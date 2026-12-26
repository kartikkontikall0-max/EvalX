import math
import cv2
import numpy as np
import pytesseract


def correct_page_perspective(image: np.ndarray):
    """
    Detect dominant 4-corner page boundary on dark/cluttered backgrounds and warp
    perspective. Returns (warped_image, did_warp).
    """
    h, w = image.shape[:2]
    if h < 100 or w < 100:
        return image, False

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    blur = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(blur, 50, 150)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
    edges = cv2.dilate(edges, kernel, iterations=1)

    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return image, False

    page_area = float(h * w)
    contours = sorted(contours, key=cv2.contourArea, reverse=True)[:5]

    for cnt in contours:
        area = cv2.contourArea(cnt)
        if area < page_area * 0.45 or area > page_area * 0.97:
            continue
        peri = cv2.arcLength(cnt, True)
        approx = cv2.approxPolyDP(cnt, 0.02 * peri, True)
        if len(approx) == 4:
            pts = approx.reshape(4, 2).astype(np.float32)
            # Order points: tl, tr, br, bl
            s = pts.sum(axis=1)
            diff = np.diff(pts, axis=1)
            rect = np.zeros((4, 2), dtype=np.float32)
            rect[0] = pts[np.argmin(s)]
            rect[2] = pts[np.argmax(s)]
            rect[1] = pts[np.argmin(diff)]
            rect[3] = pts[np.argmax(diff)]

            w_top = np.linalg.norm(rect[1] - rect[0])
            w_bot = np.linalg.norm(rect[2] - rect[3])
            h_left = np.linalg.norm(rect[3] - rect[0])
            h_right = np.linalg.norm(rect[2] - rect[1])

            max_w = int(max(w_top, w_bot))
            max_h = int(max(h_left, h_right))
            if max_w < 200 or max_h < 200:
                continue

            dst = np.array(
                [[0, 0], [max_w - 1, 0], [max_w - 1, max_h - 1], [0, max_h - 1]],
                dtype=np.float32,
            )
            M = cv2.getPerspectiveTransform(rect, dst)
            warped = cv2.warpPerspective(image, M, (max_w, max_h))
            return warped, True

    return image, False


def detect_orientation_angle(image: np.ndarray, allow_osd: bool = False) -> int:
    """
    Detect 0/90/180/270 degree orientation.
    By default avoids Tesseract OSD because it is slow (1-3s/page) and can flip
    upright handwritten pages upside-down by 180 degrees. Callers should verify
    90/270/180 candidates directly using OCR upright text scoring.
    """
    h, w = image.shape[:2]
    if allow_osd:
        try:
            osd = pytesseract.image_to_osd(
                cv2.cvtColor(image, cv2.COLOR_BGR2RGB),
                output_type=pytesseract.Output.DICT,
            )
            rot = int(osd.get("rotate", 0))
            conf = float(osd.get("orientation_conf", 0))
            if rot in (0, 90, 180, 270) and conf >= 3.0:
                return rot
        except Exception:
            pass

    # Fast aspect + gradient heuristic for clearly landscape scans of portrait text
    if w > h * 1.15:
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        gx = np.abs(cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)).mean()
        gy = np.abs(cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)).mean()
        if gx > gy * 1.25:
            return 90
    return 0


def rotate_by_angle(image: np.ndarray, angle: int) -> np.ndarray:
    angle = angle % 360
    if angle == 90:
        return cv2.rotate(image, cv2.ROTATE_90_CLOCKWISE)
    if angle == 180:
        return cv2.rotate(image, cv2.ROTATE_180)
    if angle == 270:
        return cv2.rotate(image, cv2.ROTATE_90_COUNTERCLOCKWISE)
    return image


