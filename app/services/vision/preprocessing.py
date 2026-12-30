import cv2
import numpy as np

def validate(frame):
    if not isinstance(frame, np.ndarray) or frame.size == 0 or frame.dtype != np.uint8:
        raise ValueError("frame must be a non-empty uint8 NumPy array")
    if not (frame.ndim == 2 or (frame.ndim == 3 and frame.shape[2] in (3, 4))):
        raise ValueError("frame must be grayscale, BGR or BGRA")

def to_gray(frame):
    validate(frame)
    if frame.ndim == 2:
        return frame.copy()
    code = cv2.COLOR_BGRA2GRAY if frame.shape[2] == 4 else cv2.COLOR_BGR2GRAY
    return cv2.cvtColor(frame, code)

def resize_width(img, width):
    h, w = img.shape[:2]
    if w == width:
        return img
    return cv2.resize(img, (width, max(1, round(h * width / w))), interpolation=cv2.INTER_AREA)

def crop_page(gray, min_area=0.35):
    """Perspective-correct the largest 4-corner contour; unchanged if none is convincing."""
    edges = cv2.Canny(cv2.GaussianBlur(gray, (5, 5), 0), 50, 150)
    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    for c in sorted(contours, key=cv2.contourArea, reverse=True)[:5]:
        q = cv2.approxPolyDP(c, 0.02 * cv2.arcLength(c, True), True)
        if len(q) != 4 or cv2.contourArea(q) < min_area * gray.size:
            continue
        p = q.reshape(4, 2).astype("float32")
        s, d = p.sum(1), np.diff(p, axis=1).ravel()
        src = np.array([p[s.argmin()], p[d.argmin()], p[s.argmax()], p[d.argmax()]], "float32")
        w = int(max(np.linalg.norm(src[1] - src[0]), np.linalg.norm(src[2] - src[3])))
        h = int(max(np.linalg.norm(src[3] - src[0]), np.linalg.norm(src[2] - src[1])))
        dst = np.array([[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]], "float32")
        return cv2.warpPerspective(gray, cv2.getPerspectiveTransform(src, dst), (w, h))
    return gray

def rotate_image(image, angle):
    """Rotate image clockwise by 0, 90, 180, or 270 degrees."""
    if angle == 90:
        return cv2.rotate(image, cv2.ROTATE_90_CLOCKWISE)
    if angle == 180:
        return cv2.rotate(image, cv2.ROTATE_180)
    if angle == 270:
        return cv2.rotate(image, cv2.ROTATE_90_COUNTERCLOCKWISE)
    return image


def detect_page(frame, min_area=0.25):
    """Detect whether a textbook page is visible (4-corner contour or full-frame paper+text)."""
    gray = to_gray(frame)
    edges = cv2.Canny(cv2.GaussianBlur(gray, (5, 5), 0), 50, 150)
    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    best_ratio = 0.0
    for c in sorted(contours, key=cv2.contourArea, reverse=True)[:5]:
        area = cv2.contourArea(c)
        ratio = float(area / gray.size) if gray.size else 0.0
        q = cv2.approxPolyDP(c, 0.02 * cv2.arcLength(c, True), True)
        if len(q) == 4 and ratio >= min_area:
            return {"detected": True, "method": "contour", "area_ratio": round(ratio, 3)}
        best_ratio = max(best_ratio, ratio)
    # Close-up captures often fill the entire frame with paper and text (no outer page border).
    mean, std = float(gray.mean()), float(gray.std())
    edge_density = float((edges > 0).mean())
    if mean >= 90.0 and std >= 15.0 and edge_density >= 0.003:
        return {"detected": True, "method": "full_frame_text", "area_ratio": 1.0}
    return {"detected": False, "method": "none", "area_ratio": round(best_ratio, 3)}


def adaptive_binarize(gray, block_size=31, c=11):
    """Gentle adaptive thresholding suited for uneven lighting on printed pages."""
    block = block_size if block_size % 2 == 1 else block_size + 1
    return cv2.adaptiveThreshold(
        gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, max(3, block), c
    )


def deskew(gray, limit=6.0, step=0.5):
    """Straightens slightly tilted lines: rows of text are sharpest when level."""
    scale = min(1.0, 800 / max(gray.shape))
    small = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    ink = cv2.adaptiveThreshold(small, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 31, 15)

    def turn(image, angle, **kwargs):
        h, w = image.shape[:2]
        matrix = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
        return cv2.warpAffine(image, matrix, (w, h), **kwargs)

    def sharpness(angle):
        return float(turn(ink, angle).sum(axis=1, dtype="float64").var())

    steps = int(limit / step)
    best = max((i * step for i in range(-steps, steps + 1)), key=sharpness)
    # Turn only for a clear gain; blank or irregular pages stay as they are.
    if not best or sharpness(best) < 1.05 * sharpness(0):
        return gray
    return turn(gray, best, flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def preprocess(
    frame,
    denoise=False,
    enhance=False,
    correct_perspective=False,
    adaptive_threshold=False,
):
    out = to_gray(frame)  # always a copy; the original is untouched
    if correct_perspective:
        out = crop_page(out)
    if denoise:
        out = cv2.fastNlMeansDenoising(out, None, 5)
    if enhance:
        out = cv2.createCLAHE(2.0, (8, 8)).apply(out)
    if adaptive_threshold:
        out = adaptive_binarize(out)
    return out
