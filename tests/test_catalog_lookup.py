import io
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from app import create_app
import catalog_lookup


class CatalogueTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.database = str(Path(tmp.name) / "inventory.sqlite3")
        self.client = create_app({"TESTING": True, "DATABASE": self.database}).test_client()
        self.client.get("/")
        with self.client.session_transaction() as session:
            self.token = session["csrf_token"]
        row = dict(strain_id="test-id", strain_name_display="Example", breeder="Test breeder",
                   category_type="Balanced Hybrid", genetics_type="", thc_min="15", thc_max="19")
        index = patch.object(catalog_lookup, "ci_index", return_value=({"test-id": row}, {"example": [row]}))
        index.start()
        self.addCleanup(index.stop)

    def lookup(self):
        return self.client.post("/strain-lookup", data={"q": "Example", "csrf_token": self.token})

    def buy(self, choice="manual", override=""):
        return self.client.post("/purchases", data={
            "csrf_token": self.token, "manual_name": "Example", "strain_choice": choice, "strain_type": override,
            "grams": "1", "price_per_gram": "8", "purchased_on": "2026-12-10",
        })

    @patch("catalog_lookup.urlopen")
    def test_remote_fields_only_for_display_and_purchase_uses_independent_ci_type(self, fetch):
        fetch.return_value = io.BytesIO(json.dumps({"items": [{
            "name": "Example", "type": "sativa", "thc_range": [22, 27], "cbd_range": [0, 0],
        }, {"name": "Remote Only", "type": "indica"}]}).encode())
        response = self.lookup()
        self.assertTrue(response.cache_control.no_store)
        items = response.get_json()["items"]
        self.assertEqual((items[0]["type"], items[0]["stat_type"], items[0]["thc"]), ("sativa", "hybrid", "22–27 %"))
        self.assertFalse(items[1]["local_name"])
        with closing(sqlite3.connect(self.database)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM strain").fetchone()[0], 0)
        self.assertEqual(self.buy().status_code, 302)
        with closing(sqlite3.connect(self.database)) as db:
            self.assertEqual(db.execute("SELECT strain_type, provider_id FROM strain").fetchone(), ("hybrid", None))
            self.assertEqual(db.execute("SELECT thc_bp, cbd_bp FROM purchase").fetchone(), (None, None))
        fetch.assert_called_once()

    def test_fallback_for_empty_results_offline_and_quota(self):
        for error in (None, URLError("offline"), HTTPError("https://example.org", 429, "", {}, None)):
            with self.subTest(error=error), patch("catalog_lookup.cannalib_search", return_value=[], side_effect=error):
                result = self.lookup().get_json()
                self.assertEqual(result["source"], "CI-Strains-Pro")
                self.assertEqual(result["items"][0]["local_choice"], "ci:test-id")
        self.assertEqual(self.buy("ci:test-id", "indica").status_code, 302)
        self.assertEqual(self.buy("ci:test-id").status_code, 302)
        with closing(sqlite3.connect(self.database)) as db:
            self.assertEqual(db.execute("SELECT strain_type, provider_id FROM strain").fetchone(), ("indica", "ci:test-id"))
        self.assertEqual(self.buy("ci:missing").status_code, 400)

    @patch("catalog_lookup.urlopen")
    def test_no_external_call_for_empty_query_or_missing_token(self, fetch):
        self.assertEqual(self.client.post("/strain-lookup", data={"q": "Example"}).status_code, 403)
        self.assertEqual(self.client.post("/strain-lookup", data={"q": "", "csrf_token": self.token}).status_code, 400)
        fetch.assert_not_called()

    def suggestions(self, query, scope="profiles"):
        return self.client.get("/strain-suggestions", query_string={"scope": scope, "q": query}).get_json()["results"]

    def link(self, choice, query="", strain_id=1):
        return self.client.post(f"/strains/{strain_id}/profile", data={
            "csrf_token": self.token, "strain_choice": choice, "q": query,
        }, headers={"Accept": "application/json"})

    @patch("catalog_lookup.urlopen")
    def test_variant_search_selection_and_details_use_same_offline_record(self, fetch):
        by_id, by_name = catalog_lookup.ci_index()
        first = by_id["test-id"]
        second = dict(first, strain_id="second", breeder="Other", category_type="Sativa", variant="Example #2",
                      parents="A × B", flavors="Citrus", terpenes="Limonene", cbd_min="0.5", cbd_max="1")
        by_id["second"] = second
        by_name["example"].append(second)
        matches = self.suggestions("Example")
        self.assertEqual({m["choice"] for m in matches if m["name"] == "Example"}, {"ci:test-id", "ci:second"})
        self.assertEqual(self.suggestions("Example #2")[0]["choice"], "ci:second")
        self.assertEqual(self.suggestions("Example Other")[0]["choice"], "ci:second")
        self.assertEqual(self.buy("ci:second").status_code, 302)
        page = self.client.get("/").get_data(as_text=True)
        for text in ("Other", "A × B", "Citrus", "Limonene", "CBD 0,5–1 %"):
            self.assertIn(text, page)
        with closing(sqlite3.connect(self.database)) as db:
            self.assertEqual(db.execute("SELECT strain_type, provider_id FROM strain").fetchone(), ("sativa", "ci:second"))
            self.assertEqual(db.execute("SELECT thc_bp, cbd_bp FROM purchase").fetchone(), (None, None))
        self.assertEqual(self.suggestions("Example")[0]["choice"], "existing:1")
        self.assertEqual(self.suggestions("Example")[0]["profile"]["breeder"], "Other")
        fetch.assert_not_called()

    def test_shared_name_does_not_guess_a_variant_and_link_preserves_known_type(self):
        by_id, by_name = catalog_lookup.ci_index()
        second = dict(by_id["test-id"], strain_id="other", category_type="Indica", breeder="Another")
        by_id["other"] = second
        by_name["example"].append(second)
        self.buy()
        self.assertNotIn("Test breeder", self.client.get("/").get_data(as_text=True))
        self.assertEqual(self.suggestions("Example")[0]["stat_type"], "unknown")
        self.assertEqual(self.link("ci:other").status_code, 200)
        self.assertEqual(self.link("ci:test-id").status_code, 200)
        self.assertEqual(self.buy("existing:1").status_code, 302)
        with closing(sqlite3.connect(self.database)) as db:
            self.assertEqual(db.execute("SELECT name, strain_type, provider_id FROM strain").fetchone(),
                             ("Example", "indica", "ci:test-id"))
            self.assertEqual(db.execute("SELECT COUNT(*) FROM purchase WHERE strain_id=1").fetchone()[0], 2)

    def test_link_checks_token_id_and_existing_ownership(self):
        self.buy("ci:test-id")
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("INSERT INTO strain(name) VALUES ('Second')")
        self.client.post("/strains/1/profile", data={"strain_choice": "catalog:apotheke:bedica", "q": "Bedica"})
        self.assertEqual(self.link("ci:false").status_code, 400)
        self.assertEqual(self.link("catalog:apotheke:bedica", "Afina").status_code, 400)
        self.assertEqual(self.link("ci:test-id", strain_id=2).status_code, 400)
        with closing(sqlite3.connect(self.database)) as db:
            self.assertEqual(db.execute("SELECT provider_id FROM strain ORDER BY id").fetchall(), [("ci:test-id",), (None,)])

    def test_product_alias_and_profile_survive_rename_and_manual_override(self):
        hit = self.suggestions("Talea")[0]
        self.assertEqual((hit["choice"], hit["stat_type"]), ("catalog:apotheke:bedica", "indica"))
        self.client.post("/purchases", data={
            "csrf_token": self.token, "strain_choice": hit["choice"], "q": "Talea",
            "grams": "1", "price_per_gram": "8", "purchased_on": "2026-12-10",
        })
        self.assertEqual(self.suggestions("Bedica")[0]["stat_type"], "indica")
        self.client.post("/strains/1/edit", data={"csrf_token": self.token, "name": "Custom", "strain_type": "hybrid"})
        self.buy("existing:1")
        saved = self.suggestions("Custom")[0]
        self.assertEqual(saved["stat_type"], "hybrid")
        self.assertEqual(saved["profile"]["variant"], "Talea")
        self.assertEqual(saved["profile"]["stat_type"], "indica")

    def test_percentages_are_consistent_and_missing_values_not_invented(self):
        row = dict(catalog_lookup.ci_index()[0]["test-id"], category_type="Indica Dominant Hybrid",
                   indica_percentage="70", sativa_percentage="30", thc_max="8211", cbd_min="0", cbd_max="0")
        card = catalog_lookup.ci_card(row)
        self.assertEqual(card["genetics"], {"indica": 70, "sativa": 30})
        self.assertEqual((card["stat_type"], card["thc"], card["cbd"]), ("hybrid", "", ""))
        for left, right in [("20", "80"), ("90", "20"), ("", "50"), ("110", "-10")]:
            row.update(indica_percentage=left, sativa_percentage=right)
            self.assertIsNone(catalog_lookup.ci_card(row)["genetics"])

    def test_exact_manual_product_and_ambiguous_names(self):
        for name, kind in (("Bedrocan", "sativa"), ("Bedica", "indica"), ("Bedro", "unknown")):
            response = self.client.post("/purchases", data={
                "csrf_token": self.token, "manual_name": name, "strain_choice": "manual",
                "grams": "1", "price_per_gram": "8", "purchased_on": "2026-12-10",
            })
            self.assertEqual(response.status_code, 302)
            with closing(sqlite3.connect(self.database)) as db:
                row = db.execute("SELECT strain_type, provider_id FROM strain WHERE name=?", (name,)).fetchone()
                self.assertEqual(row, (kind, None))
