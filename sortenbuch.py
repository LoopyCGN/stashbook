"""Personal ratings and local photos, each scoped to one strain or batch."""

from datetime import date
from io import BytesIO
import re

from PIL import Image, ImageOps

from i18n import translate as tr


DETAILS = {"taste": "Geschmack", "smell": "Geruch", "quality": "Qualität", "value": "Preis-Leistung"}
REPURCHASE = {"yes": "Ja", "maybe": "Vielleicht", "no": "Nein"}
SCORES = ("stars", *DETAILS)
TEXT_FIELDS = ("note", "effect", "tolerance", "repurchase", "tags")
PHOTO_LIMIT = 10 * 1024 * 1024
REQUEST_LIMIT = 24 * 1024 * 1024

RATING_SCHEMA = """
CREATE TABLE IF NOT EXISTS rating (
    strain_id INTEGER UNIQUE REFERENCES strain(id) ON DELETE CASCADE,
    batch_id INTEGER UNIQUE REFERENCES strain_batch(id) ON DELETE CASCADE,
    stars NUMERIC CHECK (stars IN (0.5, 1, 1.5, 2, 2.5, 3, 3.5, 4, 4.5, 5)),
    note TEXT NOT NULL DEFAULT '' CHECK (length(note) <= 240),
    updated_on TEXT NOT NULL,
    taste NUMERIC CHECK (taste IN (0.5, 1, 1.5, 2, 2.5, 3, 3.5, 4, 4.5, 5)),
    smell NUMERIC CHECK (smell IN (0.5, 1, 1.5, 2, 2.5, 3, 3.5, 4, 4.5, 5)),
    quality NUMERIC CHECK (quality IN (0.5, 1, 1.5, 2, 2.5, 3, 3.5, 4, 4.5, 5)),
    value NUMERIC CHECK (value IN (0.5, 1, 1.5, 2, 2.5, 3, 3.5, 4, 4.5, 5)),
    effect TEXT NOT NULL DEFAULT '' CHECK (length(effect) <= 240),
    tolerance TEXT NOT NULL DEFAULT '' CHECK (length(tolerance) <= 240),
    repurchase TEXT NOT NULL DEFAULT '' CHECK (repurchase IN ('', 'yes', 'maybe', 'no')),
    tags TEXT NOT NULL DEFAULT '' CHECK (length(tags) <= 240 AND (batch_id IS NULL OR tags = '')),
    CHECK ((strain_id IS NULL) <> (batch_id IS NULL)),
    CHECK (stars IS NOT NULL OR note <> '' OR taste IS NOT NULL OR smell IS NOT NULL
           OR quality IS NOT NULL OR value IS NOT NULL OR effect <> '' OR tolerance <> ''
           OR repurchase <> '' OR tags <> '')
);
"""

PHOTO_SCHEMA = """
CREATE TABLE IF NOT EXISTS photo (
    id INTEGER PRIMARY KEY,
    strain_id INTEGER UNIQUE REFERENCES strain(id) ON DELETE CASCADE,
    batch_id INTEGER UNIQUE REFERENCES strain_batch(id) ON DELETE CASCADE,
    image BLOB NOT NULL,
    thumbnail BLOB NOT NULL,
    CHECK ((strain_id IS NULL) <> (batch_id IS NULL))
);
"""


def migrate(db):
    # Both previous schemas (whole and half stars) require a new non-empty check.
    columns = {row[1] for row in db.execute("PRAGMA table_info(rating)")}
    if columns and "taste" not in columns:
        db.execute("ALTER TABLE rating RENAME TO rating_old")
        db.execute(RATING_SCHEMA)
        db.execute(
            "INSERT INTO rating(strain_id, batch_id, stars, note, updated_on) "
            "SELECT strain_id, batch_id, stars, note, updated_on FROM rating_old"
        )
        db.execute("DROP TABLE rating_old")
    else:
        db.execute(RATING_SCHEMA)
    db.execute(PHOTO_SCHEMA)


def tags(text):
    unique = {}
    for part in text.split(","):
        tag = " ".join(part.split())
        if tag:
            unique.setdefault(tag.casefold(), tag)
    return unique


def _jpeg(image):
    data = BytesIO()
    image.save(data, format="JPEG", quality=86)
    return data.getvalue()


