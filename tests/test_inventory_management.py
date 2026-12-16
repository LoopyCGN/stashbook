from contextlib import closing
from datetime import date, timedelta
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from jinja2 import DictLoader

from app import create_app


class InventoryManagementTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.database = str(Path(self.tempdir.name) / "stashbook.sqlite3")
        self.app = create_app({"TESTING": True, "SECRET_KEY": "inventory", "DATABASE": self.database})
        self.app.jinja_loader = DictLoader({
            "index.html": "{{ strains|tojson }}|{{ csrf_token }}",
            "statistics.html": "",
        })
        self.client = self.app.test_client()

    def tearDown(self):
        self.tempdir.cleanup()

    def token(self):
        return self.client.get("/").get_data(as_text=True).rsplit("|", 1)[1]

    def inventory(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        return json.loads(response.get_data(as_text=True).rsplit("|", 1)[0])

    def test_coverage_uses_30_calendar_days_and_only_consumption(self):
        client = create_app({"TESTING": True, "DATABASE": self.database}).test_client()

        def overview():
            return client.get("/").get_data(as_text=True).split('class="inventory-metrics"', 1)[1].split("</div>", 1)[0]

        today = date.today()
        self.assertIn("<strong>0 Tage</strong>", overview())
        self.assertIn("Noch keine Buchung bis heute", overview())
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("INSERT INTO strain(id, name) VALUES (1, 'Test')")
            db.execute(
                "INSERT INTO purchase(id, strain_id, amount_mg, price_cents, shop, purchased_on) "
                "VALUES (1, 1, 12500, 0, '', ?)", ((today - timedelta(days=40)).isoformat(),)
            )
            insert = "INSERT INTO deduction(purchase_id, amount_mg, reason, deducted_on) VALUES (1, ?, ?, ?)"
            db.executemany(insert, [
                (3000, "loss", today.isoformat()),
                (2000, "consumption", (today - timedelta(days=30)).isoformat()),
                (1500, "consumption", (today + timedelta(days=1)).isoformat()),
            ])
            db.commit()
            self.assertIn("Kein Verbrauch im Zeitraum gebucht", overview())
            self.assertIn("0 g/Tag", overview())
            db.executemany(insert, [
                (2000, "consumption", (today - timedelta(days=29)).isoformat()),
                (1000, "consumption", today.isoformat()),
            ])
            db.commit()
            self.assertIn("<strong>ca. 30 Tage</strong>", overview())
            self.assertIn("<strong>0,1 g/Tag</strong>", overview())
            self.assertIn("30 Kalendertage", overview())
            db.execute(insert, (2950, "loss", today.isoformat()))
            db.commit()
            self.assertIn("<strong>&lt; 1 Tag</strong>", overview())

    def test_short_history_starts_with_first_booking_and_includes_today(self):
        today = date.today()
        client = create_app({"TESTING": True, "DATABASE": self.database}).test_client()
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("INSERT INTO strain(id, name) VALUES (1, 'Test')")
            db.execute(
                "INSERT INTO purchase(id, strain_id, amount_mg, price_cents, shop, purchased_on) "
                "VALUES (1, 1, 5000, 0, '', ?)", (today.isoformat(),)
            )
            db.execute(
                "INSERT INTO deduction(purchase_id, amount_mg, reason, deducted_on) VALUES (1, 1000, 'consumption', ?)",
                (today.isoformat(),)
            )
            db.commit()
            page = client.get("/").get_data(as_text=True)
            self.assertIn("<strong>ca. 4 Tage</strong>", page)
            self.assertIn("<strong>1 g/Tag</strong>", page)
            self.assertIn("<small>1 Kalendertag</small>", page)

            db.execute("UPDATE purchase SET purchased_on = ?", ((today - timedelta(days=2)).isoformat(),))
            db.commit()
            page = client.get("/").get_data(as_text=True)
            self.assertIn("<strong>ca. 12 Tage</strong>", page)
            self.assertIn("<strong>0,333 g/Tag</strong>", page)
            self.assertIn("<small>3 Kalendertage</small>", page)

    def test_inventory_view_model_uses_only_active_lots_and_effective_batch_values(self):
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("INSERT INTO strain(id, name, strain_type) VALUES (1, 'Lemon', 'hybrid')")
            db.execute(
                "INSERT INTO strain_batch(id, strain_id, code, thc_bp, cbd_bp) VALUES (1, 1, 'A-7', 2100, NULL)"
            )
            db.executemany(
                "INSERT INTO purchase(id, strain_id, batch_id, amount_mg, price_cents, shop, purchased_on, thc_bp, cbd_bp) "
                "VALUES (?, 1, ?, ?, ?, '', ?, ?, ?)",
                [
                    (1, 1, 1000, 1200, "2026-03-01", None, 500),
                    (2, None, 2000, 1800, "2026-04-01", 1800, None),
                    (3, None, 1000, 999, "2026-05-01", 2500, 900),
                ],
            )
            db.execute(
                "INSERT INTO deduction(purchase_id, amount_mg, reason, deducted_on) VALUES (3, 1000, 'consumption', '2026-05-02')"
            )

        strain = self.inventory()[0]
        self.assertEqual(strain["name"], "Lemon")
        self.assertTrue(strain["is_in_stock"])
        self.assertEqual(strain["active_purchase_count"], 2)
        self.assertEqual(strain["active_batch_count"], 1)
        self.assertEqual(strain["last_purchased_on"], "2026-05-01")
        self.assertEqual((strain["price_per_gram_min_cents"], strain["price_per_gram_max_cents"]), (900, 1200))
        self.assertEqual((strain["thc_bp_min"], strain["thc_bp_max"]), (1800, 2100))
        self.assertEqual((strain["cbd_bp_min"], strain["cbd_bp_max"]), (500, 500))

    def test_inventory_orders_available_before_exhausted_and_keeps_empty_metrics_null(self):
        with closing(sqlite3.connect(self.database)) as db, db:
            db.executemany(
                "INSERT INTO strain(id, name) VALUES (?, ?)",
                [(1, "Zulu"), (2, "Alpha"), (3, "Empty")],
            )
            db.execute(
                "INSERT INTO purchase(strain_id, amount_mg, price_cents, shop, purchased_on) "
                "VALUES (1, 1000, 100, '', '2026-01-01')"
            )
            db.execute(
                "INSERT INTO purchase(id, strain_id, amount_mg, price_cents, shop, purchased_on) "
                "VALUES (2, 2, 1000, 100, '', '2026-01-02')"
            )
            db.execute(
                "INSERT INTO deduction(purchase_id, amount_mg, reason, deducted_on) VALUES (2, 1000, 'consumption', '2026-01-03')"
            )

        strains = self.inventory()
        self.assertEqual([strain["name"] for strain in strains], ["Zulu", "Alpha", "Empty"])
        alpha, empty = strains[1:]
        self.assertFalse(alpha["is_in_stock"])
        self.assertEqual(alpha["last_purchased_on"], "2026-01-02")
        self.assertEqual(alpha["active_purchase_count"], 0)
        self.assertIsNone(alpha["price_per_gram_min_cents"])
        self.assertFalse(empty["is_in_stock"])
        self.assertIsNone(empty["last_purchased_on"])
        self.assertEqual(empty["active_batch_count"], 0)

    def test_zero_thc_cbd_and_free_active_purchase_are_displayable_values(self):
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("INSERT INTO strain(id, name) VALUES (1, 'Zero')")
            db.execute(
                "INSERT INTO purchase(strain_id, amount_mg, price_cents, shop, purchased_on, thc_bp, cbd_bp) "
                "VALUES (1, 1000, 0, '', '2026-01-01', 0, 0)"
            )

        strain = self.inventory()[0]
        self.assertTrue(strain["is_in_stock"])
        self.assertEqual((strain["thc_bp_min"], strain["thc_bp_max"]), (0, 0))
        self.assertEqual((strain["cbd_bp_min"], strain["cbd_bp_max"]), (0, 0))
        self.assertEqual((strain["price_per_gram_min_cents"], strain["price_per_gram_max_cents"]), (0, 0))

    def test_edit_is_csrf_protected_atomic_and_case_insensitively_unique(self):
        with closing(sqlite3.connect(self.database)) as db, db:
            db.executemany(
                "INSERT INTO strain(id, name, strain_type) VALUES (?, ?, ?)",
                [(1, "Lemon", "unknown"), (2, "Blue Dream", "sativa")],
            )

        self.client.post("/strains/1/edit", data={"name": "Changed", "strain_type": "hybrid"})
        with closing(sqlite3.connect(self.database)) as db, db:
            self.assertEqual(db.execute("SELECT name, strain_type FROM strain WHERE id=1").fetchone(), ("Lemon", "unknown"))

        response = self.client.post(
            "/strains/1/edit", data={"csrf_token": self.token(), "name": "  Lemon Haze  ", "strain_type": "hybrid"}
        )
        self.assertEqual(response.status_code, 302)
        with closing(sqlite3.connect(self.database)) as db, db:
            self.assertEqual(db.execute("SELECT name, strain_type FROM strain WHERE id=1").fetchone(), ("Lemon Haze", "hybrid"))

        self.client.post(
            "/strains/1/edit", data={"csrf_token": self.token(), "name": "BLUE DREAM", "strain_type": "indica"}
        )
        with closing(sqlite3.connect(self.database)) as db, db:
            self.assertEqual(db.execute("SELECT name, strain_type FROM strain WHERE id=1").fetchone(), ("Lemon Haze", "hybrid"))

    def test_edit_rejects_invalid_input_and_unknown_id_without_writing(self):
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("INSERT INTO strain(id, name, strain_type) VALUES (1, 'Lemon', 'unknown')")

        for values in (
            {"name": "", "strain_type": "hybrid"},
            {"name": "Changed", "strain_type": "invalid"},
        ):
            response = self.client.post("/strains/1/edit", data={"csrf_token": self.token(), **values})
            self.assertEqual(response.status_code, 302)
        response = self.client.post(
            "/strains/999/edit", data={"csrf_token": self.token(), "name": "Changed", "strain_type": "hybrid"}
        )
        self.assertEqual(response.status_code, 302)
        with closing(sqlite3.connect(self.database)) as db, db:
            self.assertEqual(db.execute("SELECT name, strain_type FROM strain WHERE id=1").fetchone(), ("Lemon", "unknown"))
            self.assertEqual(db.execute("SELECT COUNT(*) FROM strain").fetchone()[0], 1)

    def test_delete_only_removes_orphaned_strain_and_its_batches(self):
        with closing(sqlite3.connect(self.database)) as db, db:
            db.executemany("INSERT INTO strain(id, name) VALUES (?, ?)", [(1, "Orphan"), (2, "Recorded")])
            db.execute("INSERT INTO strain_batch(strain_id, code) VALUES (1, 'O-1')")
            db.execute(
                "INSERT INTO purchase(strain_id, amount_mg, price_cents, shop, purchased_on) VALUES (2, 1000, 100, '', '2026-01-01')"
            )

        self.client.post("/strains/1/delete", data={"csrf_token": self.token()})
        with closing(sqlite3.connect(self.database)) as db, db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM strain WHERE id=1").fetchone()[0], 1)

        self.client.post("/strains/1/delete", data={"confirm": "yes"})
        self.client.post("/strains/999/delete", data={"csrf_token": self.token(), "confirm": "yes"})
        with closing(sqlite3.connect(self.database)) as db, db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM strain WHERE id=1").fetchone()[0], 1)

        self.client.post("/strains/2/delete", data={"csrf_token": self.token(), "confirm": "yes"})
        with closing(sqlite3.connect(self.database)) as db, db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM strain WHERE id=2").fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM purchase WHERE strain_id=2").fetchone()[0], 1)

        response = self.client.post("/strains/1/delete", data={"csrf_token": self.token(), "confirm": "yes"})
        self.assertEqual(response.status_code, 302)
        with closing(sqlite3.connect(self.database)) as db, db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM strain WHERE id=1").fetchone()[0], 0)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM strain_batch WHERE strain_id=1").fetchone()[0], 0)

    def test_real_inventory_template_exposes_search_filters_metadata_and_management_actions(self):
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("INSERT INTO strain(id, name) VALUES (1, 'Lemon')")
            db.execute(
                "INSERT INTO purchase(strain_id, amount_mg, price_cents, shop, purchased_on, thc_bp, cbd_bp) "
                "VALUES (1, 2500, 1000, '', '2026-01-03', 2050, 0)"
            )
        real_app = create_app({"TESTING": True, "DATABASE": self.database})
        page = real_app.test_client().get("/").get_data(as_text=True)
        for marker in (
            'data-inventory-search', 'data-stock-filter="available"', 'data-stock-filter="empty"',
            'data-stock-state="available"', 'data-add-purchase-for="1"', 'THC 20,5', 'CBD 0',
            '4,00 €/g', '1 aktiver Kauf', '03.01.2026', 'action="/strains/1/edit"',
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, page)

    def test_deduction_form_routes_the_selected_purchase_and_validates_ids(self):
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("INSERT INTO strain(id, name) VALUES (1, 'Lemon')")
            db.executemany(
                "INSERT INTO purchase(id, strain_id, amount_mg, price_cents, shop, purchased_on) "
                "VALUES (?, 1, 1000, 100, '', '2026-01-01')", [(1,), (2,)]
            )
        fields = {"grams": "0,25", "reason": "loss", "deducted_on": "2026-01-02"}
        self.client.post("/deductions", data={**fields, "purchase_id": "1"})
        fields["csrf_token"] = self.token()
        for invalid in ("", "x", "42", "9" * 25):
            self.client.post("/deductions", data={**fields, "purchase_id": invalid})
        self.client.post("/deductions", data={**fields, "purchase_id": "2"})
        with closing(sqlite3.connect(self.database)) as db:
            self.assertEqual(db.execute("SELECT purchase_id, amount_mg FROM deduction").fetchall(), [(2, 250)])

    def test_real_template_only_offers_strain_deletion_without_purchase_history(self):
        with closing(sqlite3.connect(self.database)) as db, db:
            db.executemany(
                "INSERT INTO strain(id, name) VALUES (?, ?)",
                [(1, "Empty"), (2, "Historic"), (3, "Exhausted")],
            )
            db.executemany(
                "INSERT INTO purchase(id, strain_id, amount_mg, price_cents, shop, purchased_on) "
                "VALUES (?, ?, 1000, 100, '', '2026-01-01')",
                [(1, 2), (2, 3)],
            )
            db.execute(
                "INSERT INTO deduction(purchase_id, amount_mg, reason, deducted_on) "
                "VALUES (2, 1000, 'consumption', '2026-01-02')"
            )

        real_app = create_app({"TESTING": True, "SECRET_KEY": "inventory-real", "DATABASE": self.database})
        page = real_app.test_client().get("/").get_data(as_text=True)

        for strain_id in (1, 2, 3):
            self.assertIn(f'action="/strains/{strain_id}/edit"', page)
        self.assertIn('action="/strains/1/delete"', page)
        self.assertNotIn('action="/strains/2/delete"', page)
        self.assertNotIn('action="/strains/3/delete"', page)


if __name__ == "__main__":
    unittest.main()
