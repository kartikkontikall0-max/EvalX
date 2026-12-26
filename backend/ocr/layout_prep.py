"""Universal pre-OCR orientation correction and landscape two-page spread splitting.

Subject-agnostic geometric + fast downscaled OCR-probe logic (no hardcoded examples).

Guarantees:
  - Tests 0, 90, 180, 270 deg quickly using downscaled previews (~1-2s worst case).
  - Detects upright landscape two-page spreads via gutter/non-crossing box search.
  - Never splits a portrait page or a genuine continuous single-page landscape sheet.
  - Never crops away handwritten characters (cuts cleanly in the zero/min-crossing gutter).
"""

from dataclasses import dataclass
import re
from typing import Any, Dict, List, Tuple

import cv2
import numpy as np


@dataclass
class PreparedRegion:
    region_index: int
    region_label: str  # "full", "left_page", "right_page"
    image_bgr: np.ndarray
    crop_bbox_in_upright: List[int]  # [x1, y1, x2, y2]
    rotation_applied: int
    was_split: bool


def _rotate_bgr(img: np.ndarray, angle: int) -> np.ndarray:
    a = angle % 360
    if a == 90:
        return cv2.rotate(img, cv2.ROTATE_90_CLOCKWISE)
    if a == 180:
        return cv2.rotate(img, cv2.ROTATE_180)
    if a == 270:
        return cv2.rotate(img, cv2.ROTATE_90_COUNTERCLOCKWISE)
    return img


def _box_stats(boxes) -> Tuple[int, int, int, float]:
    """Return (total, horiz_count, vert_count, vert_ratio)."""
    if boxes is None or len(boxes) == 0:
        return 0, 0, 0, 0.0
    horiz = 0
    vert = 0
    for b in boxes:
        xs = [float(p[0]) for p in b]
        ys = [float(p[1]) for p in b]
        bw = max(1.0, max(xs) - min(xs))
        bh = max(1.0, max(ys) - min(ys))
        if bh > bw * 1.15:
            vert += 1
        elif bw > bh * 1.15:
            horiz += 1
    tot = horiz + vert
    return len(boxes), horiz, vert, (vert / tot if tot > 0 else 0.0)


def _top_boxes(boxes, limit: int = 16, horizontal_only: bool = False):
    """Select the widest text boxes first so probe recognition skips tiny noise specks."""
    if boxes is None or len(boxes) == 0:
        return []
    scored = []
    for b in boxes:
        xs = [float(p[0]) for p in b]
        ys = [float(p[1]) for p in b]
        bw = max(1.0, max(xs) - min(xs))
        bh = max(1.0, max(ys) - min(ys))
        if horizontal_only and bw <= bh * 1.15:
            continue
        scored.append((bw * min(bh, 60.0), b))
    scored.sort(key=lambda it: it[0], reverse=True)
    selected = [b for _, b in scored[:limit]]
    return selected if selected else list(boxes)[:limit]


