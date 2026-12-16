from contextlib import closing
import sqlite3
import sys
import tempfile
import threading
import types
import unittest
from pathlib import Path

from jinja2 import DictLoader

from app import create_app


class StashbookTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.database = str(Path(self.tempdir.name) / "stashbook.sqlite3")
        self.app = create_app({
            "TESTING": True,
            "SECRET_KEY": "test-secret",
            "DATABASE": self.database,
        })
        self.app.jinja_loader = DictLoader({
            "index.html": "{{ csrf_token }}|{{ total_mg }}|{{ strains|length }}|{{ purchases|length }}|{{ search_error }}|{{ purchase_form|tojson }}"
        })
        self.client = self.app.test_client()

    def tearDown(self):
        self.tempdir.cleanup()

    def token(self, client=None):
        return (client or self.client).get("/").get_data(as_text=True).split("|", 1)[0]

    def add_purchase(self, grams="1,250", price="12.34", choice="manual", name="Lemon"):
        return self.client.post("/purchases", data={
            "strain_choice": choice, "manual_name": name, "grams": grams, "price": price, "shop": "Laden",
            "purchased_on": "2026-12-01", "csrf_token": self.token(),
        })

    def test_purchases_deductions_and_derived_exhausted_history(self):
        self.add_purchase(grams="1,250")
        self.client.post("/purchases/1/deductions", data={
            "grams": "1.25", "reason": "consumption", "csrf_token": self.token(),
        })
        with closing(sqlite3.connect(self.database)) as db, db:
            purchase_columns = [row[1] for row in db.execute("PRAGMA table_info(purchase)")]
            self.assertNotIn("remaining_mg", purchase_columns)
            self.assertEqual(db.execute("SELECT amount_mg, price_cents FROM purchase").fetchone(), (1250, 1234))
            self.assertEqual(db.execute("SELECT amount_mg FROM deduction").fetchone(), (1250,))
        page = self.client.get("/").get_data(as_text=True)
        self.assertIn("|0|1|1|", page)  # zero stock still renders strain and exhausted purchase

    def test_two_parallel_requests_cannot_overspend(self):
        self.add_purchase(grams="1", price="0")
        clients = [self.app.test_client(), self.app.test_client()]
        tokens = [self.token(client) for client in clients]
        barrier = threading.Barrier(2)
        statuses = []

        def deduct(client, csrf):
            barrier.wait()
            response = client.post("/purchases/1/deductions", data={
                "grams": "0.75", "reason": "loss", "csrf_token": csrf,
            })
            statuses.append(response.status_code)

        threads = [threading.Thread(target=deduct, args=(client, csrf)) for client, csrf in zip(clients, tokens)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=10)
        self.assertTrue(all(not thread.is_alive() for thread in threads))
        self.assertEqual(statuses, [302, 302])
        with closing(sqlite3.connect(self.database)) as db, db:
            self.assertEqual(db.execute("SELECT SUM(amount_mg) FROM deduction").fetchone()[0], 750)

    def test_decimal_validation_and_large_ids(self):
        for invalid in ("1e2", "NaN", "Infinity", "0.0001", "999999999999999999999999999999999999"):
            response = self.add_purchase(grams=invalid)
            self.assertEqual(response.status_code, 400)
        response = self.client.post("/purchases", data={
            "strain_choice": "existing:" + "9" * 5000, "grams": "1", "price": "1", "purchased_on": "2026-12-01",
            "shop": "Shop", "csrf_token": self.token(),
        })
        self.assertEqual(response.status_code, 400)
        with closing(sqlite3.connect(self.database)) as db, db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM purchase").fetchone()[0], 0)

    def test_csrf_and_non_ascii_token(self):
        self.assertEqual(self.client.post("/purchases", data={"strain_choice": "manual"}).status_code, 302)
        self.assertEqual(self.client.post("/purchases", data={"strain_choice": "manual", "csrf_token": "é"}).status_code, 302)
        with closing(sqlite3.connect(self.database)) as db, db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM strain").fetchone()[0], 0)

    def test_multiple_buys_and_manual_name_deduplication(self):
        self.add_purchase(name="Lemon")
        self.add_purchase(name="LEMON", grams="2")
        self.add_purchase(choice="existing:1", grams="0.5")
        with closing(sqlite3.connect(self.database)) as db, db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM strain").fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM purchase").fetchone()[0], 3)

    def test_provider_search_success_and_provider_error(self):
        provider = types.ModuleType("strain_provider")
        provider.ProviderError = type("ProviderError", (Exception,), {})
        calls = []
        provider.search = lambda query: calls.append(query) or [{"name": "Blue", "provider_id": "QID-1"}]
        original = sys.modules.get("strain_provider")
        sys.modules["strain_provider"] = provider
        try:
            response = self.client.get("/?q=Blue")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(calls, ["Blue"])

            response = self.client.post("/purchases", data={
                "strain_choice": "catalog:QID-1", "q": "Blue", "grams": "1.5", "price": "2.25",
                "shop": "Shop", "purchased_on": "2026-12-01", "csrf_token": self.token(),
            })
            self.assertEqual(response.status_code, 302)
            self.assertEqual(calls, ["Blue", "Blue"])
            with closing(sqlite3.connect(self.database)) as db, db:
                self.assertEqual(db.execute("SELECT name, provider_id FROM strain").fetchone(), ("Blue", "QID-1"))
                self.assertEqual(db.execute("SELECT amount_mg, price_cents FROM purchase").fetchone(), (1500, 225))

            response = self.client.post("/purchases", data={
                "strain_choice": "catalog:EVIL", "q": "Blue", "grams": "1", "price": "1",
                "shop": "Shop", "purchased_on": "2026-12-01", "csrf_token": self.token(),
            })
            self.assertEqual(response.status_code, 400)
            self.assertIn('"grams": "1"', response.get_data(as_text=True))
            with closing(sqlite3.connect(self.database)) as db, db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM strain").fetchone()[0], 1)

            response = self.client.post("/purchases", data={
                "strain_choice": "manual", "manual_name": "Orphan?", "grams": "bad", "price": "1",
                "shop": "Shop", "purchased_on": "2026-12-01", "csrf_token": self.token(),
            })
            self.assertEqual(response.status_code, 400)
            with closing(sqlite3.connect(self.database)) as db, db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM strain").fetchone()[0], 1)

            def unavailable(_query):
                raise provider.ProviderError("offline")
            provider.search = unavailable
            response = self.client.get("/?q=Blue")
            self.assertIn("konnte nicht geladen werden", response.get_data(as_text=True))
        finally:
            if original is None:
                sys.modules.pop("strain_provider", None)
            else:
                sys.modules["strain_provider"] = original

    def test_strain_suggestions_prioritize_saved_and_add_catalog_results(self):
        self.add_purchase(name="Café-Kush")
        provider = types.ModuleType("strain_provider")
        provider.ProviderError = type("ProviderError", (Exception,), {})
        provider.search = lambda query: [
            {"name": "Cafe Kush", "provider_id": "duplicate"},
            {"name": "Café Haze", "provider_id": "catalog-1"},
        ]
        original = sys.modules.get("strain_provider")
        sys.modules["strain_provider"] = provider
        try:
            response = self.client.get("/strain-suggestions?q=%20cafe%20")
            self.assertEqual(response.status_code, 200)
            payload = response.get_json()
            self.assertEqual(payload["search_error"], "")
            self.assertEqual(payload["results"], [
                {"name": "Café-Kush", "choice": "existing:1", "source": "Dein Bestand"},
                {"name": "Café Haze", "choice": "catalog:catalog-1", "source": "Katalog"},
            ])

            for query in ("x" * 101, "%FF"):
                response = self.client.get("/strain-suggestions?q=" + query)
                self.assertEqual(response.status_code, 200)
                self.assertIn("results", response.get_json())
        finally:
            if original is None:
                sys.modules.pop("strain_provider", None)
            else:
                sys.modules["strain_provider"] = original

    def test_strain_suggestions_keep_saved_matches_when_catalog_fails(self):
        self.add_purchase(name="Blue Dream")
        provider = types.ModuleType("strain_provider")
        provider.ProviderError = type("ProviderError", (Exception,), {})

        def unavailable(_query):
            raise provider.ProviderError("offline")

        provider.search = unavailable
        original = sys.modules.get("strain_provider")
        sys.modules["strain_provider"] = provider
        try:
            payload = self.client.get("/strain-suggestions?q=blue").get_json()
            self.assertEqual(payload["results"], [
                {"name": "Blue Dream", "choice": "existing:1", "source": "Dein Bestand"},
            ])
            self.assertIn("konnte nicht geladen werden", payload["search_error"])
        finally:
            if original is None:
                sys.modules.pop("strain_provider", None)
            else:
                sys.modules["strain_provider"] = original

    def test_grams_filter_keeps_integer_zeroes(self):
        with self.app.app_context():
            render = self.app.jinja_env.from_string("{{ 10000|grams }}|{{ 0|grams }}|{{ 10500|grams }}")
            self.assertEqual(render.render(), "10|0|10,5")


if __name__ == "__main__":
    unittest.main()
