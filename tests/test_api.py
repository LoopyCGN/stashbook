import json
import re
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import date
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import backups
import maintenance
from app import create_app

TOOLS = "/admin/tools"
STATUS = "/api/v1/status"
STRAINS = "/api/v1/strains"


class ApiTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "stashbook.sqlite3"
        self.app = create_app({"TESTING": True, "DATABASE": str(self.path)})
        self.browser = self.app.test_client()
        self.browser.get(TOOLS)
        self.client = self.app.test_client()
        self.db = sqlite3.connect(self.path)
        self.addCleanup(self.db.close)

    def post(self, url=TOOLS, **fields):
        with self.browser.session_transaction() as state:
            fields["csrf_token"] = state["csrf_token"]
        return self.browser.post(url, data=fields)

    def issue(self, name="Sensor", **fields):
        result = self.post(action="create_key", name=name, **fields)
        self.assertEqual(result.status_code, 200)
        self.assertTrue(result.cache_control.no_store)
        key = re.search(r">(sb_[A-Za-z0-9_-]{43})<", result.get_data(as_text=True))[1]
        self.assertNotIn(key.encode(), self.browser.get(TOOLS).data)
        return key

    def get(self, key, path=STATUS):
        return self.client.get(path, headers={"Authorization": "Bearer " + key})

    def test_authentication_scope_and_revocation(self):
        self.browser.post(TOOLS, data={"action": "create_key", "name": "Forged"})
        self.assertFalse(self.db.execute("SELECT id FROM api_key").fetchall())
        key = self.issue()
        self.assertEqual(self.db.execute("SELECT digest FROM api_key").fetchone()[0],
                         sha256(key.encode()).hexdigest())
        for result in (self.browser.get(STATUS), self.client.get(STATUS + "?token=" + key),
                       self.get("wrong"), self.get("sb_" + "x" * 43)):
            self.assertEqual(result.status_code, 401)
            self.assertEqual(result.json, {"error": "unauthorized"})
            self.assertTrue(result.cache_control.no_store)
            self.assertIn("Bearer", result.headers["WWW-Authenticate"])
        self.assertEqual(self.get(key, STRAINS).status_code, 403)
        self.assertEqual(self.get(key).json, {
            "total_mg": 0, "coverage_days": None, "warning_mg": None, "warning_days": None,
            "low_stock": False, "low_stock_count": 0, "low_coverage": False,
        })
        self.assertIsNone(self.client.get_cookie("session"))
        for name in ("", "sensor", "x" * 49):
            self.assertEqual(self.post(action="create_key", name=name).status_code, 400)
        self.assertEqual(self.post(action="revoke_key", key_id=1).status_code, 303)
        self.assertEqual(self.get(key).status_code, 401)

    def test_read_only_and_json_errors(self):
        key = self.issue()
        for method in ("POST", "PUT", "DELETE", "PATCH"):
            result = self.client.open(STATUS, method=method, headers={"Authorization": "Bearer " + key})
            self.assertEqual(result.status_code, 405)
            self.assertEqual(result.json, {"error": "method_not_allowed"})
            self.assertIn("GET", result.headers["Allow"])
        self.assertEqual(self.get(key, "/api/v1/missing").json, {"error": "not_found"})
        self.assertFalse(self.client.get("/missing").is_json)

    def test_alerts_include_stocktakes_exclude_loss_and_aggregate_purchases(self):
        key = self.issue(include_strains="yes")
        today = date.today().isoformat()
        with self.db as db:
            db.execute("INSERT INTO strain(name) VALUES('Fern'),('Mint')")
            db.executemany("INSERT INTO purchase(strain_id,amount_mg,price_cents,shop,purchased_on) "
                           "VALUES(?,?,999,'Private',?)", [(1,1000,today), (1,500,today), (2,100,today)])
            db.executemany("INSERT INTO deduction(purchase_id,amount_mg,reason,deducted_on) VALUES(?,?,?,?)",
                           [(1, 500, "consumption", today), (3, 100, "loss", today)])
            db.execute("INSERT INTO stocktake(purchase_id,previous_mg,counted_mg,checked_on) "
                       "VALUES(1,500,250,?)", (today,))
            db.execute("INSERT INTO preferences(id,currency,weight_unit,language,coverage_days,stats_period,"
                       "revision,warning_mg,warning_days) VALUES(1,'EUR','oz','es',7,'30',1,750,1)")
        self.assertEqual(self.get(key).json, {
            "total_mg": 750, "coverage_days": 1, "warning_mg": 750, "warning_days": 1,
            "low_stock": True, "low_stock_count": 1, "low_coverage": True,
        })
        self.assertEqual(self.get(key, STRAINS).json, {"strains": [
            {"id": 1, "name": "Fern", "remaining_mg": 750, "low_stock": True},
            {"id": 2, "name": "Mint", "remaining_mg": 0, "low_stock": False},
        ]})
        with self.db as db:
            db.execute("UPDATE preferences SET warning_mg=749, warning_days=NULL")
        self.assertFalse(self.get(key).json["low_stock"])
        self.assertFalse(self.get(key).json["low_coverage"])

    def test_profile_isolation_and_pin_reset(self):
        self.post("/profiles", action="enable", name="Main", new_pin="1234", repeat_pin="1234")
        self.post("/profiles", action="create", name="Other", pin="1234", new_pin="5678", repeat_pin="5678")
        self.assertEqual(self.post(action="create_key", name="x", pin="1111").status_code, 400)
        main = self.issue("Main key", pin="1234", include_strains="yes")
        self.post("/profiles", action="lock")
        self.browser.get("/profiles")
        self.post("/profiles", action="unlock", profile_id=2, pin="5678")
        self.assertNotIn(b"Main key", self.browser.get(TOOLS).data)
        self.assertEqual(self.post(action="revoke_key", key_id=1, pin="5678").status_code, 404)
        other = self.issue(pin="5678", include_strains="yes")
        self.assertNotEqual(self.get(other).headers["X-Stashbook-Profile"],
                            self.get(main).headers["X-Stashbook-Profile"])
        with self.db as db:
            db.execute("INSERT INTO strain(profile_id,name) VALUES(1,'Private'),(2,'Other')")
            db.execute("INSERT INTO purchase(strain_id,amount_mg,price_cents,shop,purchased_on) "
                       "VALUES(1,900,0,'','2026-01-01')")
        self.assertEqual(self.get(other, STATUS + "?profile_id=1").json["total_mg"], 0)
        self.assertEqual(self.get(main).json["total_mg"], 900)
        self.assertNotIn(b"Private", self.get(other, STRAINS).data)
        self.assertIn(b"Other", self.get(other, STRAINS).data)
        self.post("/profiles", action="change_pin", pin="5678", new_pin="9876", repeat_pin="9876")
        self.assertEqual(self.get(other).status_code, 401)
        self.assertEqual(self.get(main).status_code, 200)

    def test_app_lock_does_not_authorize_browser_or_block_valid_key(self):
        old = self.issue()
        self.post(action="security", new_secret="1234", repeat_secret="1234")
        self.assertEqual(self.get(old).status_code, 401)
        self.browser.get("/unlock")
        self.post("/unlock", secret="1234")
        self.browser.get(TOOLS)
        self.assertEqual(self.post(action="create_key", name="x", secret="9999").status_code, 400)
        key = self.issue(secret="1234")
        self.post("/lock")
        self.assertEqual(self.get(key).status_code, 200)
        self.assertEqual(self.get(key, TOOLS).location, "/unlock")
        self.assertEqual(self.browser.get(STATUS).status_code, 401)

    def test_keys_survive_restart_but_never_restore(self):
        key = self.issue()
        identity = self.get(key).headers["X-Stashbook-Profile"]
        self.client = create_app({"TESTING": True, "DATABASE": str(self.path)}).test_client()
        self.assertEqual(self.get(key).status_code, 200)
        path = backups.snapshot(self.path, "manual")
        with closing(sqlite3.connect(path)) as copy:
            self.assertFalse(copy.execute("SELECT * FROM api_key").fetchall())
        self.assertEqual(self.post(action="restore", snapshot=path.name, confirm="yes").status_code, 303)
        self.assertEqual(self.get(key).status_code, 401)
        self.browser.get(TOOLS)
        self.assertEqual(self.get(self.issue()).headers["X-Stashbook-Profile"], identity)

    def test_upgrade_existing_key_and_restore_pre_integration_snapshot(self):
        key = self.issue()
        with self.db as db:
            db.execute("DROP TABLE api_profile")
        old = backups.snapshot(self.path, "manual")
        self.client = create_app({"TESTING": True, "DATABASE": str(self.path)}).test_client()
        identity = self.get(key).headers["X-Stashbook-Profile"]
        self.assertRegex(identity, r"^[0-9a-f]{32}$")
        self.assertEqual(self.get(self.issue("Second")).headers["X-Stashbook-Profile"], identity)
        self.assertEqual(self.post(action="restore", snapshot=old.name, confirm="yes").status_code, 303)
        self.browser.get(TOOLS)
        self.assertNotEqual(self.get(self.issue()).headers["X-Stashbook-Profile"], identity)

    def test_home_assistant_download(self):
        key = self.issue()
        route = TOOLS + "/home-assistant.zip"
        self.assertIn(route.encode(), self.browser.get(TOOLS).data)
        result = self.browser.get(route)
        self.assertEqual(result.mimetype, "application/zip")
        self.assertIn(maintenance.HA_FILENAME, result.headers["Content-Disposition"])
        self.assertIn(f"v{maintenance.HA_VERSION}", self.browser.get(TOOLS).get_data(as_text=True))
        self.assertEqual(sha256(result.data).hexdigest(), maintenance.HA_DIGEST)
        root = "custom_components/stashbook/"
        with ZipFile(BytesIO(result.data)) as archive:
            self.assertEqual(set(archive.namelist()), {root + filename for filename in (
                "LICENSE", "manifest.json", "__init__.py", "client.py", "config_flow.py",
                "sensor.py", "binary_sensor.py", "translations/de.json", "translations/en.json",
                "translations/es.json", "brand/icon.png", "brand/icon@2x.png",
            )})
            manifest = json.loads(archive.read(root + "manifest.json"))
            self.assertEqual(manifest["version"], maintenance.HA_VERSION)
            self.assertEqual(manifest["domain"], "stashbook")
            self.assertEqual(len(archive.namelist()), len(set(archive.namelist())))
            self.assertTrue(manifest["config_flow"])
            for name in archive.namelist():
                self.assertNotIn(key.encode(), archive.read(name))
                if name.endswith(".json"):
                    json.loads(archive.read(name))
        self.post(action="security", new_secret="1234", repeat_secret="1234")
        self.assertEqual(self.client.get(route).status_code, 401)
