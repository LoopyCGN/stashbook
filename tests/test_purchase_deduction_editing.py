from contextlib import closing
import sqlite3
import tempfile
import unittest
from pathlib import Path

from jinja2 import DictLoader

from app import create_app


class PurchaseDeductionEditingTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.database = str(Path(self.tempdir.name) / "stashbook.sqlite3")
        self.app = create_app({"TESTING": True, "SECRET_KEY": "editing", "DATABASE": self.database})
        self.app.jinja_loader = DictLoader({
            "index.html": "{{ csrf_token }}|{{ total_mg }}|{{ purchases|tojson }}|{{ deductions|tojson }}",
            "statistics.html": "{{ consumption_mg }}|{{ loss_mg }}|{{ spending_cents }}",
        })
        self.client = self.app.test_client()

    def tearDown(self):
        self.tempdir.cleanup()

    def token(self):
        return self.client.get("/").get_data(as_text=True).split("|", 1)[0]

    def post(self, path, **data):
        return self.client.post(path, data={"csrf_token": self.token(), **data})

    def purchase(self, **data):
        values = {
            "strain_choice": "manual", "manual_name": "Lemon", "grams": "2",
            "price_per_gram": "3,335", "shop": "Shop", "purchased_on": "2026-12-01",
        }
        values.update(data)
        return self.post("/purchases", **values)

    def deduction(self, purchase_id=1, **data):
        return self.post(f"/purchases/{purchase_id}/deductions", **{
            "grams": "0,5", "reason": "consumption", "deducted_on": "2026-12-02", **data,
        })

    def test_price_per_gram_decimal_and_half_up_rounding(self):
        # 1g at €0.005/g is exactly half a cent; half-up stores one cent.
        self.purchase(grams="1", price_per_gram="0,005")
        with closing(sqlite3.connect(self.database)) as db, db:
            self.assertEqual(db.execute("SELECT amount_mg, price_cents FROM purchase").fetchone(), (1000, 1))
        self.purchase(manual_name="Normal", grams="1,5", price_per_gram="2,50")
        with closing(sqlite3.connect(self.database)) as db, db:
            self.assertEqual(db.execute("SELECT amount_mg, price_cents FROM purchase WHERE id=2").fetchone(), (1500, 375))
        response = self.purchase(manual_name="Blank", price_per_gram="")
        self.assertEqual(response.status_code, 400)
        with closing(sqlite3.connect(self.database)) as db, db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM purchase").fetchone(), (2,))

    def test_purchase_edit_keeps_identity_strain_batch_and_deductions(self):
        self.purchase(batch_code="Shared")
        self.deduction(grams="0,75")
        self.purchase(manual_name="Lemon", batch_code="Shared", grams="1")
        response = self.post("/purchases/1/edit", grams="1,5", price_per_gram="4,00",
                             shop="New shop", purchased_on="2026-12-03")
        self.assertEqual(response.status_code, 302)
        with closing(sqlite3.connect(self.database)) as db, db:
            self.assertEqual(db.execute(
                "SELECT strain_id, amount_mg, price_cents, shop, purchased_on, batch_id FROM purchase WHERE id=1"
            ).fetchone(), (1, 1500, 600, "New shop", "2026-12-03", 1))
            self.assertEqual(db.execute("SELECT amount_mg FROM deduction WHERE purchase_id=1").fetchone(), (750,))
            self.assertEqual(db.execute("SELECT COUNT(*) FROM strain_batch").fetchone(), (1,))
        self.assertIn('|1750|', self.client.get("/").get_data(as_text=True))

    def test_purchase_edit_rejects_quantity_below_deductions_and_csrf(self):
        self.purchase()
        self.deduction(grams="1")
        self.client.post("/purchases/1/edit", data={"grams": "0,5", "price": "1"})
        self.post("/purchases/1/edit", grams="0,5", price="1")
        with closing(sqlite3.connect(self.database)) as db, db:
            self.assertEqual(db.execute("SELECT amount_mg FROM purchase").fetchone(), (2000,))

    def test_blank_edit_price_keeps_historic_total_and_exact_quantity(self):
        self.post("/purchases", strain_choice="manual", manual_name="Lemon", grams="1,234",
                  price="12,34", shop="Shop", purchased_on="2026-12-01")
        self.post("/purchases/1/edit", grams="1,235", price_per_gram="",
                  shop="New shop", purchased_on="2026-12-03")
        with closing(sqlite3.connect(self.database)) as db, db:
            self.assertEqual(db.execute(
                "SELECT amount_mg, price_cents, shop, purchased_on FROM purchase WHERE id=1"
            ).fetchone(), (1235, 1234, "New shop", "2026-12-03"))

    def test_confirmed_purchase_delete_removes_deductions_preserves_shared_batch(self):
        self.purchase(batch_code="Shared")
        self.deduction(grams="0,5")
        self.purchase(batch_code="Shared")
        self.deduction(2, grams="0,25")
        self.post("/purchases/1/delete")  # No explicit confirmation.
        with closing(sqlite3.connect(self.database)) as db, db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM purchase").fetchone(), (2,))
            self.assertEqual(db.execute("SELECT COUNT(*) FROM deduction").fetchone(), (2,))
        self.post("/purchases/1/delete", confirm="yes")
        with closing(sqlite3.connect(self.database)) as db, db:
            self.assertEqual(db.execute("SELECT id FROM purchase").fetchall(), [(2,)])
            self.assertEqual(db.execute("SELECT purchase_id FROM deduction").fetchall(), [(2,)])
            self.assertEqual(db.execute("SELECT COUNT(*) FROM strain_batch").fetchone(), (1,))
        self.assertIn('|1750|', self.client.get("/").get_data(as_text=True))

    def test_deduction_edit_validates_remaining_and_delete_restores_stock(self):
        self.purchase()
        self.deduction(grams="0,5")
        self.deduction(grams="0,5", reason="loss")
        self.post("/deductions/1/edit", grams="1,25", reason="consumption", deducted_on="2026-12-04")
        with closing(sqlite3.connect(self.database)) as db, db:
            self.assertEqual(db.execute("SELECT amount_mg FROM deduction WHERE id=1").fetchone(), (1250,))
        self.post("/deductions/1/edit", grams="1,501", reason="consumption", deducted_on="2026-12-04")
        with closing(sqlite3.connect(self.database)) as db, db:
            self.assertEqual(db.execute("SELECT amount_mg FROM deduction WHERE id=1").fetchone(), (1250,))
        self.client.post("/deductions/2/delete", data={})
        self.client.post("/deductions/2/delete", data={"csrf_token": self.token()})
        with closing(sqlite3.connect(self.database)) as db, db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM deduction").fetchone(), (2,))
        self.post("/deductions/2/delete", confirm="yes")
        with closing(sqlite3.connect(self.database)) as db, db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM deduction").fetchone(), (1,))
        self.assertIn('|750|', self.client.get("/").get_data(as_text=True))
        stats = self.client.get("/statistiken?zeitraum=gesamt").get_data(as_text=True)
        self.assertTrue(stats.startswith("1250|0|"))

    def test_invalid_deduction_amount_and_csrf_do_not_change_records(self):
        self.purchase()
        self.deduction()
        self.client.post("/deductions/1/delete", data={"csrf_token": "wrong", "confirm": "yes"})
        self.post("/deductions/1/edit", grams="0", reason="loss", deducted_on="2026-12-05")
        with closing(sqlite3.connect(self.database)) as db, db:
            self.assertEqual(db.execute("SELECT amount_mg, reason FROM deduction").fetchone(), (500, "consumption"))


if __name__ == "__main__":
    unittest.main()
