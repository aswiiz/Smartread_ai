import cv2
import numpy as np

class OCREngine:
    """Subclass (e.g. for cloud OCR). recognize() returns (text, confidence 0-1 or None)."""
    name = "base"
    def supports(self, language): raise NotImplementedError
    def recognize(self, image, language): raise NotImplementedError

def load_image(image):
    if isinstance(image, (bytes, bytearray)):
        image = cv2.imdecode(np.frombuffer(image, np.uint8), cv2.IMREAD_COLOR)
    elif not isinstance(image, np.ndarray):
        image = cv2.imread(str(image))
    if image is None or image.size == 0 or image.dtype != np.uint8:
        raise ValueError("image could not be read")
    return image

def weighted(pairs):
    """Mean of (confidence, text) weighted by text length."""
    n = sum(len(t) for _, t in pairs)
    return sum(c * len(t) for c, t in pairs) / n if n else None
