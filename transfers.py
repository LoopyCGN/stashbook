"""Profile-scoped analysis exports and a signed, two-step purchase import."""
import csv
from datetime import date
import io
import json
import re

from flask import Response, current_app, g, session
from itsdangerous import BadData, URLSafeTimedSerializer

from i18n import translate as tr
from reports import STRAIN_TYPES


FIELDS = ("strain", "purchased_on", "amount_mg", "price_cents", "currency", "shop",
          "batch", "thc_bp", "cbd_bp", "storage", "booked_at", "strain_type")
REQUIRED = set(FIELDS[:4])
PURCHASES = """
SELECT s.name AS strain, p.purchased_on, p.amount_mg, p.price_cents, ? AS currency, p.shop,
       coalesce(b.code,'') AS batch, coalesce(b.thc_bp,p.thc_bp) AS thc_bp,
       coalesce(b.cbd_bp,p.cbd_bp) AS cbd_bp, p.storage, p.booked_at, s.strain_type
FROM active_purchase p JOIN strain s ON p.strain_id=s.id
LEFT JOIN strain_batch b ON p.batch_id=b.id ORDER BY p.id"""
HISTORY = """
SELECT p.id AS purchase_id, s.name AS strain, d.reason AS event, d.deducted_on AS date,
       d.booked_at AS booked_at, -d.amount_mg AS change_mg, NULL AS counted_mg
FROM active_deduction d JOIN active_purchase p ON p.id=d.purchase_id JOIN strain s ON s.id=p.strain_id
UNION ALL
SELECT p.id, s.name, 'stocktake', t.checked_on, t.booked_at, t.counted_mg-t.previous_mg, t.counted_mg
FROM stocktake t JOIN active_purchase p ON p.id=t.purchase_id JOIN strain s ON s.id=p.strain_id
ORDER BY date, booked_at, purchase_id"""
LIMIT = 1024 * 1024
MAX_ROWS = 1000


def _csv_cell(value):
    # Prevent spreadsheet applications from interpreting user input as formulas.
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@", "'")):
        return "'" + value
    return value


def export(db, dataset, fmt):
    if dataset == "purchases":
        rows = db.execute(PURCHASES, (g.preferences.currency,))
    else:
        rows = db.execute(HISTORY)
    if fmt == "csv":
        out = io.StringIO(newline="")
        writer = csv.writer(out)
        writer.writerow([column[0] for column in rows.description])
        writer.writerows([_csv_cell(value) for value in row] for row in rows)
        data = out.getvalue().encode("utf-8-sig")
    else:
        data = json.dumps([dict(row) for row in rows], ensure_ascii=False, indent=2)
    result = Response(data, mimetype="text/csv" if fmt == "csv" else "application/json")
    result.headers["Content-Disposition"] = f'attachment; filename="stashbook-{dataset}.{fmt}"'
    return result


def _parse(upload):
    try:
        text = upload.stream.read(LIMIT + 1)
        if len(text) > LIMIT:
            raise ValueError
        text = text.decode("utf-8-sig")
        if upload.filename.lower().endswith(".json"):
            rows = json.loads(text)
        elif upload.filename.lower().endswith(".csv"):
            reader = csv.DictReader(io.StringIO(text, newline=""), strict=True)
            if not reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames):
                raise ValueError
            rows = []
            for row in reader:
                for key, value in row.items():
                    if isinstance(value, str) and value.startswith("'") and _csv_cell(value[1:]) == value:
                        row[key] = value[1:]
                rows.append(row)
                if len(rows) > MAX_ROWS:
                    raise ValueError
        else:
            raise ValueError
        if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_ROWS:
            raise ValueError
        return rows
    except (ValueError, RecursionError, csv.Error):
        raise ValueError(tr("Erwartet wird eine UTF-8-Datei mit 1–1.000 Käufen und höchstens 1 MiB.")) from None


