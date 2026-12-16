import csv
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from strain_provider import ProviderError, search


class StrainProviderTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        root = Path(self.tempdir.name)
        self.kushy = root / "kushy.csv"
        self.apotheke = root / "apothekenprodukte.csv"
        self.write(self.kushy, ("id", "name"), [
            ("12", "Gelato #33"),
            ("13", "Blue Dream"),
        ])
        self.write(self.apotheke, ("id", "name", "aliases"), [
            ("pedanios-22-1", "Pedanios 22/1", "Pedanios 22 1|Aurora 22/1"),
            ("gelato-product", "Gelato 33", "Gelato #33|Gelato Dreiunddreißig"),
        ])
        self.paths = patch(
            "strain_provider.KUSHY_CSV", self.kushy
        ), patch("strain_provider.APOTHEKE_CSV", self.apotheke)
        for path_patch in self.paths:
            path_patch.start()
        self.addCleanup(lambda: [path_patch.stop() for path_patch in reversed(self.paths)])
        self.addCleanup(self.tempdir.cleanup)

    @staticmethod
    def write(path, fields, rows):
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(fields)
            writer.writerows(rows)

    def test_exact_names_aliases_and_stable_ids(self):
        self.assertEqual(search("gelato 33")[0], {
            "name": "Gelato #33",
            "provider_id": "kushy:12",
            "source": "Kushy",
        })
        self.assertEqual(search("Aurora 22/1")[0], {
            "name": "Pedanios 22/1",
            "provider_id": "apotheke:pedanios-22-1",
            "source": "DE-Apothekenprodukt",
        })

    def test_case_punctuation_prefix_and_token_matching_are_ranked(self):
        results = search("PEDANIOS 22 1")
        self.assertEqual(results[0]["provider_id"], "apotheke:pedanios-22-1")
        self.assertEqual(search("gelato #33")[0]["provider_id"], "kushy:12")

    def test_same_name_from_two_sources_is_not_deduplicated(self):
        results = search("gelato 33")
        self.assertEqual(
            [result["provider_id"] for result in results],
            ["kushy:12", "apotheke:gelato-product"],
        )
        self.assertEqual(results[1]["source"], "DE-Apothekenprodukt")

    def test_optional_user_csv_is_namespaced(self):
        local = Path(self.tempdir.name) / "local.csv"
        self.write(local, ("id", "name", "aliases"), [("home-1", "Home Gelato", "Gelato zuhause")])
        with patch.dict(os.environ, {"STASHBOOK_PHARMACY_CSV": str(local)}):
            result = search("gelato zuhause")
        self.assertEqual(result, [{
            "name": "Home Gelato",
            "provider_id": "apotheke-lokal:home-1",
            "source": "Eigene Apothekenliste",
        }])

    def test_optional_user_csv_errors_are_not_hidden(self):
        with patch.dict(os.environ, {"STASHBOOK_PHARMACY_CSV": str(Path(self.tempdir.name) / "gone.csv")}):
            with self.assertRaises(ProviderError):
                search("gelato")

    def test_blank_and_unknown_queries(self):
        self.assertEqual(search("  ... "), [])
        self.assertEqual(search("not in either catalogue"), [])

    def test_result_limit_is_bounded(self):
        rows = [(str(number), f"Same Name {number}") for number in range(20)]
        self.write(self.kushy, ("id", "name"), rows)
        self.assertEqual(len(search("same name")), 15)


if __name__ == "__main__":
    unittest.main()
