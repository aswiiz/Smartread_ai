import csv, io, subprocess
from threading import Lock
import cv2
from .base import OCREngine, weighted
from .language_support import TESSERACT, resolve_tessdata_dir, resolve_tesseract_cmd, tesseract_languages


def without_background(rows):
    """Removes "letters" that Tesseract sees in cloth, wood or shadows beside the page.

    Words on one line are grouped wherever there is a wide gap. A group is dropped
    when Tesseract is unsure of it, or when it holds no letter or digit at all.
    """
    lines = {}
    for r in rows:
        try:
            word, conf = (r.get("text") or "").strip(), float(r.get("conf"))
            left, width, height = int(r["left"]), int(r["width"]), int(r["height"])
        except (TypeError, ValueError, KeyError):
            continue
        if word and conf >= 30:
            key = (r["block_num"], r["par_num"], r["line_num"])
            lines.setdefault(key, []).append((left, width, height, conf, word, r))
    kept = []
    for words in lines.values():
        usual = sorted(w[2] for w in words)[len(words) // 2]
        groups = [[words[0]]]
        for word in words[1:]:
            last = groups[-1][-1]
            if word[0] - (last[0] + last[1]) > 2 * usual:
                groups.append([])
            groups[-1].append(word)
        for group in groups:
            letters = sum(len(w[4]) for w in group)
            score = sum(w[3] * len(w[4]) for w in group) / letters
            if score >= 65 and any(c.isalnum() for w in group for c in w[4]):
                kept += [w[5] for w in group]
    return kept


class TesseractEngine(OCREngine):
    name = "tesseract"

    def __init__(self, timeout=60, cmd=None, enabled=True, psm=6, tessdata_dir=None):
        self.timeout = timeout
        self._configured_cmd = cmd
        self._configured_tessdata_dir = tessdata_dir
        self.enabled = bool(enabled)
        self.psm = psm
        self._cmd = None
        self._tessdata_dir = None
        self._langs = None
        self._lock = Lock()

    def _ensure_probe(self):
        with self._lock:
            if self._cmd is None:
                self._cmd = resolve_tesseract_cmd(self._configured_cmd)
                self._tessdata_dir = resolve_tessdata_dir(self._configured_tessdata_dir)
                self._langs = tesseract_languages(self._cmd, self._tessdata_dir) if self._cmd else set()

    def refresh(self):
        with self._lock:
            self._cmd = None
            self._tessdata_dir = None
            self._langs = None

    def executable(self):
        self._ensure_probe()
        return self._cmd

    def installed_languages(self):
        self._ensure_probe()
        return set(self._langs or ())

    def is_available(self):
        return self.enabled and self.executable() is not None

    def supports(self, language):
        if not self.enabled or language not in TESSERACT:
            return False
        return TESSERACT[language] in self.installed_languages()

    def recognize(self, image, language):
        if not self.enabled:
            raise RuntimeError("tesseract_disabled")
        cmd = self.executable()
        if not cmd:
            raise RuntimeError("tesseract_executable_not_found")
        lang_code = TESSERACT.get(language)
        if not lang_code:
            raise RuntimeError(f"unsupported_language: {language}")
        if lang_code not in self.installed_languages():
            raise RuntimeError(f"language_model_missing: {lang_code}.traineddata")
        if hasattr(image, "shape") and len(image.shape) >= 2 and 0 < image.shape[1] < 1200:
            image = cv2.resize(image, None, fx=1.5, fy=1.5, interpolation=cv2.INTER_CUBIC)
        ok, png = cv2.imencode(".png", image)
        if not ok:
            raise RuntimeError("could_not_encode_image_for_tesseract")
        args = [cmd, "stdin", "stdout"]
        if self._tessdata_dir:
            args.extend(["--tessdata-dir", self._tessdata_dir])
        args.extend(["-l", lang_code, "--oem", "1", "--psm", str(self.psm), "-c", "tessedit_create_tsv=1"])
        try:
            p = subprocess.run(args, input=png.tobytes(), capture_output=True, timeout=self.timeout)
        except subprocess.TimeoutExpired as exc:
            raise TimeoutError("tesseract_timeout") from exc
        if p.returncode:
            raise RuntimeError(p.stderr.decode(errors="replace")[:300] or "tesseract_failed")
        output = p.stdout.decode("utf-8", errors="replace")
        # Guard against plain-text fallback if TSV columns are absent.
        first_line = output.splitlines()[0] if output.strip() else ""
        if "\t" not in first_line or "conf" not in first_line.lower():
            return output.strip(), None
        rows = csv.DictReader(io.StringIO(output), delimiter="\t", quoting=csv.QUOTE_NONE)
        lines, tops, scores, pairs = {}, {}, {}, []
        for r in without_background(rows) if language == "en" else rows:
            word = (r.get("text") or "").strip()
            raw_conf = r.get("conf")
            if not word or raw_conf is None:
                continue
            try:
                conf = float(raw_conf)
            except ValueError:
                continue
            if conf >= 0:
                key = (int(r["block_num"]), int(r["par_num"]), int(r["line_num"]))
                lines.setdefault(key, []).append(word)
                if r.get("top"):
                    tops[key] = min(int(r["top"]), tops.get(key, int(r["top"])))
                scores.setdefault(key, []).append(conf / 100.0)
                pairs.append((key, conf / 100.0, word))
        # Lines cut off at the edge of the picture come out as nonsense with a low score.
        good = {k for k, v in scores.items() if sum(v) / len(v) >= 0.45}
        if good:
            lines = {k: v for k, v in lines.items() if k in good}
        pairs = [(conf, word) for key, conf, word in pairs if key in lines]
        # A much larger step than usual between two lines is a paragraph break.
        steps = sorted(tops[b] - tops[a] for a, b in zip(lines, list(lines)[1:])
                       if a in tops and b in tops and tops[b] > tops[a])
        usual = steps[(len(steps) - 1) // 2] if steps else 0
        text, prev = "", None
        for key, words in lines.items():
            if prev:
                gap = usual and tops.get(key, 0) - tops.get(prev, 0) > 1.6 * usual
                text += "\n" if key[:2] == prev[:2] and not gap else "\n\n"
            text += " ".join(words)
            prev = key
        return text, weighted(pairs)

    def detect_orientation(self, image):
        """Best-effort OSD orientation angle (0, 90, 180, 270) using Tesseract."""
        cmd = self.executable()
        if not cmd or "osd" not in self.installed_languages():
            return 0
        ok, png = cv2.imencode(".png", image)
        if not ok:
            return 0
        osd_args = [cmd, "stdin", "stdout"]
        if self._tessdata_dir:
            osd_args.extend(["--tessdata-dir", self._tessdata_dir])
        osd_args.extend(["--psm", "0"])
        try:
            p = subprocess.run(
                osd_args,
                input=png.tobytes(),
                capture_output=True,
                timeout=min(15, self.timeout),
            )
        except (OSError, subprocess.SubprocessError):
            return 0
        if p.returncode != 0:
            return 0
        report = p.stdout.decode("utf-8", errors="replace")
        for line in report.splitlines():
            if line.startswith("Orientation confidence:") and float(line.split(":", 1)[1]) < 2.0:
                return 0
        for line in report.splitlines():
            if line.lower().startswith("rotate:"):
                try:
                    angle = int(line.split(":", 1)[1].strip())
                    return angle if angle in (0, 90, 180, 270) else 0
                except ValueError:
                    return 0
        return 0