def process_photo(upload):
    upload.seek(0, 2)
    if upload.tell() > PHOTO_LIMIT:
        raise ValueError(tr("Ein Foto darf höchstens 10 MiB groß sein."))
    upload.seek(0)
    try:
        with Image.open(upload.stream, formats=("JPEG", "PNG", "WEBP")) as source:
            if source.width * source.height > 25_000_000 or getattr(source, "is_animated", False):
                raise ValueError
            source.thumbnail((1600, 1600))
            image = ImageOps.exif_transpose(source).convert("RGB")
            image.info.clear()
            full = _jpeg(image)
            image.thumbnail((240, 240))
            return full, _jpeg(image)
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise ValueError(tr("Bitte ein gültiges Foto als JPEG, PNG oder WebP mit höchstens 25 Megapixeln wählen.")) from None


def _save_rating(db, column, target_id, key, form):
    old = db.execute(f"SELECT * FROM rating WHERE {column}=?", (target_id,)).fetchone()
    values = {}
    for field in SCORES:
        raw = form.get(f"{field}-{key}")
        if raw is None and field != "stars":
            values[field] = old[field] if old else None
        elif not re.fullmatch(r"[0-5]|[0-4]\.5", (raw or "").replace(",", ".")):
            raise ValueError(tr("Ungültige Bewertung."))
        else:
            values[field] = float(raw.replace(",", ".")) or None
    if f"note-{key}" not in form:
        raise ValueError(tr("Ungültige Bewertung."))
    for field in TEXT_FIELDS:
        text = form.get(f"{field}-{key}", old[field] if old else "").strip()
        if field == "tags":
            if len(text) > 240 or (text and column != "strain_id"):
                raise ValueError(tr("Ungültige Bewertung."))
            text = ", ".join(tags(text).values())
            if len(text) > 240:
                raise ValueError(tr("Tags dürfen zusammen höchstens 240 Zeichen lang sein."))
        elif field == "repurchase":
            if text and text not in REPURCHASE:
                raise ValueError(tr("Ungültige Bewertung."))
        elif len(text) > 240:
            raise ValueError(tr("Eine Notiz darf höchstens 240 Zeichen lang sein."))
        values[field] = text

    # Unchanged entries keep their previous date, including during photo edits.
    if old and all(old[field] == value for field, value in values.items()):
        return
    if not any(values.values()):
        if old:
            db.execute(f"DELETE FROM rating WHERE {column}=?", (target_id,))
        return
    values["updated_on"] = date.today().isoformat()
    if old:
        updates = ", ".join(f"{field}=:{field}" for field in values)
        db.execute(f"UPDATE rating SET {updates} WHERE {column}=:target", dict(values, target=target_id))
    else:
        values[column] = target_id
        fields = ", ".join(values)
        placeholders = ", ".join(f":{field}" for field in values)
        db.execute(f"INSERT INTO rating({fields}) VALUES ({placeholders})", values)


def save(db, strain_id, form, files):
    prefixes = tuple(f"{name}-" for name in (*SCORES, *TEXT_FIELDS, "removephoto"))
    keys = {name.partition("-")[2] for name in form if name.startswith(prefixes)}
    photos = {name.removeprefix("photo-"): process_photo(upload) for name, upload in files.items()
              if name.startswith("photo-") and upload.filename}
    keys.update(photos)

    # Decode uploads before taking the write lock. Validate ownership under the lock.
    db.execute("BEGIN IMMEDIATE")
    if not db.execute("SELECT 1 FROM active_strain WHERE id=?", (strain_id,)).fetchone():
        raise ValueError(tr("Sorte nicht gefunden."))
    targets = {f"strain-{strain_id}": ("strain_id", strain_id)}
    for row in db.execute("SELECT id FROM strain_batch WHERE strain_id=?", (strain_id,)):
        targets[f"batch-{row['id']}"] = ("batch_id", row["id"])
    if not keys or not keys <= targets.keys():
        raise ValueError(tr("Ungültige Bewertung."))
    for key in keys:
        column, target_id = targets[key]
        _save_rating(db, column, target_id, key, form)
        if form.get(f"removephoto-{key}") == "1":
            if key in photos:
                raise ValueError(tr("Bitte das Foto entweder ersetzen oder entfernen."))
            db.execute(f"DELETE FROM photo WHERE {column}=?", (target_id,))
        elif key in photos:
            db.execute(f"INSERT INTO photo({column}, image, thumbnail) VALUES (?, ?, ?) "
                       f"ON CONFLICT({column}) DO UPDATE SET image=excluded.image, thumbnail=excluded.thumbnail",
                       (target_id, *photos[key]))
