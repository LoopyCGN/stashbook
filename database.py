"""Create and upgrade the local SQLite store on application startup."""
from contextlib import closing
from pathlib import Path
import sqlite3

import access
import preferences
import profile_store
import sortenbuch


SCHEMA = """
CREATE TABLE IF NOT EXISTS purchase (
    id INTEGER PRIMARY KEY,
    strain_id INTEGER NOT NULL REFERENCES strain(id),
    amount_mg INTEGER NOT NULL CHECK (amount_mg > 0),
    price_cents INTEGER NOT NULL CHECK (price_cents >= 0),
    shop TEXT NOT NULL,
    purchased_on TEXT NOT NULL,
    thc_bp INTEGER CHECK (thc_bp IS NULL OR thc_bp BETWEEN 0 AND 10000),
    cbd_bp INTEGER CHECK (cbd_bp IS NULL OR cbd_bp BETWEEN 0 AND 10000)
);
CREATE TABLE IF NOT EXISTS strain_batch (
    id INTEGER PRIMARY KEY,
    strain_id INTEGER NOT NULL REFERENCES strain(id),
    code TEXT NOT NULL COLLATE NOCASE,
    thc_bp INTEGER CHECK (thc_bp IS NULL OR thc_bp BETWEEN 0 AND 10000),
    cbd_bp INTEGER CHECK (cbd_bp IS NULL OR cbd_bp BETWEEN 0 AND 10000),
    UNIQUE(strain_id, code)
);
CREATE TABLE IF NOT EXISTS deduction (
    id INTEGER PRIMARY KEY,
    purchase_id INTEGER NOT NULL REFERENCES purchase(id),
    amount_mg INTEGER NOT NULL CHECK (amount_mg > 0),
    reason TEXT NOT NULL CHECK (reason IN ('consumption', 'loss')),
    deducted_on TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS deduction_purchase ON deduction(purchase_id);
CREATE TABLE IF NOT EXISTS stocktake (
    id INTEGER PRIMARY KEY,
    purchase_id INTEGER NOT NULL REFERENCES purchase(id) ON DELETE CASCADE,
    previous_mg INTEGER NOT NULL CHECK (previous_mg >= 0),
    counted_mg INTEGER NOT NULL CHECK (counted_mg >= 0 AND counted_mg <> previous_mg),
    checked_on TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS stocktake_purchase ON stocktake(purchase_id);
CREATE VIEW IF NOT EXISTS purchase_balance AS
    SELECT p.id, p.amount_mg
        - COALESCE((SELECT SUM(amount_mg) FROM deduction WHERE purchase_id=p.id), 0)
        + COALESCE((SELECT SUM(counted_mg - previous_mg) FROM stocktake WHERE purchase_id=p.id), 0)
        AS remaining_mg
    FROM purchase p;
CREATE TABLE IF NOT EXISTS quick_undo (
    token TEXT PRIMARY KEY,
    deduction_id INTEGER UNIQUE NOT NULL REFERENCES deduction(id) ON DELETE CASCADE,
    expires_at REAL NOT NULL
);
"""


def _migrate_schema(db):
    """Add the tracking columns to databases created by earlier versions."""
    db.execute("PRAGMA foreign_keys = OFF")
    db.executescript(access.SCHEMA + profile_store.SCHEMA + profile_store.STRAIN + SCHEMA
                     + preferences.SCHEMA + preferences.EXTRA_QUICK_SCHEMA)
    # Lock before checking and altering so two app starts cannot race an ALTER TABLE.
    db.execute("BEGIN IMMEDIATE")
    for table, columns in {
        "user_profile": {"return_on_idle": "INTEGER NOT NULL DEFAULT 1 CHECK (return_on_idle IN (0, 1))"},
        "preferences": {
            "quick_mg": "INTEGER CHECK (quick_mg > 0)",
            "warning_mg": "INTEGER CHECK (warning_mg > 0)",
            "warning_days": "INTEGER CHECK (warning_days > 0)",
            "storage_enabled": "INTEGER NOT NULL DEFAULT 0 CHECK (storage_enabled IN (0, 1))",
            "budget_cents": "INTEGER CHECK (budget_cents > 0)",
        },
        "strain": {"favorite": "INTEGER NOT NULL DEFAULT 0 CHECK (favorite IN (0, 1))"},
        "purchase": {"storage": "TEXT NOT NULL DEFAULT ''", "booked_at": "TEXT"},
        "deduction": {"booked_at": "TEXT"},
        "stocktake": {"booked_at": "TEXT"},
    }.items():
        existing = {row[1] for row in db.execute(f"PRAGMA table_info({table})")}
        for column, definition in columns.items():
            if column not in existing:
                db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
    sortenbuch.migrate(db)
    strain_columns = {row[1] for row in db.execute("PRAGMA table_info(strain)")}
    if "strain_type" not in strain_columns:
        db.execute(
            "ALTER TABLE strain ADD COLUMN strain_type TEXT NOT NULL DEFAULT 'unknown' "
            "CHECK (strain_type IN ('indica', 'sativa', 'hybrid', 'unknown'))"
        )
    purchase_columns = {row[1] for row in db.execute("PRAGMA table_info(purchase)")}
    if "thc_bp" not in purchase_columns:
        db.execute(
            "ALTER TABLE purchase ADD COLUMN thc_bp INTEGER "
            "CHECK (thc_bp IS NULL OR thc_bp BETWEEN 0 AND 10000)"
        )
    if "cbd_bp" not in purchase_columns:
        db.execute(
            "ALTER TABLE purchase ADD COLUMN cbd_bp INTEGER "
            "CHECK (cbd_bp IS NULL OR cbd_bp BETWEEN 0 AND 10000)"
        )
    if "batch_id" not in purchase_columns:
        db.execute("ALTER TABLE purchase ADD COLUMN batch_id INTEGER REFERENCES strain_batch(id)")
    profile_store.migrate(db, preferences.SCHEMA, preferences.EXTRA_QUICK_SCHEMA)
    db.commit()


def initialize(filename):
    Path(filename).parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(filename)) as db, db:
        _migrate_schema(db)
