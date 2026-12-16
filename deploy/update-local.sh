#!/usr/bin/env bash
# Update the systemd user service installed from this checkout.
set -euo pipefail
cd "$(dirname "$0")/.."
exec 9>.git/stashbook-update.lock
flock -n 9 || { echo "Ein Update läuft bereits."; exit 1; }

if [[ $(git branch --show-current) != main || -n $(git status --porcelain) ]]; then
    echo "Bitte zuerst lokale Änderungen sichern und auf main wechseln."
    exit 1
fi
unit=stashbook.service
if ! systemctl --user is-active --quiet "$unit" && systemctl --user is-active --quiet weedtrack.service; then
    unit=weedtrack.service
fi
if [[ $(systemctl --user show "$unit" -p WorkingDirectory --value) != "$PWD" ]]; then
    echo "Der Stashbook-Dienst verwendet ein anderes Projektverzeichnis."
    exit 1
fi
systemctl --user is-active --quiet "$unit"
git fetch origin main
target=$(git rev-parse FETCH_HEAD)
if [[ $(git rev-parse HEAD) == "$target" && ! -e .git/stashbook-update-pending ]]; then
    echo "Stashbook ist aktuell ($(git rev-parse --short HEAD))."
    exit 0
fi
git merge-base --is-ancestor HEAD "$target" || { echo "Die lokale Historie weicht von GitHub ab."; exit 1; }

umask 077
pid=$(systemctl --user show "$unit" -p MainPID --value)
.venv/bin/python - "$pid" <<'PY'
from contextlib import closing
from datetime import datetime
from pathlib import Path
import sqlite3
import sys

from settings import database_path

items = Path("/proc", sys.argv[1], "environ").read_bytes().split(b"\0")
env = dict(item.decode(errors="surrogateescape").split("=", 1) for item in items if b"=" in item)
db_path = database_path("instance", env)
source = Path(db_path).resolve(strict=True)
backup = source.with_name(f"stashbook-before-update-{datetime.now():%Y%m%d-%H%M%S-%f}.sqlite3")
with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as db, closing(sqlite3.connect(backup)) as copy:
    db.backup(copy)
    if copy.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
        raise SystemExit("Sicherung beschädigt. Update abgebrochen.")
print("Geprüfte Sicherung:", backup)
PY

touch .git/stashbook-update-pending
git merge --ff-only "$target"
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -q
systemctl --user restart "$unit"
curl --retry 5 --retry-connrefused --retry-delay 1 -fsS -o /dev/null http://127.0.0.1:8080/
rm -f .git/stashbook-update-pending
echo "Stashbook läuft auf Stand $(git rev-parse --short HEAD)."