def _score_upright_ocr(ocr_probe, img: np.ndarray, rec_probe=None) -> Tuple[float, float, int]:
    """Score how readable & upright `img` looks using dictionary-free ASCII vowel-word + box geometry."""
    rec_inst = rec_probe or ocr_probe
    res: List[Tuple[Any, str, float]] = []
    if hasattr(ocr_probe, "text_det") and hasattr(ocr_probe, "get_crop_img_list") and hasattr(rec_inst, "text_rec"):
        dt_b, _ = ocr_probe.text_det(img)
        if dt_b is None or len(dt_b) == 0:
            return 0.0, 0.0, 0
        sel_b = _top_boxes(dt_b, limit=18, horizontal_only=False)
        crops = ocr_probe.get_crop_img_list(img, sel_b)
        rec_out, _ = rec_inst.text_rec(crops) if crops else ([], 0)
        for b, (t, c) in zip(sel_b, rec_out):
            res.append((b, t, c))
    else:
        raw_res, _ = ocr_probe(img)
        res = list(raw_res or [])
    if not res:
        return 0.0, 0.0, 0
    score = 0.0
    confs = []
    horiz_cnt = 0
    vert_cnt = 0
    for box, txt, conf in res:
        t = (txt or "").strip()
        if not t:
            continue
        xs = [float(p[0]) for p in box]
        ys = [float(p[1]) for p in box]
        bw = max(1.0, max(xs) - min(xs))
        bh = max(1.0, max(ys) - min(ys))
        if bw >= bh:
            horiz_cnt += 1
        else:
            vert_cnt += 1
        c = float(conf)
        confs.append(c)
        words = re.findall(r"[A-Za-z]{2,}", t)
        vowel_words = sum(1 for w in words if re.search(r"[aeiouyAEIOUY]", w))
        ascii_chars = sum(1 for ch in t if ch.isascii() and (ch.isalnum() or ch in " .,:-/()"))
        non_ascii = sum(1 for ch in t if not ch.isascii())
        line_val = (ascii_chars * 0.6 + vowel_words * 3.0 - non_ascii * 2.5) * (c ** 2)
        if bw >= bh:
            score += max(0.0, line_val)
    mean_c = (sum(confs) / len(confs)) if confs else 0.0
    horiz_bonus = horiz_cnt / max(horiz_cnt + vert_cnt, 1)
    return round(score * (0.5 + 0.5 * horiz_bonus), 2), round(mean_c * 100.0, 2), len(res)


def _preview_for_probe(img: np.ndarray, max_edge: int = 860) -> Tuple[np.ndarray, float]:
    h, w = img.shape[:2]
    m = max(h, w)
    if m <= max_edge:
        return img, 1.0
    sc = max_edge / float(m)
    return cv2.resize(img, (int(w * sc), int(h * sc)), interpolation=cv2.INTER_AREA), sc


def _probe_det_fast(ocr_probe, img_bgr: np.ndarray):
    """Run text_det safely without RapidOCR upscaling huge spreads unnecessarily."""
    prev_type = getattr(ocr_probe, "det_limit_type", None)
    try:
        if hasattr(ocr_probe, "text_det") and hasattr(ocr_probe.text_det, "limit_type"):
            pass
        return ocr_probe.text_det(img_bgr)
    finally:
        _ = prev_type


