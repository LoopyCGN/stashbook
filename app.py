"""Small, local-only Stashbook inventory application."""

from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from fractions import Fraction
import hmac
from pathlib import Path
import re
import secrets
import sqlite3
import time
import unicodedata

from flask import (
    Flask, Response, abort, current_app, flash, g, get_flashed_messages, jsonify, redirect,
    render_template, request, session, url_for,
)

import access
import backups
import catalog_lookup
import database
import i18n
import maintenance
import preferences
import profile_store
import profiles as users
import reports
import settings
import sortenbuch
import statistics_view
from i18n import translate as tr


_PLAIN_DECIMAL = re.compile(r"[0-9]+(?:[.,][0-9]+)?")
_SQLITE_INTEGER_MAX = 9223372036854775807
# This is the largest total accepted by the legacy ``price`` parser
# (nine whole-number digits plus cents).  Keep the derived €/g total within
# the same per-row bound so aggregate SUMs cannot overflow SQLite sooner than
# they could with legacy purchases.
_MAX_PRICE_CENTS = 99999999999
PROFILE_LABELS = {
    "Indica Dominant": "Indica-dominant", "Indica Dominant Hybrid": "Indica-dominant",
    "Sativa Dominant": "Sativa-dominant", "Sativa Dominant Hybrid": "Sativa-dominant",
    "Balanced Hybrid": "Ausgewogener Hybrid",
}


def _display_profile(profile):
    if not profile:
        return None
    data = dict(profile)
    kind = data.get("stat_type", "unknown")
    data["type_label"] = tr(PROFILE_LABELS.get(data.get("type"), reports.STRAIN_TYPES[kind]))
    data["source"] = tr(data["source"])
    for key in ("thc", "cbd"):
        if data.get(key):
            data[key] = i18n.number(data[key])
    return data


def _catalog_choice(choice, query):
    """Resolve immutable IDs locally. No client-supplied profile values are trusted."""
    if choice.startswith("ci:"):
        row = catalog_lookup.ci_index()[0].get(choice[3:])
        if not row:
            raise ValueError(tr("CI-Sorte nicht gefunden."))
        return catalog_lookup.ci_card(row), choice, []
    if not choice.startswith("catalog:"):
        raise ValueError(tr("Bitte eine Sorte auswählen."))
    provider_id = choice[len("catalog:"):]
    if not provider_id or len(provider_id) > 200 or not 1 <= len(query) <= 100:
        raise ValueError(tr("Katalogsorte nicht gefunden."))
    import strain_provider
    try:
        results = strain_provider.search(query)
    except strain_provider.ProviderError:
        raise ValueError(tr("Der Sortenkatalog konnte nicht geladen werden. Du kannst die Sorte selbst eintragen."))
    for item in results:
        name = item.get("name")
        if (str(item.get("provider_id", "")) == provider_id and isinstance(name, str)
                and 1 <= len(name.strip()) <= 200):
            return item, provider_id, results
    raise ValueError(tr("Katalogsorte nicht gefunden."))


def _decimal_integer(value, scale, label, *, allow_zero=False):
    """Parse a bounded plain decimal into an integer without rounding."""
    text = (value or "").strip()
    if not _PLAIN_DECIMAL.fullmatch(text):
        raise ValueError(tr("Bitte eine gültige Menge für {label} eingeben.", label=tr(label)))
    normalized = text.replace(",", ".")
    whole, dot, fraction = normalized.partition(".")
    places = len(str(scale)) - 1
    whole = whole.lstrip("0") or "0"
    # Keep each entry small enough that aggregates stay within SQLite's integer range.
    if len(whole) > (12 if scale == 1 else 9):
        raise ValueError(tr("{label} ist zu groß.", label=tr(label)))
    if dot and len(fraction) > places:
        raise ValueError(tr("{label} darf höchstens {places} Nachkommastellen haben.", label=tr(label), places=places))
    fraction_value = int((fraction + ("0" * places))[:places]) if fraction else 0
    result = int(whole) * scale + fraction_value
    if result == 0 and not allow_zero:
        raise ValueError(tr("{label} muss größer als 0 sein.", label=tr(label)))
    return result


def _weight(value, unit=None, *, allow_zero=False):
    """Parse in the selected unit, rounding to mg only at the storage boundary."""
    unit = unit or preferences.current().unit
    scale = 10 ** unit.places
    quantity = Fraction(_decimal_integer(value, scale, "Menge", allow_zero=allow_zero), scale)
    mg = preferences.round_half_up(quantity * unit.mg)
    if quantity and mg < 1:
        raise ValueError(tr("Die kleinste speicherbare Menge ist 1 mg."))
    if mg > 999_999_999_999:
        raise ValueError(tr("{label} ist zu groß.", label=tr("Menge")))
    return mg, quantity


def _setting_weight(value, unit):
    if unit not in preferences.UNITS:
        raise ValueError(tr("Bitte prüfe die ausgewählten Einstellungen."))
    return _weight(value, preferences.UNITS[unit])[0] if value.strip() else None


def _booking_time(value):
    if not value:
        return None
    if not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", value):
        raise ValueError(tr("Bitte eine gültige Uhrzeit eingeben."))
    return value


def _booking_now():
    # A Docker server can run in UTC while the browser is in a different time zone.
    offset = request.form.get("utc_offset", "")
    if re.fullmatch(r"-?[0-9]{1,3}", offset) and abs(int(offset)) <= 840:
        return datetime.now(timezone(timedelta(minutes=int(offset))))
    return datetime.now()


def _storage(form, existing=""):
    if not g.preferences.storage_enabled:
        return existing
    value = form.get("storage", existing).strip()
    if len(value) > 100:
        raise ValueError(tr("Der Lagerort darf höchstens 100 Zeichen lang sein."))
    return value


def _purchase_price_cents(form, quantity, *, existing_price_cents=None):
    """Use the entered quantity for pricing before rounding its weight to mg."""
    if form.get("price_mode") == "total":
        return _decimal_integer(form.get("price"), 100, "Preis", allow_zero=True)
    # Keep the original field names for compatibility with existing forms.
    rate = form.get("price_per_gram")
    if rate is not None and rate.strip():
        millionths = _decimal_integer(rate, 1_000_000, "Preis", allow_zero=True)
        cents = preferences.round_half_up(quantity * millionths / 10_000)
        if cents > _MAX_PRICE_CENTS:
            raise ValueError(tr("Der Gesamtpreis ist zu groß."))
        return cents
    if rate is None and "price" in form:
        return _decimal_integer(form.get("price"), 100, "Preis", allow_zero=True)
    if existing_price_cents is not None:
        return existing_price_cents
    raise ValueError(tr("Bitte einen Preis pro Einheit eingeben."))


def _purchase_fields(form, *, existing_price_cents=None):
    """Validate fields shared by purchase creation and editing."""
    amount_mg, quantity = _weight(form.get("grams"))
    price_cents = _purchase_price_cents(form, quantity, existing_price_cents=existing_price_cents)
    purchased_on = _valid_date(form.get("purchased_on"))
    shop = (form.get("shop") or "").strip()
    if len(shop) > 500:
        raise ValueError(tr("Der Shopname ist zu lang."))
    return amount_mg, price_cents, shop, purchased_on


def _valid_date(value):
    try:
        return date.fromisoformat(value).isoformat()
    except (TypeError, ValueError):
        raise ValueError(tr("Bitte ein gültiges Datum wählen."))