def deskew_small_angle(image: np.ndarray, max_skew_deg: float = 10.0):
    """Correct fine skew (-10..+10 deg) without distorting upright pages."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    inv = cv2.bitwise_not(gray)
    thresh = cv2.threshold(inv, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)[1]
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (25, 3))
    connected = cv2.dilate(thresh, kernel, iterations=1)
    contours, _ = cv2.findContours(connected, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)

    angles = []
    h, w = gray.shape
    for cnt in contours:
        x, y, cw, ch = cv2.boundingRect(cnt)
        if cw < w * 0.08 or ch > h * 0.15 or cw < ch * 2:
            continue
        rect = cv2.minAreaRect(cnt)
        ang = rect[-1]
        if ang < -45:
            ang = 90 + ang
        elif ang > 45:
            ang = ang - 90
        if abs(ang) <= max_skew_deg:
            angles.append(ang)

    if len(angles) < 3:
        return image, 0.0

    median_angle = float(np.median(angles))
    if abs(median_angle) < 0.4:
        return image, 0.0

    center = (w / 2.0, h / 2.0)
    M = cv2.getRotationMatrix2D(center, median_angle, 1.0)
    rotated = cv2.warpAffine(
        image, M, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE
    )
    return rotated, round(median_angle, 2)


def normalize_illumination_if_uneven(image: np.ndarray) -> np.ndarray:
    """Fix harsh shadows or low-light photographs gently without darkening ruling lines."""
    lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB)
    l_chan, a_chan, b_chan = cv2.split(lab)

    # Check illumination unevenness via local mean spread
    small = cv2.resize(l_chan, (32, 32), interpolation=cv2.INTER_AREA)
    p95, p05 = np.percentile(small, [95, 5])
    mean_l = float(np.mean(l_chan))

    if (p95 - p05) > 55 or mean_l < 115:
        k = max(31, (min(image.shape[:2]) // 18) | 1)
        bg = cv2.GaussianBlur(l_chan, (k, k), 0)
        norm_l = cv2.divide(l_chan, np.maximum(bg, 1), scale=240)
        merged = cv2.merge([norm_l, a_chan, b_chan])
        return cv2.cvtColor(merged, cv2.COLOR_LAB2BGR)
    return image


def suppress_notebook_ruling_lines(image: np.ndarray) -> np.ndarray:
    """
    Fast, stroke-preserving suppression of continuous horizontal notebook ruling lines.
    Replaces isolated ruling-line pixels with local background brightness instead of
    slow cv2.inpaint, and strictly preserves handwriting strokes that cross the lines.
    """
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    h, w = gray.shape
    inv = cv2.adaptiveThreshold(
        gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 25, 10
    )
    horiz_len = max(60, int(w * 0.30))
    horiz_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (horiz_len, 1))
    detected_lines = cv2.morphologyEx(inv, cv2.MORPH_OPEN, horiz_kernel, iterations=1)

    # Apply only when genuine long horizontal ruling lines exist
    line_pixels = int(np.count_nonzero(detected_lines))
    if line_pixels < w * 2.0:
        return image

    # Protect strokes crossing or touching ruling lines (including light blue pen ink!)
    vert_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 7))
    text_strokes = cv2.morphologyEx(inv, cv2.MORPH_OPEN, vert_kernel, iterations=1)
    bg_luma = float(np.percentile(gray, 80))
    # Any pixel noticeably darker than background (0.86 threshold) protects light blue ink
    ink_mask = (gray < bg_luma * 0.86).astype(np.uint8) * 255
    # Also protect any line segment sandwiched by vertical strokes directly above/below
    vert_dil = cv2.dilate(text_strokes, np.ones((7, 7), np.uint8), iterations=1)
    above = np.roll(ink_mask, 2, axis=0)
    below = np.roll(ink_mask, -2, axis=0)
    crossing_ink = cv2.bitwise_and(above, below)
    protected = cv2.bitwise_or(vert_dil, cv2.dilate(crossing_ink, np.ones((3, 3), np.uint8), iterations=1))

    safe_line_mask = cv2.bitwise_and(detected_lines, cv2.bitwise_not(protected))
    if int(np.count_nonzero(safe_line_mask)) < w * 0.5:
        return image

    out = image.copy()
    bg_pixels = image[gray >= bg_luma]
    if bg_pixels.size == 0:
        return image
    bg_color = np.median(bg_pixels, axis=0).astype(np.uint8)
    out[safe_line_mask > 0] = bg_color
    return out


def normalize_resolution(image: np.ndarray, min_short_edge: int = 400, max_long_edge: int = 2400) -> np.ndarray:
    h, w = image.shape[:2]
    short_edge = min(h, w)
    long_edge = max(h, w)
    if short_edge < min_short_edge:
        scale = min(2.0, min_short_edge / max(short_edge, 1))
        return cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    if long_edge > max_long_edge:
        scale = max_long_edge / float(long_edge)
        return cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    return image


def preprocess_page_image(image: np.ndarray, remove_ruling_lines: bool = True, run_osd: bool = False):
    """
    Fast, stroke-preserving preprocessing pipeline for answer-sheet images:
    1. Perspective crop (if photo on dark/cluttered background)
    2. Fast aspect orientation hint (full 90/180/270 check handled by OCR engine)
    3. Safe resolution normalization
    4. Fine deskew (-10..+10 deg)
    5. Illumination/shadow normalization (only when uneven/low-light)
    6. Stroke-preserving notebook ruling-line suppression (optional)
    Returns (preprocessed_bgr, metadata_dict)
    """
    meta = {
        "perspective_warped": False,
        "rotation_applied": 0.0,
        "fine_skew_deg": 0.0,
    }

    img, warped = correct_page_perspective(image)
    meta["perspective_warped"] = warped

    coarse_rot = detect_orientation_angle(img, allow_osd=run_osd)
    if coarse_rot:
        img = rotate_by_angle(img, coarse_rot)
        meta["rotation_applied"] = float(coarse_rot)

    img = normalize_resolution(img)
    img, skew = deskew_small_angle(img)
    meta["fine_skew_deg"] = skew

    img = normalize_illumination_if_uneven(img)
    if remove_ruling_lines:
        img = suppress_notebook_ruling_lines(img)

    return img, meta


def make_tesseract_binary(image: np.ndarray) -> np.ndarray:
    """Clean grayscale + adaptive binarization specifically for Tesseract fallback."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    blur = cv2.GaussianBlur(gray, (3, 3), 0)
    return cv2.adaptiveThreshold(
        blur, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 12
    )