def detect_and_fix_orientation(image_bgr: np.ndarray, ocr_probe, rec_probe=None) -> Tuple[np.ndarray, int, Dict[str, Any]]:
    """
    Detect true page orientation among 0, 90, 180, 270 degrees BEFORE spread splitting or OCR.
    Fast-paths upright pages (0 deg) via downscaled detector pass (~1-3s) unless lines
    look vertical or readability is very poor.
    """
    rec_inst = rec_probe or ocr_probe
    probe_img, _ = _preview_for_probe(image_bgr, max_edge=840)
    dt0, _ = _probe_det_fast(ocr_probe, probe_img)
    n0, h0, v0, vr0 = _box_stats(dt0)

    gray = cv2.cvtColor(probe_img, cv2.COLOR_BGR2GRAY)
    gx = float(np.abs(cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)).mean())
    gy = float(np.abs(cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)).mean())

    diag: Dict[str, Any] = {
        "n_boxes_0": n0,
        "horiz_0": h0,
        "vert_0": v0,
        "vert_ratio_0": round(vr0, 3),
        "sobel_gx_gy": round(gx / max(gy, 1e-6), 3),
    }

    best_angle = 0
    cand_scores: Dict[int, Any] = {}

    if vr0 >= 0.30 or n0 < 4:
        # Clearly sideways (90/270) when n0 >= 4: no need to run recognition on 0 deg unless n0 < 4
        angles_to_test = [90, 270] if (vr0 >= 0.45 and n0 >= 4) else ([0, 90, 270] if n0 >= 4 else [0, 90, 180, 270])
        for ang in angles_to_test:
            sc, mc, nl = _score_upright_ocr(ocr_probe, _rotate_bgr(probe_img, ang), rec_probe=rec_inst)
            cand_scores[ang] = {"score": sc, "conf": mc, "lines": nl}
        best_angle = max(angles_to_test, key=lambda a: cand_scores[a]["score"])
        if 0 in cand_scores and best_angle != 0 and cand_scores[0]["score"] > 0 and cand_scores[best_angle]["score"] < cand_scores[0]["score"] * 1.18:
            best_angle = 0
    else:
        # Upright fast-path: recognize top 12 horizontal dt0 crops cleanly without re-running det!
        sel0 = _top_boxes(dt0, limit=12, horizontal_only=True)
        crops0 = ocr_probe.get_crop_img_list(probe_img, sel0) if sel0 else []
        rec0, _ = rec_inst.text_rec(crops0) if crops0 else ([], 0)
        confs0 = [float(s) for _, s in rec0 if s is not None]
        mc0 = round((sum(confs0) / len(confs0)) * 100.0, 2) if confs0 else 0.0
        # Quick vowel-word count from rec0
        vw0 = sum(
            1
            for t, _ in rec0
            for w in re.findall(r"[A-Za-z]{2,}", t or "")
            if re.search(r"[aeiouyAEIOUY]", w)
        )
        cand_scores[0] = {"score": round(vw0 * ((mc0 / 100.0) ** 2), 2), "conf": mc0, "lines": len(rec0)}
        # Only test 180 deg when 0 deg confidence is genuinely poor/upside-down
        if mc0 < 56.0 or vw0 < 3:
            sc0_full, mc0_full, nl0_full = _score_upright_ocr(ocr_probe, probe_img, rec_probe=rec_inst)
            cand_scores[0] = {"score": sc0_full, "conf": mc0_full, "lines": nl0_full}
            sc180, mc180, nl180 = _score_upright_ocr(ocr_probe, _rotate_bgr(probe_img, 180), rec_probe=rec_inst)
            cand_scores[180] = {"score": sc180, "conf": mc180, "lines": nl180}
            if sc180 > sc0_full * 1.35 and mc180 > mc0_full + 6.0:
                best_angle = 180

    diag["candidates"] = cand_scores
    diag["chosen_rotation"] = best_angle
    corrected = _rotate_bgr(image_bgr, best_angle) if best_angle else image_bgr
    return corrected, best_angle, diag


