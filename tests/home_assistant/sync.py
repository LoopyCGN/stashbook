"""Stage the latest stable upstream ZIP from GitHub release metadata on stdin."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import sys
from urllib.request import urlopen
from zipfile import ZipFile

BUNDLE = Path(__file__).resolve().parents[2] / "integration"
REPO = "LoopyCGN/stashbook-home-assistant"
STABLE = r"(?:0|[1-9][0-9]{0,5})"
VERSION = rf"{STABLE}\.{STABLE}\.{STABLE}"
MAX_SIZE = 2 * 1024 * 1024


def fetch(version, name):
    url = f"https://github.com/{REPO}/releases/download/{version}/{name}"
    with urlopen(url, timeout=30) as response:
        data = response.read(MAX_SIZE + 1)
    if len(data) > MAX_SIZE:
        raise ValueError("Oversized asset")
    return data


def stage(release, folder=BUNDLE):
    version = release["tag_name"]
    if release["draft"] or release["prerelease"] or not re.fullmatch(VERSION, version):
        raise ValueError("Expected a stable integration release")
    filename = f"stashbook-home-assistant-v{version}.zip"
    asset, = (a for a in release["assets"] if a["name"] == filename)
    digest = asset["digest"].removeprefix("sha256:")
    if not re.fullmatch("[0-9a-f]{64}", digest):
        raise ValueError("Invalid asset digest")
    checksum = f"{digest}  {filename}\n"
    lock = folder / "SHA256SUMS"
    previous = None
    if lock.exists():
        old = lock.read_text().split()[1]
        match = re.fullmatch(rf"stashbook-home-assistant-v({VERSION})\.zip", old)
        if not match:
            raise ValueError("Invalid pinned filename")
        previous = folder / old
        if tuple(map(int, version.split("."))) < tuple(map(int, match[1].split("."))):
            raise ValueError("Refusing to downgrade the integration")
        if old == filename:
            if lock.read_text() != checksum or sha256(previous.read_bytes()).hexdigest() != digest:
                raise ValueError("Published asset differs from the pinned release")
            return None

    if checksum.strip() not in fetch(version, "SHA256SUMS").decode().splitlines():
        raise ValueError("Missing or mismatched release checksum")
    data = fetch(version, filename)
    if sha256(data).hexdigest() != digest:
        raise ValueError("ZIP digest mismatch")
    with ZipFile(BytesIO(data)) as archive:
        if sum(item.file_size for item in archive.infolist()) > MAX_SIZE:
            raise ValueError("Oversized integration")
        manifest = json.loads(archive.read("custom_components/stashbook/manifest.json"))
        if manifest["version"] != version or manifest["domain"] != "stashbook":
            raise ValueError("Wrong integration or version")

    folder.mkdir(exist_ok=True)
    (folder / filename).write_bytes(data)
    lock.write_text(checksum)
    if previous:
        previous.unlink()
    return digest


if __name__ == "__main__":
    release = json.load(sys.stdin)
    digest = stage(release)
    if digest:
        print("version=" + release["tag_name"])
        print("sha256=" + digest)
