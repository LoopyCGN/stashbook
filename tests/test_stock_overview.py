from contextlib import closing
from datetime import date, timedelta
from pathlib import Path
import re
import sqlite3
import tempfile
import unittest

from jinja2 import DictLoader

from app import create_app


class StockOverviewTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.database = str(Path(folder.name) / "inventory.sqlite3")
        app = create_app({"TESTING": True, "DATABASE": self.database})
        self.client = app.test_client()
        self.today = date.today().isoformat()
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("INSERT INTO strain(id, name, strain_type) VALUES (1, 'Garden', 'hybrid')")
            db.execute("INSERT INTO strain_batch VALUES (1, 1, 'LOT-1', 1850, 0)")
            db.executemany(
                "INSERT INTO purchase(id,strain_id,amount_mg,price_cents,shop,purchased_on,batch_id) "
                "VALUES (?,1,?,?, 'Musterladen',?,?)",
                [(1, 3000, 1000, self.today, None), (2, 2000, 1600, self.today, 1)],
            )
        page = self.client.get("/").get_data(as_text=True)
        self.token = re.search(r'name="csrf_token" value="([^"]+)"', page).group(1)

    def post(self, url, **fields):
        return self.client.post(url, data={"csrf_token": self.token, **fields},
                                headers={"Accept": "application/json"})

    def row(self, query):
        with closing(sqlite3.connect(self.database)) as db:
            return db.execute(query).fetchone()

    def test_today_use_only_counts_current_profile_consumption_on_booking_date(self):
        def metric():
            page = self.client.get("/").get_data(as_text=True)
            return page.split('class="today-use"', 1)[1].split("</article>", 1)[0]

        self.assertIn("<strong>0 g</strong>", metric())
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("UPDATE purchase SET purchased_on=?", (yesterday,))
            db.execute("INSERT INTO user_profile(id, name, pin_hash) VALUES(2, 'Other', '')")
            db.execute("INSERT INTO strain(id, name, profile_id) VALUES(2, 'Garden', 2)")
            db.execute("INSERT INTO purchase(id,strain_id,amount_mg,price_cents,shop,purchased_on) "
                       "VALUES(3,2,1000,500,'',?)", (self.today,))
            db.executemany("INSERT INTO deduction(purchase_id,amount_mg,reason,deducted_on) VALUES(?,?,?,?)", [
                (1, 125, "consumption", self.today), (2, 300, "consumption", self.today),
                (1, 250, "consumption", yesterday), (1, 200, "loss", self.today),
                (3, 500, "consumption", self.today),
            ])
            db.execute("INSERT INTO stocktake(purchase_id,previous_mg,counted_mg,checked_on) "
                       "VALUES(2,1700,1600,?)", (self.today,))
        self.assertIn("<strong>0,425 g</strong>", metric())
        self.assertEqual(self.post("/deductions/2/edit", grams="0.3", reason="consumption",
                                   deducted_on=yesterday).status_code, 200)
        self.assertIn("<strong>0,125 g</strong>", metric())

    def test_stocktake_uses_purchase_price_and_preserves_old_loss(self):
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("UPDATE purchase SET batch_id=1 WHERE id=1")
            db.execute("INSERT INTO deduction(id,purchase_id,amount_mg,reason,deducted_on) VALUES (1,2,500,'loss',?)", (self.today,))
        url = "/purchases/2/stocktake"
        self.assertEqual(self.post(url, previous_mg=1500, grams="1,25").status_code, 200)
        self.assertEqual(self.post(url, previous_mg=1250, grams="1.625").status_code, 200)
        self.assertEqual(self.row("SELECT remaining_mg FROM purchase_balance WHERE id=1"), (3000,))
        self.assertEqual(self.row("SELECT remaining_mg FROM purchase_balance WHERE id=2"), (1625,))
        self.assertEqual(self.row("SELECT amount_mg,price_cents FROM purchase WHERE id=2"), (2000, 1600))
        self.assertEqual(self.row("SELECT count(*),amount_mg,reason FROM deduction"), (1, 500, "loss"))
        page = self.client.get("/").get_data(as_text=True)
        for text in ("23,00 €", "4,625 g", "1,5 → 1,25 g", "−0,25 g", "+0,375 g", "Schwund"):
            self.assertIn(text, page)
        self.assertNotIn('value="loss"', page)
        stats = self.client.get("/statistiken?buchung=stocktake").get_data(as_text=True)
        self.assertEqual(stats.count('class="dash-event-kind stocktake"'), 2)
        self.assertNotIn('class="dash-event-kind loss"', stats)
        self.client.application.jinja_loader = DictLoader({"statistics.html":
            "{{ stock }}|{{ stock_value }}|{{ spending_cents }}|{{ consumption_mg }}|"
            "{{ consumption_days }}|{{ loss_mg }}|{{ loss_cost }}"})
        self.client.application.jinja_env.cache.clear()
        self.assertEqual(self.client.get("/statistiken").get_data(as_text=True), "4625|2300|2600|0|0|500|400")

    def test_stocktake_validates_current_balance_and_allows_zero_or_no_change(self):
        url = "/purchases/1/stocktake"
        for amount in ("", "-1", "3,0001", "abc", "1000000000"):
            self.assertEqual(self.post(url, grams=amount, previous_mg=3000).status_code, 400)
        self.assertEqual(self.post(url, grams="0", previous_mg=3000, csrf_token="bad").status_code, 400)
        self.assertEqual(self.post(url, grams="3", previous_mg=3000).status_code, 200)
        self.assertEqual(self.row("SELECT COUNT(*) FROM stocktake"), (0,))
        self.post("/deductions", purchase_id=1, grams="0,35", reason="consumption")
        self.assertEqual(self.post(url, previous_mg=3000, grams="2,42").status_code, 400)
        self.assertEqual(self.post(url, previous_mg=2650, grams="0").status_code, 200)
        self.assertEqual(self.row("SELECT previous_mg,counted_mg,checked_on FROM stocktake"), (2650, 0, self.today))
        self.assertEqual(self.post("/deductions", purchase_id=1, grams="0.001", reason="consumption").status_code, 400)
        self.assertEqual(self.post("/purchases/1/edit", grams="2.99").status_code, 400)
        self.assertEqual(self.post("/deductions/1/edit", grams="0.36", reason="consumption",
                                   deducted_on=self.today).status_code, 400)
        self.assertEqual(self.post(url, previous_mg=0, grams="0,5").status_code, 200)
        self.assertEqual(self.post("/deductions", purchase_id=1, grams="0.5", reason="consumption").status_code, 200)
        self.assertEqual(self.row("SELECT remaining_mg FROM purchase_balance WHERE id=1"), (0,))
        self.assertEqual(self.post("/purchases/1/delete", confirm="yes").status_code, 200)
        self.assertEqual(self.row("SELECT COUNT(*) FROM stocktake"), (0,))

    def test_pins_are_persistent_and_independent_of_ratings(self):
        self.post("/purchases", strain_choice="manual", manual_name="Zeta", grams="2",
                  price="5", purchased_on=self.today)
        url = "/strains/2/favorite"
        self.assertEqual(self.post(url, favorite=1, csrf_token="bad").status_code, 400)
        self.assertEqual(self.post(url, favorite=2).status_code, 400)
        self.assertEqual(self.post(url, favorite=1).status_code, 200)
        page = self.client.application.test_client().get("/").get_data(as_text=True)
        self.assertLess(page.index('<tr data-id="2"'), page.index('<tr data-id="1"'))
        self.assertIn('title="Zeta lösen"', page)
        self.assertEqual(self.row("SELECT COUNT(*) FROM rating"), (0,))
        self.assertEqual(self.post(url, favorite=0).status_code, 200)
        self.assertEqual(self.row("SELECT favorite FROM strain WHERE id=2"), (0,))

    def test_optional_booking_times_are_validated_preserved_and_sorted(self):
        for clock in ("24:00", "12:60", "12", "13:45:00"):
            self.assertEqual(self.post("/purchases/1/edit", booked_at=clock).status_code, 400)
            self.assertEqual(self.post("/deductions", purchase_id=1, grams="1", reason="consumption",
                                       booked_at=clock).status_code, 400)
        self.assertEqual(self.row("SELECT booked_at FROM purchase WHERE id=1"), (None,))
        self.assertEqual(self.post("/purchases/1/edit", booked_at="09:30").status_code, 200)
        for clock in ("20:10", "07:15"):
            self.post("/deductions", purchase_id=1, grams="0.5", reason="consumption", booked_at=clock)
        self.post("/deductions/1/edit", grams="0.4", reason="consumption", deducted_on=self.today)
        self.assertEqual(self.row("SELECT booked_at FROM deduction WHERE id=1"), ("20:10",))
        log = self.client.get("/").get_data(as_text=True).split('data-panel="log"')[1].split("</section>")[0]
        stats = self.client.get("/statistiken").get_data(as_text=True).split('id="verlauf"')[1]
        for history in (log, stats):
            self.assertLess(history.index("20:10"), history.index("09:30"))
            self.assertLess(history.index("09:30"), history.index("07:15"))
            self.assertNotIn("00:00", history)
        self.post("/deductions/1/edit", grams="0.4", reason="consumption", deducted_on=self.today, booked_at="")
        self.assertEqual(self.row("SELECT booked_at FROM deduction WHERE id=1"), (None,))
        self.post("/purchases/1/stocktake", previous_mg=2100, grams="2")
        self.assertEqual(self.row("SELECT length(booked_at) FROM stocktake"), (5,))

    def test_shop_list_includes_previous_purchases_and_allows_new_places(self):
        self.post("/purchases/2/edit", shop="  MUSTERLADEN  ")
        self.post("/purchases", strain_choice="existing:1", shop="A & B", grams="1",
                  price="9", purchased_on=self.today)
        self.post("/deductions", purchase_id="3", grams="1", reason="consumption")
        page = self.client.get("/").get_data(as_text=True)
        options = page.split('<datalist id="shops">')[1].split('</datalist>')[0]
        self.assertEqual(options, '<option value="A &amp; B"></option><option value="MUSTERLADEN"></option>')
        self.assertEqual(page.count('data-shop-list'), 4)
        self.assertIn("Neuen Kaufort eingeben", page)
        self.assertEqual(self.row("SELECT shop FROM purchase WHERE id=1"), ("Musterladen",))

    def test_value_coverage_and_combined_history(self):
        for purchase, amount, reason in [(1, "1", "consumption"), (2, "0,5", "loss")]:
            result = self.post("/deductions", purchase_id=str(purchase), grams=amount,
                               reason=reason, deducted_on=self.today)
            self.assertEqual(result.status_code, 200)
        page = self.client.get("/").get_data(as_text=True)
        end = (date.today() + timedelta(days=3)).strftime("%d.%m.%Y")
        for text in ("18,67 €", "3,5 g", "ca. 3 Tage", "Bis etwa " + end, "1 g/Tag",
                     'max="5000" value="3500"', "Musterladen LOT-1", "CBD 0 %"):
            self.assertIn(text, page)
        log = page.split('data-panel="log"', 1)[1].split("</section>", 1)[0]
        self.assertIn("Schwund", log)
        self.assertIn("Verbrauch", log)
        self.assertEqual(log.count('class="movement purchase"'), 2)

    def test_explicit_total_is_not_recomputed_from_rounded_unit_price(self):
        response = self.post("/purchases", strain_choice="existing:1", grams="3", price="10",
                             price_mode="total", price_per_gram="3,33", purchased_on=self.today)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.row("SELECT price_cents FROM purchase WHERE id=3"), (1000,))
        self.post("/purchases/3/edit", price_mode="unit", price="10", price_per_gram="3,335")
        self.assertEqual(self.row("SELECT price_cents FROM purchase WHERE id=3"), (1001,))

    def test_pack_values_are_editable_and_batch_values_protected(self):
        self.post("/purchases/1/edit", thc_percent="19,75", cbd_percent="0")
        self.assertEqual(self.row("SELECT thc_bp,cbd_bp FROM purchase WHERE id=1"), (1975, 0))
        result = self.post("/purchases/1/edit", thc_percent="101", grams="10")
        self.assertEqual(result.status_code, 400)
        self.assertEqual(self.row("SELECT amount_mg,thc_bp FROM purchase WHERE id=1"), (3000, 1975))
        self.post("/purchases/1/edit", thc_percent="")
        self.assertEqual(self.row("SELECT thc_bp,cbd_bp FROM purchase WHERE id=1"), (None, 0))
        result = self.post("/purchases/2/edit", thc_percent="9")
        self.assertEqual(result.status_code, 400)
        self.assertEqual(self.row("SELECT thc_bp FROM strain_batch WHERE id=1"), (1850,))

    def test_inline_errors_do_not_change_stock(self):
        result = self.post("/deductions", purchase_id="2", grams="2,1", reason="loss")
        self.assertEqual(result.status_code, 400)
        self.assertIn("Bestand", result.get_json()["message"])
        invalid = self.post("/deductions", csrf_token="wrong", purchase_id="2", grams="1", reason="loss")
        self.assertEqual(invalid.status_code, 400)
        self.assertEqual(self.row("SELECT COUNT(*) FROM deduction"), (0,))
        result = self.post("/purchases", strain_choice="existing:1", grams="2", price_mode="total",
                           price="1,234", purchased_on=self.today)
        self.assertEqual(result.status_code, 400)
        self.assertIn("Nachkommastellen", result.get_json()["message"])
        self.assertEqual(self.row("SELECT COUNT(*) FROM purchase"), (2,))

    def test_strain_and_batch_ratings_are_independent_and_survive_archive(self):
        result = self.post("/strains/1/ratings", **{
            "stars-strain-1": "5", "note-strain-1": "  A < B  ",
            "stars-batch-1": "3", "note-batch-1": "Fruchtig",
        })
        self.assertEqual(result.status_code, 200)
        self.assertEqual(self.row("SELECT stars, note, updated_on FROM rating WHERE strain_id=1"),
                         (5, "A < B", self.today))
        self.assertEqual(self.row("SELECT stars, note FROM rating WHERE batch_id=1"), (3, "Fruchtig"))
        self.post("/batches/1", batch_code="Umbenannt", thc_percent="18,5", cbd_percent="0")
        for purchase, amount in [(1, "3"), (2, "2")]:
            self.post("/deductions", purchase_id=str(purchase), grams=amount, reason="consumption",
                      deducted_on=self.today)
        create_app({"TESTING": True, "DATABASE": self.database})
        page = self.client.get("/").get_data(as_text=True)
        for text in ('data-stock-state="empty"', 'data-rating="5"', 'data-average="3.0"',
                     'value="A &lt; B"', 'value="Fruchtig"', 'Charge Umbenannt'):
            self.assertIn(text, page)
        self.assertEqual(self.row("SELECT SUM(amount_mg), SUM(price_cents) FROM purchase"), (5000, 2600))

    def test_average_counts_each_rated_batch_once_and_excludes_note_only(self):
        self.post("/purchases/1/batch", batch_code="LOT-1")
        with closing(sqlite3.connect(self.database)) as db, db:
            db.executemany("INSERT INTO strain_batch(id, strain_id, code) VALUES (?,1,?)", [(2, "B"), (3, "C")])
        self.assertEqual(self.row("SELECT COUNT(*) FROM purchase WHERE batch_id=1"), (2,))
        self.post("/strains/1/ratings", **{
            "stars-batch-1": "2", "note-batch-1": "",
            "stars-batch-2": "5", "note-batch-2": "",
            "stars-batch-3": "0", "note-batch-3": "Noch offen",
        })
        page = self.client.get("/").get_data(as_text=True)
        self.assertIn('data-rating="" data-average="3.5"', page)
        self.assertIn("Chargen Ø 3,5", page)
        self.assertIn("Batches Ø 3.5", self.client.get("/?lang=en", follow_redirects=True).get_data(as_text=True))
        self.assertIn("Lotes Ø 3,5", self.client.get("/?lang=es", follow_redirects=True).get_data(as_text=True))
        self.assertEqual(self.row("SELECT stars, note FROM rating WHERE batch_id=3"), (None, "Noch offen"))

    def test_edit_and_clear_rating_preserves_other_dates(self):
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("INSERT INTO rating(strain_id, stars, updated_on) VALUES (1, 4, '2025-01-01')")
        self.post("/strains/1/ratings", **{"stars-strain-1": "4", "note-strain-1": "",
                                         "stars-batch-1": "5", "note-batch-1": "Neu"})
        self.assertEqual(self.row("SELECT updated_on FROM rating WHERE strain_id=1"), ("2025-01-01",))
        self.post("/strains/1/ratings", **{"stars-strain-1": "1", "note-strain-1": "Geändert"})
        self.assertEqual(self.row("SELECT stars, updated_on FROM rating WHERE strain_id=1"), (1, self.today))
        self.post("/strains/1/ratings", **{"stars-strain-1": "0", "note-strain-1": ""})
        self.assertEqual(self.row("SELECT COUNT(*), MAX(stars) FROM rating"), (1, 5))

    def test_invalid_ratings_are_rejected_atomically(self):
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("INSERT INTO strain(id, name) VALUES (2, 'Other')")
            db.execute("INSERT INTO strain_batch(id, strain_id, code) VALUES (2,2,'LOT-1')")
        valid = {"stars-strain-1": "4", "note-strain-1": "Gut"}
        for invalid in [{"csrf_token": "wrong"}, {"stars-batch-2": "5", "note-batch-2": ""},
                        {"stars-strain-2": "1", "note-strain-2": ""}, {"stars-batch-1": "5"},
                        {"stars-batch-1": "1", "note-batch-1": "a" * 241},
                        *[{"stars-strain-1": n} for n in ("6", "-1", "1.25", "0.1", "4,7", "5.5", "", "abc")]]:
            result = self.post("/strains/1/ratings", **{**valid, **invalid})
            self.assertEqual(result.status_code, 400, invalid)
            self.assertEqual(self.row("SELECT COUNT(*) FROM rating"), (0,))
        self.assertEqual(self.post("/strains/999/ratings", **valid).status_code, 400)

    def test_deleting_empty_strain_removes_only_its_ratings(self):
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("INSERT INTO strain(id, name) VALUES (2, 'Other')")
            db.execute("INSERT INTO strain_batch(id, strain_id, code) VALUES (2,2,'LOT-1')")
        self.post("/strains/1/ratings", **{"stars-batch-1": "3", "note-batch-1": ""})
        self.post("/strains/2/ratings", **{"stars-strain-2": "4", "note-strain-2": "",
                                         "stars-batch-2": "2", "note-batch-2": ""})
        self.assertEqual(self.row("SELECT COUNT(*) FROM rating"), (3,))
        self.assertEqual(self.post("/strains/2/delete", confirm="yes").status_code, 200)
        self.assertEqual(self.row("SELECT COUNT(*), MAX(batch_id) FROM rating"), (1, 1))

    def test_half_stars_in_forms_overview_and_average(self):
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("INSERT INTO strain_batch(id, strain_id, code) VALUES (2,1,'LOT-2')")
        result = self.post("/strains/1/ratings", **{
            "stars-strain-1": "3,5", "note-strain-1": "Gut",
            "stars-batch-1": "0.5", "note-batch-1": "",
            "stars-batch-2": "4", "note-batch-2": "",
        })
        self.assertEqual(result.status_code, 200)
        self.assertEqual(self.row("SELECT stars, note FROM rating WHERE strain_id=1"), (3.5, "Gut"))
        self.assertEqual(self.row("SELECT stars FROM rating WHERE batch_id=1"), (0.5,))
        page = self.client.get("/").get_data(as_text=True)
        for text in ('data-rating="3.5" data-average="2.25"', '--fill: 70%', 'Chargen Ø 2,3',
                     'Charge 0,5/5', 'aria-label="3,5 von 5 Sternen" checked'):
            self.assertIn(text, page)
        en = self.client.get("/?lang=en", follow_redirects=True).get_data(as_text=True)
        self.assertIn('aria-label="3.5 out of 5 stars" checked', en)
        self.assertIn('Batches Ø 2.3', en)

    def test_whole_star_migration_preserves_notes_scores_and_dates(self):
        with closing(sqlite3.connect(self.database)) as db, db:
            db.executescript('''
                DROP TABLE rating;
                CREATE TABLE rating (strain_id INTEGER UNIQUE, batch_id INTEGER UNIQUE,
                    stars INTEGER CHECK (stars BETWEEN 1 AND 5), note TEXT, updated_on TEXT);
                INSERT INTO rating VALUES (1,NULL,4,'Gut','2026-01-02');
                INSERT INTO rating VALUES (NULL,1,NULL,'Notiz','2026-01-03');
            ''')
        for _ in range(2):
            create_app({"TESTING": True, "DATABASE": self.database})
        self.assertEqual(self.row("SELECT stars,note,updated_on FROM rating WHERE strain_id=1"),
                         (4, "Gut", "2026-01-02"))
        self.assertEqual(self.row("SELECT stars,note,updated_on FROM rating WHERE batch_id=1"),
                         (None, "Notiz", "2026-01-03"))
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("UPDATE rating SET stars=0.5 WHERE batch_id=1")
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE rating SET stars=3.25 WHERE strain_id=1")
