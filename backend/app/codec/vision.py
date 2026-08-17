from __future__ import annotations

import itertools
import math
from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np

from ..schemas import Profile
from ..services.models import NeuralColorModel, color_features, spatial_feature_windows
from .constants import CALIBRATION, GRID_SIZES
from .frame import DecodedFrame, decode_grid
from .layout import GridLayout
from .render import hex_rgb


class VisionDecodeError(ValueError):
    pass


@dataclass
class FinderGeometry:
    tl: np.ndarray
    tr: np.ndarray
    bl: np.ndarray
    tl_quad: np.ndarray
    tr_quad: np.ndarray
    bl_quad: np.ndarray
    detected_version: int


@dataclass
class VisionResult:
    frame: DecodedFrame
    confidence: float
    calibration_rmse: float
    geometry: str
    finder_points: list[list[float]]
    grid_values: list[list[int]]

    def public(self) -> dict[str, Any]:
        droplet = self.frame.droplet
        return {
            "ok": True,
            "stream_id": str(droplet.metadata.stream_id),
            "droplet_id": droplet.droplet_id,
            "degree": len(droplet.indices),
            "version": self.frame.version,
            "ecc": self.frame.ecc,
            "mask": self.frame.mask_id,
            "rs_corrected_symbols": self.frame.corrected_symbols,
            "confidence": self.confidence,
            "calibration_rmse": self.calibration_rmse,
            "geometry": self.geometry,
            "finder_points": self.finder_points,
            "filename": droplet.metadata.filename,
            "mime_type": droplet.metadata.mime_type,
            "file_size": droplet.metadata.file_size,
            "source_blocks": droplet.metadata.source_blocks,
            "block_size": droplet.metadata.block_size,
        }


def _order_by_axes(points: np.ndarray, center: np.ndarray, u: np.ndarray, v: np.ndarray) -> np.ndarray:
    u = u / max(float(np.linalg.norm(u)), 1e-6)
    v = v / max(float(np.linalg.norm(v)), 1e-6)
    projected = np.array([[(point - center) @ u, (point - center) @ v] for point in points])
    targets = np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]], dtype=np.float32)
    scale = np.maximum(np.abs(projected).max(axis=0), 1e-6)
    normalized = projected / scale
    best: tuple[float, tuple[int, ...]] | None = None
    for permutation in itertools.permutations(range(4)):
        score = sum(float(np.linalg.norm(normalized[permutation[i]] - targets[i])) for i in range(4))
        if best is None or score < best[0]:
            best = score, permutation
    assert best is not None
    return np.array([points[i] for i in best[1]], dtype=np.float32)


def _hue_distance(hue: np.ndarray, target: float) -> np.ndarray:
    direct = np.abs(hue.astype(np.float32) - target)
    return np.minimum(direct, 180 - direct)


