"""Optional server-wide login, independent of the selected profile."""
from hashlib import sha256
import re
import secrets
import time

import click
from flask import abort, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from i18n import translate as tr
import profiles


SCHEMA = """
CREATE TABLE IF NOT EXISTS app_settings (
    id INTEGER PRIMARY KEY CHECK(id=1),
    password_hash TEXT,
    failures INTEGER NOT NULL DEFAULT 0,
    retry_at INTEGER NOT NULL DEFAULT 0,
    interval_days INTEGER NOT NULL DEFAULT 0,
    retention_days INTEGER NOT NULL DEFAULT 30
);
INSERT OR IGNORE INTO app_settings(id) VALUES(1);
CREATE TABLE IF NOT EXISTS app_session (
    digest TEXT PRIMARY KEY,
    expires INTEGER NOT NULL
);
"""
LIFETIME = 12 * 3600


def _digest():
    return sha256(session.get("access", "").encode()).hexdigest()


def _new_secret(value):
    is_password = len(value.strip()) >= 10 and len(value) <= 128
    if not (re.fullmatch(r"[0-9]{4,8}", value) or is_password):
        raise ValueError(tr("Nutze eine PIN mit 4–8 Ziffern oder ein Passwort mit 10–128 Zeichen."))
    return generate_password_hash(value, method="scrypt:32768:8:3")


def _verify(db):
    row = db.execute("SELECT * FROM app_settings WHERE id=1").fetchone()
    if not row["password_hash"]:
        return
    now = int(time.time())
    wait = tr("Zu viele Fehlversuche. Bitte warte vor dem nächsten Versuch.")
    if row["retry_at"] > now:
        raise ValueError(wait)
    value = request.form.get("secret", "")
    if not 4 <= len(value) <= 128 or not check_password_hash(row["password_hash"], value):
        failures = row["failures"] + 1
        delay = profiles.retry_delay(failures)
        db.execute("UPDATE app_settings SET failures=?, retry_at=?", (failures, now + delay))
        db.commit()
        raise ValueError(wait if delay else tr("Die App-PIN oder das Passwort ist falsch."))
    db.execute("UPDATE app_settings SET failures=0, retry_at=0")


def can_manage(db):
    if g.profiles_enabled:
        return bool(g.profile and g.profile["id"] == 1 and
                    (g.profile["protected"] or not profiles.has_protected_children(db)))
    return True


def authorize_profile(db):
    """Confirm the current profile and credentials under the write lock."""
    enabled = bool(db.execute("SELECT pin_hash IS NOT NULL FROM user_profile WHERE id=1").fetchone()[0])
    if enabled != g.profiles_enabled:
        abort(403)
    _verify(db)
    if enabled:
        profile = db.execute(profiles.SESSION_SQL, (profiles.session_digest(), int(time.time()))).fetchone()
        if not profile or profile["id"] != g.profile["id"]:
            abort(403)
        profiles.verify(db, profile["id"])


def authorize(db):
    """Call inside a write transaction. Confirm the current administrator's credentials."""
    if not can_manage(db):
        abort(403)
    authorize_profile(db)


def _replace(db, hashed):
    db.execute("UPDATE app_settings SET password_hash=?, failures=0, retry_at=0", (hashed,))
    db.execute("DELETE FROM app_session")
    db.execute("DELETE FROM profile_session")
    db.execute("DELETE FROM api_key")


def configure(db):
    if request.form.get("remove") == "yes" and g.app_protected:
        hashed = None
    else:
        value = request.form.get("new_secret", "")
        if value != request.form.get("repeat_secret"):
            raise ValueError(tr("Die Eingaben stimmen nicht überein."))
        hashed = _new_secret(value)
    _replace(db, hashed)
    session.clear()


def install(app, get_db, csrf_token, check_csrf):
    @app.before_request
    def guard_application():
        if request.blueprint == "api" or request.endpoint in ("static", "service_worker", None):
            return
        db = get_db()
        g.app_protected = bool(db.execute("SELECT password_hash IS NOT NULL FROM app_settings").fetchone()[0])
        if request.endpoint == "unlock_app" or not g.app_protected:
            return
        row = db.execute("SELECT expires FROM app_session WHERE digest=? AND expires>?",
                         (_digest(), int(time.time()))).fetchone() if session.get("access") else None
        if row:
            g.app_expires = row[0]
            g.app_tag = _digest()[:16]
        else:
            if request.endpoint != "app_status":
                session.clear()
            if request.method == "GET" and request.endpoint in (
                "index", "statistics", "admin", "profiles.manage", "tools.manage"
            ):
                return redirect(url_for("unlock_app"), code=303)
            abort(401)

    @app.get("/app-status")
    def app_status():
        if not g.app_protected:
            abort(401)
        return {"tag": g.app_tag, "remaining": max(0, g.app_expires - int(time.time()))}

    @app.route("/unlock", methods=["GET", "POST"])
    def unlock_app():
        db = get_db()
        if not g.app_protected:
            return redirect(url_for("index"), code=303)
        error = None
        if request.method == "POST":
            request.max_content_length = 8192
            if not check_csrf():
                return redirect(url_for("unlock_app"), code=303)
            try:
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    _verify(db)
                    now = int(time.time())
                    db.execute("DELETE FROM app_session WHERE expires<=? OR digest=?", (now, _digest()))
                    session.clear()
                    session["access"] = secrets.token_urlsafe(32)
                    db.execute("INSERT INTO app_session VALUES (?,?)", (_digest(), now + LIFETIME))
                return redirect(url_for("index"), code=303)
            except ValueError as exc:
                error = str(exc)
        return render_template("unlock.html", csrf_token=csrf_token(), error=error), 401 if error else 200

    @app.post("/lock")
    def lock_app():
        db = get_db()
        if not check_csrf():
            abort(400)
        with db:
            db.execute("DELETE FROM app_session WHERE digest=?", (_digest(),))
            db.execute("DELETE FROM profile_session WHERE digest=?", (profiles.session_digest(),))
        session.clear()
        return redirect(url_for("unlock_app"), code=303)

    @app.context_processor
    def lock_context():
        if g.get("app_protected"):
            return {"lock_csrf": csrf_token()}
        return {}

    @app.cli.command("reset-app-password")
    def reset():
        """Replace a forgotten application secret at the server console."""
        value = click.prompt("Neue App-PIN oder Passwort", hide_input=True, confirmation_prompt=True)
        try:
            hashed = _new_secret(value)
        except ValueError as exc:
            raise click.ClickException(str(exc)) from exc
        with get_db() as db:
            _replace(db, hashed)
        click.echo("App-Schutz aktualisiert.")
