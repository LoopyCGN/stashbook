"""Local snapshots. Only files created on the server are eligible for web restore."""
from contextlib import closing
from datetime import datetime, timezone
import os
from pathlib import Path
import re
import secrets
import sqlite3
import threading
import time

from i18n import translate as tr


INTERVALS = (0, 1, 3, 7, 14, 30)
RETENTIONS = (7, 14, 30, 60, 90, 180, 365)
NAME = re.compile(r"(auto|manual|before)-[0-9]{8}-[0-9]{6}-[a-f0-9]{12}\.sqlite3")
# Parents first. Sessions, undo tokens and the server's own settings stay local.
TABLES = ("user_profile", "preferences", "extra_quick", "strain", "strain_batch",
          "purchase", "deduction", "stocktake", "rating", "photo")


def directory(source):
    source = Path(source)
    return source.parent / "backups" / source.stem


def snapshots(source):
    folder = directory(source)
    if not folder.is_dir():
        return []
    paths = (p for p in folder.iterdir() if NAME.fullmatch(p.name) and not p.is_symlink() and p.is_file())
    return sorted(paths, key=lambda p: p.stat().st_mtime, reverse=True)


def snapshot(source, kind):
    folder = directory(source)
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    name = f"{kind}-{datetime.now(timezone.utc):%Y%m%d-%H%M%S}-{secrets.token_hex(6)}.sqlite3"
    destination = folder / name
    temp = destination.with_suffix(".tmp")
    temp.touch(mode=0o600, exist_ok=False)
    try:
        # A separate read connection also works under the caller's BEGIN IMMEDIATE.
        with closing(sqlite3.connect(Path(source).resolve().as_uri() + "?mode=ro", uri=True)) as db, \
                closing(sqlite3.connect(temp)) as copy:
            db.backup(copy)
            with copy:
                for table in ("profile_session", "app_session", "quick_undo", "api_key"):
                    copy.execute(f"DELETE FROM {table}")
            if copy.execute("PRAGMA quick_check").fetchall() != [("ok",)] or \
                    copy.execute("PRAGMA foreign_key_check").fetchone():
                raise ValueError(tr("Die Datenbankprüfung ist fehlgeschlagen."))
        os.replace(temp, destination)
        return destination
    finally:
        temp.unlink(missing_ok=True)


def restore(db, source, name):
    """Replace profile data in one transaction without swapping the live SQLite file."""
    path = directory(source) / name
    if not NAME.fullmatch(name) or path.is_symlink() or not path.is_file():
        raise ValueError(tr("Sicherung nicht gefunden."))
    db.execute("PRAGMA trusted_schema=OFF")
    db.execute("ATTACH DATABASE ? AS saved", (str(path.resolve()),))
    if [row[0] for row in db.execute("PRAGMA saved.quick_check")] != ["ok"] or \
            db.execute("PRAGMA saved.foreign_key_check").fetchone():
        raise ValueError(tr("Die Datenbankprüfung ist fehlgeschlagen."))
    columns = {}
    for table in TABLES:
        fields = [r[1] for r in db.execute(f"PRAGMA main.table_info({table})")]
        if set(fields) != {r[1] for r in db.execute(f"PRAGMA saved.table_info({table})")}:
            raise ValueError(tr("Diese Sicherung passt nicht zur installierten Version."))
        columns[table] = ", ".join(fields)
    if not db.execute("SELECT id FROM saved.user_profile WHERE id=1").fetchone():
        raise ValueError(tr("Die Datenbankprüfung ist fehlgeschlagen."))
    snapshot(source, "before")
    for table in ("profile_session", "app_session", "quick_undo", "api_key", "api_profile", *reversed(TABLES)):
        db.execute(f"DELETE FROM main.{table}")
    for table, names in columns.items():
        db.execute(f"INSERT INTO main.{table} ({names}) SELECT {names} FROM saved.{table}")
    # Backups before v1.2 have no integration identities. Never reuse an unrelated ID.
    if db.execute("SELECT 1 FROM saved.sqlite_master WHERE type='table' AND name='api_profile'").fetchone():
        db.execute("INSERT INTO main.api_profile(profile_id,public_id) SELECT profile_id,public_id FROM saved.api_profile")
    if db.execute("PRAGMA main.foreign_key_check").fetchone():
        raise ValueError(tr("Die Datenbankprüfung ist fehlgeschlagen."))


def schedule(db, interval, retention):
    if interval not in INTERVALS or retention not in RETENTIONS or interval > retention:
        raise ValueError(tr("Die Aufbewahrung muss mindestens so lang wie das Intervall sein."))
    db.execute("UPDATE app_settings SET interval_days=?, retention_days=?", (interval, retention))


def run_due(source):
    with closing(sqlite3.connect(Path(source).resolve().as_uri() + "?mode=rw", uri=True)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        interval, retention = db.execute("SELECT interval_days, retention_days FROM app_settings").fetchone()
        if not interval:
            return
        now = time.time()
        previous = [p for p in snapshots(source) if p.name.startswith("auto-")]
        if not previous or previous[0].stat().st_mtime <= now - interval * 86400:
            snapshot(source, "auto")
        for path in previous:
            if path.stat().st_mtime < now - retention * 86400:
                path.unlink()


def install(app):
    if app.testing or not app.config.get("BACKUP_WORKER", True):
        return
    source = app.config["DATABASE"]
    wake = threading.Event()
    app.extensions["backup_wake"] = wake

    def worker():
        while True:
            wake.clear()
            try:
                run_due(source)
                app.extensions["backup_failed"] = False
            except (OSError, sqlite3.Error, ValueError):
                app.extensions["backup_failed"] = True
                app.logger.exception("Scheduled backup failed")
            wake.wait(3600)

    threading.Thread(target=worker, name="stashbook-backups", daemon=True).start()
