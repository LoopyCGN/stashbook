from contextlib import closing
from datetime import date
from io import BytesIO
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

from app import create_app


def avatar():
    stream = BytesIO()
    Image.new("RGB", (380, 260), "green").save(stream, "PNG")
    stream.seek(0)
    return stream, "avatar.png"


def token(client):
    with client.session_transaction() as state:
        return state["csrf_token"]


def profile(client, action, **data):
    if "new_pin" in data:
        data.setdefault("repeat_pin", data["new_pin"])
    return client.post("/profiles", data={"action": action, "csrf_token": token(client), **data},
                       follow_redirects=True)


def post(client, route, **data):
    return client.post(route, headers={"Accept": "application/json"}, data={
        "csrf_token": token(client), **data,
    })


def buy(client, name, **data):
    return post(client, "/purchases", strain_choice="manual", manual_name=name,
                grams="3", price="15", purchased_on=date.today().isoformat(), **data)


class Profiles(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = str(Path(folder.name) / "inventory.sqlite3")
        self.config = {"TESTING": True, "DATABASE": self.path, "SECRET_KEY": "test-key"}
        self.app = create_app(self.config)
        self.db = sqlite3.connect(self.path)
        self.addCleanup(self.db.close)
        self.main = self.app.test_client()
        self.main.get("/")

    def first(self, sql):
        return self.db.execute(sql).fetchone()

    def enable(self, **fields):
        response = profile(self.main, "enable", name="Anna", new_pin="0012", **fields)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"data-lock", response.data)

    def second(self):
        self.enable()
        self.assertEqual(profile(self.main, "create", name="Ben", pin="0012", new_pin="98765432").status_code, 200)
        client = self.app.test_client()
        client.get("/profiles")
        self.assertEqual(profile(client, "unlock", profile_id=2, pin="98765432").status_code, 200)
        return client

    def test_open_profiles_stay_separate_after_restart_and_require_delete_confirmation(self):
        buy(self.main, "Wiese")
        self.assertIn(b"Profil wechseln", profile(self.main, "enable", name="Anna").data)
        self.assertIn(b"Ben", profile(self.main, "create", name="Ben").data)
        other = create_app(self.config).test_client()
        locked = other.get("/", follow_redirects=True)
        self.assertEqual(locked.request.path, "/profiles")
        self.assertNotIn(b'type="password"', locked.data)
        self.assertNotIn(b"Wiese", profile(other, "unlock", profile_id=2).data)
        self.assertEqual(buy(other, "Wald").status_code, 200)
        self.assertNotIn(b"Wald", self.main.get("/").data)
        self.assertEqual(profile(other, "delete", profile_id=2).status_code, 400)
        profile(other, "lock")
        self.assertIn(b"Wiese", profile(other, "unlock", profile_id=1).data)
        self.assertEqual(profile(self.main, "delete", profile_id=2, confirm="yes").status_code, 200)
        self.assertEqual(profile(self.main, "disable").status_code, 400)
        profile(self.main, "disable", confirm="yes")
        self.assertIn(b"Wiese", self.app.test_client().get("/").data)

    def test_optional_pin_never_accepts_incomplete_or_unconfirmed_input(self):
        for data in (dict(protect="1"), dict(repeat_pin="1111"), dict(new_pin="1111", repeat_pin="")):
            self.assertEqual(profile(self.main, "enable", name="Anna", **data).status_code, 400)
        self.enable()
        self.assertEqual(profile(self.main, "create", name="Ben").status_code, 400)
        self.assertEqual(profile(self.main, "create", name="Ben", pin="0012").status_code, 200)
        profile(self.main, "lock")
        self.assertEqual(profile(self.main, "unlock", profile_id=1).status_code, 400)
        self.assertIn(b"Profil wechseln", profile(self.main, "unlock", profile_id=2).data)
        self.assertEqual(profile(self.main, "create", name="Third").status_code, 403)

    def test_adding_and_removing_a_pin_revokes_logins_and_preserves_data(self):
        profile(self.main, "enable", name="Anna")
        buy(self.main, "Wiese")
        second = self.app.test_client()
        second.get("/profiles")
        profile(second, "unlock", profile_id=1)
        self.assertEqual(profile(self.main, "change_pin", new_pin="").status_code, 400)
        self.assertEqual(profile(self.main, "change_pin", new_pin="0009").request.path, "/profiles")
        self.assertEqual(second.get("/").location, "/profiles")
        self.assertEqual(profile(self.main, "unlock", profile_id=1).status_code, 400)
        self.assertIn(b"Wiese", profile(self.main, "unlock", profile_id=1, pin="0009").data)
        self.assertEqual(profile(self.main, "remove_pin", confirm="yes").status_code, 400)
        self.assertEqual(profile(self.main, "remove_pin", pin="0009").status_code, 400)
        self.assertEqual(profile(self.main, "change_pin", pin="0009", new_pin="").status_code, 400)
        self.assertTrue(self.first("SELECT pin_hash FROM user_profile")[0])
        self.assertEqual(profile(self.main, "remove_pin", pin="0009", confirm="yes").request.path, "/profiles")
        self.assertIn(b"Wiese", profile(self.main, "unlock", profile_id=1).data)

    def test_open_main_cannot_take_over_or_delete_protected_profile(self):
        profile(self.main, "enable", name="Anna")
        self.assertEqual(profile(self.main, "create", name="Ben", new_pin="1234").status_code, 200)
        for action in ("reset", "change_pin", "delete"):
            result = profile(self.main, action, profile_id=2, new_pin="9876", confirm="yes")
            self.assertEqual(result.status_code, 403)
        self.assertEqual(profile(self.main, "disable", confirm="yes").status_code, 400)
        other = self.app.test_client()
        other.get("/profiles")
        self.assertEqual(profile(other, "unlock", profile_id=2).status_code, 400)
        self.assertEqual(profile(other, "unlock", profile_id=2, pin="1234").request.path, "/")
        result = self.app.test_cli_runner().invoke(args=["reset-main-pin"], input="4321\n4321\n")
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertEqual(self.main.get("/").location, "/profiles")

    def test_existing_database_migration_and_repeated_start(self):
        path = str(Path(self.path).with_name("legacy.sqlite3"))
        with closing(sqlite3.connect(path)) as db:
            db.executescript("""
                CREATE TABLE strain(id INTEGER PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE UNIQUE,
                    provider_id TEXT UNIQUE, strain_type TEXT, favorite INTEGER);
                INSERT INTO strain VALUES(5,'Wiese','katalog-1','hybrid',1);
                CREATE TABLE preferences(id INTEGER PRIMARY KEY CHECK(id=1), currency TEXT, weight_unit TEXT,
                    language TEXT, coverage_days INTEGER, stats_period TEXT, revision INTEGER, quick_mg INTEGER);
                INSERT INTO preferences VALUES(1,'USD','mg','de',30,'7',5,200);
                CREATE TABLE extra_quick(position INTEGER PRIMARY KEY, amount_mg INTEGER UNIQUE);
                INSERT INTO extra_quick VALUES(0,350);
            """)
        for _ in range(2):
            app = create_app({**self.config, "DATABASE": path})
            self.assertIn(b"Wiese", app.test_client().get("/").data)
        with closing(sqlite3.connect(path)) as db:
            self.assertEqual(db.execute("SELECT id, favorite, profile_id FROM strain").fetchall(), [(5, 1, 1)])
            self.assertEqual(db.execute("SELECT weight_unit, revision FROM preferences").fetchone(), ("mg", 5))
            self.assertEqual(db.execute("SELECT profile_id, amount_mg FROM extra_quick").fetchone(), (1, 350))
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_optional_setup_names_avatars_hash_and_validation(self):
        self.assertNotIn(b"data-lock", self.main.get("/").data)
        self.assertEqual(buy(self.main, "Wiese").status_code, 200)
        for pin in ("123", "123456789", "12aa", "１２３４"):
            self.assertEqual(profile(self.main, "enable", name="Anna", new_pin=pin).status_code, 400)
        self.assertEqual(profile(self.main, "enable", name="Anna", new_pin="1234", repeat_pin="9876").status_code, 400)
        self.main.post("/profiles", data=dict(action="enable", name="Test", new_pin="0000", repeat_pin="0000"))
        self.assertIsNone(self.first("SELECT pin_hash FROM user_profile")[0])
        self.enable(avatar=avatar(), color="rose", minutes="5")
        self.assertIn(b"Wiese", self.main.get("/").data)
        hashed, color, minutes = self.first("SELECT pin_hash, color, minutes FROM user_profile")
        self.assertTrue(hashed.startswith("scrypt:"))
        self.assertEqual((color, minutes), ("rose", 5))
        response = self.main.get("/profiles/avatar")
        self.assertTrue(response.cache_control.no_store)
        with Image.open(BytesIO(response.data)) as image:
            self.assertLessEqual(max(image.size), 240)
        profile(self.main, "edit", name=" Ria  A ", color="plum", minutes="30", remove_avatar=1)
        self.assertEqual(self.first("SELECT name,color,minutes,avatar FROM user_profile"), ("Ria A","plum",30,None))
        self.assertEqual(profile(self.main, "create", name="ria a", pin="0012", new_pin="6543").status_code, 400)
        self.assertEqual(profile(self.main, "edit", name="X", minutes="0").status_code, 400)

    def test_locked_routes_and_replay_after_logout(self):
        self.enable()
        before = self.main.get_cookie("session").value
        old_csrf = token(self.main)
        profile(self.main, "lock")
        for path in ("/", "/admin", "/statistiken", "/?ansicht=vergleich"):
            self.assertEqual(self.main.get(path).location, "/profiles")
        other = self.app.test_client()
        other.set_cookie("session", before)
        self.assertEqual(other.get("/").location, "/profiles")
        for path in ("/photos/1", "/profiles/avatar", "/strain-suggestions"):
            self.assertEqual(self.main.get(path).status_code, 401)
        self.assertEqual(self.main.post("/purchases", data=dict(csrf_token=old_csrf)).status_code, 401)
        self.assertEqual(self.main.get("/sw.js").status_code, 200)
        self.assertIn(b"Open profile", self.main.get("/profiles?lang=en", follow_redirects=True).data)

    def test_failure_limit_persists_across_clients_and_timeout_is_server_side(self):
        with patch("profiles._now", return_value=2000):
            self.enable(minutes=5)
            other = self.app.test_client()
            other.get("/profiles")
            for _ in range(5):
                self.assertEqual(profile(other, "unlock", profile_id=1, pin="0000").status_code, 400)
            fresh = self.app.test_client()
            fresh.get("/profiles")
            self.assertIn(b"Fehlversuche", profile(fresh, "unlock", profile_id=1, pin="0012").data)
        with patch("profiles._now", return_value=2061):
            self.assertEqual(profile(other, "unlock", profile_id=1, pin="0012").status_code, 200)
            self.assertEqual(self.first("SELECT failures FROM user_profile"), (0,))
        with patch("profiles._now", return_value=2299):
            self.assertEqual(post(self.main, "/profiles/activity", touch="0").json["remaining"], 1)
            self.assertEqual(post(other, "/profiles/activity", touch="1").json["remaining"], 300)
        with patch("profiles._now", return_value=2300):
            self.assertEqual(self.main.get("/admin").location, "/profiles")
            self.assertEqual(other.get("/admin").status_code, 200)

    def test_private_data_reports_suggestions_photos_and_same_names(self):
        buy(self.main, "Wiese", batch_code="A", shop="Hauptladen")
        saved = post(self.main, "/strains/1/ratings", **{
            "note-strain-1": "Geheim", "stars-strain-1": "4", "stars-batch-1": "0",
            "photo-batch-1": avatar(), "note-batch-1": "Privat",
        })
        self.assertEqual(saved.status_code, 200)
        other = self.second()
        self.assertEqual(self.main.get("/photos/1").status_code, 200)
        self.assertEqual(other.get("/photos/1?size=small").status_code, 404)
        self.assertEqual(other.get("/strain-suggestions?scope=inventory").json["results"], [])
        for path in ("/", "/statistiken?ansicht=sorten", "/statistiken?ansicht=rueckblick", "/?ansicht=chargen&sorte=1"):
            self.assertNotIn(b"Wiese", other.get(path).data)
        self.assertEqual(buy(other, "Wiese", batch_code="A", shop="Nebenladen").status_code, 200)
        self.assertEqual(self.db.execute("SELECT profile_id FROM strain ORDER BY id").fetchall(), [(1,), (2,)])
        for marker in (b"Hauptladen", b"Geheim", b"Privat"):
            self.assertNotIn(marker, other.get("/").data)
        self.assertNotIn(b"Nebenladen", self.main.get("/").data)
        self.assertIn(b"Geheim", self.main.get("/").data)

    def test_never_is_per_profile_and_keeps_manual_lock_and_revocation(self):
        with patch("profiles._now", return_value=2000):
            self.enable(minutes="never")
            page = profile(self.main, "create", name="Ben", pin="0012", minutes=5)
            self.assertIn(b'<option value="never" selected>Nie</option>', page.data)
            self.assertIn(b'data-minutes="0"', page.data)
            other = self.app.test_client()
            other.get("/profiles")
            profile(other, "unlock", profile_id=2)
        with patch("profiles._now", return_value=200000):
            self.assertEqual(other.get("/").location, "/profiles")
            other.get("/profiles")
            # Opening another profile also triggers cleanup of expired logins.
            profile(other, "unlock", profile_id=2)
            for touch in ("0", "1"):
                self.assertIsNone(post(self.main, "/profiles/activity", touch=touch).json["remaining"])
            self.assertEqual(self.main.get("/admin").status_code, 200)
            profile(self.main, "lock")
            self.assertEqual(self.main.get("/").location, "/profiles")
            self.assertEqual(profile(self.main, "unlock", profile_id=1).status_code, 400)
            self.assertEqual(profile(self.main, "unlock", profile_id=1, pin="0012").request.path, "/")

    def test_open_profile_can_enable_and_disable_never(self):
        with patch("profiles._now", return_value=2000):
            profile(self.main, "enable", name="Anna")
            profile(self.main, "create", name="Ben", minutes="never")
            profile(self.main, "lock")
            profile(self.main, "unlock", profile_id=2)
        with patch("profiles._now", return_value=90000):
            page = self.main.get("/profiles?lang=en", follow_redirects=True)
            self.assertIn(b'<option value="never" selected>Never</option>', page.data)
            profile(self.main, "edit", name="Ben", minutes=5)
            self.assertEqual(post(self.main, "/profiles/activity").json["remaining"], 300)
        with patch("profiles._now", return_value=90300):
            self.assertEqual(self.main.get("/").location, "/profiles")

    def test_upgrade_preserves_existing_timeouts_and_never_on_restart(self):
        self.enable(minutes=30)
        with self.db:
            self.db.execute("ALTER TABLE user_profile DROP COLUMN return_on_idle")
        create_app(self.config)
        self.assertEqual(self.first("SELECT minutes, return_on_idle FROM user_profile"), (30, 1))
        profile(self.main, "edit", name="Anna", minutes="never")
        create_app(self.config)
        self.assertEqual(self.first("SELECT return_on_idle FROM user_profile"), (0,))

    def test_longer_timeout_cannot_reactivate_an_expired_browser(self):
        with patch("profiles._now", return_value=2000):
            self.enable(minutes=5)
        other = self.app.test_client()
        with patch("profiles._now", return_value=2250):
            other.get("/profiles")
            profile(other, "unlock", profile_id=1, pin="0012")
        with patch("profiles._now", return_value=2350):
            profile(other, "edit", name="Anna", minutes="never")
            self.assertEqual(self.main.get("/").location, "/profiles")
            self.assertEqual(other.get("/").status_code, 200)

    def test_main_can_delete_secondary_and_revoke_its_devices(self):
        other = self.second()
        self.assertEqual(profile(self.main, "delete", profile_id=2, pin="0012", confirm="yes").status_code, 200)
        self.assertEqual(other.get("/admin").location, "/profiles")
        self.assertEqual(self.db.execute("SELECT id FROM user_profile").fetchall(), [(1,)])
        self.assertEqual(self.main.get("/admin").status_code, 200)

    def test_foreign_updates_deletions_and_stale_forms(self):
        buy(self.main, "Wiese", batch_code="A")
        post(self.main, "/deductions", purchase_id=1, grams="0.5", reason="loss")
        other = self.second()
        for route, fields in [
            ("/strains/1/favorite", dict(favorite=1)),
            ("/strains/1/ratings", {"note-strain-1": "No", "stars-strain-1": "1"}),
            ("/strains/1/edit", dict(name="No")),
            ("/purchases", dict(strain_choice="existing:1", grams=2, price=4, purchased_on=date.today().isoformat())),
            ("/purchases/1/edit", dict(grams=2)),
            ("/purchases/1/delete", dict(confirm="yes")),
            ("/purchases/1/stocktake", dict(previous_mg=2500, grams=1)),
            ("/deductions", dict(purchase_id=1, grams=1, reason="consumption")),
            ("/deductions/1/delete", dict(confirm="yes")),
            ("/batches/1", dict(batch_code="New")),
        ]:
            with self.subTest(route=route):
                self.assertEqual(post(other,route,**fields).status_code,400)
        self.assertEqual(self.first("SELECT remaining_mg FROM purchase_balance"), (2500,))
        self.assertEqual(self.first("SELECT favorite FROM strain"), (0,))
        old = token(self.main)
        profile(self.main, "lock")
        profile(self.main, "unlock", profile_id=2, pin="98765432")
        self.assertNotEqual(token(self.main), old)
        self.assertEqual(buy(self.main, "No", csrf_token=old).status_code, 400)
        self.assertEqual(self.first("SELECT COUNT(*) FROM strain"), (1,))

    def test_profile_settings_quick_undo_and_budget(self):
        other = self.second()
        for client, budget in [(self.main, "71"), (other, "39")]:
            buy(client, "Wiese")
            response = client.post("/admin", data=dict(csrf_token=token(client), currency="EUR", language="de",
                weight_unit="g", coverage_days=30, stats_period=30, revision=0,
                quick_amount=["0.1", "0.2"], quick_unit=["g","g"], budget=budget))
            self.assertEqual(response.status_code, 303)
        self.assertIn(b'71,00',self.main.get("/admin").data)
        self.assertNotIn(b'71,00',other.get("/admin").data)
        self.assertEqual(self.first("SELECT COUNT(*) FROM extra_quick"), (2,))
        undo = post(self.main, "/deductions", purchase_id=1, quick=1, settings_revision=1).json["undo"]["token"]
        for client,status in [(other,400), (self.main,200)]:
            self.assertEqual(post(client,"/deductions/undo",token=undo,settings_revision=1).status_code,status)

    def test_admin_permissions_reset_and_revocation(self):
        other = self.second()
        for action in ("create", "disable", "reset"):
            self.assertEqual(profile(other, action, pin="98765432", profile_id=1, new_pin="1111").status_code,403)
        self.assertEqual(profile(self.main, "reset", profile_id=2, pin="1234", new_pin="5555").status_code,400)
        self.assertEqual(profile(self.main, "reset", profile_id=2, pin="0012", new_pin="5555").status_code,200)
        self.assertEqual(other.get("/").location, "/profiles")
        other.get("/profiles")
        self.assertEqual(profile(other, "unlock", profile_id=2, pin="98765432").status_code,400)
        profile(other, "unlock", profile_id=2, pin="5555")
        self.assertEqual(profile(other, "change_pin", pin="5555", new_pin="4444").request.path,"/profiles")
        self.assertEqual(other.get("/").location, "/profiles")
        self.assertIn(b"data-lock",profile(other,"unlock",profile_id=2,pin="4444").data)

    def test_delete_requires_pin_and_confirmation_preserves_main(self):
        other = self.second()
        buy(self.main, "First")
        buy(other, "Second", batch_code="A")
        post(other, "/deductions", purchase_id=2, grams="1", reason="loss")
        saved = post(other, "/strains/2/ratings", **{
            "stars-strain-2": "4", "note-strain-2": "Test", "photo-batch-2": avatar(),
            "stars-batch-2": "3", "note-batch-2": "",
        })
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(profile(self.main, "disable", pin="0012", confirm="yes").status_code,400)
        self.assertEqual(profile(other, "delete", profile_id=1, pin="98765432", confirm="yes").status_code,403)
        self.assertEqual(profile(other, "delete", profile_id=2, pin="98765432").status_code,400)
        self.assertEqual(profile(other, "delete", profile_id=2, pin="1111", confirm="yes").status_code,400)
        self.assertEqual(profile(other, "delete", profile_id=2, pin="98765432", confirm="yes").status_code,200)
        self.assertEqual(self.first("SELECT name FROM strain"), ("First",))
        self.assertEqual(self.db.execute("SELECT strain_id FROM strain_batch").fetchall(), [(1,)])
        for table in ("deduction", "rating", "photo"):
            self.assertEqual(self.first(f"SELECT COUNT(*) FROM {table}"), (0,))
        self.assertEqual(self.first("PRAGMA foreign_key_check"), None)
        self.assertIn(b"First", self.main.get("/").data)
        profile(self.main, "disable", pin="0012", confirm="yes")
        self.assertIn(b"First", self.app.test_client().get("/").data)

    def test_local_recovery_revokes_main_sessions(self):
        self.enable()
        result = self.app.test_cli_runner().invoke(args=["reset-main-pin"], input="002244\n002244\n")
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertEqual(self.main.get("/").location, "/profiles")
        self.main.get("/profiles")
        self.assertIn(b"data-lock",profile(self.main, "unlock", profile_id=1, pin="002244").data)
