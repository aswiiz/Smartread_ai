"""Writes original synthetic test pages to samples/."""
import cv2, numpy as np
from pathlib import Path
PAGES = {"page1": ["Chapter 1: Water", "Water moves in a cycle.", "The sun heats the sea.",
                   "Vapour rises and cools.", "Clouds bring the rain.", "Page 1"],
         "page2": ["Chapter 2: Plants", "Green leaves make food.", "Roots take in minerals.",
                   "Stems carry water upward.", "Flowers produce seeds.", "Page 2"]}
def page(lines):
    img = np.full((900, 700, 3), 235, np.uint8)
    for i, s in enumerate(lines):
        cv2.putText(img, s, (50, 110 + i * 110), cv2.FONT_HERSHEY_SIMPLEX, 1.3, (20, 20, 20), 2, cv2.LINE_AA)
    return img
if __name__ == "__main__":
    out = Path(__file__).resolve().parents[1] / "samples"
    out.mkdir(exist_ok=True)
    for name, lines in PAGES.items():
        cv2.imwrite(str(out / f"{name}.png"), page(lines))
    cv2.imwrite(str(out / "page1_blurred.png"), cv2.GaussianBlur(page(PAGES["page1"]), (21, 21), 0))
