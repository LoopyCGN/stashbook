from io import BytesIO
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

from app import create_app
import sortenbuch


def picture(color="red", format="JPEG"):
    data = BytesIO()
    exif = Image.Exif()
    exif[270] = "private metadata"
    Image.new("RGB", (1920, 960), color).save(data, format=format, exif=exif)
    data.seek(0)
    return data, "photo." + format.lower()


class StrainBookTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.database = str(Path(folder.name) / "test.sqlite3")
        self.config = {"DATABASE": self.database, "TESTING": True}
        self.client = create_app(self.config).test_client()
        self.db = sqlite3.connect(self.database)
        self.addCleanup(self.db.close)
        self.db.executescript("""
            INSERT INTO strain(id, name) VALUES (1, 'Garden'), (2, 'Wald'), (3, 'Zitrone');
            INSERT INTO strain_batch(id, strain_id, code) VALUES (1, 1, 'ALT'), (2, 1, 'NEU'), (3, 2, 'FREMD');
            INSERT INTO purchase(id, strain_id, amount_mg, price_cents, shop, purchased_on, batch_id)
                VALUES (1, 1, 1000, 920, '', '2026-03-01', 1),
                       (2, 1, 2000, 2100, '', '2026-04-04', 2),
                       (3, 1, 1000, 850, '', '2026-04-12', 2);
            INSERT INTO deduction(purchase_id, amount_mg, reason, deducted_on)
                VALUES (1, 1000, 'consumption', '2026-03-03');
        """)
        with self.client.session_transaction() as session:
            session["csrf_token"] = "test"

    def post(self, **fields):
        return self.client.post("/strains/1/ratings", headers={"Accept": "application/json"},
                                data={"csrf_token": "test", "stars-strain-1": "0", "note-strain-1": "", **fields})

    def test_migration_from_half_stars_and_legacy_form(self):
        self.db.executescript("""
            DROP TABLE rating;
            CREATE TABLE rating (strain_id INTEGER UNIQUE, batch_id INTEGER UNIQUE, stars NUMERIC,
                note TEXT, updated_on TEXT, CHECK (stars IS NOT NULL OR note <> ''));
            INSERT INTO rating VALUES (1, NULL, 3.5, 'Alt', '2025-01-01');
            INSERT INTO rating VALUES (NULL, 1, NULL, 'Ohne Sterne', '2025-01-02');
        """)
        create_app(self.config)
        create_app(self.config)
        self.assertEqual(self.db.execute("SELECT stars,note,updated_on FROM rating ORDER BY rowid").fetchall(),
                         [(3.5, "Alt", "2025-01-01"), (None, "Ohne Sterne", "2025-01-02")])
        self.assertEqual(self.post(**{"taste-strain-1": "4,5"}).status_code, 200)
        self.assertEqual(self.post(**{"note-strain-1": "Neu"}).status_code, 200)
        self.assertEqual(self.db.execute("SELECT stars,taste,note FROM rating WHERE strain_id=1").fetchone(),
                         (None, 4.5, "Neu"))
        self.assertEqual(self.post(**{"taste-strain-1": "0"}).status_code, 200)
        self.assertEqual(self.db.execute("SELECT batch_id,updated_on FROM rating").fetchall(), [(1, "2025-01-02")])

    def test_independent_details_and_case_insensitive_tags(self):
        response = self.post(**{
            "smell-strain-1": "3", "quality-strain-1": "4.5", "value-strain-1": "0.5",
            "effect-strain-1": "  A < B ", "tolerance-strain-1": "gut", "repurchase-strain-1": "maybe",
            "tags-strain-1": " Fruchtig, FRUCHTIG,, Süß, süß, <Tag> ",
            "stars-batch-1": "0", "note-batch-1": "", "taste-batch-1": "5", "repurchase-batch-1": "no",
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.db.execute("SELECT stars,smell,quality,value,effect,tolerance,repurchase,tags "
                                         "FROM rating WHERE strain_id=1").fetchone(),
                         (None, 3, 4.5, 0.5, "A < B", "gut", "maybe", "Fruchtig, Süß, <Tag>"))
        self.assertEqual(self.db.execute("SELECT stars,taste,repurchase FROM rating WHERE batch_id=1").fetchone(),
                         (None, 5, "no"))
        page = self.client.get("/").text
        for expected in ('value="A &lt; B"', 'value="süss">Süß', 'data-tag-filter', '&lt;Tag&gt;', 'data-average=""'):
            self.assertIn(expected, page)
        self.assertNotIn("<Tag>", page)

    def test_invalid_changes_roll_back_whole_form(self):
        for invalid in [{"taste-batch-1": "4.1"}, {"quality-strain-1": "6"}, {"smell-strain-1": "-1"},
                        {"effect-batch-1": "a" * 241}, {"tolerance-strain-1": "a" * 241},
                        {"repurchase-strain-1": "other"}, {"tags-batch-1": "no"},
                        {"tags-strain-1": "b" * 241}, {"value-batch-3": "4"},
                        {"photo-batch-3": picture()}, {"photo-batch-1": (BytesIO(b"<svg/>"), "fake.jpg")}]:
            with self.subTest(field=next(iter(invalid))):
                response = self.post(**{"stars-strain-1": "4", "stars-batch-1": "5", "note-batch-1": "", **invalid})
                self.assertEqual(response.status_code, 400)
                for table in ("rating", "photo"):
                    self.assertEqual(self.db.execute(f"SELECT count(*) FROM {table}").fetchone()[0], 0)

    def test_photo_limits_and_csrf(self):
        with patch.object(sortenbuch, "PHOTO_LIMIT", 50):
            self.assertIn("10 MiB", self.post(**{"photo-strain-1": picture()}).json["message"])
        with patch.object(sortenbuch, "REQUEST_LIMIT", 100):
            self.assertIn("24 MiB", self.post(**{"photo-strain-1": picture()}).json["message"])
        self.assertEqual(self.post(**{"csrf_token": "bad", "photo-strain-1": picture()}).status_code, 400)
        self.assertEqual(self.db.execute("SELECT count(*) FROM photo").fetchone()[0], 0)

    def test_photos_are_independent_resized_and_removable(self):
        response = self.post(**{"photo-strain-1": picture(), "photo-batch-2": picture("blue", "PNG"),
                                "stars-batch-2": "0", "note-batch-2": ""})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.db.execute("SELECT count(*) FROM rating").fetchone()[0], 0)
        url = "/photos/%d" % self.db.execute("SELECT id FROM photo WHERE strain_id=1").fetchone()[0]
        for suffix, size in (("", (1600, 800)), ("?size=small", (240, 120))):
            response = self.client.get(url + suffix)
            self.assertEqual(response.mimetype, "image/jpeg")
            self.assertTrue(response.cache_control.no_store)
            with Image.open(BytesIO(response.data)) as image:
                self.assertEqual(image.size, size)
                self.assertFalse(image.getexif())
        first = self.client.get(url).data
        self.assertEqual(self.post(**{"photo-strain-1": picture("green", "WEBP")}).status_code, 200)
        self.assertNotEqual(first, self.client.get(url).data)
        self.assertEqual(self.post(**{"photo-strain-1": picture(), "removephoto-strain-1": "1"}).status_code, 400)
        self.assertEqual(self.post(**{"removephoto-strain-1": "1"}).status_code, 200)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.db.execute("SELECT batch_id FROM photo").fetchall(), [(2,)])

    def test_batch_comparison_includes_empty_and_repeat_purchases(self):
        self.post(**{"stars-batch-1": "4.5", "note-batch-1": "Ernte", "repurchase-batch-1": "yes",
                     "photo-batch-1": picture(), "taste-batch-1": "3.5"})
        page = self.client.get("/?ansicht=chargen&sorte=1").text
        for expected in ("Aufgebraucht", "ALT", "NEU", "01.03.2026", "04.04.2026", "12.04.2026", "9,20 €/g",
                         "10,50 €/g", "8,50 €/g", "4,5", "3,5", "Ernte", "Ja", "/photos/"):
            self.assertIn(expected, page)
        self.assertNotIn("FREMD", page)
        self.assertEqual(page.count('class="compare-lot"'), 3)
        self.assertLess(page.index("NEU"), page.index("ALT"))

    def test_strain_comparison_selection_units_and_language(self):
        self.post(**{"tags-strain-1": "Frisch", "repurchase-strain-1": "maybe", "value-strain-1": "4.5"})
        with self.db:
            self.db.execute("INSERT INTO preferences(id,currency,weight_unit,language,coverage_days,stats_period,revision) "
                            "VALUES (1,'USD','mg','de',30,'30',1)")
        url = "/?ansicht=vergleich&sorte=3&sorte=1"
        page = self.client.get(url + "&lang=en", follow_redirects=True).text
        for text in ("Strain comparison", "Maybe", "Value for money", "4.5", "Frisch", "12/04/2026", "0.00850 $/mg"):
            self.assertIn(text, page)
        self.assertLess(page.index("Zitrone"), page.index("Garden"))
        self.assertNotIn("Wald", page)
        es = self.client.get(url + "&sorte=2&lang=es", follow_redirects=True).text
        self.assertIn("Quizá", es)
        self.assertIn("Wald", es)
        self.assertEqual(self.client.get(url + "&sorte=999").status_code, 404)
        self.assertEqual(self.client.get("/?ansicht=vergleich&sorte=1&sorte=1").status_code, 302)
