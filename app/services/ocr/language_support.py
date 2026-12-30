import os, shutil, subprocess
from importlib.util import find_spec
from pathlib import Path

# EasyOCR ships no Malayalam model, so "ml" is Tesseract only.
EASYOCR = {"en": ["en"], "hi": ["hi", "en"]}
TESSERACT = {"en": "eng", "hi": "hin", "ml": "mal"}
LANGUAGES = ("en", "ml", "hi")
REQUIRED_TRAINEDDATA = ("eng", "hin", "mal")
DEFAULT_WINDOWS_TESSERACT_PATHS = (
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
)


def resolve_tesseract_cmd(tesseract_cmd=None):
    """Return a usable Tesseract executable path on Windows/POSIX, or None."""
    candidates = []
    if tesseract_cmd:
        candidates.append(str(tesseract_cmd).strip().strip('"'))
    env_cmd = os.environ.get("TESSERACT_CMD", "").strip().strip('"')
    if env_cmd:
        candidates.append(env_cmd)
    which_cmd = shutil.which("tesseract")
    if which_cmd:
        candidates.append(which_cmd)
    if os.name == "nt":
        candidates.extend(DEFAULT_WINDOWS_TESSERACT_PATHS)
    for candidate in candidates:
        if not candidate:
            continue
        if Path(candidate).is_file():
            return str(Path(candidate))
        found = shutil.which(candidate)
        if found:
            return found
    return None


DEFAULT_PROJECT_TESSDATA = Path(__file__).resolve().parents[2] / "models" / "tessdata"


def resolve_tessdata_dir(tessdata_dir=None):
    """Return a usable tessdata directory (explicit, TESSDATA_PREFIX, or app/models/tessdata)."""
    candidates = []
    if tessdata_dir:
        candidates.append(str(tessdata_dir).strip().strip('"'))
    env_dir = os.environ.get("TESSDATA_PREFIX", "").strip().strip('"')
    if env_dir:
        candidates.append(env_dir)
    candidates.append(str(DEFAULT_PROJECT_TESSDATA))
    for candidate in candidates:
        p = Path(candidate)
        if p.is_dir() and any(p.glob("*.traineddata")):
            return str(p)
    return None


def easyocr_installed():
    return find_spec("easyocr") is not None


def tesseract_languages(tesseract_cmd=None, tessdata_dir=None):
    cmd = resolve_tesseract_cmd(tesseract_cmd)
    if not cmd:
        return set()
    args = [cmd]
    data_dir = resolve_tessdata_dir(tessdata_dir)
    if data_dir:
        args.extend(["--tessdata-dir", data_dir])
    args.append("--list-langs")
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return set()
    if p.returncode != 0:
        return set()
    lines = [line.strip() for line in p.stdout.splitlines() if line.strip()]
    return set(lines[1:]) if len(lines) > 1 else set()


def verify_traineddata(tesseract_cmd=None, tessdata_dir=None):
    """Report Tesseract executable status and eng/hin/mal traineddata availability."""
    cmd = resolve_tesseract_cmd(tesseract_cmd)
    data_dir = resolve_tessdata_dir(tessdata_dir)
    if not cmd:
        return {
            "executable": None,
            "tessdata_dir": data_dir,
            "available": False,
            "languages": set(),
            "traineddata": {code: False for code in REQUIRED_TRAINEDDATA},
            "error": "tesseract_executable_not_found",
        }
    langs = tesseract_languages(cmd, data_dir)
    if not langs:
        return {
            "executable": cmd,
            "tessdata_dir": data_dir,
            "available": True,
            "languages": set(),
            "traineddata": {code: False for code in REQUIRED_TRAINEDDATA},
            "error": "tesseract_list_langs_failed_or_empty",
        }
    return {
        "executable": cmd,
        "tessdata_dir": data_dir,
        "available": True,
        "languages": langs,
        "traineddata": {code: (code in langs) for code in REQUIRED_TRAINEDDATA},
        "error": None,
    }


def availability(tesseract_cmd=None, easyocr_enabled=True, tesseract_enabled=True, tessdata_dir=None):
    """Installed and enabled engines per language. Says nothing about accuracy."""
    tess = tesseract_languages(tesseract_cmd, tessdata_dir) if tesseract_enabled else set()
    easy = easyocr_installed() if easyocr_enabled else False
    return {
        lang: [
            name
            for name, ok in (
                ("easyocr", easy and lang in EASYOCR),
                ("tesseract", TESSERACT[lang] in tess),
            )
            if ok
        ]
        for lang in LANGUAGES
    }
