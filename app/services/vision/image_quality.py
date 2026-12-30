import cv2
from .preprocessing import to_gray, resize_width

def blur(frame, cfg):
    g = resize_width(to_gray(frame), cfg.analysis_width)
    v = float(cv2.Laplacian(g, cv2.CV_64F).var())
    return {"success": True, "value": v, "threshold": cfg.blur_threshold,
            "is_sharp": v >= cfg.blur_threshold, "error": None}

def brightness(frame, cfg):
    g = to_gray(frame)
    mean, std = float(g.mean()), float(g.std())
    status = "ok"
    if std < cfg.min_contrast:
        if mean < cfg.dark_mean: status = "too_dark"
        elif mean > cfg.bright_mean: status = "too_bright"
        else: status = "low_contrast"
    return {"success": True, "mean": mean, "contrast": std, "status": status,
            "acceptable": status in ("ok", "low_contrast"), "error": None}


def shadow_and_tilt(frame):
    """Detect heavy uneven shadows across a 3x3 grid and severe page tilt."""
    g = resize_width(to_gray(frame), 480)
    h, w = g.shape[:2]
    cells = [
        float(g[r * (h // 3):(r + 1) * (h // 3), c * (w // 3):(c + 1) * (w // 3)].mean())
        for r in range(3) for c in range(3)
    ]
    heavy_shadow = (max(cells) - min(cells)) > 95.0 and min(cells) < 65.0

    edges = cv2.Canny(cv2.GaussianBlur(g, (5, 5), 0), 50, 150)
    lines = cv2.HoughLinesP(edges, 1, 3.14159265 / 180, threshold=60,
                            minLineLength=max(40, w // 6), maxLineGap=15)
    tilted = False
    if lines is not None and len(lines) >= 3:
        import math
        angles = []
        for x1, y1, x2, y2 in lines.reshape(-1, 4)[:20]:
            if abs(int(x2) - int(x1)) > abs(int(y2) - int(y1)):
                ang = abs(math.degrees(math.atan2(int(y2) - int(y1), int(x2) - int(x1))))
                angles.append(ang)
        if angles:
            angles.sort()
            med = angles[len(angles) // 2]
            tilted = 12.0 < med < 45.0
    return {"heavy_shadow": heavy_shadow, "tilted": tilted}

def calibrate_blur(sharp, blurred, cfg):
    """Suggest a threshold from sample frames of the actual camera."""
    lo = min(blur(f, cfg)["value"] for f in sharp)
    hi = max(blur(f, cfg)["value"] for f in blurred)
    if lo <= hi:
        raise ValueError(f"samples overlap (sharp min {lo:.1f}, blurred max {hi:.1f})")
    return (lo * hi) ** 0.5 if hi > 0 else lo / 2
