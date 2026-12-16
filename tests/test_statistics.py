from contextlib import closing
import json
import sqlite3
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from jinja2 import DictLoader

from app import create_app


class StatisticsTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.database = str(Path(self.tempdir.name) / "stashbook.sqlite3")
        self.app = create_app({
            "TESTING": True,
            "SECRET_KEY": "test-secret",
            "DATABASE": self.database,
        })
        self.app.jinja_loader = DictLoader({
            "statistics.html": (
                "{{ period }}|{{ consumption_mg }}|{{ loss_mg }}|{{ spending_cents }}|"
                "{{ chart|tojson }}|{{ events|tojson }}|{{ strain_consumption|tojson }}"
            ),
        })
        self.client = self.app.test_client()

    def tearDown(self):
        self.tempdir.cleanup()

    def seed(self, purchases, deductions=()):
        """Seed event rows directly, keeping these tests independent of the UI."""
        with closing(sqlite3.connect(self.database)) as db, db:
            for name in {purchase[0] for purchase in purchases}:
                db.execute("INSERT OR IGNORE INTO strain(name) VALUES (?)", (name,))
            ids = {
                row[1]: row[0]
                for row in db.execute("SELECT id, name FROM strain")
            }
            for name, amount, price, shop, purchased_on in purchases:
                db.execute(
                    "INSERT INTO purchase(strain_id, amount_mg, price_cents, shop, purchased_on) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (ids[name], amount, price, shop, purchased_on),
                )
            for purchase_id, amount, reason, deducted_on in deductions:
                db.execute(
                    "INSERT INTO deduction(purchase_id, amount_mg, reason, deducted_on) "
                    "VALUES (?, ?, ?, ?)",
                    (purchase_id, amount, reason, deducted_on),
                )

    def payload(self, period=None):
        query = {} if period is None else {"zeitraum": period}
        response = self.client.get("/statistiken", query_string=query)
        self.assertEqual(response.status_code, 200)
        parts = response.get_data(as_text=True).split("|", 6)
        return {
            "period": parts[0],
            "consumption_mg": int(parts[1]),
            "loss_mg": int(parts[2]),
            "spending_cents": int(parts[3]),
            "chart": json.loads(parts[4]),
            "events": json.loads(parts[5]),
            "strain_consumption": json.loads(parts[6]),
        }

    def test_default_invalid_and_inclusive_window_use_actual_event_dates(self):
        today = date.today()
        start = today - timedelta(days=29)
        seven_start = today - timedelta(days=6)
        purchases = [
            ("Lemon", 1000, 120, "Shop", today.isoformat()),
            ("Blue", 2000, 200, "", start.isoformat()),
            # The purchase is outside the window, but its deduction is inside it.
            ("Old", 3000, 999, "Old shop", (today - timedelta(days=40)).isoformat()),
            ("Future", 4000, 888, "Future shop", (today + timedelta(days=1)).isoformat()),
        ]
        self.seed(purchases, [
            (1, 100, "consumption", today.isoformat()),
            (2, 200, "loss", start.isoformat()),
            (3, 300, "consumption", start.isoformat()),
            (4, 400, "consumption", (today + timedelta(days=1)).isoformat()),
        ])

        result = self.payload()
        self.assertEqual(result["period"], "30")
        self.assertEqual((result["consumption_mg"], result["loss_mg"], result["spending_cents"]), (400, 200, 320))
        self.assertEqual(result["events"][0]["date"], today.isoformat())
        self.assertIn(start.isoformat(), [event["date"] for event in result["events"]])
        self.assertTrue(all(event["date"] <= today.isoformat() for event in result["events"]))
        self.assertEqual(set(result["events"][0]), {
            "date", "kind", "strain_name", "amount_mg", "price_cents", "shop",
        })
        self.assertEqual(self.payload("invalid")["period"], "30")

        weekly = self.payload("7")
        self.assertEqual((weekly["consumption_mg"], weekly["loss_mg"], weekly["spending_cents"]), (100, 0, 120))
        self.assertEqual(len(weekly["chart"]), 7)
        self.assertEqual(weekly["chart"][0]["label"], seven_start.strftime("%d.%m."))
        self.assertEqual(weekly["chart"][0]["amount_mg"], 0)
        self.assertEqual(weekly["chart"][-1]["amount_mg"], 100)
        self.assertTrue(all(0 <= item["height"] <= 100 for item in weekly["chart"]))

    def test_consumption_by_strain_combines_purchases_and_follows_period(self):
        today = date.today()
        now, prior = today.isoformat(), (today - timedelta(days=12)).isoformat()
        self.seed([
            (name, 5000, 1000, "", prior)
            for name in ("Blue", "Blue", "Lemon", "Amber", "Only loss")
        ], [
            (1, 200, "consumption", now), (2, 600, "consumption", now),
            (3, 500, "consumption", now), (3, 500, "consumption", prior),
            (4, 500, "consumption", now), (5, 3000, "loss", now),
        ])
        self.assertEqual(self.payload("7")["strain_consumption"], [
            {"name": "Blue", "amount_mg": 800},
            {"name": "Amber", "amount_mg": 500},
            {"name": "Lemon", "amount_mg": 500},
        ])
        self.assertEqual(self.payload("30")["strain_consumption"][0], {"name": "Lemon", "amount_mg": 1000})

    def test_same_day_order_is_deterministic_and_reason_fields_are_separate(self):
        today = date.today().isoformat()
        self.seed(
            [("Lemon", 3000, 450, "Shop", today)],
            [(1, 100, "loss", today), (1, 200, "consumption", today)],
        )
        events = self.payload("gesamt")["events"]
        self.assertEqual([event["kind"] for event in events], ["purchase", "consumption", "loss"])
        self.assertEqual(events[1]["price_cents"], None)
        self.assertEqual(events[1]["shop"], "")
        self.assertEqual((self.payload("gesamt")["consumption_mg"], self.payload("gesamt")["loss_mg"]), (200, 100))

    def test_total_groups_consumption_by_month_and_keeps_empty_months(self):
        today = date.today()
        first = today.replace(day=1)
        middle = first - timedelta(days=1)
        prior = (middle.replace(day=1) - timedelta(days=1)).replace(day=15)
        self.seed(
            [("Lemon", 3000, 450, "Shop", today.isoformat())],
            [(1, 100, "consumption", today.isoformat()), (1, 250, "consumption", prior.isoformat())],
        )
        chart = self.payload("gesamt")["chart"]
        self.assertEqual([(item["label"], item["amount_mg"], item["height"]) for item in chart], [
            (prior.strftime("%m.%Y"), 250, 100.0),
            (middle.strftime("%m.%Y"), 0, 0.0),
            (first.strftime("%m.%Y"), 100, 40.0),
        ])

    def test_short_history_and_finance_use_booked_days_and_original_purchase_price(self):
        today = date.today()
        purchase_day = (today - timedelta(days=2)).isoformat()
        self.seed(
            [("Lemon", 5000, 1500, "", purchase_day)],
            [(1, 200, "consumption", today.isoformat()), (1, 100, "loss", today.isoformat())],
        )
        self.app.jinja_loader = DictLoader({"statistics.html": (
            "{{ tracked_days }}|{{ average_mg }}|{{ coverage.coverage }}|{{ spending_cents }}|"
            "{{ consumption_cost }}|{{ loss_cost }}|{{ stock_value }}"
        )})
        self.assertEqual(self.client.get("/statistiken").get_data(as_text=True), "3|67|70|1500|60|30|1410")
        query = {"zeitraum": "frei", "von": today.isoformat(), "bis": today.isoformat(), "ansicht": "finanzen"}
        self.assertEqual(self.client.get("/statistiken", query_string=query).get_data(as_text=True), "1|200|70|0|60|30|1410")

    def test_zero_data_has_zero_chart_and_backdated_post_deduction_is_counted(self):
        empty = self.payload("7")
        self.assertEqual(empty["strain_consumption"], [])
        self.assertEqual((empty["consumption_mg"], empty["loss_mg"], empty["spending_cents"]), (0, 0, 0))
        self.assertEqual(len(empty["chart"]), 7)
        self.assertTrue(all(item["amount_mg"] == 0 and item["height"] == 0 for item in empty["chart"]))

        today = date.today()
        self.seed([("Lemon", 2000, 100, "Shop", today.isoformat())])
        with self.client.session_transaction() as session:
            session["csrf_token"] = "test-token"
        backdated = (today - timedelta(days=2)).isoformat()
        response = self.client.post("/purchases/1/deductions", data={
            "grams": "0.5", "reason": "consumption", "deducted_on": backdated,
            "csrf_token": "test-token",
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.payload("7")["consumption_mg"], 500)
        self.assertEqual(self.payload("7")["events"][-1]["date"], backdated)


if __name__ == "__main__":
    unittest.main()
