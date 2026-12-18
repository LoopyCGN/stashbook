"""Profile ownership and session storage in the existing inventory database."""

SCHEMA = """
CREATE TABLE IF NOT EXISTS user_profile (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT,
    name_key TEXT UNIQUE,
    pin_hash TEXT,
    color TEXT NOT NULL DEFAULT 'fern',
    avatar BLOB,
    minutes INTEGER NOT NULL DEFAULT 15 CHECK (minutes IN (5,15,30)),
    failures INTEGER NOT NULL DEFAULT 0,
    retry_at INTEGER NOT NULL DEFAULT 0,
    CHECK (id = 1 OR (name IS NOT NULL AND pin_hash IS NOT NULL))
);
INSERT INTO user_profile(id) SELECT 1 WHERE NOT EXISTS (SELECT 1 FROM user_profile WHERE id=1);
CREATE TABLE IF NOT EXISTS profile_session (
    digest TEXT PRIMARY KEY,
    profile_id INTEGER NOT NULL REFERENCES user_profile(id) ON DELETE CASCADE,
    last_active INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS api_key (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id INTEGER NOT NULL REFERENCES user_profile(id) ON DELETE CASCADE,
    digest TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL COLLATE NOCASE,
    include_strains INTEGER NOT NULL CHECK (include_strains IN (0,1)),
    UNIQUE(profile_id, name)
);
CREATE TABLE IF NOT EXISTS api_profile (
    profile_id INTEGER PRIMARY KEY REFERENCES user_profile(id) ON DELETE CASCADE,
    public_id TEXT NOT NULL UNIQUE DEFAULT (lower(hex(randomblob(16))))
);
INSERT OR IGNORE INTO api_profile(profile_id) SELECT DISTINCT profile_id FROM api_key;
"""

STRAIN = """
CREATE TABLE IF NOT EXISTS strain (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL COLLATE NOCASE,
    provider_id TEXT,
    strain_type TEXT NOT NULL DEFAULT 'unknown'
        CHECK (strain_type IN ('indica', 'sativa', 'hybrid', 'unknown')),
    favorite INTEGER NOT NULL DEFAULT 0 CHECK (favorite IN (0, 1)),
    profile_id INTEGER NOT NULL DEFAULT 1 REFERENCES user_profile(id),
    UNIQUE(profile_id, name),
    UNIQUE(profile_id, provider_id)
);
"""


def migrate(db, preferences_schema, extra_quick_schema):
    """Replace legacy uniqueness constraints under the startup write lock."""
    if any(row[1] == "profile_id" for row in db.execute("PRAGMA table_info(strain)")):
        return
    # Foreign keys are off on this migration connection. Keep all existing strain
    # IDs so dependent purchases, ratings, batches and photos still point to them.
    db.execute(STRAIN.replace("IF NOT EXISTS strain (", "strain_new ("))
    db.execute("INSERT INTO strain_new(id,name,provider_id,strain_type,favorite) "
               "SELECT id,name,provider_id,strain_type,favorite FROM strain")
    db.execute("DROP TABLE strain")
    db.execute("ALTER TABLE strain_new RENAME TO strain")
    db.execute("ALTER TABLE preferences RENAME TO preferences_old")
    db.execute(preferences_schema)
    columns = ("id, currency, weight_unit, language, coverage_days, stats_period, revision, "
               "quick_mg, warning_mg, warning_days, storage_enabled, budget_cents")
    db.execute(f"INSERT INTO preferences({columns}) SELECT {columns} FROM preferences_old")
    db.execute("DROP TABLE preferences_old")
    db.execute("ALTER TABLE extra_quick RENAME TO extra_quick_old")
    db.execute(extra_quick_schema)
    db.execute("INSERT INTO extra_quick(position, amount_mg) SELECT position, amount_mg FROM extra_quick_old")
    db.execute("DROP TABLE extra_quick_old")
    if db.execute("PRAGMA foreign_key_check").fetchone():
        raise RuntimeError("Profile migration failed foreign key check")


# One connection per request. Reads and ownership checks before writes use
# these private views. All dependent ownership follows the strain.
_VIEWS = (
    "CREATE TEMP VIEW active_strain AS SELECT * FROM strain WHERE profile_id=current_profile()",
    "CREATE TEMP VIEW active_batch AS SELECT * FROM strain_batch WHERE strain_id IN (SELECT id FROM active_strain)",
    "CREATE TEMP VIEW active_purchase AS SELECT * FROM purchase WHERE strain_id IN (SELECT id FROM active_strain)",
    "CREATE TEMP VIEW active_balance AS SELECT * FROM purchase_balance WHERE id IN (SELECT id FROM active_purchase)",
    "CREATE TEMP VIEW active_deduction AS SELECT * FROM deduction WHERE purchase_id IN (SELECT id FROM active_purchase)",
    "CREATE TEMP VIEW active_rating AS SELECT * FROM rating "
    "WHERE strain_id IN (SELECT id FROM active_strain) OR batch_id IN (SELECT id FROM active_batch)",
    "CREATE TEMP VIEW active_photo AS SELECT * FROM photo "
    "WHERE strain_id IN (SELECT id FROM active_strain) OR batch_id IN (SELECT id FROM active_batch)",
)


def bind(db, profile_id):
    db.create_function("current_profile", 0, lambda: profile_id, deterministic=True)
    # executescript would commit an API request's read transaction between
    # checking its key and reading the associated inventory.
    for view in _VIEWS:
        db.execute(view)


def delete(db, profile_id):
    """Delete within the caller's confirmed transaction, children first."""
    if profile_id == 1:
        raise ValueError("Cannot delete the main profile")
    ids = "SELECT id FROM strain WHERE profile_id=?"
    purchases = f"SELECT id FROM purchase WHERE strain_id IN ({ids})"
    db.execute(f"DELETE FROM deduction WHERE purchase_id IN ({purchases})", (profile_id,))
    db.execute(f"DELETE FROM purchase WHERE strain_id IN ({ids})", (profile_id,))
    db.execute(f"DELETE FROM strain_batch WHERE strain_id IN ({ids})", (profile_id,))
    db.execute("DELETE FROM strain WHERE profile_id=?", (profile_id,))
    db.execute("DELETE FROM extra_quick WHERE profile_id=?", (profile_id,))
    db.execute("DELETE FROM preferences WHERE id=?", (profile_id,))
    db.execute("DELETE FROM user_profile WHERE id=?", (profile_id,))
