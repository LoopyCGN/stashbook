from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from tests.home_assistant import sync


class IntegrationReleaseTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    def stage(self, version, *, manifest=None, corrupt=False, bad_sum=False, preview=False):
        stream = BytesIO()
        with ZipFile(stream, "w") as archive:
            archive.writestr("custom_components/stashbook/manifest.json",
                             json.dumps({"domain": "stashbook", "version": manifest or version}))
        data = stream.getvalue()
        digest = sha256(data).hexdigest()
        filename = f"stashbook-home-assistant-v{version}.zip"
        release = {"draft": False, "prerelease": preview, "tag_name": version,
                   "assets": [{"name": filename, "digest": "sha256:" + digest}]}
        checksum = f"{digest}  {filename}\n".encode()
        with patch.object(sync, "fetch", side_effect=[b"" if bad_sum else checksum,
                                                      b"broken" if corrupt else data]):
            return sync.stage(release, self.folder)

    def test_numeric_update_replaces_only_the_pinned_release(self):
        self.stage("1.2.9")
        self.assertTrue(self.stage("1.2.10"))
        self.assertEqual([p.name for p in self.folder.glob("*.zip")],
                         ["stashbook-home-assistant-v1.2.10.zip"])
        with patch.object(sync, "fetch") as fetch:
            digest, name = (self.folder / "SHA256SUMS").read_text().split()
            self.assertIsNone(sync.stage({"tag_name": "1.2.10", "draft": False, "prerelease": False,
                                          "assets": [{"name": name, "digest": "sha256:" + digest}]},
                                         self.folder))
            fetch.assert_not_called()

    def test_refuse_bad_updates_without_overwriting_local_files(self):
        self.stage("1.2.2")
        before = {p.name: p.read_bytes() for p in self.folder.iterdir()}
        for version, changes in [("1.2.1", {}), ("1.2.2", {"manifest": "1.2.0"}),
                                 ("1.2.3-beta", {}), ("1.2.3", {"preview": True}),
                                 ("1.2.3", {"corrupt": True}), ("1.2.3", {"bad_sum": True}),
                                 ("1.2.3", {"manifest": "1.2.1"})]:
            with self.subTest(version=version, changes=changes):
                with self.assertRaises(ValueError):
                    self.stage(version, **changes)
                self.assertEqual(before, {p.name: p.read_bytes() for p in self.folder.iterdir()})
