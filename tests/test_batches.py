from contextlib import closing
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from jinja2 import DictLoader

from app import create_app


class BatchTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.database = str(Path(self.tempdir.name) / "stashbook.sqlite3")
        self.app = create_app({"TESTING": True, "SECRET_KEY": "batches", "DATABASE": self.database})
        self.app.jinja_loader = DictLoader({"index.html": "{{ csrf_token }}|{{ batches|tojson }}|{{ purchases|tojson }}"})
        self.client = self.app.test_client()

    def tearDown(self):
        self.tempdir.cleanup()

    def token(self):
        return self.client.get("/").get_data(as_text=True).split("|", 1)[0]

    def post_purchase(self, **values):
        data = {"strain_choice": "manual", "manual_name": "Lemon", "grams": "3", "price": "20",
                "shop": "Shop", "purchased_on": "2026-12-01", "csrf_token": self.token()}
        data.update(values)
        return self.client.post("/purchases", data=data)

    def post(self, path, **values):
        return self.client.post(path, data={"csrf_token": self.token(), **values})

    def test_old_schema_migration_idempotent_and_preserves_deductions(self):
        old = str(Path(self.tempdir.name) / "old.sqlite3")
        with closing(sqlite3.connect(old)) as db, db:
            db.executescript("""
                CREATE TABLE strain(id INTEGER PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE UNIQUE, provider_id TEXT UNIQUE);
                CREATE TABLE purchase(id INTEGER PRIMARY KEY, strain_id INTEGER NOT NULL, amount_mg INTEGER NOT NULL,
                    price_cents INTEGER NOT NULL, shop TEXT NOT NULL, purchased_on TEXT NOT NULL);
                CREATE TABLE deduction(id INTEGER PRIMARY KEY, purchase_id INTEGER NOT NULL, amount_mg INTEGER NOT NULL,
                    reason TEXT NOT NULL, deducted_on TEXT NOT NULL);
                INSERT INTO strain VALUES(1, 'Old', NULL);
                INSERT INTO purchase VALUES(1, 1, 5000, 1234, 'Shop', '2026-01-02');
                INSERT INTO deduction VALUES(1, 1, 500, 'consumption', '2026-01-03');
            """)
        create_app({"TESTING": True, "SECRET_KEY": "batches", "DATABASE": old})
        create_app({"TESTING": True, "SECRET_KEY": "batches", "DATABASE": old})
        with closing(sqlite3.connect(old)) as db, db:
            self.assertEqual(db.execute("SELECT batch_id, thc_bp, cbd_bp FROM purchase").fetchone(), (None, None, None))
            self.assertEqual(db.execute("SELECT amount_mg FROM deduction").fetchone(), (500,))
            self.assertEqual(db.execute("SELECT COUNT(*) FROM strain_batch").fetchone(), (0,))
            self.assertIn("batch_id", {r[1] for r in db.execute("PRAGMA table_info(purchase)")})

    def test_shared_within_strain_distinct_between_strains_and_analytical_fallback(self):
        self.post_purchase(batch_code="Batch-A", thc_percent="20", cbd_percent="1")
        self.post_purchase(batch_code=" batch-a ", thc_percent="20", cbd_percent="")
        self.post_purchase(manual_name="Other", batch_code="batch-a", thc_percent="5")
        with closing(sqlite3.connect(self.database)) as db, db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM strain_batch").fetchone()[0], 2)
            self.assertEqual(db.execute("SELECT batch_id FROM purchase WHERE id=1").fetchone(),
                             db.execute("SELECT batch_id FROM purchase WHERE id=2").fetchone())
            self.assertEqual(db.execute("SELECT thc_bp, cbd_bp FROM strain_batch WHERE id=1").fetchone(), (2000, 100))
        response = self.client.get("/")
        purchase = json.loads(response.get_data(as_text=True).split("|", 2)[2])[0]
        self.assertIn("strain_id", purchase)
        self.assertIn("batch_id", purchase)
        self.assertIn("batch_code", purchase)
        self.post("/batches/1", batch_code="Batch-A", thc_percent="", cbd_percent="")
        with closing(sqlite3.connect(self.database)) as db, db:
            self.assertEqual(db.execute("SELECT thc_bp, cbd_bp FROM strain_batch WHERE id=1").fetchone(), (None, None))
            self.assertEqual(db.execute("SELECT thc_bp, cbd_bp FROM purchase WHERE batch_id=1").fetchall(), [(None, None), (None, None)])

    def test_conflict_rolls_back_new_strain_type_and_purchase(self):
        self.post_purchase(batch_code="A", thc_percent="20", strain_type="indica")
        response = self.post_purchase(batch_code="a", thc_percent="21", strain_type="sativa")
        self.assertEqual(response.status_code, 400)
        with closing(sqlite3.connect(self.database)) as db, db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM purchase").fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT strain_type FROM strain WHERE name='Lemon'").fetchone()[0], "indica")

    def test_default_batches_skip_existing_codes_and_keep_separate_ratings(self):
        self.post_purchase(batch_code="002")
        self.post_purchase(thc_percent="12.5")
        self.post_purchase(batch_code="  ", strain_choice="existing:1")
        self.post_purchase(manual_name="Other")
        self.post("/strains/1/ratings", **{"stars-batch-2": "4", "note-batch-2": "A",
                                         "stars-batch-3": "2.5", "note-batch-3": "B"})
        result = self.post_purchase(reuse_batch="1", batch_id="2", purchased_on="2026-12-03")
        self.assertEqual(result.status_code, 302)
        with closing(sqlite3.connect(self.database)) as db, db:
            self.assertEqual(db.execute(
                "SELECT b.code, b.thc_bp, r.stars FROM purchase p JOIN strain_batch b ON b.id=p.batch_id "
                "LEFT JOIN rating r ON r.batch_id=b.id ORDER BY p.id"
            ).fetchall(), [("002", None, None), ("001", 1250, 4), ("003", None, 2.5),
                           ("001", None, None), ("001", 1250, 4)])
            self.assertEqual(db.execute("SELECT COUNT(*) FROM strain_batch").fetchone(), (4,))
        batches = json.loads(self.client.get("/").get_data(as_text=True).split("|")[1])
        self.assertEqual((batches[0]["id"], batches[0]["last_purchase"]), (2, "03.12.2026"))
        self.post_purchase(reuse_batch="1", batch_id="1", purchased_on="2026-12-03")
        batches = json.loads(self.client.get("/").get_data(as_text=True).split("|")[1])
        self.assertEqual([b["id"] for b in batches[:2]], [1, 2])

    def test_invalid_reuse_never_creates_a_fallback_batch(self):
        self.post_purchase(thc_percent="20")
        for fields in ({"batch_id": "1", "manual_name": "Other"}, {"batch_id": "999"},
                       {"batch_id": "1", "thc_percent": "21"}, {"batch_id": "1", "batch_code": "B"},
                       {"batch_id": "X"}, {"batch_id": "9" * 20}, {}):
            self.assertEqual(self.post_purchase(reuse_batch="1", **fields).status_code, 400)
        with closing(sqlite3.connect(self.database)) as db, db:
            for table in ("purchase", "strain", "strain_batch"):
                self.assertEqual(db.execute(f"SELECT COUNT(*) FROM {table}").fetchone(), (1,))

    def legacy_purchase(self):
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("INSERT INTO strain(id, name) VALUES (1, 'Lemon')")
            db.execute("INSERT INTO purchase(strain_id, amount_mg, price_cents, shop, purchased_on, thc_bp, cbd_bp) "
                       "VALUES (1, 3000, 2000, 'Shop', '2026-12-01', 800, 100)")

    def test_create_batch_for_legacy_purchase_only_once(self):
        self.legacy_purchase()
        self.post("/strains/1/ratings", **{"stars-strain-1": "4", "note-strain-1": "Alt"})
        for _ in range(2):
            self.post("/purchases/1/batch", new_batch="1")
        with closing(sqlite3.connect(self.database)) as db, db:
            self.assertEqual(db.execute("SELECT code,thc_bp,cbd_bp FROM strain_batch").fetchall(), [("001", 800, 100)])
            self.assertEqual(db.execute("SELECT batch_id FROM purchase").fetchone(), (1,))
            self.assertEqual(db.execute("SELECT strain_id,batch_id,stars FROM rating").fetchall(), [(1, None, 4)])

    def test_assignment_edit_rename_clear_csrf_and_invalid(self):
        self.legacy_purchase()
        self.assertEqual(self.post("/purchases/1/batch", batch_code="Retro").status_code, 302)
        with closing(sqlite3.connect(self.database)) as db, db:
            self.assertEqual(db.execute("SELECT thc_bp, cbd_bp FROM strain_batch").fetchone(), (None, None))
        self.assertEqual(self.post("/batches/1", batch_code="Renamed", thc_percent="10", cbd_percent="").status_code, 302)
        response = self.client.get("/").get_data(as_text=True)
        purchase = json.loads(response.split("|", 2)[2])[0]
        self.assertEqual((purchase["batch_code"], purchase["thc_bp"], purchase["cbd_bp"]), ("Renamed", 1000, 100))
        self.assertEqual(self.client.post("/batches/1", data={"batch_code": "", "thc_percent": "", "cbd_percent": ""}).status_code, 302)
        self.assertEqual(self.client.post("/purchases/1/batch", data={"batch_code": "Bad", "csrf_token": "wrong"}).status_code, 302)
        self.assertEqual(self.post("/batches/1", batch_code="", thc_percent="", cbd_percent="").status_code, 302)
        self.assertEqual(self.post("/purchases/1/batch", batch_code="").status_code, 302)
        with closing(sqlite3.connect(self.database)) as db, db:
            self.assertIsNone(db.execute("SELECT batch_id FROM purchase WHERE id=1").fetchone()[0])
            self.assertEqual(db.execute("SELECT code FROM strain_batch").fetchone()[0], "Renamed")


if __name__ == "__main__":
    unittest.main()