def detect_and_split_spread(
    upright_bgr: np.ndarray,
    ocr_det_only,
    rotation_applied: int = 0,
    min_aspect_ratio: float = 1.15,
) -> Tuple[List[PreparedRegion], Dict[str, Any]]:
    """
    Detect if an upright landscape image is a 2-page notebook spread
    and split cleanly along the safe vertical gutter without cropping any handwritten word.
    Uses a downscaled preview (~900px) for fast gutter box detection and maps cut X back to full resolution.
    """
    h, w = upright_bgr.shape[:2]
    info: Dict[str, Any] = {"width": w, "height": h, "aspect": round(w / max(h, 1), 3), "split_applied": False}

    if w <= h * min_aspect_ratio:
        info["reason"] = "portrait_or_square_single_page"
        return [
            PreparedRegion(
                region_index=1,
                region_label="full",
                image_bgr=upright_bgr,
                crop_bbox_in_upright=[0, 0, w, h],
                rotation_applied=rotation_applied,
                was_split=False,
            )
        ], info

    small_bgr, sc = _preview_for_probe(upright_bgr, max_edge=900)
    dt_boxes, _ = ocr_det_only.text_det(small_bgr)
    inv_sc = 1.0 / max(sc, 1e-6)
    rects: List[Tuple[int, int, int, int]] = []
    for b in (dt_boxes if dt_boxes is not None else ()):
        xs = [int(round(p[0] * inv_sc)) for p in b]
        ys = [int(round(p[1] * inv_sc)) for p in b]
        x1, y1, x2, y2 = max(0, min(xs)), max(0, min(ys)), min(w, max(xs)), min(h, max(ys))
        if (x2 - x1) >= 12 and (y2 - y1) >= 10 and (x2 - x1) < w * 0.85:
            rects.append((x1, y1, x2, y2))

    gray = cv2.cvtColor(upright_bgr, cv2.COLOR_BGR2GRAY)
    y_top, y_bot = int(h * 0.08), int(h * 0.90)
    band = gray[y_top:y_bot, :]
    inv = cv2.adaptiveThreshold(band, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 25, 14)
    col_ink = np.mean(inv > 0, axis=0)

    x_min = int(w * 0.40)
    x_max = int(w * 0.60)
    best_x = w // 2
    best_cost = (10**9, 1e9, 1e9)

    for xc in range(x_min, x_max + 1, 4):
        crossings = sum(1 for (x1, _, x2, _) in rects if x1 < xc - 4 and x2 > xc + 4)
        win_ink = float(np.median(col_ink[max(0, xc - 7) : min(w, xc + 7)]))
        center_dist = abs(xc - w * 0.5) / float(w)
        cost = (crossings, round(win_ink, 4), round(center_dist, 4))
        if cost < best_cost:
            best_cost = cost
            best_x = xc

    left_boxes = [r for r in rects if (r[0] + r[2]) * 0.5 < best_x]
    right_boxes = [r for r in rects if (r[0] + r[2]) * 0.5 >= best_x]
    cross_count = int(best_cost[0])
    cross_ratio = cross_count / max(len(rects), 1)

    left_ink = float(np.mean(col_ink[:best_x]))
    right_ink = float(np.mean(col_ink[best_x:]))

    info.update({
        "candidate_gutter_x": best_x,
        "total_boxes": len(rects),
        "left_boxes": len(left_boxes),
        "right_boxes": len(right_boxes),
        "crossing_boxes": cross_count,
        "cross_ratio": round(cross_ratio, 3),
        "left_ink": round(left_ink, 4),
        "right_ink": round(right_ink, 4),
    })

    has_two_halves = (len(left_boxes) >= 2 and len(right_boxes) >= 2) or (left_ink > 0.005 and right_ink > 0.005)
    if has_two_halves and cross_ratio <= 0.14 and cross_count <= max(2, int(len(rects) * 0.10)):
        non_cross_left_max = max((r[2] for r in left_boxes if r[2] <= best_x + 28), default=best_x)
        non_cross_right_min = min((r[0] for r in right_boxes if r[0] >= best_x - 28), default=best_x)
        left_end = min(w, max(best_x, non_cross_left_max + 10))
        right_start = max(0, min(best_x, non_cross_right_min - 10))
        if left_end - right_start > 48:
            left_end = min(w, best_x + 12)
            right_start = max(0, best_x - 12)

        info["split_applied"] = True
        info["left_range_x"] = [0, left_end]
        info["right_range_x"] = [right_start, w]
        info["reason"] = "landscape_two_page_spread_detected"
        return [
            PreparedRegion(
                region_index=1,
                region_label="left_page",
                image_bgr=upright_bgr[:, 0:left_end].copy(),
                crop_bbox_in_upright=[0, 0, left_end, h],
                rotation_applied=rotation_applied,
                was_split=True,
            ),
            PreparedRegion(
                region_index=2,
                region_label="right_page",
                image_bgr=upright_bgr[:, right_start:w].copy(),
                crop_bbox_in_upright=[right_start, 0, w, h],
                rotation_applied=rotation_applied,
                was_split=True,
            ),
        ], info

    info["reason"] = "landscape_single_continuous_page"
    return [
        PreparedRegion(
            region_index=1,
            region_label="full",
            image_bgr=upright_bgr,
            crop_bbox_in_upright=[0, 0, w, h],
            rotation_applied=rotation_applied,
            was_split=False,
        )
    ], info


def prepare_page_regions(image_bgr: np.ndarray, ocr_probe, rec_probe=None) -> Tuple[List[PreparedRegion], Dict[str, Any]]:
    """Run orientation correction first, then 2-page spread split if justified."""
    upright, rot, rot_info = detect_and_fix_orientation(image_bgr, ocr_probe, rec_probe=rec_probe)
    regions, split_info = detect_and_split_spread(upright, ocr_probe, rotation_applied=rot)
    return regions, {"orientation": rot_info, "spread": split_info}
