"""Deterministic fixture. Project every ground contact with the same projective camera."""

import csv
from pathlib import Path
import sys
import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import MARK, ROOT, write_json
from src.geometry import make_oriented_rect, bus_polygon
from src.stress_test import NAMES

OUT = ROOT / "data/sample_synthetic"
H_true = np.array([[7.0, 15.0, 790.0], [-0.82, -21.0, 452.0], [0.0, 0.018, 1.0]])
BUS = dict(cx=-8.0, cy=0.1, length_m=11.0, width_m=2.5, heading_rad=0.0, facing=1)
META = dict(watermark=MARK, provenance="assisted_manual")
FONT = cv2.FONT_HERSHEY_SIMPLEX


def project(x, y):
    u, v, z = H_true @ (x, y, 1.0)
    return u / z, v / z


def polygon(im, pts, color):
    cv2.fillConvexPoly(im, np.rint([project(*p) for p in pts]).astype("int32"), color, cv2.LINE_AA)


def box(im, x, y, l, w, col):
    polygon(im, make_oriented_rect(x, y, l, w), col)


def landscape():
    rng = np.random.default_rng(41)
    im = np.full((720, 1280, 3), (99, 151, 159), np.uint8)
    for i in range(-150, 120, 16):
        box(im, i, 16, 15.9, 14, (66, 120 + i % 32, 104 + i % 42))
        box(im, i, -10, 15.9, 15, (70, 121 + i % 27, 156))
    box(im, 0, 3.5, 350, 10, (154, 184, 199))
    box(im, 0, 3.5, 350, 7, (76, 77, 73))
    for y in (0.14, 6.86):
        box(im, 0, y, 350, 0.1, (212, 233, 232))
    for x in range(-150, 120, 7):
        box(im, x, 3.5, 3, 0.1, (230, 236, 238))
    for y in np.arange(0.55, 7, 0.85):
        box(im, 0, y, 2.2, 0.37, (205, 220, 223))
    for i in range(34):
        x, y = rng.uniform(-111, 69), rng.choice([-1, 1])
        y = rng.uniform(10, 19) if y > 0 else rng.uniform(-9, -5)
        a, b = map(round, project(x, y))
        if i % 4 == 0:
            box(im, x, y, 7, 4, (44, 63, 84))
            box(im, x - 0.4, y + 0.35, 7, 4, (66, 97, 172))
            box(im, x - 0.4, y + 0.9, 7, 1.9, (87, 121, 196))
        else:
            for j, col in enumerate([(56, 81, 67), (61, 106, 69), (74, 135, 85), (82, 153, 108)]):
                cv2.circle(im, (a - j * 2, b - j * 4), 22 - 3 * j, col, -1, cv2.LINE_AA)
    noise = rng.normal(0, 3, (720, 1280, 1))
    return np.clip(im.astype(float) + noise, 0, 255).astype("uint8")


def vehicle(im, x, y, d, color, bike=False):
    l, w = (1.9, 0.66) if bike else (4.3, 1.65)
    cx = x - d * l / 2
    box(im, cx + 0.22, y - 0.14, l, w, (45, 47, 42))
    box(im, cx, y, l, w, color)
    box(im, cx, y, l * 0.6, w * 0.91, (63, 53, 41))
    box(im, cx, y, l * 0.34, w * 0.97, color)
    for side in (-1, 1):
        box(im, x - d * 0.18, y + side * w * 0.32, 0.24, 0.18, (182, 243, 252))


def position(t, crossing_time, d):
    dt = t - crossing_time
    slow = d == 1 and crossing_time > 5
    # Travel at 62 km/h, decelerate uniformly from t_cross-4 to t_cross-2.
    x = dt * (50 if slow else 62) / 3.6
    if slow and dt < -2:
        x -= (12 / 3.6) * (min(-dt - 2, 2) ** 2 / 4 + max(0, -dt - 4))
    return d * x, (2.66 if slow else 2.35) if d == 1 else 5.6


