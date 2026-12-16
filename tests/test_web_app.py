from datetime import date
from io import BytesIO
import json
from pathlib import Path
import re
import tempfile
import unittest

from PIL import Image

from app import create_app


class WebAppTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        database = str(Path(folder.name) / "test.sqlite3")
        self.client = create_app({"DATABASE": database, "TESTING": True}).test_client()

    def check_browser_access(self, origin):
        for path in ("/", "/admin", "/statistiken"):
            page = self.client.get(path, base_url=origin)
            self.assertEqual(page.status_code, 200)
            html = page.get_data(as_text=True)
            self.assertIn('src="/static/theme.js"', html)
            self.assertIn('src="/static/install.js"', html)
            self.assertEqual('rel="manifest"' in html, origin.startswith("https:"))
            if path == "/admin":
                before, form = html.split('<form method="post" action="/admin"')
                for value in ("light", "dark", "system"):
                    self.assertIn(f'name="theme" value="{value}"', before)
                self.assertNotIn('name="theme"', form)

        with self.client.session_transaction(base_url=origin) as session:
            token = session["csrf_token"]
        purchase = self.client.post("/purchases", base_url=origin, data={
            "csrf_token": token, "strain_choice": "manual", "manual_name": "Testgarten",
            "grams": "2", "price": "10", "purchased_on": date.today().isoformat(),
        }, follow_redirects=True)
        self.assertIn("Testgarten", purchase.get_data(as_text=True))
        self.assertEqual(purchase.request.host_url, origin + "/")
        report = self.client.get("/statistiken?ansicht=sorten", base_url=origin)
        self.assertIn("Testgarten", report.get_data(as_text=True))
        admin = self.client.post("/admin", base_url=origin, data={
            "csrf_token": token, "revision": "0", "currency": "EUR", "weight_unit": "g",
            "language": "de", "coverage_days": "30", "stats_period": "7",
        }, follow_redirects=True)
        self.assertEqual(admin.request.host_url, origin + "/")
        self.assertIn('name="revision" value="1"', admin.get_data(as_text=True))

    def test_http_without_installation(self):
        self.check_browser_access("http://stashbook.test:8080")

    def test_https_without_installation(self):
        self.check_browser_access("https://stashbook.test")

    def check_png(self, url, size):
        with self.client.get(url) as response:
            self.assertEqual(response.mimetype, "image/png")
            with Image.open(BytesIO(response.data)) as image:
                self.assertEqual(image.size, size)
                self.assertNotIn("A", image.getbands())
                image.verify()

    def test_manifest_and_launch_images(self):
        html = self.client.get("/", base_url="https://stashbook.test").get_data(as_text=True)
        folder = "/static/app/"
        manifest = folder + "stashbook.webmanifest"
        self.assertIn(f'rel="manifest" href="{manifest}"', html)
        with self.client.get(manifest) as response:
            self.assertEqual(response.mimetype, "application/manifest+json")
            app = json.loads(response.data)
        self.assertEqual(app["start_url"], "/")
        self.assertEqual(app["scope"], "/")
        self.assertEqual(app["display"], "standalone")
        self.assertTrue({"192x192", "512x512"} <= {icon["sizes"] for icon in app["icons"]})
        for icon in app["icons"]:
            self.check_png(folder + icon["src"], tuple(map(int, icon["sizes"].split("x"))))
        self.assertIn('rel="apple-touch-icon" sizes="180x180" href="/static/app/icon-180.png"', html)
        self.check_png(folder + "icon-180.png", (180, 180))
        images = re.findall(r'href="(/static/app/start-(\d+)x(\d+)\.png)"', html)
        self.assertTrue(images)
        for url, width, height in images:
            self.check_png(url, (int(width), int(height)))

    def test_worker_contains_only_generic_localized_fallback(self):
        self.client.get("/")
        with self.client.session_transaction() as session:
            token = session["csrf_token"]
        self.client.post("/purchases", data={
            "csrf_token": token, "strain_choice": "manual", "manual_name": "Privater Eintrag",
            "grams": "1", "price": "10", "purchased_on": date.today().isoformat(),
        })
        worker = self.client.get("/sw.js")
        self.assertEqual(worker.mimetype, "text/javascript")
        self.assertTrue(worker.cache_control.private and worker.cache_control.no_cache)
        self.assertIn("Cookie", worker.vary)
        script = worker.get_data(as_text=True)
        self.assertIn("Server nicht erreichbar", script)
        self.assertNotIn(token, script)
        self.assertNotIn("Privater Eintrag", script)
        self.client.get("/?lang=en")
        self.assertIn(b"Server unreachable", self.client.get("/sw.js").data)
