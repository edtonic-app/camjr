"""The tutor's voice pack: what is in it, whether this computer has it, and fetching it once.

The pack lives in the data folder (not the program folder), so an update does not remove it."""
from __future__ import annotations

import hashlib
import shutil
import urllib.request
import zipfile
from pathlib import Path
from typing import Callable

from app.config import GITHUB_REPO

NAME = "voice-1"                      # a different pack gets a new name; the app never changes one in place
ASSET = f"camjr-{NAME}.zip"
URL = f"https://github.com/{GITHUB_REPO}/releases/download/{NAME}/{ASSET}"
VOICES = ("bf_emma", "bm_george")     # British; Emma is the one used
FILES: dict[str, tuple[int, str]] = {
    "NOTICE.txt": (242, "334ac4f8405618c205e6a34295ce95aae0c3a87154af26cc83e7342c4ae025f7"),
    "bf_emma.bin": (522240, "669fe0647f9dd04fcab92f1439a40eeb4c8b4ab1f82e4996fe3d918ce4a63b73"),
    "bm_george.bin": (522240, "c4b235a4c1f2cd3b939fed08b899ce9385638b763f7b73a59616c4fc9bd6c9bc"),
    "gb_gold.json": (2838552, "29e62f4b60261c88f7f3c2c7811ca3825978948090b72d2b27d565b729282f71"),
    "gb_silver.json": (3663898, "48131e2d92ccc41655f4543e87e0f938e71463eb5a54be7f0693bb712ebb6bce"),
    "model.onnx": (92361271, "6e742170d309016e5891a994e1ce1559c702a2ccd0075e67ef7157974f6406cb"),
    "vocab.json": (1416, "6ac2eb630bdf211ca6271684589933cf7e1934abc785313976a7732fd570dccf"),
}
DOWNLOAD_MB = 70                      # what the learner is told before downloading (66 MB on 7 Dec 2026)
SPACE_MB = 270                        # free space wanted: the download and the unpacked files together


class PackError(Exception):
    pass


def folder(data_dir: Path) -> Path:
    return Path(data_dir) / "voice" / NAME


def installed(where: Path) -> bool:
    """Quick check (names and sizes); the contents were verified when the pack was unpacked."""
    try:
        return all((where / n).stat().st_size == size for n, (size, _) in FILES.items())
    except OSError:
        return False


def download(where: Path, progress: Callable[[int], None] | None = None,
             cancelled: Callable[[], bool] | None = None, url: str = URL, opener=urllib.request.urlopen) -> bool:
    """Fetch, unpack and verify the pack. True when installed, False when cancelled; PackError otherwise.
    Nothing half-done is ever left where `installed` would accept it."""
    where = Path(where)
    work = where.with_name(where.name + ".part")
    try:
        shutil.rmtree(work, ignore_errors=True)
        work.mkdir(parents=True)
        if shutil.disk_usage(work).free < SPACE_MB * 1_000_000:
            raise PackError("There is not enough free space on this computer for the voice.")
        archive = work / ASSET
        req = urllib.request.Request(url, headers={"User-Agent": "CamJr"})
        with opener(req, timeout=60) as r, open(archive, "wb") as f:
            total = int(r.headers.get("Content-Length") or 0)
            done, shown = 0, -1
            while True:
                if cancelled and cancelled():
                    return False
                block = r.read(256 * 1024)
                if not block:
                    break
                f.write(block)
                done += len(block)
                percent = min(99, done * 100 // total) if total else 0
                if progress and percent != shown:
                    shown = percent
                    progress(percent)
        unpacked = work / "files"
        unpacked.mkdir()
        with zipfile.ZipFile(archive) as z:
            for name, (size, sha) in FILES.items():          # only the names we know: nothing else is written
                if cancelled and cancelled():
                    return False
                h, n = hashlib.sha256(), 0
                with z.open(name) as src, open(unpacked / name, "wb") as out:
                    while block := src.read(1024 * 1024):
                        n += len(block)
                        if n > size:
                            break
                        h.update(block)
                        out.write(block)
                if n != size or h.hexdigest() != sha:
                    raise PackError("The download was damaged. Please try again.")
        shutil.rmtree(where, ignore_errors=True)
        unpacked.rename(where)
        return True
    except (zipfile.BadZipFile, KeyError) as exc:
        raise PackError("The download was damaged. Please try again.") from exc
    except OSError as exc:
        raise PackError("The voice could not be downloaded. Check the internet connection and try again.") from exc
    finally:
        shutil.rmtree(work, ignore_errors=True)
