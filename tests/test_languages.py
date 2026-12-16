from contextlib import closing
from datetime import date
from pathlib import Path
import re
import sqlite3
from string import Formatter
import tempfile
import unittest
from unittest.mock import patch

from app import create_app
import i18n


class LanguageTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.database = str(Path(folder.name) / "inventory.sqlite3")
        self.app = create_app({"TESTING": True, "DATABASE": self.database})
        self.client = self.app.test_client()
        self.today = date.today().isoformat()
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("INSERT INTO strain(id, name, strain_type) VALUES (1, 'Bestand', 'hybrid')")
            db.execute(
                "INSERT INTO purchase(id,strain_id,amount_mg,price_cents,shop,purchased_on,thc_bp) "
                "VALUES (1,1,3000,1200,'Kauf',?,2150)", (self.today,)
            )
            db.execute("INSERT INTO deduction(id,purchase_id,amount_mg,reason,deducted_on) VALUES (1,1,500,'consumption',?)", (self.today,))
        self.client.get("/")
        with self.client.session_transaction() as session:
            self.token = session["csrf_token"]

    def page(self, url):
        response = self.client.get(url, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        return response.get_data(as_text=True)

    def test_only_three_languages_and_client_local_preference(self):
        page = self.page("/")
        self.assertEqual(re.findall('hreflang="(.*?)"', page), ["de", "en", "es"])
        self.assertIn('<html lang="de">', page)
        response = self.client.get("/statistiken?ansicht=sorten&zeitraum=7&lang=es")
        self.assertEqual(response.location, "/statistiken?ansicht=sorten&zeitraum=7")
        self.assertIn("Max-Age=31536000", response.headers["Set-Cookie"])
        self.assertIn("Consumo por variedad", self.page(response.location))
        self.assertIn("<h1>Inventario</h1>", self.page("/?lang=fr"))
        self.assertEqual(self.app.test_client().get("/").headers["Content-Language"], "de")
        self.client.set_cookie(i18n.COOKIE, "fr")
        self.assertIn('<html lang="de">', self.page("/"))

    def test_stashbook_brand_in_all_languages(self):
        for lang, home in (("de", "Startseite"), ("en", "Home"), ("es", "Inicio")):
            for route in ("/", "/statistiken", "/admin"):
                with self.subTest(lang=lang, route=route):
                    page = self.page(f"{route}?lang={lang}")
                    self.assertIn("<title>Stashbook · ", page)
                    self.assertIn(f'aria-label="Stashbook – {home}"', page)
                    self.assertRegex(page, r">\s*stashbook\s*</a>")
                    self.assertNotIn("WeedTrack", page)

    def test_inventory_formats_and_names_survive_repeated_switches(self):
        for lang, amount, price, thc, placeholder in [
            ("en", "2.5 g", "10.00 €", "21.5 %", "0.00"),
            ("es", "2,5 g", "10,00 €", "21,5 %", "0,00"),
            ("de", "2,5 g", "10,00 €", "21,5 %", "0,00"),
        ]:
            page = self.page("/?lang=" + lang)
            for text in (amount, price, thc, f'placeholder="{placeholder}"', 'data-name="Bestand"', 'value="Kauf"'):
                self.assertIn(text, page)
            self.assertIn(self.today, page)

    def test_all_statistics_tabs_and_calendar(self):
        for code, labels in [
            ("en", ("Use over time", "Consumption calendar", "Use by strain", "Monthly costs")),
            ("es", ("Consumo a lo largo del tiempo", "Calendario de consumo", "Consumo por variedad", "Costes por mes")),
        ]:
            self.page("/?lang=" + code)
            for tab, heading in zip(("uebersicht", "konsum", "sorten", "finanzen"), labels):
                page = self.page("/statistiken?ansicht=" + tab)
                self.assertIn(heading, page)
                self.assertIn(date.today().strftime("%d/%m/%Y"), page)
                if tab == "konsum":
                    self.assertIn("Mon" if code == "en" else "Lu", page)
                if tab == "sorten":
                    self.assertIn(">Bestand<", page)
                    self.assertIn("Híbrida" if code == "es" else "Hybrid", page)

    def test_errors_and_success_messages_follow_language(self):
        self.page("/?lang=es")
        def post(grams):
            return self.client.post("/deductions", data={
                "csrf_token": self.token, "purchase_id": "1", "reason": "loss", "grams": grams
            }, headers={"Accept": "application/json"})
        self.assertIn("decimales", post("0,1234").get_json()["message"])
        self.assertIn("existencias", post("99").get_json()["message"])
        self.assertEqual(post("0,25").get_json()["message"], "Salida guardada.")
        self.page("/?lang=en")
        self.assertEqual(post("0.25").get_json()["message"], "Deduction saved.")
        with closing(sqlite3.connect(self.database)) as db:
            self.assertEqual(db.execute("SELECT SUM(amount_mg) FROM deduction WHERE reason='loss'").fetchone()[0], 500)

    @patch("catalog_lookup.cannalib_search", return_value=[])
    @patch("catalog_lookup.ci_search", return_value=[{"name": "Bestand", "thc": "12,5 %"}])
    def test_localised_catalogue_keeps_names_and_display_only_policy(self, local, online):
        self.page("/?lang=en")
        response = self.client.post("/strain-lookup", data={"csrf_token": self.token, "q": "Bestand"})
        self.assertTrue(response.cache_control.no_store)
        self.assertEqual(response.get_json()["message"], "No results on CannaLib.")
        self.assertEqual(response.get_json()["items"], [{"name": "Bestand", "thc": "12.5 %"}])
        result = self.client.get("/strain-suggestions?scope=inventory&q=Bestand").get_json()
        self.assertEqual(result["results"][0]["source"], "Your inventory")

    def test_translation_keys_and_placeholders(self):
        def fields(s):
            return sorted(name for _, name, _, _ in Formatter().parse(s) if name)
        for catalog in (i18n.MESSAGES, i18n.CLIENT):
            for source, translations in catalog.items():
                self.assertEqual(set(translations), {"en", "es"})
                for text in translations.values():
                    self.assertTrue(text)
                    self.assertEqual(fields(text), fields(source))
        root = Path(__file__).resolve().parents[1]
        for template in (root / "templates").glob("*.html"):
            for key in re.findall(r"_\('([^']+)'", template.read_text(encoding="utf-8")):
                self.assertIn(key, i18n.MESSAGES)
        for script in (root / "static").glob("*.js"):
            for key in re.findall(r"stashbookText\('([^']+)'", script.read_text(encoding="utf-8")):
                self.assertIn(key, i18n.CLIENT)
