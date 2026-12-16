from datetime import date
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from flask import template_rendered

from app import create_app


class Today(date):
    @classmethod
    def today(cls):
        return cls(2024, 3, 5)


class ReportTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.database = str(Path(folder.name) / "reports.sqlite3")
        self.config = {"TESTING": True, "DATABASE": self.database}
        self.app = create_app(self.config)
        self.client = self.app.test_client()
        self.db = sqlite3.connect(self.database)
        self.addCleanup(self.db.close)
        self.db.executescript("""
            INSERT INTO strain(id, name) VALUES (1,'Garden'),(2,'Orange'),(3,'Old'),(4,'Future');
            INSERT INTO strain_batch(id, strain_id, code) VALUES (1,1,'A'),(2,1,'B'),(3,2,'C');
            INSERT INTO purchase(id,strain_id,amount_mg,price_cents,shop,purchased_on,batch_id) VALUES
                (1,3,2000,3100,'','2023-12-31',NULL),
                (2,1,1000,800,'Nord','2024-02-01',1),
                (3,1,2000,1800,'nord','2024-02-29',1),
                (4,1,2000,2100,'West','2024-03-01',1),
                (5,1,1000,1200,'Nord','2024-03-02',2),
                (6,2,1000,1001,'Nord','2024-03-05',3),
                (7,4,1000,9900,'West','2024-03-06',NULL);
            INSERT INTO deduction(purchase_id,amount_mg,reason,deducted_on) VALUES
                (1,100,'consumption','2024-02-29'),(2,300,'consumption','2024-02-29'),
                (2,700,'consumption','2024-03-01'),(3,100,'loss','2024-03-02'),
                (6,250,'consumption','2024-03-05'),(7,200,'consumption','2024-03-06');
            INSERT INTO stocktake(purchase_id,previous_mg,counted_mg,checked_on)
                VALUES (3,1900,1600,'2024-03-03');
            INSERT INTO rating(batch_id,stars,note,updated_on) VALUES
                (1,4.5,'','2024-02-01'),(2,2,'','2024-03-03'),(3,NULL,'Test','2024-03-04');
            INSERT INTO rating(strain_id,stars,updated_on) VALUES (1,4,'2024-02-02'),(2,3,'2024-03-05');
        """)
        with self.client.session_transaction() as session:
            session["csrf_token"] = "test"

    def stats(self, tab, **query):
        data = {}

        def capture(sender, template, context, **extra):
            data.update(context)

        with patch("app.date", Today), template_rendered.connected_to(capture, self.app):
            response = self.client.get("/statistiken", query_string=dict(ansicht=tab, **query))
        self.assertEqual(response.status_code, 200)
        data["html"] = response.text
        return data

    def settings(self, revision, **kwargs):
        return self.client.post("/admin", data=dict(
            csrf_token="test", revision=revision, currency="EUR", language="de",
            weight_unit="g", coverage_days=30, stats_period="30", **kwargs,
        ))

    def test_calendar_comparison_leap_day_and_partial_month(self):
        result = self.stats("rueckblick", zeitraum="7")
        r = result["review"]
        self.assertEqual((r["first"], r["second"]), (date(2024, 2, 1), date(2024, 3, 1)))
        self.assertEqual((r["a"].spending, r["a"].consumption_mg, len(r["a"].days)), (2600, 400, 1))
        self.assertEqual((r["b"].spending, r["b"].consumption_mg, len(r["b"].days)), (4301, 950, 2))
        self.assertIn("Monatsvergleich", result["html"])
        self.assertIn("17,01", result["html"])
        # The existing rolling comparison is independent of the calendar controls.
        previous = self.stats("uebersicht", zeitraum="frei", von="2024-03-01", bis="2024-03-05")
        self.assertEqual(previous["comparison"], {"previous": 400, "delta": 550})

    def test_annual_review_and_independent_months(self):
        r = self.stats("rueckblick", monat_a="2023-12", monat_b="2024-01", jahr=2024)["review"]
        self.assertEqual((r["a"].spending, r["b"].spending), (3100, 0))
        self.assertEqual((r["annual"].spending, r["annual"].consumption_mg), (6901, 1350))
        self.assertEqual(r["annual"].strains, {"Garden", "Orange", "Old"})
        self.assertEqual(len(r["months"]), 3)
        prior = self.stats("rueckblick", jahr=2023)["review"]
        self.assertEqual(prior["annual"].strains, {"Old"})
        self.assertEqual(len(prior["months"]), 12)
        for year in ("bad", "9999", "-1"):
            r = self.stats("rueckblick", jahr=year, monat_b="2024-13", monat_a="9999-12")["review"]
            self.assertEqual((r["year"], r["first"].month, r["second"].month), (2024, 2, 3))

    def test_budget_is_optional_persistent_and_independent_of_period(self):
        self.assertIsNone(self.stats("finanzen")["budget"])
        self.assertEqual(self.settings(0, budget="40,01").status_code, 303)
        create_app(self.config)
        result = self.stats("finanzen", zeitraum="frei", von="2024-02-01", bis="2024-02-29")
        self.assertEqual(result["budget"], dict(limit=4001, spent=4301, remaining=-300))
        self.assertIn("über Budget", result["html"])
        self.assertEqual(result["daily_spending"], 90)
        self.assertEqual(self.settings(1).status_code, 303)
        self.assertEqual(self.stats("uebersicht")["budget"]["limit"], 4001)
        with self.db:
            self.db.execute("UPDATE purchase SET price_cents=0 WHERE id=5")
        self.assertEqual(self.stats("finanzen")["budget"]["remaining"], 900)
        self.assertEqual(self.settings(2, budget="").status_code, 303)
        self.assertIsNone(self.stats("finanzen")["budget"])

    def test_bad_budget_and_stale_settings_are_atomic(self):
        for value in ("0", "1.235", "-1", "nan", "1234567890", "1e2"):
            self.assertEqual(self.settings(0, budget=value, warning_days=5).status_code, 400)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM preferences").fetchone()[0], 0)
        self.assertEqual(self.settings(0, budget="43.01").status_code, 303)
        self.assertEqual(self.settings(0, budget="1").status_code, 400)
        self.assertEqual(self.stats("finanzen")["budget"]["remaining"], 0)

    def test_free_days_ignore_loss_corrections_and_pre_tracking_dates(self):
        result = self.stats("konsum", zeitraum="frei", von="2024-02-29", bis="2024-03-05", einheit="monat")
        self.assertEqual((result["free_days"], result["tracked_days"], result["free_share"]), (3, 6, 500))
        self.assertEqual([(d["free_days"], d["tracked_days"]) for d in result["chart"]], [(0, 1), (3, 5)])
        self.assertIn("50,0 %", result["html"])
        early = self.stats("konsum", zeitraum="frei", von="2023-12-01", bis="2024-01-02", einheit="woche")
        self.assertEqual((early["free_days"], early["tracked_days"], early["free_share"]), (3, 3, 1000))
        self.assertEqual(sum(r["free_days"] for r in early["chart"]), 3)
        before = self.stats("konsum", zeitraum="frei", von="2023-10-01", bis="2023-10-31")
        self.assertIsNone(before["free_share"])
        self.assertNotIn('class="free-history"', before["html"])

    def test_shop_scores_count_shared_batch_once_per_shop(self):
        data = self.stats("finanzen", zeitraum="gesamt")
        shops = {s["name"]: s for s in data["origins"]}
        self.assertEqual(len(shops), 3)
        self.assertEqual(shops["Nord"]["spent"], 4801)
        self.assertEqual(shops["Nord"]["strain_average"], 35)
        self.assertEqual(shops["Nord"]["batch_average"], 33)
        self.assertEqual(shops["West"]["batch_average"], 45)
        self.assertIsNone(shops[""]["batch_average"])
        self.assertEqual(sum(s["spent"] for s in shops.values()), data["spending_cents"])
        self.assertIn("Ohne Kaufort", data["html"])

    def test_unit_prices_and_stock_age_keep_repeat_purchases_separate(self):
        data = self.stats("sorten", zeitraum="7")
        series = data["prices"][0]
        self.assertEqual([p["price"] for p in series["points"]], [900, 1050, 1200])
        self.assertEqual(series["delta"], 300)
        self.assertIsNone(data["prices"][1]["delta"])
        self.assertEqual([lot["id"] for lot in data["stock_age"]], [1, 3, 4, 5, 6])
        self.assertEqual([(lot["age"], lot["remaining_mg"]) for lot in data["stock_age"] if lot["code"] == "A"],
                         [(5, 1600), (4, 2000)])
        self.assertIn("Ohne Charge", data["html"])
        with self.db:
            self.db.execute("INSERT INTO preferences(id,currency,weight_unit,language,coverage_days,stats_period,revision) "
                            "VALUES (1,'USD','mg','en',30,'7',1)")
        english = self.stats("sorten")["html"]
        self.assertIn("0.00900", english)
        self.assertIn("$/mg", english)
        self.assertIn("Stock age", english)

    def test_empty_database_all_tabs(self):
        with self.db:
            self.db.executescript("DELETE FROM stocktake; DELETE FROM deduction; DELETE FROM purchase;")
        self.assertIsNone(self.stats("konsum")["free_share"])
        self.assertEqual(self.stats("finanzen")["daily_spending"], 0)
        self.assertEqual(self.stats("sorten")["stock_age"], [])
        self.assertEqual(self.stats("rueckblick")["review"]["annual"].strains, set())
