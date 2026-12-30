"""Textbook layout analysis, spacing inspection, completeness check, and visual verification.

Combines OpenCV geometric analysis, Tesseract TSV word/line bounding boxes, and
targeted cropped-region Gemini Vision verification (only when needed).
"""
import csv
import io
import re
import subprocess
from statistics import median

import cv2
import numpy as np

from app.services.ai import gemini
from .language_support import TESSERACT, resolve_tessdata_dir, resolve_tesseract_cmd

_BULLET_RE = re.compile(r"^\s*(?:[\u2022\u25cf\u25cb\-\*]|\d+[.)]|[a-zA-Z][.)])\s+")
_CAPTION_RE = re.compile(r"^\s*(?:fig(?:ure)?|table|diagram|chart)\s*\d*[:.\-]?", re.IGNORECASE)
_NUMBERED_RE = re.compile(r"^\s*\d+[.)]\s+")


def extract_word_boxes(image, language="en", tesseract_cmd=None, tessdata_dir=None, timeout=30):
    """Run Tesseract TSV to obtain word-level bounding boxes and confidences."""
    cmd = resolve_tesseract_cmd(tesseract_cmd)
    if not cmd:
        return []
    lang_code = TESSERACT.get(language, "eng")
    data_dir = resolve_tessdata_dir(tessdata_dir)
    ok, png = cv2.imencode(".png", image)
    if not ok:
        return []
    args = [cmd, "stdin", "stdout"]
    if data_dir:
        args.extend(["--tessdata-dir", data_dir])
    args.extend(["-l", lang_code, "--oem", "1", "--psm", "3", "-c", "tessedit_create_tsv=1"])
    try:
        proc = subprocess.run(args, input=png.tobytes(), capture_output=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return []
    if proc.returncode != 0:
        return []
    output = proc.stdout.decode("utf-8", errors="replace")
    if "\t" not in (output.splitlines()[0] if output.strip() else ""):
        return []
    boxes = []
    for row in csv.DictReader(io.StringIO(output), delimiter="\t", quoting=csv.QUOTE_NONE):
        word = (row.get("text") or "").strip()
        if not word:
            continue
        try:
            conf = float(row.get("conf", -1))
            left = int(row["left"])
            top = int(row["top"])
            width = int(row["width"])
            height = int(row["height"])
        except (TypeError, ValueError, KeyError):
            continue
        if conf < 0 or width <= 0 or height <= 0:
            continue
        boxes.append({
            "text": word,
            "left": left,
            "top": top,
            "width": width,
            "height": height,
            "conf": conf / 100.0,
            "block": row.get("block_num", "0"),
            "par": row.get("par_num", "0"),
            "line": row.get("line_num", "0"),
        })
    return boxes


def _group_into_lines(boxes):
    """Group word boxes into horizontal text lines by vertical overlap."""
    if not boxes:
        return []
    sorted_boxes = sorted(boxes, key=lambda b: (b["top"], b["left"]))
    lines = []
    for box in sorted_boxes:
        cy = box["top"] + box["height"] / 2.0
        placed = False
        for line in lines:
            l_cy = line["top"] + line["height"] / 2.0
            if abs(cy - l_cy) <= max(box["height"], line["height"]) * 0.6:
                # Keep separate column segments if there is a very wide horizontal gap.
                if box["left"] - (line["right"]) <= max(box["height"], line["height"]) * 4.0:
                    line["words"].append(box)
                    line["left"] = min(line["left"], box["left"])
                    line["top"] = min(line["top"], box["top"])
                    line["right"] = max(line["right"], box["left"] + box["width"])
                    line["bottom"] = max(line["bottom"], box["top"] + box["height"])
                    line["height"] = line["bottom"] - line["top"]
                    placed = True
                    break
        if not placed:
            lines.append({
                "words": [box],
                "left": box["left"],
                "top": box["top"],
                "right": box["left"] + box["width"],
                "bottom": box["top"] + box["height"],
                "height": box["height"],
            })
    for idx, line in enumerate(lines):
        line["words"].sort(key=lambda w: w["left"])
        line["text"] = " ".join(w["text"] for w in line["words"])
        confs = [w["conf"] for w in line["words"] if w.get("conf") is not None]
        line["conf"] = round(sum(confs) / len(confs), 4) if confs else None
        line["id"] = f"line_{idx + 1}"
    return lines


def detect_columns(lines, page_width):
    """Detect column count and assign lines in true reading order."""
    if len(lines) < 3 or not page_width:
        ordered = sorted(lines, key=lambda l: (l["top"], l["left"]))
        return 1, ordered
    mid = page_width / 2.0
    left_col = [l for l in lines if l["right"] < mid + page_width * 0.04]
    right_col = [l for l in lines if l["left"] > mid - page_width * 0.04]
    # True 2-column layout has substantial non-overlapping text on both sides at similar Y.
    if len(left_col) >= 2 and len(right_col) >= 2:
        l_tops = (min(l["top"] for l in left_col), max(l["bottom"] for l in left_col))
        r_tops = (min(l["top"] for l in right_col), max(l["bottom"] for l in right_col))
        overlap = min(l_tops[1], r_tops[1]) - max(l_tops[0], r_tops[0])
        if overlap > 0:
            full_width = [l for l in lines if l not in left_col and l not in right_col]
            ordered = (
                sorted(full_width, key=lambda l: l["top"])
                + sorted(left_col, key=lambda l: l["top"])
                + sorted(right_col, key=lambda l: l["top"])
            )
            return 2, ordered
    ordered = sorted(lines, key=lambda l: (l["top"], l["left"]))
    return 1, ordered


def classify_blocks(lines):
    """Classify lines into heading, caption, list_item, or paragraph and detect duplicates."""
    if not lines:
        return [], [], []
    med_h = median(l["height"] for l in lines) or 20
    blocks = []
    duplicates = []
    seen = {}
    prev_bottom = None

    for line in lines:
        txt = line["text"].strip()
        kind = "paragraph"
        if _CAPTION_RE.match(txt):
            kind = "caption"
        elif _NUMBERED_RE.match(txt):
            kind = "numbered_list"
        elif _BULLET_RE.match(txt):
            kind = "bullet_list"
        elif line["height"] >= med_h * 1.25 or (len(txt) <= 45 and txt.istitle() and not txt.endswith(".")):
            kind = "heading"

        gap = (line["top"] - prev_bottom) if prev_bottom is not None else 0
        new_paragraph = prev_bottom is not None and gap > med_h * 1.4
        prev_bottom = line["bottom"]

        norm = re.sub(r"\s+", " ", txt.lower())
        if len(norm) >= 8 and norm in seen:
            duplicates.append({"line_id": line["id"], "text": txt, "first_line_id": seen[norm]})
        elif len(norm) >= 8:
            seen[norm] = line["id"]

        blocks.append({
            "line_id": line["id"],
            "kind": kind,
            "new_paragraph": new_paragraph,
            "text": txt,
            "bbox": [line["left"], line["top"], line["right"], line["bottom"]],
            "conf": line.get("conf"),
        })

    ordered_parts = []
    for b in blocks:
        if b["new_paragraph"] and ordered_parts:
            ordered_parts.append("")
        ordered_parts.append(b["text"])
    return blocks, duplicates, "\n".join(ordered_parts)


def analyze_spacing(text, lines=None):
    """Detect missing spaces, excessive spaces, merged/broken words, and punctuation spacing."""
    issues = []
    if re.search(r" {2,}", text):
        issues.append({"type": "excessive_spaces", "detail": "Multiple consecutive spaces detected."})
    if re.search(r"\s+[,.;:!?]", text):
        issues.append({"type": "punctuation_spacing", "detail": "Space before punctuation mark."})
    if re.search(r"[,.;:!?][A-Za-z0-9\u0900-\u097f\u0d00-\u0d7f]", text):
        issues.append({"type": "missing_space_after_punctuation", "detail": "Missing space after punctuation."})
    if re.search(r"[a-z]{3,}[A-Z][a-z]{2,}", text):
        issues.append({"type": "merged_words", "detail": "Possible merged words without space."})
    if re.search(r"\b[a-zA-Z]\s+[a-zA-Z]\b", text):
        issues.append({"type": "broken_words", "detail": "Possible broken word fragments."})

    if lines and len(lines) >= 3:
        gaps = [lines[i + 1]["top"] - lines[i]["bottom"] for i in range(len(lines) - 1)
                if lines[i + 1]["top"] > lines[i]["bottom"]]
        if gaps:
            med_gap = median(gaps) or 1
            if any(g > med_gap * 3.0 for g in gaps):
                issues.append({"type": "inconsistent_line_spacing", "detail": "Unusually large vertical gap between lines."})
    return issues


def check_completeness(lines, image_shape, margin_px=6):
    """Identify cut-off lines at page borders or missing/incomplete edges."""
    if not image_shape:
        return {"incomplete": False, "issues": []}
    h, w = image_shape[:2]
    issues = []
    for line in lines:
        if line["left"] <= margin_px:
            issues.append({"type": "cut_off_left", "line_id": line["id"]})
        if line["right"] >= w - margin_px:
            issues.append({"type": "cut_off_right", "line_id": line["id"]})
        if line["top"] <= margin_px:
            issues.append({"type": "cut_off_top", "line_id": line["id"]})
        if line["bottom"] >= h - margin_px:
            issues.append({"type": "cut_off_bottom", "line_id": line["id"]})
    return {"incomplete": bool(issues), "issues": issues}


def _region_quality(crop_gray):
    if crop_gray.size == 0:
        return False, False
    sharp = float(cv2.Laplacian(crop_gray, cv2.CV_64F).var()) >= 35.0
    bright = 45.0 <= float(crop_gray.mean()) <= 245.0
    return sharp, bright


def compare_image_to_text(image, lines, language="en", verify_visual=False, max_crops=3):
    """Compare image ink regions against OCR lines; optionally verify suspicious crops with Gemini Vision."""
    if image is None or not isinstance(image, np.ndarray) or image.size == 0:
        return []
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
    h, w = gray.shape[:2]
    results = []
    crops_sent = 0

    for line in lines:
        conf = line.get("conf")
        suspicious = conf is not None and conf < 0.75
        if not suspicious:
            continue
        x1 = max(0, line["left"] - 8)
        y1 = max(0, line["top"] - 6)
        x2 = min(w, line["right"] + 8)
        y2 = min(h, line["bottom"] + 6)
        crop = gray[y1:y2, x1:x2]
        sharp, bright = _region_quality(crop)
        if not sharp or not bright:
            results.append({
                "line_id": line["id"],
                "original_text": line["text"],
                "suggested_text": line["text"],
                "issue_type": "blurry_or_shadowed",
                "confidence": conf,
                "recommended_action": "reposition_or_add_light",
            })
            continue
        if verify_visual and gemini.enabled() and crops_sent < max_crops:
            ok, jpg = cv2.imencode(".jpg", image[y1:y2, x1:x2], [cv2.IMWRITE_JPEG_QUALITY, 90])
            if ok:
                crops_sent += 1
                vis = gemini.verify_region(jpg.tobytes(), line["text"], language)
                results.append({
                    "line_id": line["id"],
                    "original_text": line["text"],
                    "suggested_text": vis["suggested_text"],
                    "issue_type": vis["issue_type"],
                    "confidence": conf,
                    "recommended_action": "ask_user_to_reposition" if vis["unreadable"]
                    else ("apply_verified_fix" if (not vis["matches"] and vis["sure"]) else "keep_original"),
                })
                continue
        results.append({
            "line_id": line["id"],
            "original_text": line["text"],
            "suggested_text": line["text"],
            "issue_type": "low_confidence",
            "confidence": conf,
            "recommended_action": "verify_text",
        })
    return results


def analyze(image, text, boxes=None, language="en", verify_visual=False):
    """Full layout, spacing, completeness, and image-to-text verification."""
    shape = image.shape if isinstance(image, np.ndarray) else None
    if boxes is None and isinstance(image, np.ndarray):
        boxes = extract_word_boxes(image, language=language)
    lines = _group_into_lines(boxes or [])
    columns, ordered_lines = detect_columns(lines, shape[1] if shape else 0)
    blocks, duplicates, ordered_text = classify_blocks(ordered_lines)
    # Only adopt Tesseract's ordered_text if caller had no text or it matches the same content
    # (prevents overwriting Cloud OCR or mocked OCR text with a separate raw Tesseract pass).
    if text and text.strip():
        import difflib
        sim = difflib.SequenceMatcher(None, text.strip(), ordered_text.strip()).ratio() if ordered_text.strip() else 0.0
        final_text = ordered_text if sim >= 0.75 else text
    else:
        final_text = ordered_text
    spacing_issues = analyze_spacing(final_text, ordered_lines)
    completeness = check_completeness(ordered_lines, shape)
    visual_checks = compare_image_to_text(image, ordered_lines, language=language, verify_visual=verify_visual)

    needs_ai = bool(
        spacing_issues
        or duplicates
        or completeness["incomplete"]
        or any(c["recommended_action"] == "verify_text" for c in visual_checks)
    )
    return {
        "ordered_text": final_text,
        "lines": ordered_lines,
        "blocks": blocks,
        "columns": columns,
        "duplicates": duplicates,
        "spacing_issues": spacing_issues,
        "completeness": completeness,
        "visual_checks": visual_checks,
        "needs_ai_verification": needs_ai,
        "incomplete_page": completeness["incomplete"],
    }