def _percentage_basis_points(value, label):
    """Parse an optional percentage into hundredths of a percentage point."""
    text = (value or "").strip()
    if not text:
        return None
    if not _PLAIN_DECIMAL.fullmatch(text):
        raise ValueError(tr("Bitte einen gültigen Wert für {label} eingeben.", label=tr(label)))
    normalized = text.replace(",", ".")
    whole, dot, fraction = normalized.partition(".")
    if dot and len(fraction) > 2:
        raise ValueError(tr("{label} darf höchstens {places} Nachkommastellen haben.", label=tr(label), places=2))
    whole = whole.lstrip("0") or "0"
    fraction_value = int((fraction + "00")[:2]) if fraction else 0
    result = int(whole) * 100 + fraction_value
    if result > 10000:
        raise ValueError(tr("{label} muss zwischen 0 und 100 liegen.", label=tr(label)))
    return result


def _new_batch(db, strain_id, code, thc_bp, cbd_bp):
    # Both callers hold BEGIN IMMEDIATE while allocating a number and saving the purchase.
    if not code:
        used = {row["code"] for row in db.execute("SELECT code FROM active_batch WHERE strain_id=?", (strain_id,))}
        number = 1
        while f"{number:03d}" in used:
            number += 1
        code = f"{number:03d}"
    return db.execute(
        "INSERT INTO strain_batch(strain_id, code, thc_bp, cbd_bp) VALUES (?, ?, ?, ?)",
        (strain_id, code, thc_bp, cbd_bp),
    ).lastrowid


def _purchase_batch(db, strain_id, form, thc_bp, cbd_bp):
    code = form["batch_code"].strip()
    if form["reuse_batch"] or form["batch_id"]:
        batch_id = form["batch_id"]
        if (form["reuse_batch"] != "1" or code or not re.fullmatch(r"[0-9]{1,19}", batch_id)
                or int(batch_id) > _SQLITE_INTEGER_MAX):
            raise ValueError(tr("Bitte eine vorhandene Charge dieser Sorte auswählen."))
        batch = db.execute(
            "SELECT id, thc_bp, cbd_bp FROM active_batch WHERE strain_id=? AND id=?",
            (strain_id, int(batch_id)),
        ).fetchone()
        if not batch:
            raise ValueError(tr("Bitte eine vorhandene Charge dieser Sorte auswählen."))
    elif code:
        # A manually entered package number also works without JavaScript.
        batch = db.execute(
            "SELECT id, thc_bp, cbd_bp FROM active_batch WHERE strain_id=? AND code=? COLLATE NOCASE",
            (strain_id, code),
        ).fetchone()
    else:
        batch = None
    if batch is None:
        return _new_batch(db, strain_id, code, thc_bp, cbd_bp)
    for label, posted, column in (("THC", thc_bp, "thc_bp"), ("CBD", cbd_bp, "cbd_bp")):
        if posted is None:
            continue
        if batch[column] is None:
            db.execute(f"UPDATE strain_batch SET {column}=? WHERE id=?", (posted, batch["id"]))
        elif posted != batch[column]:
            raise ValueError(tr("{label}-Wert weicht von der Charge ab. Bitte ändere den Wert in der Charge im Bestand.", label=tr(label)))
    return batch["id"]


def _db():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"], timeout=5)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
        g.db.execute("PRAGMA busy_timeout = 5000")
    return g.db


def _csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)
    return session["csrf_token"]


def _check_csrf():
    expected = session.get("csrf_token")
    supplied = request.form.get("csrf_token")
    if not isinstance(expected, str) or not expected or not isinstance(supplied, str) or not supplied:
        valid = False
    else:
        try:
            valid = hmac.compare_digest(expected.encode("utf-8"), supplied.encode("utf-8"))
        except (TypeError, UnicodeError):
            valid = False
    if not valid:
        flash(tr("Sitzung abgelaufen. Bitte erneut versuchen."), "error")
        return False
    return True


