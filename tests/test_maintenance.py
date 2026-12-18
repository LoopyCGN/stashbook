from contextlib import closing
from io import BytesIO
import json
import os
from pathlib import Path
import re
import sqlite3
import tempfile
import time
import unittest
from unittest.mock import patch

from app import create_app
import backups
import maintenance
import settings


URL = "/admin/tools"
BUY = {"strain": "Fern", "amount_mg": 4250, "price_cents": 3020, "purchased_on": "2026-01-03"}


def csrf(client):
    with client.session_transaction() as state:
        return state["csrf_token"]


def post(client, route=URL, **data):
    return client.post(route, data={"csrf_token": csrf(client), **data})


class MaintenanceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "stashbook.sqlite3"
        self.app = create_app({"TESTING": True, "DATABASE": str(self.path)})
        self.client = self.app.test_client()
        self.assertEqual(self.client.get(URL).status_code, 200)

    def sql(self, query, args=()):
        with closing(sqlite3.connect(self.path)) as db, db:
            return db.execute(query, args).fetchall()

    def set_lock(self, value="4512"):
        result = post(self.client, action="security", new_secret=value, repeat_secret=value)
        self.assertEqual(result.status_code, 303)
        self.client.get("/unlock")

    def test_language_links_keep_settings_and_lock_routes(self):
        for route in (URL, "/unlock"):
            self.assertEqual(self.client.get(route + "?lang=es").location, route)

    def test_application_lock_guards_endpoints_revokes_tokens_and_checks_csrf(self):
        self.assertEqual(post(self.client, action="security", new_secret="a", repeat_secret="a").status_code, 400)
        self.set_lock()
        self.assertNotEqual(self.sql("SELECT password_hash FROM app_settings")[0][0], "4512")
        for path in ("/", "/admin", "/profiles", "/statistiken", URL):
            self.assertEqual(self.client.get(path).location, "/unlock")
        for path in ("/photos/1", URL + "/export/purchases.csv", "/strain-suggestions"):
            self.assertEqual(self.client.get(path).status_code, 401)
        self.assertEqual(self.client.post("/purchases").status_code, 401)
        self.assertEqual(self.client.post("/unlock", data={"secret": "4512"}).location, "/unlock")
        self.assertEqual(self.client.get("/").location, "/unlock")
        self.client.get("/unlock")
        self.assertEqual(post(self.client, "/unlock", secret="4512").status_code, 303)
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertGreater(self.client.get("/app-status").json["remaining"], 0)
        cookie = self.client.get_cookie("session").value
        self.assertEqual(post(self.client, "/lock").location, "/unlock")
        self.client.set_cookie("session", cookie)
        self.assertEqual(self.client.get("/app-status").status_code, 401)
        self.assertEqual(self.client.get("/").location, "/unlock")

    def test_lock_rate_limit_reset_and_expiry(self):
        self.set_lock("long test phrase")
        for _ in range(5):
            self.assertEqual(post(self.client, "/unlock", secret="wrong").status_code, 401)
        self.assertEqual(post(self.client, "/unlock", secret="long test phrase").status_code, 401)
        result = self.app.test_cli_runner().invoke(args=["reset-app-password"], input="0009\n0009\n")
        self.assertEqual(result.exit_code, 0)
        self.assertEqual(post(self.client, "/unlock", secret="0009").status_code, 303)
        self.sql("UPDATE app_session SET expires=0")
        self.assertEqual(self.client.get(URL).location, "/unlock")

    def test_profile_switch_keeps_application_lock_and_isolates_exports(self):
        self.set_lock()
        post(self.client, "/unlock", secret="4512")
        self.client.get("/")
        post(self.client, "/profiles", action="enable", name="Main", new_pin="1234", repeat_pin="1234")
        post(self.client, "/profiles", action="create", name="Other", pin="1234")
        self.assertEqual(post(self.client, action="backup", secret="4512").status_code, 400)
        self.sql("INSERT INTO strain(id, name) VALUES(1, 'Garden')")
        self.sql("INSERT INTO purchase(strain_id, amount_mg, price_cents, shop, purchased_on) "
                 "VALUES(1,1000,800,'Shop','2026-01-01')")
        self.assertIn(b"Garden", self.client.get(URL + "/export/purchases.csv").data)
        post(self.client, "/profiles", action="lock")
        self.assertEqual(self.client.get("/profiles").status_code, 200)
        post(self.client, "/profiles", action="unlock", profile_id=2)
        self.assertEqual(self.client.get(URL + "/export/purchases.json").json, [])
        for action in ("backup", "restore", "schedule", "security"):
            self.assertEqual(post(self.client, action=action).status_code, 403)

    def test_backup_download_and_transactional_restore_with_photo(self):
        self.sql("INSERT INTO strain(id,name) VALUES(1,'Garden')")
        self.sql("INSERT INTO photo(strain_id,image,thumbnail) VALUES(1,?,?)", (b"original", b"tiny"))
        with post(self.client, action="backup") as download:
            self.assertTrue(download.data.startswith(b"SQLite format 3"))
        name = backups.snapshots(self.path)[0].name
        self.sql("UPDATE photo SET image=?", (b"changed",))
        self.assertEqual(post(self.client, action="restore", snapshot=name).status_code, 400)
        self.assertEqual(post(self.client, action="restore", snapshot="../"+name, confirm="yes").status_code, 400)
        self.assertEqual(self.sql("SELECT image FROM photo"), [(b"changed",)])
        self.assertEqual(post(self.client, action="restore", snapshot=name, confirm="yes").status_code, 303)
        self.assertEqual(self.sql("SELECT image FROM photo"), [(b"original",)])
        self.assertEqual(self.sql("PRAGMA foreign_key_check"), [])
        self.assertEqual(len(backups.snapshots(self.path)), 2)
        self.assertTrue(backups.snapshots(self.path)[0].name.startswith("before-"))

    def test_broken_snapshot_cannot_replace_inventory(self):
        self.sql("INSERT INTO strain(name) VALUES('Fern')")
        path = backups.snapshot(self.path, "manual")
        path.write_bytes(b"bad")
        with self.assertLogs("app", level="ERROR"):
            self.assertEqual(post(self.client, action="restore", snapshot=path.name, confirm="yes").status_code, 400)
        self.assertEqual(self.sql("SELECT name FROM strain"), [("Fern",)])

    def test_backup_schedule_and_retention_only_prune_automatic_copies(self):
        self.assertEqual(post(self.client, action="schedule", interval=30, retention=7).status_code, 400)
        self.assertEqual(post(self.client, action="schedule", interval=1, retention=7).status_code, 303)
        backups.run_due(self.path)
        backups.run_due(self.path)
        self.assertEqual(len(backups.snapshots(self.path)), 1)
        manual = backups.snapshot(self.path, "manual")
        old = time.time() - 10 * 86400
        for path in backups.snapshots(self.path):
            os.utime(path, (old, old))
        backups.run_due(self.path)
        self.assertTrue(manual.exists())
        self.assertEqual(len(backups.snapshots(self.path)), 2)
        self.assertEqual(self.sql("SELECT interval_days FROM app_settings"), [(1,)])

    def preview(self, client, rows):
        result = post(client, action="preview", file=(BytesIO(json.dumps(rows).encode()), "data.json"))
        self.assertEqual(result.status_code, 200)
        match = re.search(rb'name="token" value="([^"]+)"', result.data)
        return match[1].decode() if match else None

    def test_import_only_after_preview_skips_duplicate_invalid_and_wrong_currency(self):
        token = self.preview(self.client, [BUY, BUY, dict(BUY, amount_mg=-1),
                                           dict(BUY, purchased_on="2025-02-29"), dict(BUY, currency="USD")])
        self.assertEqual(self.sql("SELECT id FROM purchase"), [])
        other = self.app.test_client()
        other.get(URL)
        self.assertEqual(post(other, action="import", token=token).status_code, 400)
        self.assertEqual(post(self.client, action="import", token=token+"test").status_code, 400)
        self.assertEqual(post(self.client, action="import", token=token).status_code, 303)
        self.assertEqual(post(self.client, action="import", token=token).status_code, 400)
        self.assertEqual(self.sql("SELECT amount_mg FROM purchase"), [(4250,)])
        self.assertIsNone(self.preview(self.client, [BUY]))

    def test_csv_and_json_roundtrip_preserves_values_and_neutralizes_formulas(self):
        token = self.preview(self.client, [dict(BUY, shop="=1+1", batch="A01", thc_bp=1000)])
        post(self.client, action="import", token=token)
        data = self.client.get(URL + "/export/purchases.csv").data
        self.assertIn(b"'=1+1", data)
        self.assertEqual(self.client.get(URL + "/export/purchases.json").json[0]["shop"], "=1+1")
        self.sql("DELETE FROM purchase")
        result = post(self.client, action="preview", file=(BytesIO(data), "purchases.csv"))
        token = re.search(rb'name="token" value="([^"]+)"', result.data)[1].decode()
        post(self.client, action="import", token=token)
        self.assertEqual(self.sql("SELECT shop FROM purchase"), [("=1+1",)])
        self.sql("INSERT INTO deduction(purchase_id,amount_mg,reason,deducted_on) "
                 "VALUES(1,100,'consumption','2026-01-03')")
        self.assertEqual(self.client.get(URL + "/export/history.json").json[0]["change_mg"], -100)

    @patch("maintenance.urlopen")
    def test_versions_check_only_when_requested(self, fetch):
        version = f"v{maintenance.VERSION}"
        overview = self.client.get("/admin").get_data(as_text=True)
        self.assertIn(URL, overview)
        self.assertNotIn(version, overview)
        self.assertIn(f"Stashbook · {version}", self.client.get(URL).get_data(as_text=True))
        fetch.assert_not_called()
        fetch.return_value = BytesIO(b'[{"name":"v1.9.0"},{"name":"v1.10.0"},{"name":"v2.0.0-beta"}]')
        post(self.client, action="updates")
        self.assertIn(b"v1.10.0", self.client.get(URL).data)
        fetch.side_effect = TimeoutError
        self.assertEqual(post(self.client, action="updates").status_code, 400)

    def test_old_database_environment_and_cookie(self):
        folder = self.path.parent
        self.assertEqual(settings.database_path(folder, {}), str(self.path))
        legacy = folder / "weedtrack.sqlite3"
        self.sql("INSERT INTO strain(name) VALUES('Old inventory')")
        self.path.rename(legacy)
        self.assertEqual(settings.database_path(folder, {}), str(legacy))
        with patch("flask.Flask.auto_find_instance_path", return_value=str(folder)), patch.dict(os.environ, {}, clear=True):
            client = create_app({"TESTING": True}).test_client()
            client.set_cookie("weedtrack_lang", "es")
            self.assertIn(b"Old inventory", client.get("/").data)
            self.assertEqual(client.get("/").headers["Content-Language"], "es")
            self.assertEqual(client.get("/?lang=en").status_code, 302)
            self.assertEqual(client.get("/").headers["Content-Language"], "en")
        self.assertFalse(self.path.exists())
        self.path.touch()
        with self.assertRaises(RuntimeError):
            settings.database_path(folder, {})
        self.assertEqual(settings.database_path(folder, {"WEEDTRACK_DB": "old"}), "old")
        self.assertEqual(settings.database_path(folder, {"WEEDTRACK_DB": "old", "STASHBOOK_DB": "new"}), "new")
