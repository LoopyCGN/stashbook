from contextlib import closing
import json
import sqlite3
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from jinja2 import DictLoader

from app import create_app


class TrackingTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.database = str(Path(self.tempdir.name) / "stashbook.sqlite3")
        self.app = create_app({"TESTING": True, "SECRET_KEY": "tracking", "DATABASE": self.database})
        self.app.jinja_loader = DictLoader({
            "index.html": (
                "{{ csrf_token }}|{{ strains|length }}|{{ purchases|length }}|"
                "{{ purchase_form|tojson }}|{{ strain_types|tojson }}"
            ),
            "statistics.html": (
                "{{ consumption_days }}|{{ type_consumption|tojson }}|{{ events|tojson }}"
            ),
        })
        self.client = self.app.test_client()

    def tearDown(self):
        self.tempdir.cleanup()

    def token(self):
        return self.client.get("/").get_data(as_text=True).split("|", 1)[0]

    def post_purchase(self, **values):
        data = {
            "strain_choice": "manual", "manual_name": "Lemon", "grams": "3",
            "price": "20", "shop": "Shop", "purchased_on": "2026-12-01",
            "csrf_token": self.token(),
        }
        data.update(values)
        return self.client.post("/purchases", data=data)

    def test_old_schema_migrates_idempotently_and_preserves_records(self):
        old_database = str(Path(self.tempdir.name) / "old.sqlite3")
        with closing(sqlite3.connect(old_database)) as db, db:
            db.executescript("""
                CREATE TABLE strain (id INTEGER PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE UNIQUE, provider_id TEXT UNIQUE);
                CREATE TABLE purchase (id INTEGER PRIMARY KEY, strain_id INTEGER NOT NULL, amount_mg INTEGER NOT NULL,
                    price_cents INTEGER NOT NULL, shop TEXT NOT NULL, purchased_on TEXT NOT NULL);
                CREATE TABLE deduction (id INTEGER PRIMARY KEY, purchase_id INTEGER NOT NULL, amount_mg INTEGER NOT NULL,
                    reason TEXT NOT NULL, deducted_on TEXT NOT NULL);
                INSERT INTO strain(id, name) VALUES (1, 'Old');
                INSERT INTO purchase(id, strain_id, amount_mg, price_cents, shop, purchased_on)
                    VALUES (1, 1, 5000, 1234, 'Shop', '2026-01-02');
                INSERT INTO deduction(id, purchase_id, amount_mg, reason, deducted_on)
                    VALUES (1, 1, 500, 'consumption', '2026-01-03');
            """)
        app2 = create_app({"TESTING": True, "SECRET_KEY": "tracking", "DATABASE": old_database})
        with closing(sqlite3.connect(old_database)) as db, db:
            self.assertEqual(db.execute("SELECT amount_mg, price_cents FROM purchase").fetchone(), (5000, 1234))
            self.assertEqual(db.execute("SELECT amount_mg FROM deduction").fetchone(), (500,))
            self.assertEqual(db.execute("SELECT strain_type FROM strain").fetchone(), ("unknown",))
            self.assertEqual(db.execute("SELECT thc_bp, cbd_bp FROM purchase").fetchone(), (None, None))
        # A restart must remain a no-op migration and keep the old totals.
        create_app({"TESTING": True, "SECRET_KEY": "tracking", "DATABASE": old_database})
        with app2.app_context():
            pass
        with closing(sqlite3.connect(old_database)) as db, db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM purchase").fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT SUM(amount_mg) FROM deduction").fetchone()[0], 500)

    def test_set_type_requires_csrf_and_allowed_value(self):
        self.post_purchase(strain_type="unknown")
        self.assertEqual(self.client.post("/strains/1/type", data={"strain_type": "sativa"}).status_code, 302)
        with closing(sqlite3.connect(self.database)) as db, db:
            self.assertEqual(db.execute("SELECT strain_type FROM strain").fetchone()[0], "unknown")
        response = self.client.post("/strains/1/type", data={"strain_type": "sativa", "csrf_token": self.token()})
        self.assertEqual(response.status_code, 302)
        with closing(sqlite3.connect(self.database)) as db, db:
            self.assertEqual(db.execute("SELECT strain_type FROM strain").fetchone()[0], "sativa")
        response = self.client.post("/strains/1/type", data={"strain_type": "bad", "csrf_token": self.token()})
        self.assertEqual(response.status_code, 302)
        with closing(sqlite3.connect(self.database)) as db, db:
            self.assertEqual(db.execute("SELECT strain_type FROM strain").fetchone()[0], "sativa")

    def test_purchase_round_trip_percentages_zero_and_blank_and_type(self):
        response = self.post_purchase(strain_type="indica", thc_percent="0", cbd_percent="2,50")
        self.assertEqual(response.status_code, 302)
        response = self.post_purchase(manual_name="Second", strain_type="", thc_percent="", cbd_percent="")
        self.assertEqual(response.status_code, 302)
        with closing(sqlite3.connect(self.database)) as db, db:
            self.assertEqual(db.execute("SELECT strain_type FROM strain WHERE name='Lemon'").fetchone()[0], "indica")
            self.assertEqual(db.execute(
                "SELECT b.thc_bp, b.cbd_bp FROM purchase p JOIN strain_batch b ON b.id=p.batch_id ORDER BY p.id"
            ).fetchall(), [(0, 250), (None, None)])
        response = self.post_purchase(manual_name="No write", strain_type="hybrid", thc_percent="100,001")
        self.assertEqual(response.status_code, 400)
        with closing(sqlite3.connect(self.database)) as db, db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM purchase").fetchone()[0], 2)
            self.assertIsNone(db.execute("SELECT strain_type FROM strain WHERE name='No write'").fetchone())

    def test_filters_price_rounding_and_percentage(self):
        with self.app.app_context():
            template = self.app.jinja_env.from_string("{{ 2000|price_per_gram(3000) }}|{{ 0|percentage }}|{{ 250|percentage }}|{{ none|percentage }}")
            self.assertEqual(template.render(), "6,67|0|2,5|")

    def test_statistics_distinct_days_and_type_grouping_only_consumption(self):
        self.post_purchase(manual_name="Indica", strain_type="indica", grams="5")
        self.post_purchase(manual_name="Hybrid", strain_type="hybrid", grams="5")
        today = date.today()
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("INSERT INTO deduction(purchase_id, amount_mg, reason, deducted_on) VALUES (1, 100, 'consumption', ?)", (today.isoformat(),))
            db.execute("INSERT INTO deduction(purchase_id, amount_mg, reason, deducted_on) VALUES (1, 200, 'consumption', ?)", ((today - timedelta(days=1)).isoformat(),))
            db.execute("INSERT INTO deduction(purchase_id, amount_mg, reason, deducted_on) VALUES (2, 300, 'loss', ?)", (today.isoformat(),))
            db.commit()
        response = self.client.get("/statistiken?zeitraum=gesamt")
        self.assertEqual(response.status_code, 200)
        days, type_consumption, events = response.get_data(as_text=True).split("|", 2)
        self.assertEqual(int(days), 2)
        self.assertEqual(json.loads(type_consumption), [{"label": "Indica", "amount_mg": 300}])
        self.assertEqual(
            sorted(event["kind"] for event in json.loads(events)),
            sorted(["purchase", "purchase", "consumption", "consumption", "loss"]),
        )


if __name__ == "__main__":
    unittest.main()
