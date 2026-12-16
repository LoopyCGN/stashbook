from contextlib import closing
from datetime import date, timedelta
from pathlib import Path
import sqlite3
import tempfile
import unittest

from app import create_app
from preferences import UNITS


class AdminTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.database = str(Path(folder.name) / "inventory.sqlite3")
        self.config = {"TESTING": True, "DATABASE": self.database}
        self.app = create_app(self.config)
        self.client = self.app.test_client()
        self.today = date.today()
        self.client.get("/admin")
        with self.client.session_transaction() as session:
            self.token = session["csrf_token"]
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("INSERT INTO strain(id, name) VALUES (1, 'Garden')")
            db.execute(
                "INSERT INTO purchase(id,strain_id,amount_mg,price_cents,shop,purchased_on) "
                "VALUES (1,1,10000,8000,'',?)", ((self.today - timedelta(days=12)).isoformat(),)
            )
            db.executemany("INSERT INTO deduction(purchase_id, amount_mg, reason, deducted_on) VALUES (1,?,?,?)", [
                (500, "consumption", (self.today - timedelta(days=7)).isoformat()),
                (700, "consumption", self.today.isoformat()),
                (1800, "loss", self.today.isoformat()),
            ])

    def update(self, **fields):
        form = dict(currency="EUR", weight_unit="g", language="de", coverage_days="30",
                    stats_period="30", revision="0", csrf_token=self.token)
        return self.client.post("/admin", data={**form, **fields})

    def first(self, sql):
        with closing(sqlite3.connect(self.database)) as db:
            return db.execute(sql).fetchone()

    def post(self, url, **fields):
        return self.client.post(url, data={"csrf_token": self.token, "settings_revision": "1", **fields},
                                headers={"Accept": "application/json"})

    def test_defaults_and_language_menu_stay_on_admin(self):
        page = self.client.get("/admin").get_data(as_text=True)
        for text in ("Einstellungen", "Gewichtseinheit", "Standardsprache", "Reichweite und Statistik"):
            self.assertIn(text, page)
        response = self.client.get("/admin?lang=es", follow_redirects=True)
        self.assertEqual(response.request.path, "/admin")
        self.assertIn("<h1>Ajustes</h1>", response.get_data(as_text=True))
        self.assertEqual(self.first("SELECT count(*) FROM preferences"), (0,))

    def test_invalid_or_unconfirmed_settings_never_partially_apply(self):
        self.update(csrf_token="invalid", weight_unit="mg")
        for fields in [dict(currency="USD", weight_unit="mg"), dict(currency="XYZ", confirm_currency="yes"),
                       dict(weight_unit="kg"), dict(language="fr"), dict(coverage_days="0"), dict(stats_period="frei")]:
            with self.subTest(fields=fields):
                self.assertEqual(self.update(**fields).status_code, 400)
        self.assertEqual(self.first("SELECT count(*) FROM preferences"), (0,))

    def test_persistent_units_currency_and_history_without_repricing(self):
        self.assertEqual(self.update(currency="USD", weight_unit="mg", language="en",
                                     coverage_days="7", stats_period="7", confirm_currency="yes").status_code, 303)
        other = create_app(self.config).test_client()
        overview = other.get("/").get_data(as_text=True)
        for text in ('lang="en"', "7000 mg", "100 mg/day", "≈ 70 days", "56.00 $", "0.00800 $/mg"):
            self.assertIn(text, overview)
        stats = other.get("/statistiken").get_data(as_text=True)
        self.assertIn('aria-current="true">7 days', stats)
        self.assertIn("70 <small>days</small>", stats)
        self.assertIn("0.00800 <small>$/mg</small>",
                      other.get("/statistiken?ansicht=finanzen&zeitraum=gesamt").get_data(as_text=True))
        self.assertEqual(self.first("SELECT amount_mg,price_cents FROM purchase"), (10000, 8000))
        self.assertEqual(self.first("SELECT SUM(amount_mg) FROM deduction"), (3000,))
        self.assertIn('<html lang="es">', self.client.get("/?lang=es", follow_redirects=True).get_data(as_text=True))

    def test_stale_forms_are_rejected_after_unit_change(self):
        self.update(weight_unit="mg")
        self.assertEqual(self.update(weight_unit="oz").status_code, 400)
        response = self.post("/deductions", purchase_id="1", grams="1", reason="loss", settings_revision="0")
        self.assertEqual(response.status_code, 400)
        self.assertIn("neu", response.get_json()["message"])
        self.assertEqual(self.first("SELECT count(*) FROM deduction"), (3,))
        self.assertEqual(self.first("SELECT weight_unit FROM preferences"), ("mg",))

    def test_quick_deduction_disabled_until_configured_and_reversible(self):
        self.assertNotIn("data-quick", self.client.get("/").get_data(as_text=True))
        self.assertEqual(self.post("/deductions", purchase_id="1", quick="1", settings_revision="0").status_code, 400)
        self.assertEqual(self.update(quick_amount="0,125", quick_unit="g", weight_unit="mg").status_code, 303)
        self.assertEqual(self.first("SELECT quick_mg FROM preferences"), (125,))
        page = create_app(self.config).test_client().get("/").get_data(as_text=True)
        self.assertIn("−125 mg", page)
        self.assertNotIn('id="quick-1"', page)
        result = self.post("/deductions", purchase_id="1", quick="1", reason="loss",
                           grams="999", deducted_on="2000-01-01")
        self.assertEqual(result.status_code, 200)
        self.assertEqual(self.first("SELECT purchase_id,amount_mg,reason,deducted_on FROM deduction WHERE id=4"),
                         (1, 125, "consumption", self.today.isoformat()))
        self.assertEqual(self.post("/deductions/4/delete", confirm="yes").status_code, 200)
        self.assertEqual(self.update(revision="1", quick_amount="").status_code, 303)
        self.assertEqual(self.first("SELECT quick_mg FROM preferences"), (None,))
        self.assertEqual(self.post("/deductions", purchase_id="1", quick="1", settings_revision="2").status_code, 400)
        self.assertEqual(self.first("SELECT COUNT(*) FROM deduction"), (3,))

    def test_quick_deduction_respects_selected_purchase_and_available_stock(self):
        self.update(quick_amount="2", quick_unit="g")
        self.post("/purchases", strain_choice="existing:1", grams="1", price="5", purchased_on=self.today.isoformat())
        page = self.client.get("/").get_data(as_text=True)
        self.assertIn('data-open="quick-1"', page)
        self.assertIn("Restmenge zu gering", page)
        for fields in ({"purchase_id": "2"}, {"purchase_id": "1", "csrf_token": "bad"},
                       {"purchase_id": "1", "settings_revision": "0"}, {}):
            self.assertEqual(self.post("/deductions", quick="1", **fields).status_code, 400)
        self.assertEqual(self.post("/deductions", purchase_id="1", quick="1").status_code, 200)
        self.assertEqual(self.first("SELECT COUNT(*), SUM(amount_mg) FROM deduction"), (4, 5000))
        self.assertEqual(self.first("SELECT COUNT(*) FROM deduction WHERE purchase_id=2"), (0,))

    def test_quick_undo_is_single_use_and_only_affects_the_requested_booking(self):
        self.update(quick_amount="0,125", quick_unit="g")
        token = self.post("/deductions", purchase_id=1, quick=1).get_json()["undo"]["token"]
        self.post("/deductions", purchase_id=1, quick=1)
        self.assertEqual(self.post("/deductions/undo", token=token, csrf_token="bad").status_code, 400)
        self.assertEqual(self.post("/deductions/undo", token=token).status_code, 200)
        self.assertEqual(self.first("SELECT group_concat(id) FROM (SELECT id FROM deduction ORDER BY id)"), ("1,2,3,5",))
        self.assertEqual(self.first("SELECT remaining_mg FROM purchase_balance"), (6875,))
        self.assertEqual(self.post("/deductions/undo", token=token).status_code, 400)

    def test_quick_undo_rejects_reused_ids_edits_and_expired_tokens(self):
        self.update(quick_amount="0,1", quick_unit="g")

        def quick():
            return self.post("/deductions", purchase_id=1, quick=1).get_json()["undo"]["token"]

        old = quick()
        self.post("/deductions/4/delete", confirm="yes")
        changed = quick()
        self.assertEqual(self.post("/deductions/undo", token=old).status_code, 400)
        self.assertEqual(self.post("/deductions/4/edit", grams="0,2", reason="consumption",
                                   deducted_on=self.today.isoformat()).status_code, 200)
        self.assertEqual(self.post("/deductions/undo", token=changed).status_code, 400)
        expired = quick()
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("UPDATE quick_undo SET expires_at=0")
        self.assertEqual(self.post("/deductions/undo", token=expired).status_code, 400)
        self.assertEqual(self.first("SELECT remaining_mg FROM purchase_balance"), (6700,))

    def test_stocktake_with_units_and_prior_quick_deduction(self):
        self.update(quick_amount="0,1", quick_unit="g", weight_unit="mg")
        token = self.post("/deductions", purchase_id=1, quick=1).get_json()["undo"]["token"]
        url = "/purchases/1/stocktake"
        self.assertEqual(self.post(url, previous_mg=6900, grams="6400").status_code, 200)
        self.assertEqual(self.post("/deductions/undo", token=token).status_code, 400)
        self.update(revision="1", weight_unit="oz")
        for weight in ("0.00001", "0.5"):
            self.assertEqual(self.post(url, previous_mg=6400, grams=weight, settings_revision="1").status_code, 400)
        self.assertEqual(self.post(url, previous_mg=6400, grams="0.00001", settings_revision="2").status_code, 400)
        self.assertEqual(self.post(url, previous_mg=6400, grams="0.5", settings_revision="2").status_code, 200)
        self.assertEqual(self.first("SELECT remaining_mg FROM purchase_balance"), (14175,))

    def test_multiple_presets_use_saved_values_and_validate_as_one_change(self):
        self.assertEqual(self.update(quick_amount=["0,125", "", "70"], quick_unit=["g", "oz", "mg"]).status_code, 303)
        self.assertEqual(self.first("SELECT quick_mg FROM preferences"), (125,))
        self.assertEqual(self.first("SELECT amount_mg FROM extra_quick"), (70,))
        for amounts in (["0.125", "125"], ["0.25", "-1"]):
            self.assertEqual(self.update(revision=1, quick_amount=amounts, quick_unit=["g", "mg"]).status_code, 400)
        self.assertEqual(self.post("/deductions", purchase_id=1, quick=1, preset=71).status_code, 400)
        result = self.post("/deductions", purchase_id=1, quick=1, preset=70, grams="5")
        self.assertEqual(result.status_code, 200)
        amount, clock = self.first("SELECT amount_mg, booked_at FROM deduction WHERE id=4")
        self.assertEqual(amount, 70)
        self.assertRegex(clock, r"^[0-2][0-9]:[0-5][0-9]$")
        self.assertEqual(self.post("/deductions/undo", token=result.get_json()["undo"]["token"]).status_code, 200)
        self.assertEqual(self.update(revision=1, weight_unit="mg").status_code, 303)
        page = create_app(self.config).test_client().get("/").get_data(as_text=True)
        for label in ("−125 mg", "−70 mg"):
            self.assertIn(label, page)
        self.assertEqual(self.update(revision=2, quick_amount="", quick_unit="mg").status_code, 303)
        self.assertEqual(self.first("SELECT COUNT(*) FROM extra_quick"), (0,))
        self.assertNotIn("data-quick", self.client.get("/").get_data(as_text=True))

    def test_stock_warnings_use_separate_inclusive_thresholds(self):
        def warnings():
            page = self.client.get("/").get_data(as_text=True)
            return 'class="low-stock"' in page, 'class="coverage-warning"' in page

        self.assertEqual(warnings(), (False, False))
        for value in ("0", "1.5", "-2", "10000"):
            self.assertEqual(self.update(warning_days=value).status_code, 400)
        self.assertEqual(self.update(warning_amount="0").status_code, 400)
        self.update(coverage_days="7", warning_amount="7", warning_days="69")
        self.assertEqual(warnings(), (True, False))
        self.update(revision=1, coverage_days="7", warning_amount="6999", warning_unit="mg", warning_days="70")
        self.assertEqual(warnings(), (False, True))
        self.post("/purchases/1/stocktake", previous_mg=7000, grams="6", settings_revision=2)
        self.assertEqual(warnings(), (True, True))
        self.update(revision=2, warning_amount="", warning_days="")
        self.assertEqual(warnings(), (False, False))

    def test_storage_is_optional_and_survives_disabled_edits(self):
        self.assertNotIn('name="storage"', self.client.get("/").get_data(as_text=True))
        self.update(inventory_settings=1, storage_enabled=1)
        self.assertEqual(self.post("/purchases/1/edit", storage="x" * 101).status_code, 400)
        self.assertEqual(self.post("/purchases/1/edit", storage=" Glas A ", shop="Nord").status_code, 200)
        self.post("/purchases", strain_choice="existing:1", grams="1", price="10",
                  purchased_on=self.today, storage="Glas B")
        page = self.client.get("/").get_data(as_text=True)
        self.assertIn('option value="Glas A"', page)
        self.assertIn("Lagerort Glas B", page)
        self.update(revision=1, inventory_settings=1)
        self.assertEqual(self.post("/purchases/1/edit", settings_revision=2, storage="X", shop="West").status_code, 200)
        self.assertEqual(self.first("SELECT shop, storage FROM purchase WHERE id=1"), ("West", "Glas A"))
        page = self.client.get("/").get_data(as_text=True)
        self.assertNotIn("Glas A", page)
        self.assertNotIn('name="storage"', page)
        self.update(revision=2, inventory_settings=1, storage_enabled=1)
        self.assertIn("Lagerort Glas A", self.client.get("/").get_data(as_text=True))

    def test_quick_preference_validates_units_and_preserves_existing_defaults(self):
        for value, unit in [("0", "g"), ("-1", "mg"), ("0,5", "mg"), ("1", "kg"),
                            ("0.00001", "oz"), ("abc", "g")]:
            self.assertEqual(self.update(quick_amount=value, quick_unit=unit).status_code, 400)
        self.assertEqual(self.first("SELECT COUNT(*) FROM preferences"), (0,))
        self.assertEqual(self.update(quick_amount="1", quick_unit="oz").status_code, 303)
        self.assertEqual(self.update(revision="1", weight_unit="mg").status_code, 303)
        self.assertEqual(self.first("SELECT quick_mg FROM preferences"), (28350,))

    def test_older_preferences_keep_values_after_upgrade(self):
        with closing(sqlite3.connect(self.database)) as db, db:
            for column in ("quick_mg", "warning_mg", "warning_days", "storage_enabled", "budget_cents"):
                db.execute(f"ALTER TABLE preferences DROP COLUMN {column}")
            db.execute("INSERT INTO preferences VALUES (1,'EUR','mg','es',7,'7',4)")
        for _ in range(2):
            create_app(self.config)
        self.assertEqual(self.first("SELECT * FROM preferences"), (1, "EUR", "mg", "es", 7, "7", 4, None, None, None, 0, None))

    def test_milligram_booking_and_exact_price(self):
        self.update(weight_unit="mg")
        purchase = self.post("/purchases", strain_choice="existing:1", grams="2500", price_per_gram="0,008",
                             purchased_on=self.today.isoformat())
        self.assertEqual(purchase.status_code, 200)
        self.assertEqual(self.first("SELECT amount_mg,price_cents FROM purchase WHERE id=2"), (2500, 2000))
        for amount in ("0.1", "2501", "0"):
            self.assertEqual(self.post("/deductions", purchase_id="2", grams=amount, reason="loss").status_code, 400)
        self.assertEqual(self.post("/deductions", purchase_id="2", grams="1", reason="loss").status_code, 200)
        self.assertEqual(self.first("SELECT amount_mg FROM deduction WHERE purchase_id=2"), (1,))

    def test_ounce_entries_and_edits_preserve_milligrams(self):
        self.update(weight_unit="oz")
        purchase = self.post("/purchases", strain_choice="existing:1", grams="1", price_per_gram="199.95",
                             purchased_on=self.today.isoformat())
        self.assertEqual(purchase.status_code, 200)
        self.assertEqual(self.first("SELECT amount_mg,price_cents FROM purchase WHERE id=2"), (28350, 19995))
        self.assertEqual(UNITS["oz"].amount(28350), "1")
        for amount in (1, 150, 1000, 28350, 100000):
            result = self.post("/purchases/2/edit", grams=UNITS["oz"].amount(amount))
            self.assertEqual(result.status_code, 200)
            self.assertEqual(self.first("SELECT amount_mg,price_cents FROM purchase WHERE id=2"), (amount, 19995))
        self.assertEqual(self.post("/deductions", purchase_id="2", grams="0.00001", reason="loss").status_code, 400)
