"""Read-only inventory API. Browser sessions never authorize these routes."""
import re
import secrets
from collections import defaultdict
from datetime import date
from hashlib import sha256

from flask import Blueprint, abort, g, request

import preferences
import profile_store
import reports
from i18n import translate as tr


def create_key(db, form):
    name = " ".join(form.get("name", "").split())
    if not 1 <= len(name) <= 48 or not name.isprintable():
        raise ValueError(tr("Gib dem Schlüssel einen Namen mit 1 bis 48 Zeichen."))
    token = "sb_" + secrets.token_urlsafe(32)
    result = db.execute(
        "INSERT INTO api_key(profile_id, digest, name, include_strains) VALUES(current_profile(), ?, ?, ?) "
        "ON CONFLICT(profile_id, name) DO NOTHING",
        (sha256(token.encode()).hexdigest(), name, form.get("include_strains") == "yes"),
    )
    if not result.rowcount:
        raise ValueError(tr("Dieser Schlüsselname ist bereits vergeben."))
    db.execute("INSERT OR IGNORE INTO api_profile(profile_id) VALUES(current_profile())")
    return token


def revoke_key(db, key_id):
    if key_id is None or not 1 <= key_id < 2**63:
        abort(404)
    if not db.execute(
        "DELETE FROM api_key WHERE profile_id=current_profile() AND id=?", (key_id,)
    ).rowcount:
        abort(404)


def install(app, get_db):
    bp = Blueprint("api", __name__, url_prefix="/api/v1")

    @bp.before_request
    def authenticate():
        match = re.fullmatch(r"(?i:Bearer) +(sb_[A-Za-z0-9_-]{43})", request.headers.get("Authorization", ""))
        unauthorized = {"error": "unauthorized"}, 401, {"WWW-Authenticate": 'Bearer realm="Stashbook"'}
        if not match:
            return unauthorized
        db = get_db()
        db.execute("BEGIN")
        key = db.execute("SELECT profile_id, include_strains, public_id FROM api_key "
                         "JOIN api_profile USING (profile_id) WHERE digest=?",
                         (sha256(match[1].encode()).hexdigest(),)).fetchone()
        if not key:
            return unauthorized
        profile_store.bind(db, key["profile_id"])
        db.execute("PRAGMA query_only=ON")
        g.preferences = preferences.read(db)
        g.include_strains = key["include_strains"]
        g.api_profile = key["public_id"]

    @bp.get("/status")
    def status():
        db = get_db()
        purchases = db.execute(
            "SELECT p.strain_id, p.purchased_on, b.remaining_mg FROM active_purchase p "
            "JOIN purchase_balance b ON b.id=p.id"
        ).fetchall()
        amounts = defaultdict(int)
        for row in purchases:
            amounts[row["strain_id"]] += row["remaining_mg"]
        total = sum(amounts.values())
        deductions = db.execute("SELECT deducted_on, amount_mg, reason FROM active_deduction")
        coverage = reports.inventory_coverage(date.today(), purchases, deductions, total)
        low_count = sum(reports.low_stock(mg) for mg in amounts.values())
        return {
            "total_mg": total, "coverage_days": coverage["coverage"],
            "warning_mg": g.preferences.warning_mg, "warning_days": g.preferences.warning_days,
            "low_stock": low_count > 0, "low_stock_count": low_count,
            "low_coverage": coverage["low_coverage"],
        }, 200, {"X-Stashbook-Profile": g.api_profile}

    @bp.get("/strains")
    def strains():
        if not g.include_strains:
            return {"error": "insufficient_scope"}, 403
        rows = get_db().execute(
            "SELECT s.id, s.name, COALESCE(SUM(b.remaining_mg),0) AS remaining_mg FROM active_strain s "
            "LEFT JOIN purchase p ON p.strain_id=s.id LEFT JOIN purchase_balance b ON b.id=p.id "
            "GROUP BY s.id ORDER BY s.name COLLATE NOCASE, s.id"
        )
        return {"strains": [dict(row, low_stock=reports.low_stock(row["remaining_mg"])) for row in rows]}

    @app.errorhandler(404)
    @app.errorhandler(405)
    def routing_error(error):
        if not request.path.startswith("/api/"):
            return error
        response = error.get_response()
        response.data = app.json.dumps({"error": "not_found" if error.code == 404 else "method_not_allowed"})
        response.mimetype = "application/json"
        return response

    app.register_blueprint(bp)