def detect_finders(rgb: np.ndarray, palette: list[str]) -> FinderGeometry:
    height, width = rgb.shape[:2]
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    target_rgb = np.uint8([[hex_rgb(palette[2])]])
    target_hsv = cv2.cvtColor(target_rgb, cv2.COLOR_RGB2HSV)[0, 0]
    hue_tolerance = 20
    mask = ((_hue_distance(hsv[:, :, 0], float(target_hsv[0])) < hue_tolerance)
            & (hsv[:, :, 1] > max(45, int(target_hsv[1]) * 0.35))
            & (hsv[:, :, 2] > 45)).astype(np.uint8) * 255
    kernel = np.ones((3, 3), np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    candidates: list[tuple[float, np.ndarray, np.ndarray]] = []
    min_area = height * width * 0.00015
    max_area = height * width * 0.20
    for contour in contours:
        area = abs(cv2.contourArea(contour))
        if not min_area <= area <= max_area:
            continue
        perimeter = cv2.arcLength(contour, True)
        approx = cv2.approxPolyDP(contour, 0.035 * perimeter, True)
        if len(approx) != 4 or not cv2.isContourConvex(approx):
            rect = cv2.minAreaRect(contour)
            box = cv2.boxPoints(rect)
        else:
            box = approx[:, 0, :].astype(np.float32)
        rect = cv2.minAreaRect(box.astype(np.float32))
        rw, rh = rect[1]
        if min(rw, rh) < 4 or max(rw, rh) / min(rw, rh) > 1.55:
            continue
        center = np.mean(box, axis=0)
        candidates.append((area, center, box.astype(np.float32)))
    candidates.sort(key=lambda item: item[0], reverse=True)
    candidates = candidates[:12]
    if len(candidates) < 3:
        raise VisionDecodeError(f"found {len(candidates)} finder candidates; need 3")

    best: tuple[float, tuple[int, int, int], int] | None = None
    for combo in itertools.combinations(range(len(candidates)), 3):
        centers = [candidates[index][1] for index in combo]
        for right in range(3):
            others = [i for i in range(3) if i != right]
            a = centers[others[0]] - centers[right]
            b = centers[others[1]] - centers[right]
            la, lb = float(np.linalg.norm(a)), float(np.linalg.norm(b))
            if min(la, lb) < 8:
                continue
            cosine = abs(float(a @ b) / (la * lb))
            ratio = abs(math.log(la / lb))
            diagonal = float(np.linalg.norm(centers[others[0]] - centers[others[1]]))
            pythagorean = abs(diagonal / math.sqrt(la * la + lb * lb) - 1)
            areas = [candidates[index][0] for index in combo]
            # True finder rings have comparable projected areas. Without this
            # term, three isolated red payload cells can form an accidentally
            # perfect right triangle and outrank the actual finders.
            area_penalty = abs(math.log(max(areas) / max(min(areas), 1e-6)))
            mean_area = sum(areas) / 3
            size_penalty = max(0.0, math.log(candidates[0][0] / max(mean_area, 1e-6)))
            score = cosine * 2.0 + ratio * 0.25 + pythagorean + area_penalty * 0.6 + size_penalty * 0.45
            if best is None or score < best[0]:
                best = score, combo, right
    if best is None or best[0] > 1.15:
        raise VisionDecodeError("finder candidates do not form a valid right triangle")
    _, combo, right = best
    selected = [candidates[index] for index in combo]
    others = [i for i in range(3) if i != right]
    tl_item = selected[right]
    a_item, b_item = selected[others[0]], selected[others[1]]
    tl = tl_item[1]
    arm_a = a_item[1] - tl
    arm_b = b_item[1] - tl

    # Either endpoint may be canonical TR. The caller tries both orientations.
    side_lengths = []
    for _, _, quad in selected:
        rect = cv2.minAreaRect(quad)
        side_lengths.append(sum(rect[1]) / 2)
    finder_side = max(1.0, float(np.median(side_lengths)))
    arm = (float(np.linalg.norm(arm_a)) + float(np.linalg.norm(arm_b))) / 2
    n_estimate = 7 + 7 * arm / finder_side
    detected_version = min(GRID_SIZES, key=lambda version: abs(GRID_SIZES[version] - n_estimate))
    return FinderGeometry(
        tl=tl.astype(np.float32), tr=a_item[1].astype(np.float32), bl=b_item[1].astype(np.float32),
        tl_quad=tl_item[2], tr_quad=a_item[2], bl_quad=b_item[2], detected_version=detected_version,
    )


def _warp_from_finders(rgb: np.ndarray, geometry: FinderGeometry, n: int, swap: bool, sample_px: int = 12) -> tuple[np.ndarray, list[list[float]]]:
    tl = geometry.tl
    tr = geometry.bl if swap else geometry.tr
    bl = geometry.tr if swap else geometry.bl
    tr_quad = geometry.bl_quad if swap else geometry.tr_quad
    bl_quad = geometry.tr_quad if swap else geometry.bl_quad
    u, v = tr - tl, bl - tl
    source = np.concatenate([
        _order_by_axes(geometry.tl_quad, tl, u, v),
        _order_by_axes(tr_quad, tr, u, v),
        _order_by_axes(bl_quad, bl, u, v),
    ]).astype(np.float32)
    canonical = np.array([
        [0, 0], [7, 0], [7, 7], [0, 7],
        [n - 7, 0], [n, 0], [n, 7], [n - 7, 7],
        [0, n - 7], [7, n - 7], [7, n], [0, n],
    ], dtype=np.float32) * sample_px
    homography, _ = cv2.findHomography(source, canonical, method=cv2.RANSAC, ransacReprojThreshold=2.5)
    if homography is None:
        raise VisionDecodeError("could not compute finder homography")
    warped = cv2.warpPerspective(rgb, homography, (n * sample_px, n * sample_px), flags=cv2.INTER_LINEAR)
    points = [tl.tolist(), tr.tolist(), (tr + bl - tl).tolist(), bl.tolist()]
    return warped, points


def _order_screen_quad(points: np.ndarray) -> np.ndarray:
    points = np.asarray(points, dtype=np.float32)
    sums = points.sum(axis=1)
    differences = points[:, 0] - points[:, 1]
    return np.array([
        points[np.argmin(sums)], points[np.argmax(differences)],
        points[np.argmax(sums)], points[np.argmin(differences)],
    ], dtype=np.float32)


def _warp_from_quiet_zone(rgb: np.ndarray, profile: Profile, sample_px: int = 12) -> tuple[np.ndarray, list[list[float]]]:
    """Use the mandatory Paper White ring as a fourth-corner anchor.

    Finder-only homography is excellent near TL/TR/BL but small contour errors
    can accumulate at the unsupported BR corner on a dense V4 symbol. The quiet
    zone surrounds all four corners and provides a direct projective fit when
    it is visibly brighter than the display background.
    """
    height, width = rgb.shape[:2]
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    target = cv2.cvtColor(np.uint8([[hex_rgb(profile.palette[1])]]), cv2.COLOR_RGB2HSV)[0, 0]
    if target[1] < 80:
        mask = ((hsv[:, :, 1] < 95) & (hsv[:, :, 2] > max(165, int(target[2] * 0.72)))).astype(np.uint8) * 255
    else:
        mask = ((_hue_distance(hsv[:, :, 0], float(target[0])) < 18)
                & (hsv[:, :, 1] > int(target[1] * 0.45))
                & (hsv[:, :, 2] > int(target[2] * 0.55))).astype(np.uint8) * 255
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    candidates: list[tuple[float, np.ndarray]] = []
    image_area = height * width
    for contour in contours:
        area = abs(cv2.contourArea(contour))
        if not image_area * 0.04 < area < image_area * 0.96:
            continue
        perimeter = cv2.arcLength(contour, True)
        approx = cv2.approxPolyDP(contour, 0.025 * perimeter, True)
        if len(approx) != 4 or not cv2.isContourConvex(approx):
            continue
        quad = _order_screen_quad(approx[:, 0, :])
        candidates.append((area, quad))
    if not candidates:
        raise VisionDecodeError("mandatory quiet zone was not isolated")
    source = max(candidates, key=lambda item: item[0])[1]
    n, quiet = GRID_SIZES[profile.version], profile.quiet_zone
    destination = np.array([
        [-quiet * sample_px, -quiet * sample_px],
        [(n + quiet) * sample_px, -quiet * sample_px],
        [(n + quiet) * sample_px, (n + quiet) * sample_px],
        [-quiet * sample_px, (n + quiet) * sample_px],
    ], dtype=np.float32)
    matrix = cv2.getPerspectiveTransform(source, destination)
    warped = cv2.warpPerspective(rgb, matrix, (n * sample_px, n * sample_px), flags=cv2.INTER_LINEAR)
    return warped, source.tolist()


def _warp_manual(rgb: np.ndarray, corners: list[list[float]], n: int, sample_px: int = 12) -> tuple[np.ndarray, list[list[float]]]:
    source = np.asarray(corners, dtype=np.float32)
    if source.shape != (4, 2):
        raise VisionDecodeError("manual corners must be TL, TR, BR, BL")
    destination = np.array([[0, 0], [n * sample_px, 0], [n * sample_px, n * sample_px], [0, n * sample_px]], dtype=np.float32)
    matrix = cv2.getPerspectiveTransform(source, destination)
    return cv2.warpPerspective(rgb, matrix, (n * sample_px, n * sample_px)), source.tolist()


def _fallback_warp(rgb: np.ndarray, profile: Profile, sample_px: int = 12) -> tuple[np.ndarray, list[list[float]]]:
    height, width = rgb.shape[:2]
    ratio = width / max(height, 1)
    if not 0.78 <= ratio <= 1.28:
        raise VisionDecodeError("no finders and image is not a square direct export")
    n, quiet = GRID_SIZES[profile.version], profile.quiet_zone
    # Direct PNG exports have a known quiet-zone-to-symbol ratio.
    inset_x = width * quiet / (n + 2 * quiet)
    inset_y = height * quiet / (n + 2 * quiet)
    corners = [[inset_x, inset_y], [width - inset_x, inset_y], [width - inset_x, height - inset_y], [inset_x, height - inset_y]]
    return _warp_manual(rgb, corners, n, sample_px)


def _cell_mask(shape: str, size: int) -> np.ndarray:
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    x = (xx + 0.5) / size - 0.5
    y = (yy + 0.5) / size - 0.5
    if shape == "solid" or shape == "gradient":
        mask = (np.abs(x) < 0.36) & (np.abs(y) < 0.36)
    elif shape == "circle":
        mask = x * x + y * y < 0.36 ** 2
    elif shape == "diamond":
        mask = np.abs(x) + np.abs(y) < 0.43
    elif shape == "triangle":
        mask = (y > -0.35) & (y < 0.36) & (np.abs(x) < (y + 0.42) * 0.56)
    elif shape == "cross":
        mask = ((np.abs(x) < 0.14) & (np.abs(y) < 0.38)) | ((np.abs(y) < 0.14) & (np.abs(x) < 0.38))
    elif shape == "ring":
        radius = np.sqrt(x * x + y * y)
        mask = (radius > 0.20) & (radius < 0.37)
    elif shape == "stripes":
        mask = ((np.floor((x - y + 1) * 5) % 2) == 0) & (np.abs(x) < 0.45) & (np.abs(y) < 0.45)
    else:
        mask = (np.abs(x) < 0.36) & (np.abs(y) < 0.36)
    if not np.any(mask):
        mask[size // 2, size // 2] = True
    return mask


def _sample_and_decode(warped: np.ndarray, profile: Profile, model: NeuralColorModel | None) -> tuple[DecodedFrame, list[list[int]], float, float]:
    n = GRID_SIZES[profile.version]
    sample_px = warped.shape[0] // n
    references = np.array([hex_rgb(color) for color in profile.palette], dtype=np.float32)

    # Collect known calibration observations, then fit the specified independent
    # per-channel affine correction R'=aR+b (and likewise G/B).
    observed: list[np.ndarray] = []
    expected: list[np.ndarray] = []
    inner_mask = _cell_mask("solid", sample_px)
    for r in range(7):
        for c in range(7):
            patch = warped[(n - 7 + r) * sample_px : (n - 6 + r) * sample_px,
                           (n - 7 + c) * sample_px : (n - 6 + c) * sample_px]
            observed.append(patch[inner_mask].mean(axis=0))
            expected.append(references[CALIBRATION[r][c]])
    obs = np.asarray(observed, dtype=np.float32)
    exp = np.asarray(expected, dtype=np.float32)
    coefficients = []
    calibrated_obs = np.zeros_like(obs)
    for channel in range(3):
        design = np.column_stack([obs[:, channel], np.ones(len(obs))])
        solution, *_ = np.linalg.lstsq(design, exp[:, channel], rcond=None)
        coefficients.append(solution)
        calibrated_obs[:, channel] = design @ solution
    calibration_rmse = float(np.sqrt(np.mean((calibrated_obs - exp) ** 2)))

    layout = GridLayout(profile.version)
    values = [[0 for _ in range(n)] for _ in range(n)]
    confidences: list[float] = []
    data_mask = _cell_mask(profile.shape, sample_px)
    raw_samples: list[np.ndarray] = []
    corrected_samples: list[np.ndarray] = []
    shape_votes: list[int] = []
    shape_confidences: list[float] = []
    positions: list[tuple[int, int]] = []

    for row in range(n):
        for col in range(n):
            patch = warped[row * sample_px : (row + 1) * sample_px, col * sample_px : (col + 1) * sample_px]
            kind = layout.base[row][col].kind if layout.base[row][col] is not None else (
                "data" if (row, col) in layout.data_index else "padding"
            )
            mask = data_mask if kind == "data" else inner_mask
            raw = patch[mask].mean(axis=0)
            corrected = np.array([coefficients[ch][0] * raw[ch] + coefficients[ch][1] for ch in range(3)], dtype=np.float32)
            corrected = np.clip(corrected, 0, 255)

            # Non-solid custom renderers can have more background than
            # foreground (notably rings). Classify every corrected pixel and
            # select the dominant non-Paper color; an all-Paper cell is color 1.
            # Skip this more expensive path entirely for normative solid cells.
            if kind == "data" and profile.shape != "solid":
                corrected_pixels = np.empty_like(patch, dtype=np.float32)
                for ch in range(3):
                    corrected_pixels[:, :, ch] = coefficients[ch][0] * patch[:, :, ch] + coefficients[ch][1]
                corrected_pixels = np.clip(corrected_pixels, 0, 255)
                pixel_distances = np.linalg.norm(corrected_pixels[:, :, None, :] - references[None, None, :, :], axis=3)
                pixel_labels = pixel_distances.argmin(axis=2)
                counts = np.bincount(pixel_labels.ravel(), minlength=8)
                non_paper = counts.copy()
                non_paper[1] = 0
                candidate = int(non_paper.argmax())
                if non_paper[candidate] < max(3, int(pixel_labels.size * 0.025)):
                    candidate = 1
                shape_votes.append(candidate)
                shape_confidences.append(float(counts[candidate] / max(1, counts.sum())))
            else:
                shape_votes.append(0)
                shape_confidences.append(0.0)
            raw_samples.append(raw)
            corrected_samples.append(corrected)
            positions.append((row, col))

    raw_array = np.asarray(raw_samples, dtype=np.float32)
    corrected_array = np.asarray(corrected_samples, dtype=np.float32)
    feature_grid = color_features(raw_array, corrected_array).reshape(n, n, 9)
    if model is not None:
        spatial_radius = int(model.config.get("spatial_radius", 0))
        model_features = spatial_feature_windows(feature_grid, spatial_radius).reshape(n * n, -1)
        labels, ai_conf = model.predict(model_features)
    else:
        labels = np.zeros(len(positions), dtype=np.int64)
        ai_conf = np.zeros(len(positions), dtype=np.float32)

    distances = np.linalg.norm(corrected_array[:, None, :] - references[None, :, :], axis=2)
    nearest = distances.argmin(axis=1)
    sorted_dist = np.sort(distances, axis=1)
    nn_conf = 1.0 - sorted_dist[:, 0] / np.maximum(sorted_dist[:, 1], 1e-6)

    for i, (row, col) in enumerate(positions):
        # AI classification is optional and only replaces payload-cell color
        # classification. Structural and calibration cells remain deterministic.
        kind = layout.base[row][col].kind if layout.base[row][col] is not None else (
            "data" if (row, col) in layout.data_index else "padding"
        )
        if kind == "data" and profile.shape != "solid":
            value, confidence = shape_votes[i], shape_confidences[i]
        elif model is not None and kind == "data":
            value, confidence = int(labels[i]), float(ai_conf[i])
        else:
            value, confidence = int(nearest[i]), float(nn_conf[i])
        values[row][col] = value
        confidences.append(confidence)

    frame = decode_grid(values, profile)
    return frame, values, float(np.mean(confidences)), calibration_rmse


def decode_image(
    image_bytes: bytes,
    profile: Profile,
    model: NeuralColorModel | None = None,
    corners: list[list[float]] | None = None,
) -> VisionResult:
    encoded = np.frombuffer(image_bytes, dtype=np.uint8)
    bgr = cv2.imdecode(encoded, cv2.IMREAD_COLOR)
    if bgr is None:
        raise VisionDecodeError("unsupported or corrupt image")
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    n = GRID_SIZES[profile.version]
    attempts: list[tuple[np.ndarray, list[list[float]], str]] = []
    errors: list[str] = []

    if corners is not None:
        attempts.append((*_warp_manual(rgb, corners, n), "manual homography"))
    else:
        try:
            warped, points = _warp_from_quiet_zone(rgb, profile)
            attempts.append((warped, points, "quiet-zone homography"))
        except VisionDecodeError as exc:
            errors.append(str(exc))
        try:
            geometry = detect_finders(rgb, profile.palette)
            if geometry.detected_version != profile.version:
                errors.append(f"geometry resembles V{geometry.detected_version}; receiver is V{profile.version}")
            for swap in (False, True):
                warped, points = _warp_from_finders(rgb, geometry, n, swap)
                attempts.append((warped, points, "finder homography" + (" (axis swap)" if swap else "")))
        except VisionDecodeError as exc:
            errors.append(str(exc))
        try:
            warped, points = _fallback_warp(rgb, profile)
            attempts.append((warped, points, "direct-export fallback"))
        except VisionDecodeError as exc:
            errors.append(str(exc))

    for warped, points, geometry_name in attempts:
        try:
            frame, values, confidence, rmse = _sample_and_decode(warped, profile, model)
            return VisionResult(frame, confidence, rmse, geometry_name, points, values)
        except Exception as exc:
            errors.append(f"{geometry_name}: {exc}")
    raise VisionDecodeError("; ".join(errors[-6:]) or "unable to decode frame")
