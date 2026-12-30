from threading import Lock
from .base import OCREngine, weighted
from .language_support import EASYOCR, easyocr_installed


class EasyOCREngine(OCREngine):
    name = "easyocr"

    def __init__(self, gpu=False, model_dir=None, download=False, enabled=True):
        self.enabled = bool(enabled)
        self.args = dict(gpu=gpu, download_enabled=download, model_storage_directory=model_dir, verbose=False)
        self._readers, self._lock = {}, Lock()

    def is_available(self):
        return self.enabled and easyocr_installed()

    def supports(self, language):
        return self.is_available() and language in EASYOCR

    def recognize(self, image, language):
        if not self.enabled:
            raise RuntimeError("easyocr_disabled")
        if language not in EASYOCR:
            raise RuntimeError(f"language_not_supported_by_easyocr: {language}")
        with self._lock:  # one load per language; inference is serialised and reused
            if language not in self._readers:
                import easyocr
                self._readers[language] = easyocr.Reader(EASYOCR[language], **self.args)
            found = self._readers[language].readtext(image)
        items = sorted(
            (
                sum(p[1] for p in b) / 4,
                min(p[0] for p in b),
                max(p[1] for p in b) - min(p[1] for p in b),
                t,
                c,
            )
            for b, t, c in found
        )
        lines = []
        for it in items:
            if lines and it[0] - lines[-1][0][0] < 0.6 * it[2]:
                lines[-1].append(it)
            else:
                lines.append([it])
        text, prev = "", None
        for ln in lines:
            if prev is not None:
                text += "\n\n" if ln[0][0] - prev > 2 * ln[0][2] else "\n"
            text += " ".join(i[3] for i in sorted(ln, key=lambda i: i[1]))
            prev = ln[0][0]
        return text, weighted([(i[4], i[3]) for i in items])

    def close(self):
        with self._lock:
            self._readers.clear()
