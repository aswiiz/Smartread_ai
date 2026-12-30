import re, time, uuid, wave
from pathlib import Path
from ..ocr.normalization import normalize

def prepare_text(text):
    t = normalize(text)
    t = re.sub(r"(?<=[A-Za-z])-\n(?=[a-z])", "", t)
    return re.sub(r"(?<!\n)\n(?!\n)", " ", t)

def chunk(text, limit=1500):
    """Split at paragraph, sentence, clause, then word boundaries; never inside a word."""
    out = []
    for para in filter(None, text.split("\n\n")):
        cur = ""
        for sent in re.split(r"(?<=[.!?।॥])\s+", para):
            parts = [sent]
            if len(sent) > limit:
                parts = re.split(r"(?<=[,;:])\s+", sent)
            parts = [w for p in parts for w in (p.split() if len(p) > limit else [p])]
            for p in parts:
                if cur and len(cur) + len(p) + 1 > limit:
                    out.append(cur); cur = p
                else:
                    cur = f"{cur} {p}".strip()
        if cur:
            out.append(cur)
    return out

def new_path(directory, extension):
    d = Path(directory); d.mkdir(parents=True, exist_ok=True)
    return d / f"audio_{uuid.uuid4().hex}.{extension}"

def validate_audio(path):
    p = Path(path)
    head = p.read_bytes()[:4] if p.exists() else b""
    ok = head[:4] == b"RIFF" or head[:3] == b"ID3" or (len(head) > 1 and head[0] == 0xFF and head[1] & 0xE0 == 0xE0)
    if not ok or p.stat().st_size < 100:
        raise RuntimeError("provider produced no valid audio")

def concatenate(parts, target):
    if str(target).endswith(".wav"):
        with wave.open(str(target), "wb") as out:
            for i, p in enumerate(parts):
                with wave.open(str(p), "rb") as w:
                    if i == 0: out.setparams(w.getparams())
                    out.writeframes(w.readframes(w.getnframes()))
    else:
        Path(target).write_bytes(b"".join(Path(p).read_bytes() for p in parts))

def cleanup(directory, max_age_seconds=3600):
    n = 0
    for p in Path(directory).glob("audio_*"):
        if time.time() - p.stat().st_mtime > max_age_seconds:
            p.unlink(missing_ok=True); n += 1
    return n