def _normalize(raw):
    if not isinstance(raw, dict) or not REQUIRED <= raw.keys() <= set(FIELDS):
        raise ValueError(tr("Bitte prüfe die Spaltennamen."))

    def text(name, limit):
        value = raw.get(name, "")
        if value is None:
            return ""
        if not isinstance(value, str) or len(value) > limit or "\0" in value:
            raise ValueError(name)
        return value.strip()

    def number(name, low, high):
        value = str(raw.get(name, ""))
        if not re.fullmatch(r"[0-9]{1,12}", value) or not low <= int(value) <= high:
            raise ValueError(name)
        return int(value)

    name = text("strain", 200)
    if not name:
        raise ValueError("strain")
    day = text("purchased_on", 10)
    try:
        if date.fromisoformat(day).isoformat() != day:
            raise ValueError
    except ValueError:
        raise ValueError("purchased_on") from None
    clock = text("booked_at", 5)
    if clock and not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", clock):
        raise ValueError("booked_at")
    kind = text("strain_type", 7) or "unknown"
    if kind not in STRAIN_TYPES:
        raise ValueError("strain_type")
    currency = text("currency", 3) or g.preferences.currency
    if currency != g.preferences.currency:
        raise ValueError(tr("Die Währung stimmt nicht mit dem Profil überein."))
    values = [number(k, 0, 10000) if raw.get(k) not in (None, "") else None for k in ("thc_bp", "cbd_bp")]
    return dict(zip(FIELDS, (name, day, number("amount_mg", 1, 999999999999),
                             number("price_cents", 0, 99999999999), currency, text("shop", 500),
                             text("batch", 80), *values, text("storage", 100), clock or None, kind)))


def _key(row):
    return tuple(str(row[k] or "").casefold() for k in
                 ("strain", "purchased_on", "amount_mg", "price_cents", "shop", "batch", "booked_at"))


def _check(db, rows):
    seen = {_key(row) for row in db.execute(PURCHASES, (g.preferences.currency,))}
    batches = {(r[0].casefold(), r[1].casefold()): (r[2], r[3]) for r in db.execute(
        "SELECT s.name, b.code, b.thc_bp, b.cbd_bp FROM active_batch b JOIN strain s ON s.id=b.strain_id")}
    valid, errors = [], []
    for pos, raw in enumerate(rows, 1):
        try:
            row = _normalize(raw)
            key = _key(row)
            if key in seen:
                raise ValueError(tr("Möglicher doppelter Kauf"))
            if row["batch"]:
                batch = row["strain"].casefold(), row["batch"].casefold()
                levels = row["thc_bp"], row["cbd_bp"]
                if batches.setdefault(batch, levels) != levels:
                    raise ValueError(tr("Abweichende Chargenwerte"))
            seen.add(key)
            valid.append(row)
        except ValueError as exc:
            errors.append((pos, str(exc)))
    return valid, errors


def _signer():
    # Bind confirmations to this browser, profile and settings revision.
    profile = g.profile["id"] if g.profile else 1
    salt = f"import:{session['csrf_token']}:{profile}:{g.preferences.revision}"
    return URLSafeTimedSerializer(current_app.secret_key, salt=salt)


def preview(db, upload):
    rows, errors = _check(db, _parse(upload))
    return dict(rows=rows, errors=errors, token=_signer().dumps(rows) if rows else None)


def apply(db, token):
    try:
        source = _signer().loads(token, max_age=600)
    except BadData:
        raise ValueError(tr("Die Vorschau ist abgelaufen. Bitte wähle die Datei erneut.")) from None
    rows, errors = _check(db, source)
    if errors:
        raise ValueError(tr("Der Bestand hat sich geändert. Bitte prüfe die Datei erneut."))
    for row in rows:
        strain = db.execute("SELECT id FROM active_strain WHERE name=? COLLATE NOCASE", (row["strain"],)).fetchone()
        strain_id = strain[0] if strain else db.execute(
            "INSERT INTO strain(name, strain_type, profile_id) VALUES(?,?,current_profile())",
            (row["strain"], row["strain_type"])).lastrowid
        batch_id = None
        if row["batch"]:
            batch = db.execute("SELECT id FROM active_batch WHERE strain_id=? AND code=? COLLATE NOCASE",
                               (strain_id, row["batch"])).fetchone()
            batch_id = batch[0] if batch else db.execute(
                "INSERT INTO strain_batch(strain_id,code,thc_bp,cbd_bp) VALUES(?,?,?,?)",
                (strain_id, row["batch"], row["thc_bp"], row["cbd_bp"])).lastrowid
        db.execute("""INSERT INTO purchase(strain_id, batch_id, amount_mg, price_cents, purchased_on,
                    booked_at, shop, storage, thc_bp, cbd_bp) VALUES(:strain_id, :batch_id, :amount_mg,
                    :price_cents, :purchased_on, :booked_at, :shop, :storage, :thc_bp, :cbd_bp)""",
                   dict(row, strain_id=strain_id, batch_id=batch_id))
    return len(rows)
