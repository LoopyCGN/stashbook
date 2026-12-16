"""Deployment settings shared by the server and the local backup script."""
import os
from pathlib import Path


def setting(name, environ=None):
    env = os.environ if environ is None else environ
    return env.get(f"STASHBOOK_{name}") or env.get(f"WEEDTRACK_{name}")


def database_path(instance, environ=None):
    """Keep the original file in place, including SQLite journal files."""
    configured = setting("DB", environ)
    if configured:
        return configured
    folder = Path(instance)
    current = folder / "stashbook.sqlite3"
    legacy = folder / "weedtrack.sqlite3"
    if legacy.exists():
        if current.exists():
            raise RuntimeError("Both database files exist. Set STASHBOOK_DB to select one.")
        return str(legacy)
    return str(current)
