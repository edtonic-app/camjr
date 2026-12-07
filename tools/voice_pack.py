"""Builds the tutor's voice pack (the download CamJr offers the first time the voice is turned on).

  python tools/voice_pack.py build/voice        # writes build/voice/files/* and build/voice/camjr-voice-1.zip

Sources, each checked against its SHA-256 before use:
- the Kokoro-82M speech model, 8-bit ONNX export, and its voices (Apache-2.0), from the kokoro-onnx project's release
- British pronunciation dictionaries from misaki 0.9.4 (Apache-2.0), from PyPI
- the model's table of sounds, from kokoro-onnx 0.6.1, from PyPI
The app checks every unpacked file against app/speech/pack.py, so the pack must contain exactly these."""
from __future__ import annotations

import hashlib
import io
import json
import sys
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.speech import pack  # noqa: E402

MODELS = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
SOURCES = {
    "model": (MODELS + "kokoro-v1.0.int8.onnx", "6e742170d309016e5891a994e1ce1559c702a2ccd0075e67ef7157974f6406cb"),
    "voices": (MODELS + "voices-v1.0.bin", "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d"),
}
WHEELS = {"misaki": "0.9.4", "kokoro-onnx": "0.6.1"}
NOTICE = """CamJr tutor voice

Speech model and voices: Kokoro-82M by hexgrad, ONNX export from kokoro-onnx. Apache License 2.0.
Pronunciation dictionaries: misaki by hexgrad. Apache License 2.0.
Licence text: https://www.apache.org/licenses/LICENSE-2.0
"""


def get(url: str) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "CamJr-build"}), timeout=600) as r:  # noqa: S310
        return r.read()


def checked(url: str, sha: str) -> bytes:
    data = get(url)
    got = hashlib.sha256(data).hexdigest()
    if got != sha:
        raise SystemExit(f"{url}: checksum {got} is not the expected {sha}")
    return data


def wheel(name: str, version: str) -> zipfile.ZipFile:
    info = json.loads(get(f"https://pypi.org/pypi/{name}/{version}/json"))
    f = next(u for u in info["urls"] if u["filename"].endswith("py3-none-any.whl"))
    return zipfile.ZipFile(io.BytesIO(checked(f["url"], f["digests"]["sha256"])))


def build(out: Path) -> Path:
    import numpy as np
    files = out / "files"
    files.mkdir(parents=True, exist_ok=True)
    (files / "model.onnx").write_bytes(checked(*SOURCES["model"]))
    voices = np.load(io.BytesIO(checked(*SOURCES["voices"])))
    for name in pack.VOICES:
        (files / f"{name}.bin").write_bytes(voices[name].reshape(-1, 256).astype("<f4").tobytes())
    misaki = wheel("misaki", WHEELS["misaki"])
    for name in ("gb_gold.json", "gb_silver.json"):
        (files / name).write_bytes(misaki.read(f"misaki/data/{name}"))
    vocab = json.loads(wheel("kokoro-onnx", WHEELS["kokoro-onnx"]).read("kokoro_onnx/config.json"))["vocab"]
    (files / "vocab.json").write_bytes(json.dumps(vocab, sort_keys=True).encode("ascii"))
    (files / "NOTICE.txt").write_bytes(NOTICE.encode("ascii"))
    target = out / pack.ASSET
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in sorted(files.iterdir()):
            z.write(p, p.name)
    return target


if __name__ == "__main__":
    target = build(Path(sys.argv[1] if len(sys.argv) > 1 else "build/voice"))
    for p in sorted((target.parent / "files").iterdir()):
        print(f'    "{p.name}": ({p.stat().st_size}, "{hashlib.sha256(p.read_bytes()).hexdigest()}"),')
    print(f"{target}  {target.stat().st_size} bytes")
