"""Independent check points never enter the fit."""

import cv2
import numpy as np


class Homography:
    def __init__(self, config):
        pts = config["control_points"]
        fit, val = [[p for p in pts if p["split"] == split] for split in ("fit", "val")]
        if len(fit) < 4 or len(fit) + len(val) != len(pts):
            raise ValueError("Need at least four fit points and fit/val labels")
        for key in ("id", "pixel_xy", "world_xy"):
            unique = {str(p[key]) if key == "id" else tuple(p[key]) for p in pts}
            if len(unique) != len(pts):
                raise ValueError(f"Duplicate control {key}")
        uv, xy = [np.array([p[k] for p in fit], float) for k in ("pixel_xy", "world_xy")]
        self.H, _ = cv2.findHomography(uv, xy, 0 if len(fit) == 4 else cv2.LMEDS)
        if self.H is None or not np.isfinite(self.H).all() or np.linalg.matrix_rank(self.H) < 3:
            raise ValueError("Degenerate calibration. Spread points across both axes")
        self.inverse = np.linalg.inv(self.H)
        self.bounds = config.get("bounds")
        self.hull = cv2.convexHull(np.float32([p["world_xy"] for p in pts]))
        errors = []
        for p in val:
            pred = self.pixel_to_world(*p["pixel_xy"])
            errors.append(
                dict(
                    id=p["id"],
                    x=p["world_xy"][0],
                    predicted_x=pred[0],
                    error_m=float(np.linalg.norm(np.subtract(pred, p["world_xy"]))),
                )
            )
        # Use disjoint upstream/downstream pairs. Short lateral baselines are unsuitable.
        ordered = sorted(errors, key=lambda p: p["x"])
        half = len(val) // 2
        scales = []
        for a, b in zip(ordered[:half], reversed(ordered)):
            dx = b["x"] - a["x"]
            if dx >= 1:
                scales.append(abs((b["predicted_x"] - a["predicted_x"]) / dx - 1) * 100)
        rmse = float(np.mean([p["error_m"] ** 2 for p in errors]) ** 0.5) if val else None
        worst = max((p["error_m"] for p in errors), default=None)
        scale = max(scales, default=None)
        self.audit = dict(
            points=errors,
            val_rmse_m=rmse,
            val_max_error_m=worst,
            longitudinal_scale_error_pct=scale,
            pair_errors_pct=scales,
            passed=len(val) >= 4
            and len(scales) >= 2
            and rmse <= 0.5
            and worst <= 1.0
            and scale <= 5.0,
        )

    @staticmethod
    def project(matrix, x, y):
        u, v, z = matrix @ (x, y, 1.0)
        if not np.isfinite(z) or z <= 1e-10:
            raise ValueError("Projection at or behind horizon")
        return float(u / z), float(v / z)

    def pixel_to_world(self, u, v):
        return self.project(self.H, u, v)

    def world_to_pixel(self, x, y):
        return self.project(self.inverse, x, y)

    def is_in_calibrated_bounds(self, x, y):
        if self.bounds:
            x0, x1, y0, y1 = self.bounds
            if not (x0 <= x <= x1 and y0 <= y <= y1):
                return False
        return cv2.pointPolygonTest(self.hull, (float(x), float(y)), False) >= 0
