"""Download AI4Bharat Indic-TTS checkpoints (about 1.4 GB per language).
Usage: python scripts/download_indic.py ml hi en"""
import json, shutil, sys, tempfile, zipfile
from pathlib import Path
import requests

BASE = "https://github.com/AI4Bharat/Indic-TTS/releases/download/v1-checkpoints-release"
ROOT = Path(__file__).resolve().parents[1] / "models" / "indic"


def fix_paths(folder):
    """The shipped config points at the authors' speakers file; point it at ours."""
    path = folder / "fastpitch" / "config.json"
    config = json.loads(path.read_text(encoding="utf-8"))
    speakers = str(folder / "fastpitch" / "speakers.pth")
    for section in (config, config.get("model_args", {})):
        if section.get("speakers_file"):
            section["speakers_file"] = speakers
    path.write_text(json.dumps(config, indent=2), encoding="utf-8")


def install(language):
    with tempfile.TemporaryDirectory() as tmp:
        archive = Path(tmp) / "model.zip"
        print(f"Downloading {language}.zip ...")
        with requests.get(f"{BASE}/{language}.zip", stream=True, timeout=60) as r:
            r.raise_for_status()
            with archive.open("wb") as f:
                for chunk in r.iter_content(1 << 20):
                    f.write(chunk)
        with zipfile.ZipFile(archive) as z:
            z.extractall(Path(tmp) / "x")
        found = next((p.parent for p in (Path(tmp) / "x").rglob("fastpitch")
                      if (p.parent / "hifigan").is_dir()), None)
        if not found:
            sys.exit("Unexpected archive layout; see the Indic-TTS release page.")
        target = ROOT / language
        shutil.rmtree(target, ignore_errors=True)
        ROOT.mkdir(parents=True, exist_ok=True)
        shutil.move(str(found), str(target))
    fix_paths(target)
    print(f"Installed {target}")


if __name__ == "__main__":
    wanted = sys.argv[1:] or ["ml"]
    if not set(wanted) <= {"en", "ml", "hi"}:
        sys.exit("Languages: en ml hi")
    for code in wanted:
        install(code)