def create_app(config=None):
    app = Flask(__name__, instance_relative_config=True)
    i18n.install(app)
    app.config.from_mapping(
        SECRET_KEY=settings.setting("SECRET") or secrets.token_hex(32),
        HOST="127.0.0.1",
        DEBUG=False,
    )
    if config:
        app.config.update(config)
    if "DATABASE" not in app.config:
        app.config["DATABASE"] = settings.database_path(app.instance_path)
    database.initialize(app.config["DATABASE"])

    access.install(app, _db, _csrf_token, _check_csrf)
    users.install(app, _db, _csrf_token, _check_csrf)
    maintenance.install(app, _db, _csrf_token, _check_csrf)
    backups.install(app)

    @app.before_request
    def load_preferences():
        if request.endpoint in ("static", "service_worker", "unlock_app", "lock_app", "app_status", None):
            return
        if not g.get("locked"):
            profile_store.bind(_db(), g.profile["id"] if g.profile else 1)
            g.preferences = preferences.read(_db())
        if request.blueprint in ("profiles", "tools"):
            return
        if request.endpoint == "save_ratings":
            request.max_content_length = sortenbuch.REQUEST_LIMIT
            # One multipart form contains the strain and all of its batches.
            request.max_form_parts = 10_000
        # Do not silently interpret an open form using newly selected units.
        if request.method == "POST" and request.endpoint not in ("admin", "strain_lookup"):
            revision = request.form.get("settings_revision", "0")
            if revision != str(g.preferences.revision):
                flash(tr("Die Einstellungen wurden geändert. Bitte lade die Seite neu."), "error")
                return stock_response()

    @app.errorhandler(413)
    def upload_too_large(error):
        if request.endpoint != "save_ratings":
            return error
        flash(tr("Bitte pro Speichervorgang höchstens 24 MiB hochladen."), "error")
        return stock_response("bestand")

    @app.get("/sw.js")
    def service_worker():
        page = render_template("offline.html")
        response = Response(render_template("service_worker.js", offline=page), mimetype="text/javascript")
        response.cache_control.no_cache = True
        response.cache_control.private = True
        return response

    @app.get("/photos/<int:photo_id>")
    def photo(photo_id):
        if photo_id > _SQLITE_INTEGER_MAX:
            abort(404)
        field = "thumbnail" if request.args.get("size") == "small" else "image"
        row = _db().execute(f"SELECT {field} FROM active_photo WHERE id=?", (photo_id,)).fetchone()
        if row is None:
            abort(404)
        response = Response(row[0], mimetype="image/jpeg")
        response.cache_control.no_store = True
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.context_processor
    def display_preferences():
        pref = preferences.current()
        return dict(
            settings=pref, weight_unit=pref.weight_unit, currency=pref.symbol,
            price_unit=f"{pref.symbol}/{pref.weight_unit}",
            daily_unit=tr("{unit}/Tag", unit=pref.weight_unit),
        )

    @app.route("/admin", methods=["GET", "POST"])
    def admin():
        error = None
        if request.method == "POST":
            if not _check_csrf():
                return redirect(url_for("admin"))
            try:
                quick_amounts = g.preferences.quick_amounts
                if "quick_amount" in request.form:
                    amounts = request.form.getlist("quick_amount")
                    units = request.form.getlist("quick_unit") or [g.preferences.weight_unit] * len(amounts)
                    if len(amounts) != len(units):
                        raise ValueError(tr("Bitte prüfe die ausgewählten Einstellungen."))
                    quick_amounts = [mg for value, unit in zip(amounts, units)
                                     if (mg := _setting_weight(value, unit))]
                    if len(set(quick_amounts)) != len(quick_amounts):
                        raise ValueError(tr("Bitte gib jede Schnellabzugsmenge nur einmal ein."))
                warning_mg = g.preferences.warning_mg
                if "warning_amount" in request.form:
                    warning_mg = _setting_weight(request.form["warning_amount"],
                                                 request.form.get("warning_unit", g.preferences.weight_unit))
                budget_cents = g.preferences.budget_cents
                if "budget" in request.form:
                    raw = request.form["budget"].strip()
                    budget_cents = _decimal_integer(raw, 100, "Monatsbudget") if raw else None
                preferences.save(_db(), request.form, quick_amounts=quick_amounts,
                                 warning_mg=warning_mg, budget_cents=budget_cents)
            except ValueError as exc:
                error = str(exc)
            else:
                g.preferences = preferences.read(_db())
                flash(tr("Einstellungen gespeichert."), "success")
                return redirect(url_for("admin"), code=303)
        return render_template(
            "admin.html", version=maintenance.VERSION, csrf_token=_csrf_token(), error=error, example_cents=1500,
            currencies=preferences.CURRENCIES, units=preferences.UNITS,
            windows=preferences.WINDOWS, periods=preferences.PERIODS,
        ), 400 if error else 200

    @app.teardown_appcontext
    def close_db(_error=None):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    @app.template_filter("stars")
    def stars(value):
        return i18n.number(f"{value:g}".replace(".", ","))

    @app.template_filter("grams")
    @app.template_filter("weight")
    def weight(milligrams):
        return preferences.current().unit.amount(milligrams)

    @app.template_filter("euros")
    @app.template_filter("money")
    def money(cents):
        return preferences.decimal_text(cents, 2)

    @app.template_filter("rate_text")
    def rate_text(value):
        return preferences.decimal_text(value, preferences.current().unit.price_places)

    @app.template_filter("percentage")
    def percentage(basis_points):
        if basis_points is None:
            return ""
        basis_points = int(basis_points)
        whole, fraction = divmod(basis_points, 100)
        return i18n.number(f"{whole},{fraction:02d}".rstrip("0").rstrip(","))

    @app.template_filter("price_per_gram")
    @app.template_filter("unit_price")
    def unit_price(price_cents, amount_mg):
        return rate_text(preferences.current().unit.price(price_cents, amount_mg))

    def render_index(q="", purchase_form=None, results=None, search_error=""):
        db = _db()
        strains = [dict(row) for row in db.execute("SELECT id, name, strain_type, provider_id, favorite FROM active_strain")]
        purchases = [dict(row) for row in db.execute(
            "SELECT p.id, s.name AS strain_name, p.amount_mg, r.remaining_mg, p.price_cents, p.shop, p.purchased_on, "
            "p.strain_id, p.batch_id, p.booked_at, p.storage, b.code AS batch_code, "
            "COALESCE(b.thc_bp, p.thc_bp) AS thc_bp, COALESCE(b.cbd_bp, p.cbd_bp) AS cbd_bp "
            "FROM active_purchase p JOIN strain s ON s.id=p.strain_id LEFT JOIN strain_batch b ON b.id=p.batch_id "
            "JOIN purchase_balance r ON r.id=p.id "
            "ORDER BY p.purchased_on DESC, p.id DESC"
        ).fetchall()]
        # Purchases are newest first, including the entry order for purchases on the same day.
        latest = {}
        shops = {}
        storage_places = {}
        for purchase in purchases:
            if not g.preferences.storage_enabled:
                purchase["storage"] = ""
            if purchase["storage"]:
                storage_places.setdefault(purchase["storage"].casefold(), purchase["storage"])
            shop = purchase["shop"].strip()
            if shop:
                shops.setdefault(shop.casefold(), shop)
            if purchase["batch_id"] is not None:
                latest.setdefault(purchase["batch_id"], (purchase["purchased_on"], purchase["id"]))
        batches = [dict(row) for row in db.execute(
            "SELECT id, strain_id, code, thc_bp, cbd_bp FROM active_batch ORDER BY code COLLATE NOCASE"
        )]
        batches.sort(key=lambda batch: latest.get(batch["id"], ()), reverse=True)
        batches_by_strain = defaultdict(list)
        for batch in batches:
            last = latest.get(batch["id"])
            batch["last_purchase"] = i18n.display_date(last[0]) if last else None
            batches_by_strain[batch["strain_id"]].append(batch)
        strain_ratings, batch_ratings = {}, {}
        for rating in db.execute("SELECT * FROM active_rating"):
            if rating["batch_id"] is None:
                strain_ratings[rating["strain_id"]] = rating
            else:
                batch_ratings[rating["batch_id"]] = rating
        # Keep binary data out of inventory queries and the purchase picker.
        strain_photos, batch_photos = {}, {}
        for photo in db.execute("SELECT id, strain_id, batch_id FROM active_photo"):
            if photo["batch_id"] is None:
                strain_photos[photo["strain_id"]] = photo["id"]
            else:
                batch_photos[photo["batch_id"]] = photo["id"]
        tag_choices = {}
        events_by_strain = defaultdict(list)
        total_value = Fraction()
        purchases_by_strain = {}
        for purchase in purchases:
            events_by_strain[purchase["strain_id"]].append({
                "day": purchase["purchased_on"], "reason": "purchase", **purchase,
            })
            purchases_by_strain.setdefault(purchase["strain_id"], []).append(purchase)
        for strain in strains:
            strain["rating"] = strain_ratings.get(strain["id"])
            strain["photo"] = strain_photos.get(strain["id"])
            strain["tags"] = sortenbuch.tags(strain["rating"]["tags"]) if strain["rating"] else {}
            for key, label in strain["tags"].items():
                tag_choices.setdefault(key, label)
            scores = [batch_ratings[b["id"]]["stars"] for b in batches_by_strain[strain["id"]]
                      if b["id"] in batch_ratings and batch_ratings[b["id"]]["stars"] is not None]
            strain["batch_average"] = sum(scores) / len(scores) if scores else None
            if scores:
                tenths = int((20 * sum(scores) + len(scores)) // (2 * len(scores)))
                strain["batch_average_label"] = i18n.number(f"{tenths // 10},{tenths % 10}")
            strain["profile"] = _display_profile(catalog_lookup.local_profile(strain["name"], strain["provider_id"]))
            lots = purchases_by_strain.get(strain["id"], [])
            active = [lot for lot in lots if lot["remaining_mg"] > 0]
            strain["remaining_mg"] = sum(lot["remaining_mg"] for lot in lots)
            strain["is_in_stock"] = bool(active)
            strain["low_stock"] = 0 < strain["remaining_mg"] <= (g.preferences.warning_mg or 0)
            groups = {}
            for lot in active:
                groups.setdefault(lot["batch_id"], []).append(lot)
            strain["active_groups"] = list(groups.values())
            strain["active_amount_mg"] = sum(lot["amount_mg"] for lot in active)
            remaining_value = sum(
                (Fraction(lot["price_cents"] * lot["remaining_mg"], lot["amount_mg"]) for lot in active),
                Fraction(),
            )
            total_value += remaining_value
            strain["value_cents"] = reports.rounded_cents(remaining_value)
            strain["unit_cents"] = reports.rounded_cents(remaining_value * 1000 / strain["remaining_mg"]) if active else None
            profile = strain["profile"] or {}
            strain["search"] = " ".join(dict.fromkeys(
                [profile.get(key, "") for key in ("name", "breeder", "variant", "type_label")] +
                list(strain["tags"].values()) +
                [lot["shop"] for lot in lots if lot["shop"]] +
                [lot["storage"] for lot in active if lot["storage"]] +
                [batch["code"] for batch in batches_by_strain[strain["id"]]]
            ))
            strain["active_purchase_count"] = len(active)
            strain["active_batch_count"] = len({lot["batch_id"] for lot in active if lot["batch_id"] is not None})
            strain["last_purchased_on"] = max((lot["purchased_on"] for lot in lots), default=None)
            price_values = [g.preferences.unit.price(lot["price_cents"], lot["amount_mg"]) for lot in active]
            strain["price_per_gram_min_cents"] = min(price_values) if price_values else None
            strain["price_per_gram_max_cents"] = max(price_values) if price_values else None
            for key in ("thc_bp", "cbd_bp"):
                values = [lot[key] for lot in active if lot[key] is not None]
                strain[f"{key}_min"] = min(values) if values else None
                strain[f"{key}_max"] = max(values) if values else None
        strains.sort(key=lambda s: (not s["favorite"], not s["is_in_stock"], s["name"].casefold(), s["id"]))
        book = dict(details=sortenbuch.DETAILS, repurchase=sortenbuch.REPURCHASE,
                    strain_types={key: tr(label) for key, label in reports.STRAIN_TYPES.items()})
        view = request.args.get("ansicht")
        if request.method == "GET" and view in ("vergleich", "chargen"):
            by_id = {str(s["id"]): s for s in strains}
            selected = list(dict.fromkeys(request.args.getlist("sorte")))
            if any(key not in by_id for key in selected):
                abort(404)
            if view == "chargen":
                if len(selected) != 1:
                    abort(400)
                strain = by_id[selected[0]]
                lots = defaultdict(list)
                for lot in purchases_by_strain.get(strain["id"], []):
                    lots[lot["batch_id"]].append(lot)
                columns = []
                for batch in batches_by_strain[strain["id"]]:
                    batch_lots = lots[batch["id"]]
                    columns.append(dict(batch, name=batch["code"], lots=batch_lots,
                                        remaining_mg=sum(p["remaining_mg"] for p in batch_lots),
                                        rating=batch_ratings.get(batch["id"]), photo=batch_photos.get(batch["id"])))
                return render_template("comparison.html", strain=strain, columns=columns, **book)
            if len(selected) < 2:
                flash(tr("Bitte mindestens zwei Sorten auswählen."), "error")
                return redirect(url_for("index", _anchor="bestand"))
            columns = [by_id[key] for key in selected]
            for strain in columns:
                strain["lots"] = purchases_by_strain.get(strain["id"], [])[:1]
            return render_template("comparison.html", strain=None, columns=columns, **book)

        deductions = [dict(row) for row in db.execute(
            "SELECT d.id, s.name AS strain_name, d.purchase_id, d.amount_mg, d.reason, d.deducted_on, d.booked_at, "
            "p.strain_id, p.purchased_on, b.code AS batch_code "
            "FROM active_deduction d JOIN purchase p ON p.id=d.purchase_id JOIN strain s ON s.id=p.strain_id "
            "LEFT JOIN strain_batch b ON b.id=p.batch_id "
            "ORDER BY d.deducted_on DESC, d.id DESC"
        ).fetchall()]
        today = date.today()
        window_end = today.isoformat()
        first_dates = [row["purchased_on"] for row in purchases] + [row["deducted_on"] for row in deductions]
        first_booking = min((date.fromisoformat(day) for day in first_dates if day <= window_end), default=None)
        daily = defaultdict(int)
        for row in deductions:
            events_by_strain[row["strain_id"]].append({"day": row["deducted_on"], **row})
            if row["reason"] == "consumption":
                daily[date.fromisoformat(row["deducted_on"])] += row["amount_mg"]
        movements = deductions.copy()
        for row in reports.stocktakes(db):
            entry = dict(row, reason="stocktake", day=row["checked_on"], deducted_on=row["checked_on"])
            events_by_strain[row["strain_id"]].append(entry)
            movements.append(entry)
        movements.sort(key=lambda e: (e["deducted_on"], e["booked_at"] or "", e["reason"] == "stocktake", e["id"]), reverse=True)
        total_mg = sum(row["remaining_mg"] for row in strains)
        coverage = reports.coverage(today, first_booking, daily, total_mg)
        for rows in events_by_strain.values():
            rows.sort(key=lambda e: (e["day"], e["booked_at"] or "", e["reason"] != "purchase",
                                     e["reason"] == "stocktake", e["id"]), reverse=True)
        end_days = coverage["coverage"]
        end_date = None
        if total_mg and end_days is not None and end_days <= (date.max - today).days:
            end_date = (today + timedelta(days=end_days)).isoformat()
        if results is None:
            if len(q) > 100:
                search_error = tr("Suchanfrage ist zu lang.")
                results = []
            elif q and not search_error:
                import strain_provider

                try:
                    results = strain_provider.search(q)
                except strain_provider.ProviderError:
                    search_error = tr("Der Sortenkatalog konnte nicht geladen werden. Du kannst die Sorte selbst eintragen.")
                    results = []
            else:
                results = []
        return render_template(
            "index.html", strains=strains, purchases=purchases, batches=batches, deductions=deductions, movements=movements,
            undo=session.pop("quick_undo", None),
            purchases_by_strain=purchases_by_strain, batches_by_strain=batches_by_strain,
            batch_ratings=batch_ratings, batch_photos=batch_photos,
            tag_choices=sorted(tag_choices.items()),
            events_by_strain=events_by_strain, stock_value=reports.rounded_cents(total_value), end_date=end_date,
            shops=sorted(shops.values(), key=str.casefold),
            storage_places=sorted(storage_places.values(), key=str.casefold),
            low_coverage=(g.preferences.warning_days is not None and end_days is not None
                          and end_days <= g.preferences.warning_days),
            edit_entry=next((d for d in deductions if str(d["id"]) == request.args.get("buchung")), None),
            results=results, q=q, search_error=search_error, today=window_end,
            total_mg=total_mg, coverage_days=coverage['coverage'], csrf_token=_csrf_token(),
            history_days=coverage['days'], average_mg=coverage['average'], consumed_mg=coverage['consumed'],
            purchase_form=purchase_form or {}, **book,
        )

    @app.get("/")
    def index():
        q = request.args.get("q", "").strip()
        return render_index(q=q)

    @app.post("/strain-lookup")
    def strain_lookup():
        query = request.form.get("q", "").strip()
        if not _check_csrf():
            return jsonify(message=tr("Sitzung abgelaufen. Bitte die Seite neu laden.")), 403
        if not 1 <= len(query) <= 200:
            return jsonify(message=tr("Bitte einen Sortennamen mit maximal 200 Zeichen eingeben.")), 400
        payload = catalog_lookup.lookup(query, Path(app.instance_path) / "cannalib.key")
        payload["message"] = tr(payload.get("message", ""))
        for card in payload["items"]:
            for key in ("thc", "cbd"):
                if card.get(key):
                    card[key] = i18n.number(card[key])
        response = jsonify(payload)
        response.cache_control.no_store = True
        return response

    @app.get("/strain-suggestions")
    def strain_suggestions():
        q = request.args.get("q", "").strip()
        if len(q) > 100:
            return jsonify(results=[], search_error=tr("Suchanfrage ist zu lang."))

        def normalized(value):
            decomposed = unicodedata.normalize("NFKD", value.casefold())
            return "".join(char for char in decomposed if char.isalnum())

        needle = normalized(q)
        scope = request.args.get("scope")
        rows = [] if scope == "link" else _db().execute(
            "SELECT id, name, provider_id, strain_type FROM active_strain ORDER BY name, id"
        )
        profiles = scope in ("profiles", "link")
        results = []
        known_names, known_provider_ids = set(), set()
        for row in rows:
            if row["provider_id"]:
                known_provider_ids.add(row["provider_id"])
            key = normalized(row["name"])
            profile = catalog_lookup.local_profile(row["name"], row["provider_id"]) if profiles else None
            if needle and needle not in key and not (profile and any(
                needle in normalized(profile.get(field, "")) for field in ("name", "variant", "breeder")
            )):
                continue
            if key in known_names:
                continue
            known_names.add(key)
            item = {"name": row["name"], "choice": f"existing:{row['id']}", "source": tr("Dein Bestand")}
            if profiles:
                item.update(profile=_display_profile(profile), stat_type=row["strain_type"],
                            saved_type=tr(reports.STRAIN_TYPES[row["strain_type"]]))
            results.append(item)
            if len(results) == 15:
                break
        if not needle or scope == "inventory" or len(results) == 15:
            return jsonify(results=results, search_error="")
        import strain_provider
        search_error = ""
        try:
            catalog = strain_provider.search(q)
        except strain_provider.ProviderError:
            search_error = tr("Der Sortenkatalog konnte nicht geladen werden. Du kannst die Sorte selbst eintragen.")
            catalog = []
        if profiles:
            catalog = catalog_lookup.ci_search(q) + catalog
            # Keep exact product and variant matches ahead of partial names.
            catalog.sort(key=lambda c: (
                needle not in (normalized(c["name"]), normalized(c.get("variant", ""))),
                not c.get("provider_id", "").startswith("apotheke"),
                c.get("stat_type", "unknown") == "unknown",
                not normalized(c["name"]).startswith(needle),
            ))
        seen = set()
        for item in catalog:
            if not isinstance(item, dict):
                continue
            name, provider_id = item.get("name"), item.get("local_choice") or item.get("provider_id")
            if not isinstance(name, str) or not isinstance(provider_id, (str, int)):
                continue
            name, provider_id = name.strip(), str(provider_id)
            if not name or len(name) > 200 or not provider_id or len(provider_id) > 200:
                continue
            key = normalized(name)
            if key in known_names or provider_id in known_provider_ids:
                continue
            identity = (key, *(item.get(k) for k in ("source", "variant", "breeder", "type", "stat_type", "thc", "cbd", "parents")))
            if identity in seen:
                continue
            seen.add(identity)
            if not profiles:
                known_names.add(key)
            known_provider_ids.add(provider_id)
            choice = item.get("local_choice") or f"catalog:{provider_id}"
            entry = {"name": name, "choice": choice, "source": tr(item.get("source") or "Katalog")}
            if profiles:
                entry.update(profile=_display_profile(item), stat_type=item.get("stat_type", "unknown"))
            results.append(entry)
            if len(results) == 15:
                break
        return jsonify(results=results, search_error=search_error)

    def stock_response(anchor=None, **extra):
        # Enhanced forms stay open on validation errors. Standard HTML posts still redirect.
        if request.headers.get("Accept") == "application/json":
            category, message = get_flashed_messages(with_categories=True)[-1]
            return jsonify(message=message, **extra), 400 if category == "error" else 200
        return redirect(url_for("index", _anchor=anchor))

    @app.post("/strains/<int:strain_id>/favorite")
    def favorite(strain_id):
        if not _check_csrf():
            return stock_response()
        value = request.form.get("favorite")
        if value not in ("0", "1") or strain_id > _SQLITE_INTEGER_MAX:
            flash(tr("Bitte prüfe die ausgewählten Einstellungen."), "error")
        else:
            db = _db()
            with db:
                updated = db.execute("UPDATE strain SET favorite=? WHERE id=? AND profile_id=current_profile()", (int(value), strain_id))
            if updated.rowcount:
                flash(tr("Sorte angeheftet.") if value == "1" else tr("Sorte gelöst."), "success")
            else:
                flash(tr("Sorte nicht gefunden."), "error")
        return stock_response("bestand")

    @app.post("/purchases")
    def add_purchase():
        if not _check_csrf():
            return stock_response()
        q = request.form.get("q", "").strip()
        form = {key: request.form.get(key, "") for key in
                ("strain_choice", "manual_name", "grams", "price", "price_per_gram", "shop", "purchased_on", "q", "storage", "booked_at",
                 "strain_type", "thc_percent", "cbd_percent", "batch_code", "reuse_batch", "batch_id", "price_mode")}
        results = None
        search_error = ""
        try:
            choice = form["strain_choice"]
            selected_name, selected_provider_id = None, None
            selected_profile = None
            if choice == "manual":
                selected_name = form["manual_name"].strip()
                if not selected_name or len(selected_name) > 200:
                    raise ValueError(tr("Bitte einen gültigen Sortennamen eingeben."))
            elif choice.startswith("existing:"):
                strain_text = choice[len("existing:"):]
                if not re.fullmatch(r"[0-9]{1,19}", strain_text):
                    raise ValueError(tr("Sorte nicht gefunden."))
                strain_id = int(strain_text)
                if strain_id > _SQLITE_INTEGER_MAX:
                    raise ValueError(tr("Sorte nicht gefunden."))
            else:
                selected_profile, selected_provider_id, results = _catalog_choice(choice, q)
                selected_name = selected_profile["name"].strip()
            amount_mg, price_cents, shop, purchased_on = _purchase_fields(request.form)
            strain_type = request.form.get("strain_type", "").strip().lower()
            if strain_type and strain_type not in reports.STRAIN_TYPES:
                raise ValueError(tr("Ungültiger Sortentyp."))
            thc_bp = _percentage_basis_points(request.form.get("thc_percent"), "THC")
            cbd_bp = _percentage_basis_points(request.form.get("cbd_percent"), "CBD")
            if len(form["batch_code"].strip()) > 80:
                raise ValueError(tr("Die Chargenbezeichnung darf höchstens 80 Zeichen lang sein."))
            if len(shop) > 500:
                raise ValueError(tr("Der Shopname ist zu lang."))
            db = _db()
            db.execute("BEGIN IMMEDIATE")
            if choice.startswith("existing:"):
                if not db.execute("SELECT 1 FROM active_strain WHERE id=?", (strain_id,)).fetchone():
                    raise ValueError(tr("Sorte nicht gefunden."))
            else:
                found = db.execute("SELECT id, provider_id FROM active_strain WHERE name=? COLLATE NOCASE",
                                   (selected_name,)).fetchone()
                if not found and selected_provider_id:
                    found = db.execute("SELECT id, provider_id FROM active_strain WHERE provider_id=?", (selected_provider_id,)).fetchone()
                if found:
                    if selected_provider_id and found["provider_id"] != selected_provider_id:
                        raise ValueError(tr("Diese Sorte existiert bereits. Wähle sie im Bestand aus oder ändere ihr Profil unter Sorteninfos."))
                    strain_id = found["id"]
                else:
                    profile = selected_profile or catalog_lookup.local_profile(selected_name, None) or {}
                    initial_type = strain_type or profile.get("stat_type", "unknown")
                    db.execute("INSERT INTO strain(profile_id, name, provider_id, strain_type) VALUES (current_profile(), ?, ?, ?)",
                               (selected_name, selected_provider_id, initial_type))
                    strain_id = db.execute("SELECT last_insert_rowid()").fetchone()[0]
            if strain_type:
                db.execute("UPDATE strain SET strain_type=? WHERE id=?", (strain_type, strain_id))
            batch_id = _purchase_batch(db, strain_id, form, thc_bp, cbd_bp)
            db.execute(
                "INSERT INTO purchase(strain_id, amount_mg, price_cents, shop, purchased_on, batch_id, storage, booked_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (strain_id, amount_mg, price_cents, shop, purchased_on, batch_id, _storage(form),
                 _booking_time(form["booked_at"])),
            )
            db.commit()
        except (ValueError, TypeError, sqlite3.IntegrityError) as error:
            if "db" in g:
                g.db.rollback()
            flash(str(error), "error")
            if request.headers.get("Accept") == "application/json":
                return stock_response()
            return render_index(q=q, purchase_form=form, results=results, search_error=search_error), 400
        else:
            flash(tr("Einkauf gespeichert."), "success")
        return stock_response()

    def _explicit_delete_confirmation():
        """Require the UI's explicit, affirmative ``confirm=yes`` field."""
        return request.form.get("confirm") == "yes"

    @app.post("/purchases/<int:purchase_id>/edit")
    def edit_purchase(purchase_id):
        if not _check_csrf():
            return stock_response("bestand")
        try:
            if purchase_id > _SQLITE_INTEGER_MAX:
                raise ValueError(tr("Einkauf nicht gefunden."))
            db = _db()
            db.execute("BEGIN IMMEDIATE")
            purchase = db.execute(
                "SELECT amount_mg, price_cents, shop, purchased_on, batch_id, thc_bp, cbd_bp, storage, booked_at FROM active_purchase WHERE id=?", (purchase_id,)
            ).fetchone()
            if purchase is None:
                raise ValueError(tr("Einkauf nicht gefunden."))
            # Edit forms can submit only changed controls.  Use current values
            # for omitted fields while still validating every supplied value.
            edit_form = request.form.copy()
            edit_form.setdefault("grams", g.preferences.unit.amount(purchase["amount_mg"]))
            edit_form.setdefault("shop", purchase["shop"])
            edit_form.setdefault("purchased_on", purchase["purchased_on"])
            amount_mg, price_cents, shop, purchased_on = _purchase_fields(
                edit_form, existing_price_cents=purchase["price_cents"]
            )
            remaining = db.execute(
                "SELECT remaining_mg FROM active_balance WHERE id=?", (purchase_id,)
            ).fetchone()["remaining_mg"]
            if remaining + amount_mg < purchase["amount_mg"]:
                raise ValueError(tr("Die Menge darf nicht unter den bereits ausgetragenen Mengen liegen."))
            values = []
            for field, column, label in (("thc_percent", "thc_bp", "THC"), ("cbd_percent", "cbd_bp", "CBD")):
                if field in edit_form:
                    if purchase["batch_id"] is not None:
                        raise ValueError(tr("Bitte die Werte direkt an der Charge ändern."))
                    values.append(_percentage_basis_points(edit_form[field], label))
                else:
                    values.append(purchase[column])
            db.execute(
                "UPDATE purchase SET amount_mg=?, price_cents=?, shop=?, purchased_on=?, thc_bp=?, cbd_bp=?, "
                "storage=?, booked_at=? WHERE id=?",
                (amount_mg, price_cents, shop, purchased_on, *values, _storage(edit_form, purchase["storage"]),
                 _booking_time(edit_form.get("booked_at", purchase["booked_at"])), purchase_id),
            )
            db.commit()
        except (ValueError, TypeError, sqlite3.IntegrityError) as error:
            if "db" in g:
                g.db.rollback()
            flash(str(error), "error")
        else:
            flash(tr("Einkauf gespeichert."), "success")
        return stock_response("bestand")

    @app.post("/purchases/<int:purchase_id>/delete")
    def delete_purchase(purchase_id):
        if not _check_csrf():
            return stock_response("bestand")
        try:
            if not _explicit_delete_confirmation():
                raise ValueError(tr("Bitte das Löschen ausdrücklich bestätigen."))
            if purchase_id > _SQLITE_INTEGER_MAX:
                raise ValueError(tr("Einkauf nicht gefunden."))
            db = _db()
            db.execute("BEGIN IMMEDIATE")
            purchase = db.execute("SELECT batch_id FROM active_purchase WHERE id=?", (purchase_id,)).fetchone()
            if purchase is None:
                raise ValueError(tr("Einkauf nicht gefunden."))
            # The schema intentionally retains old foreign-key definitions, so
            # remove dependent rows explicitly in this transaction.  A batch
            # can be shared by other purchases and must never be removed here.
            db.execute("DELETE FROM deduction WHERE purchase_id=?", (purchase_id,))
            db.execute("DELETE FROM purchase WHERE id=?", (purchase_id,))
            db.commit()
        except (ValueError, TypeError, sqlite3.IntegrityError) as error:
            if "db" in g:
                g.db.rollback()
            flash(str(error), "error")
        else:
            flash(tr("Einkauf gelöscht."), "success")
        return stock_response("bestand")

    @app.post("/purchases/<int:purchase_id>/batch")
    def set_purchase_batch(purchase_id):
        if not _check_csrf():
            return stock_response("bestand")
        try:
            if purchase_id > _SQLITE_INTEGER_MAX:
                raise ValueError(tr("Einkauf nicht gefunden."))
            code = request.form.get("batch_code", "").strip()
            if len(code) > 80:
                raise ValueError(tr("Die Chargenbezeichnung darf höchstens 80 Zeichen lang sein."))
            db = _db()
            db.execute("BEGIN IMMEDIATE")
            purchase = db.execute(
                "SELECT strain_id, batch_id, thc_bp, cbd_bp FROM active_purchase WHERE id=?", (purchase_id,)
            ).fetchone()
            if purchase is None:
                raise ValueError(tr("Einkauf nicht gefunden."))
            batch_id = None
            if request.form.get("new_batch") == "1":
                if purchase["batch_id"] is not None or code:
                    raise ValueError(tr("Diesem Kauf ist bereits eine Charge zugeordnet."))
                batch_id = _new_batch(db, purchase["strain_id"], "", purchase["thc_bp"], purchase["cbd_bp"])
            elif code:
                batch = db.execute("SELECT id FROM active_batch WHERE strain_id=? AND code=? COLLATE NOCASE",
                                   (purchase["strain_id"], code)).fetchone()
                if batch:
                    batch_id = batch["id"]
                else:
                    db.execute("INSERT INTO strain_batch(strain_id, code) VALUES (?, ?)", (purchase["strain_id"], code))
                    batch_id = db.execute("SELECT last_insert_rowid()").fetchone()[0]
            db.execute("UPDATE purchase SET batch_id=? WHERE id=?", (batch_id, purchase_id))
            db.commit()
        except (ValueError, TypeError, sqlite3.IntegrityError) as error:
            if "db" in g:
                g.db.rollback()
            flash(str(error), "error")
        else:
            flash(tr("Charge gespeichert.") if batch_id else tr("Chargenzuordnung entfernt."), "success")
        return stock_response("bestand")

    @app.post("/batches/<int:batch_id>")
    def edit_batch(batch_id):
        if not _check_csrf():
            return stock_response("bestand")
        try:
            if batch_id > _SQLITE_INTEGER_MAX:
                raise ValueError(tr("Charge nicht gefunden."))
            code = request.form.get("batch_code", "").strip()
            if not code or len(code) > 80:
                raise ValueError(tr("Bitte eine gültige Chargenbezeichnung (maximal 80 Zeichen) eingeben."))
            thc_bp = _percentage_basis_points(request.form.get("thc_percent"), "THC")
            cbd_bp = _percentage_basis_points(request.form.get("cbd_percent"), "CBD")
            db = _db()
            db.execute("BEGIN IMMEDIATE")
            batch = db.execute("SELECT strain_id FROM active_batch WHERE id=?", (batch_id,)).fetchone()
            if batch is None:
                raise ValueError(tr("Charge nicht gefunden."))
            duplicate = db.execute(
                "SELECT 1 FROM active_batch WHERE strain_id=? AND code=? COLLATE NOCASE AND id<>?",
                (batch["strain_id"], code, batch_id),
            ).fetchone()
            if duplicate:
                raise ValueError(tr("Diese Chargenbezeichnung gibt es für diese Sorte bereits."))
            db.execute("UPDATE strain_batch SET code=?, thc_bp=?, cbd_bp=? WHERE id=?",
                       (code, thc_bp, cbd_bp, batch_id))
            db.commit()
        except (ValueError, TypeError, sqlite3.IntegrityError) as error:
            if "db" in g:
                g.db.rollback()
            flash(str(error), "error")
        else:
            flash(tr("Charge gespeichert."), "success")
        return stock_response("bestand")

    @app.post("/strains/<int:strain_id>/ratings")
    def save_ratings(strain_id):
        if not _check_csrf():
            return stock_response("bestand")
        try:
            if strain_id > _SQLITE_INTEGER_MAX:
                raise ValueError(tr("Sorte nicht gefunden."))
            with _db() as db:
                sortenbuch.save(db, strain_id, request.form, request.files)
        except ValueError as error:
            flash(str(error), "error")
        except sqlite3.IntegrityError:
            flash(tr("Ungültige Bewertung."), "error")
        else:
            flash(tr("Bewertungen gespeichert."), "success")
        return stock_response("bestand")

    @app.post("/strains/<int:strain_id>/profile")
    def link_profile(strain_id):
        if not _check_csrf():
            return stock_response("bestand")
        try:
            if strain_id > _SQLITE_INTEGER_MAX:
                raise ValueError(tr("Sorte nicht gefunden."))
            profile, provider_id, _ = _catalog_choice(
                request.form.get("strain_choice", ""), request.form.get("q", "").strip()
            )
            db = _db()
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM active_strain WHERE provider_id=? AND id<>?", (provider_id, strain_id)).fetchone():
                raise ValueError(tr("Dieses Profil gehört bereits zu einer anderen Sorte."))
            result = db.execute(
                "UPDATE strain SET provider_id=?, strain_type=CASE WHEN strain_type='unknown' THEN ? ELSE strain_type END WHERE id=? AND profile_id=current_profile()",
                (provider_id, profile.get("stat_type", "unknown"), strain_id),
            )
            if not result.rowcount:
                raise ValueError(tr("Sorte nicht gefunden."))
            db.commit()
        except (ValueError, sqlite3.IntegrityError) as error:
            if "db" in g:
                g.db.rollback()
            flash(str(error), "error")
        else:
            flash(tr("Sortenprofil gespeichert."), "success")
        return stock_response("bestand")

    @app.post("/strains/<int:strain_id>/type")
    def set_strain_type(strain_id):
        if not _check_csrf():
            return stock_response("bestand")
        try:
            strain_type = request.form.get("strain_type", "").strip().lower()
            if strain_type not in reports.STRAIN_TYPES:
                raise ValueError(tr("Ungültiger Sortentyp."))
            db = _db()
            db.execute("BEGIN IMMEDIATE")
            if not db.execute("SELECT 1 FROM active_strain WHERE id=?", (strain_id,)).fetchone():
                raise ValueError(tr("Sorte nicht gefunden."))
            db.execute("UPDATE strain SET strain_type=? WHERE id=?", (strain_type, strain_id))
            db.commit()
        except (ValueError, TypeError, sqlite3.IntegrityError) as error:
            if "db" in g:
                g.db.rollback()
            flash(str(error), "error")
        else:
            flash(tr("Sortentyp gespeichert."), "success")
        return stock_response("bestand")

    @app.post("/strains/<int:strain_id>/edit")
    def edit_strain(strain_id):
        if not _check_csrf():
            return stock_response("bestand")
        try:
            if strain_id > _SQLITE_INTEGER_MAX:
                raise ValueError(tr("Sorte nicht gefunden."))
            name = request.form.get("name", "").strip()
            strain_type = request.form.get("strain_type", "").strip().lower()
            if not name or len(name) > 200:
                raise ValueError(tr("Bitte einen gültigen Sortennamen eingeben."))
            db = _db()
            db.execute("BEGIN IMMEDIATE")
            strain = db.execute("SELECT id, provider_id FROM active_strain WHERE id=?", (strain_id,)).fetchone()
            if strain and strain_type == "ci":
                profile = catalog_lookup.local_profile(name, strain["provider_id"]) or {}
                strain_type = profile.get("stat_type", "unknown")
                if strain_type == "unknown":
                    raise ValueError(tr("Kein eindeutiger Katalogtyp. Bitte den Typ selbst wählen."))
            if strain_type not in reports.STRAIN_TYPES:
                raise ValueError(tr("Ungültiger Sortentyp."))
            if strain is None:
                raise ValueError(tr("Sorte nicht gefunden."))
            duplicate = db.execute(
                "SELECT 1 FROM active_strain WHERE name=? COLLATE NOCASE AND id<>?", (name, strain_id)
            ).fetchone()
            if duplicate:
                raise ValueError(tr("Eine Sorte mit diesem Namen gibt es bereits."))
            db.execute("UPDATE strain SET name=?, strain_type=? WHERE id=?", (name, strain_type, strain_id))
            db.commit()
        except (ValueError, TypeError, sqlite3.IntegrityError) as error:
            if "db" in g:
                g.db.rollback()
            flash(str(error), "error")
        else:
            flash(tr("Sorte gespeichert."), "success")
        return stock_response("bestand")

    @app.post("/strains/<int:strain_id>/delete")
    def delete_strain(strain_id):
        if not _check_csrf():
            return stock_response("bestand")
        try:
            if not _explicit_delete_confirmation():
                raise ValueError(tr("Bitte das Löschen ausdrücklich bestätigen."))
            if strain_id > _SQLITE_INTEGER_MAX:
                raise ValueError(tr("Sorte nicht gefunden."))
            db = _db()
            db.execute("BEGIN IMMEDIATE")
            strain = db.execute("SELECT id FROM active_strain WHERE id=?", (strain_id,)).fetchone()
            if strain is None:
                raise ValueError(tr("Sorte nicht gefunden."))
            if db.execute("SELECT 1 FROM active_purchase WHERE strain_id=?", (strain_id,)).fetchone():
                raise ValueError(tr("Sorten mit Kaufhistorie können nicht gelöscht werden."))
            db.execute("DELETE FROM strain_batch WHERE strain_id=?", (strain_id,))
            db.execute("DELETE FROM strain WHERE id=?", (strain_id,))
            db.commit()
        except (ValueError, TypeError, sqlite3.IntegrityError) as error:
            if "db" in g:
                g.db.rollback()
            flash(str(error), "error")
        else:
            flash(tr("Sorte gelöscht."), "success")
        return stock_response("bestand")

    @app.post("/purchases/<int:purchase_id>/stocktake")
    def stocktake(purchase_id):
        if not _check_csrf():
            return stock_response()
        try:
            if purchase_id > _SQLITE_INTEGER_MAX:
                raise ValueError(tr("Einkauf nicht gefunden."))
            counted, _ = _weight(request.form.get("grams"), allow_zero=True)
            db = _db()
            db.execute("BEGIN IMMEDIATE")
            purchase = db.execute(
                "SELECT remaining_mg FROM active_balance WHERE id=?", (purchase_id,)
            ).fetchone()
            if purchase is None:
                raise ValueError(tr("Einkauf nicht gefunden."))
            previous = purchase["remaining_mg"]
            if request.form.get("previous_mg") != str(previous):
                raise ValueError(tr("Der Bestand hat sich geändert. Bitte lade die Seite neu."))
            if counted != previous:
                now = _booking_now()
                db.execute(
                    "INSERT INTO stocktake(purchase_id, previous_mg, counted_mg, checked_on, booked_at) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (purchase_id, previous, counted, now.date().isoformat(), now.strftime("%H:%M")),
                )
                db.execute(
                    "DELETE FROM quick_undo WHERE deduction_id IN (SELECT id FROM active_deduction WHERE purchase_id=?)",
                    (purchase_id,),
                )
            db.commit()
        except ValueError as error:
            if "db" in g:
                g.db.rollback()
            flash(str(error), "error")
        else:
            if counted == previous:
                flash(tr("Bestand stimmt. Keine Korrektur nötig."), "success")
            else:
                amount = f"{g.preferences.unit.amount(counted)} {g.preferences.weight_unit}"
                flash(tr("Inventur gespeichert. Kauf #{id} enthält jetzt {amount}.", id=purchase_id, amount=amount), "success")
        return stock_response()

    @app.post("/deductions", defaults={"purchase_id": None})
    @app.post("/purchases/<int:purchase_id>/deductions")
    def add_deduction(purchase_id):
        if not _check_csrf():
            return stock_response()
        try:
            if purchase_id is None:
                selected = request.form.get("purchase_id", "")
                if not re.fullmatch(r"[0-9]{1,19}", selected):
                    raise ValueError(tr("Bitte einen Kauf auswählen."))
                purchase_id = int(selected)
            if purchase_id > _SQLITE_INTEGER_MAX:
                raise ValueError(tr("Einkauf nicht gefunden."))
            quick = request.form.get("quick") == "1"
            if quick:
                if not g.preferences.quick_mg:
                    raise ValueError(tr("Der Schnellabzug ist deaktiviert."))
                selected = request.form.get("preset", str(g.preferences.quick_mg))
                if selected not in {str(mg) for mg in g.preferences.quick_amounts}:
                    raise ValueError(tr("Bitte prüfe die ausgewählten Einstellungen."))
                amount_mg = int(selected)
                now = _booking_now()
                reason, deducted_on, booked_at = "consumption", now.date().isoformat(), now.strftime("%H:%M")
            else:
                booked_at = _booking_time(request.form.get("booked_at"))
                amount_mg, _ = _weight(request.form.get("grams"))
                reason = request.form.get("reason", "")
                if reason not in ("consumption", "loss"):
                    raise ValueError(tr("Ungültiger Buchungsgrund."))
                deducted_on = _valid_date(request.form.get("deducted_on") or date.today().isoformat())
            db = _db()
            db.execute("BEGIN IMMEDIATE")
            purchase = db.execute(
                "SELECT remaining_mg FROM active_balance WHERE id=?", (purchase_id,)
            ).fetchone()
            if purchase is None:
                raise ValueError(tr("Einkauf nicht gefunden."))
            if amount_mg > purchase["remaining_mg"]:
                raise ValueError(tr("Die Menge übersteigt den verfügbaren Bestand."))
            booking = db.execute(
                "INSERT INTO deduction(purchase_id, amount_mg, reason, deducted_on, booked_at) VALUES (?, ?, ?, ?, ?)",
                (purchase_id, amount_mg, reason, deducted_on, booked_at),
            )
            if quick:
                now = time.time()
                undo = {"token": secrets.token_urlsafe(24), "seconds": 15}
                db.execute("DELETE FROM quick_undo WHERE expires_at <= ? AND deduction_id IN (SELECT id FROM active_deduction)", (now,))
                db.execute(
                    "INSERT INTO quick_undo(token, deduction_id, expires_at) VALUES (?, ?, ?)",
                    (undo["token"], booking.lastrowid, now + undo["seconds"]),
                )
            db.commit()
        except (ValueError, TypeError) as error:
            if "db" in g:
                g.db.rollback()
            flash(str(error), "error")
        else:
            if quick:
                amount = f"{g.preferences.unit.amount(amount_mg)} {g.preferences.weight_unit}"
                flash(tr("{amount} als Verbrauch abgezogen.", amount=amount), "success")
                if request.headers.get("Accept") == "application/json":
                    return stock_response(undo=undo)
                session["quick_undo"] = undo
            else:
                flash(tr("Abzug gespeichert."), "success")
        return stock_response()

    @app.post("/deductions/undo")
    def undo_quick():
        if not _check_csrf():
            return stock_response()
        db = _db()
        db.execute("BEGIN IMMEDIATE")
        # Deleting the deduction also consumes its token, even if SQLite later reuses the ID.
        deleted = db.execute(
            "DELETE FROM deduction WHERE id IN (SELECT id FROM active_deduction) AND id IN "
            "(SELECT deduction_id FROM quick_undo WHERE token=? AND expires_at>?)",
            (request.form.get("token"), time.time()),
        ).rowcount
        db.commit()
        if deleted:
            flash(tr("Schnellabzug rückgängig gemacht."), "success")
        else:
            flash(tr("Dieser Schnellabzug lässt sich nicht mehr zurücknehmen. Bitte prüfe den Verlauf."), "error")
        return stock_response()

    @app.post("/deductions/<int:deduction_id>/edit")
    def edit_deduction(deduction_id):
        if not _check_csrf():
            return stock_response("bestand")
        try:
            if deduction_id > _SQLITE_INTEGER_MAX:
                raise ValueError(tr("Austrag nicht gefunden."))
            amount_mg, _ = _weight(request.form.get("grams"))
            reason = request.form.get("reason", "")
            if reason not in ("consumption", "loss"):
                raise ValueError(tr("Ungültiger Buchungsgrund."))
            deducted_on = _valid_date(request.form.get("deducted_on"))
            db = _db()
            db.execute("BEGIN IMMEDIATE")
            current = db.execute(
                "SELECT d.amount_mg, d.booked_at, b.remaining_mg FROM active_deduction d "
                "JOIN purchase_balance b ON b.id=d.purchase_id WHERE d.id=?", (deduction_id,),
            ).fetchone()
            if current is None:
                raise ValueError(tr("Austrag nicht gefunden."))
            if amount_mg > current["remaining_mg"] + current["amount_mg"]:
                raise ValueError(tr("Die Menge übersteigt den verfügbaren Bestand."))
            db.execute("DELETE FROM quick_undo WHERE deduction_id=?", (deduction_id,))
            db.execute(
                "UPDATE deduction SET amount_mg=?, reason=?, deducted_on=?, booked_at=? WHERE id=?",
                (amount_mg, reason, deducted_on, _booking_time(request.form.get("booked_at", current["booked_at"])),
                 deduction_id),
            )
            db.commit()
        except (ValueError, TypeError, sqlite3.IntegrityError) as error:
            if "db" in g:
                g.db.rollback()
            flash(str(error), "error")
        else:
            flash(tr("Abzug gespeichert."), "success")
        return stock_response("bestand")

    @app.post("/deductions/<int:deduction_id>/delete")
    def delete_deduction(deduction_id):
        if not _check_csrf():
            return stock_response("bestand")
        try:
            if not _explicit_delete_confirmation():
                raise ValueError(tr("Bitte das Löschen ausdrücklich bestätigen."))
            if deduction_id > _SQLITE_INTEGER_MAX:
                raise ValueError(tr("Austrag nicht gefunden."))
            db = _db()
            db.execute("BEGIN IMMEDIATE")
            if not db.execute("SELECT 1 FROM active_deduction WHERE id=?", (deduction_id,)).fetchone():
                raise ValueError(tr("Austrag nicht gefunden."))
            db.execute("DELETE FROM deduction WHERE id=?", (deduction_id,))
            db.commit()
        except (ValueError, TypeError, sqlite3.IntegrityError) as error:
            if "db" in g:
                g.db.rollback()
            flash(str(error), "error")
        else:
            flash(tr("Austrag gelöscht."), "success")
        return stock_response("bestand")

    @app.get("/statistiken")
    def statistics():
        return statistics_view.render(_db(), date.today())

    return app
