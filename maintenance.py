"""Administration, portability and explicit update checks."""
from datetime import datetime, timezone
from io import BytesIO
import json
from pathlib import Path
import re
import sqlite3
from urllib.request import Request, urlopen
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from flask import (
    Blueprint, abort, flash, redirect, render_template, request, send_file, session, url_for,
)

import access
import api
import backups
from i18n import translate as tr
import transfers

VERSION = "1.2.1"
REPOSITORY = "LoopyCGN/stashbook"


def home_assistant_zip():
    """Package the integration code only. Credentials are configured in Home Assistant."""
    root = Path(__file__).resolve().parent
    component = Path("custom_components/stashbook")
    archive = BytesIO()
    with ZipFile(archive, "w") as bundle:
        for name in ("__init__.py", "client.py", "config_flow.py", "sensor.py", "binary_sensor.py",
                     "manifest.json", "translations/de.json", "translations/en.json", "translations/es.json", "LICENSE"):
            source = root / "LICENSE" if name == "LICENSE" else root / component / name
            info = ZipInfo((component / name).as_posix())
            info.external_attr = 0o100644 << 16
            bundle.writestr(info, source.read_bytes(), compress_type=ZIP_DEFLATED)
    archive.seek(0)
    return archive


def update_message():
    # Contact GitHub only on request, without credentials or installation identifiers.
    req = Request(f"https://api.github.com/repos/{REPOSITORY}/tags?per_page=100",
                  headers={"User-Agent": "Stashbook", "Accept": "application/vnd.github+json"})
    try:
        with urlopen(req, timeout=5) as response:
            tags = json.loads(response.read(256 * 1024))
        versions = [tuple(map(int, match.groups())) for tag in tags
                    if (match := re.fullmatch(r"v(\d+)\.(\d+)\.(\d+)", tag["name"]))]
        newest = max(versions)
    except (ValueError, KeyError, TypeError, OSError):
        raise ValueError(tr("Keine Versionsdaten verfügbar. Bitte prüfe die GitHub-Tags.")) from None
    current = tuple(map(int, VERSION.split("-")[0].split(".")))
    if newest > current or (newest == current and "-" in VERSION):
        return tr("Eine neue Version ist verfügbar: v{version}", version=".".join(map(str, newest)))
    return tr("Keine neuere stabile Version gefunden.")


def install(app, get_db, csrf_token, check_csrf):
    bp = Blueprint("tools", __name__, url_prefix="/admin/tools")
    source = app.config["DATABASE"]

    @bp.route("", methods=["GET", "POST"])
    def manage():
        db = get_db()
        admin = access.can_manage(db)
        preview = error = new_key = None
        if request.method == "POST":
            request.max_content_length = 4 * transfers.LIMIT
            request.max_form_memory_size = 4 * transfers.LIMIT
            if not check_csrf():
                return redirect(url_for("tools.manage"), code=303)
            action = request.form.get("action")
            try:
                if action == "preview":
                    upload = request.files.get("file")
                    if not upload:
                        raise ValueError(tr("Bitte wähle eine Datei."))
                    preview = transfers.preview(db, upload)
                elif action == "import":
                    with db:
                        db.execute("BEGIN IMMEDIATE")
                        count = transfers.apply(db, request.form.get("token", ""))
                    flash(tr("{count} Käufe importiert.", count=count), "success")
                elif action in ("create_key", "revoke_key"):
                    with db:
                        db.execute("BEGIN IMMEDIATE")
                        access.authorize_profile(db)
                        if action == "create_key":
                            new_key = api.create_key(db, request.form)
                        else:
                            api.revoke_key(db, request.form.get("key_id", type=int))
                    if not new_key:
                        flash(tr("API-Schlüssel widerrufen."), "success")
                elif action == "updates" and admin:
                    flash(update_message(), "success")
                elif action in ("security", "schedule", "backup", "restore") and admin:
                    with db:
                        db.execute("BEGIN IMMEDIATE")
                        access.authorize(db)
                        if action == "security":
                            access.configure(db)
                            return redirect(url_for("index"), code=303)
                        if action == "schedule":
                            backups.schedule(db, request.form.get("interval", type=int),
                                             request.form.get("retention", type=int))
                        elif action == "backup":
                            path = backups.snapshot(source, "manual")
                            return send_file(path.resolve(), as_attachment=True, download_name=path.name,
                                             mimetype="application/octet-stream", conditional=False)
                        elif action == "restore":
                            if request.form.get("confirm") != "yes":
                                raise ValueError(tr("Bitte bestätige den Vorgang."))
                            backups.restore(db, source, request.form.get("snapshot", ""))
                    if action == "restore":
                        session.clear()
                        flash(tr("Sicherung wiederhergestellt."), "success")
                        return redirect(url_for("index"), code=303)
                    if wake := app.extensions.get("backup_wake"):
                        wake.set()
                    flash(tr("Einstellungen gespeichert."), "success")
                else:
                    abort(403)
                if preview is None and new_key is None:
                    return redirect(url_for("tools.manage"), code=303)
            except ValueError as exc:
                error = str(exc)
            except (OSError, sqlite3.Error):
                app.logger.exception("Data management failed")
                error = tr("Vorgang fehlgeschlagen. Prüfe Speicherplatz, Zugriffsrechte und Dateiformat.")
        saved = []
        if admin:
            try:
                for path in backups.snapshots(source):
                    stamp = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)
                    saved.append((path.name, stamp.strftime("%Y-%m-%d %H:%M UTC"), path.name.split("-")[0]))
            except OSError:
                error = tr("Sicherungsverzeichnis nicht lesbar.")
        return render_template(
            "tools.html", csrf_token=csrf_token(), admin=admin, preview=preview, error=error,
            new_key=new_key, keys=db.execute(
                "SELECT id, name, include_strains FROM api_key WHERE profile_id=current_profile() ORDER BY id"
            ).fetchall(),
            config_row=db.execute("SELECT interval_days,retention_days FROM app_settings").fetchone(),
            intervals=backups.INTERVALS, retentions=backups.RETENTIONS, saved=saved,
            failed=app.extensions.get("backup_failed"), version=VERSION, repository=REPOSITORY,
        ), 400 if error else 200

    @bp.get("/home-assistant.zip")
    def home_assistant():
        return send_file(home_assistant_zip(), mimetype="application/zip", as_attachment=True,
                         download_name=f"stashbook-home-assistant-v{VERSION}.zip")

    @bp.get("/export/<dataset>.<fmt>")
    def export(dataset, fmt):
        if dataset not in ("purchases", "history") or fmt not in ("csv", "json"):
            abort(404)
        return transfers.export(get_db(), dataset, fmt)

    app.register_blueprint(bp)