def save_csv(name, header, rows):
    with (OUT / name).open("w", newline="", encoding="utf8") as f:
        writer = csv.writer(f)
        writer.writerow(header.split(",") + ["watermark", "provenance"])
        for row in rows:
            writer.writerow([*row, MARK, "assisted_manual"])


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    pts = []
    for i, (x, y) in enumerate(
        [(-100, -6), (60, -6), (60, 11), (-100, 11), (-86, 0), (42, 0), (40, 7), (-85, 7)]
    ):
        dx, dy = [
            (0, 0),
            (0, 0),
            (0, 0),
            (0, 0),
            (0.14, -0.08),
            (-0.12, 0.06),
            (0.09, 0.1),
            (-0.15, 0.02),
        ][i]
        pts.append(
            dict(
                id=i + 1,
                pixel_xy=project(x, y),
                world_xy=[x + dx, y + dy],
                split="fit" if i < 4 else "val",
            )
        )
    cfg = dict(
        META,
        mode="synthetic",
        video="synthetic_bus_stop.mp4",
        H_true=H_true.tolist(),
        control_points=pts,
        bounds=[-100, 60, -6, 11],
        road_width_m=7.0,
        crossing=[0.0, 0.0],
        reference_lines_x=[-20.0, -6.0],
        posted_limit_kmh=60.0,
        grade_pct=0.0,
        driver_to_bumper_m=2.0,
        directions=[1],
        approach_y_m={"1": 2.66, "-1": 5.6},
        mode_b_curb=False,
        mode_b_offset_m=-1.85,
        zones=dict(approach_zone=[-65, -40], conflict_zone=[-20, -6], exit_zone=[5, 23]),
        overtaking_track_ids=[str(i) for i in range(4, 9)],
        candidates={
            name: dict(
                shift_m=26 if i % 2 else 0,
                recess_m=3 if i == 3 else 0,
                target_kmh=30 if i > 1 else None,
            )
            for i, name in enumerate(NAMES)
        },
    )
    write_json(OUT / "site_config.json", cfg)
    write_json(OUT / "bus_footprints.json", dict(META, bus=BUS, intervals_s=[[5.0, 15.0]]))
    crossings = [(t, 1) for t in [1.55, 3.2, 4.94, 7.1, 8.8, 10.45, 12.45, 14.35]]
    crossings += [(t, -1) for t in [1.0, 3.0, 5.3, 7.4, 9.3, 11.3, 13.25]]
    tracks, refs = [], []
    base = landscape()
    writer = cv2.VideoWriter(
        str(OUT / cfg["video"]), cv2.VideoWriter_fourcc(*"mp4v"), 30, (1280, 720)
    )
    if not writer.isOpened():
        raise RuntimeError("OpenCV MP4 writer unavailable")
    for i in range(450):
        t = i / 30
        im = base.copy()
        if t >= 5:
            polygon(im, bus_polygon(BUS), (32, 158, 231))
            box(im, -8, 0.1, 10.4, 2.1, (61, 64, 70))
            box(im, -8, 0.1, 9.6, 1.83, (90, 209, 253))
            for cx in (-10, -6):
                box(im, cx, 0.1, 1.8, 1.1, (130, 180, 191))
            cv2.putText(im, "BUS", (747, 463), FONT, 0.46, (25, 52, 82), 1, cv2.LINE_AA)
        for j, (tc, d) in enumerate(crossings, 1):
            x, y = position(t, tc, d)
            bike = j in (2, 5, 10, 14)
            kind = "motorcycle" if bike else "car"
            vehicle(im, x, y, d, [(218, 138, 63), (214, 231, 248), (71, 71, 220)][j % 3], bike)
            if -100 <= x <= 60:
                tracks.append([j, i, t, kind, *project(x, y), "assisted_manual"])
            if i == 0:
                speed = (50 if tc > 5 and d == 1 else 62) / 3.6
                # Both timing lines are in the constant-speed portion of this motion law.
                # Keep the exact crossing times independent from fitted track coordinates.
                x1, x2 = cfg["reference_lines_x"]
                a, b = sorted(tc + line * d / speed for line in (x1, x2))
                refs.append([j, kind, 30 * a, a, 30 * b, b, abs(x2 - x1), j])
        cv2.rectangle(im, (0, 0), (1280, 53), (35, 31, 20), -1)
        cv2.putText(im, MARK, (24, 35), FONT, 0.8, (82, 211, 253), 2, cv2.LINE_AA)
        cv2.putText(
            im,
            f"assisted_manual    {t:05.2f} s",
            (940, 34),
            FONT,
            0.64,
            (255, 255, 255),
            1,
            cv2.LINE_AA,
        )
        writer.write(im)
    writer.release()
    save_csv(
        "tracks_verified.csv",
        "track_id,frame_idx,timestamp_s,vehicle_class,u_ground,v_ground,source_tag",
        tracks,
    )
    save_csv(
        "ground_truth_speeds.csv",
        "vehicle_id,vehicle_class,line1_frame,line1_time_s,line2_frame,line2_time_s,segment_length_m,matched_track_id",
        refs,
    )
    checks = [
        [-7, 0, 10, 2, 0, 0, 0, -60, y, 0, 2 * y + error]
        for y, error in [(2.2, 0.03), (2.8, -0.08), (3.5, 0.05), (4.2, -0.04)]
    ]
    save_csv(
        "sightline_validation.csv",
        "cx,cy,length_m,width_m,heading_rad,target_x,target_y,entry_x,lane_y,driver_to_bumper_m,measured_reveal_m",
        checks,
    )
    write_json(
        OUT / "manual_event_counts.json",
        dict(
            META, unobstructed_vehicles=5, bus_present_events=10, overtaking_events=5, motorcycles=4
        ),
    )
    print(f"{MARK} | {len(refs)} references, {len(tracks)} points, 450 frames")


if __name__ == "__main__":
    main()
