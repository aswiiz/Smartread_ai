"""Measures how accurately this project reads a labelled dataset (for testing only).

    python -m pip install datasets
    python evaluate_ocr.py                      # 50 Malayalam samples
    python evaluate_ocr.py --limit 200
"""
import argparse
import os
import unicodedata

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "project.settings")
import django

django.setup()

import cv2
import numpy as np

from app.reader.fast import quick_ocr


def edit_distance(a, b):
    row = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        previous, row[0] = row[0], i
        for j, cb in enumerate(b, 1):
            previous, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, previous + (ca != cb))
    return row[-1]


def clean(text):
    text = unicodedata.normalize("NFC", text).replace("\u200c", "").replace("\u200d", "")
    return " ".join(text.split())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", default="ussooraj/OCR-bench-Malayalam")
    parser.add_argument("--language", default="ml", choices=("en", "ml", "hi"))
    parser.add_argument("--limit", type=int, default=50)
    args = parser.parse_args()
    from datasets import load_dataset

    errors = characters = count = 0
    stream = load_dataset(args.dataset, streaming=True)
    for row in next(iter(stream.values())).take(args.limit):
        image = next((v for v in row.values() if hasattr(v, "convert")), None)
        truth = next((row[k] for k in ("text", "ground_truth", "transcription", "label")
                      if isinstance(row.get(k), str)), None)
        if image is None or truth is None:
            raise SystemExit(f"Unknown columns: {list(row)}")
        frame = cv2.cvtColor(np.array(image.convert("RGB")), cv2.COLOR_RGB2BGR)
        # A white border helps Tesseract with tightly cropped lines.
        frame = cv2.copyMakeBorder(frame, 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=(255, 255, 255))
        read, _ = quick_ocr(frame, args.language)
        truth = clean(truth)
        errors += edit_distance(truth, clean(read))
        characters += len(truth)
        count += 1
        print(f"{count}/{args.limit}", end="\r")
    if characters:
        print(f"{count} samples, character accuracy {max(0, 1 - errors / characters):.1%}")


if __name__ == "__main__":
    main()
