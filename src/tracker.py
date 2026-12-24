"""Decode locally. Manual inputs and optional machine tracks share quality filters."""

import os
from pathlib import Path
import cv2
import numpy as np
import pandas as pd


def frames(video):
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise ValueError(f"Cannot read video {video}")
    fps = cap.get(cv2.CAP_PROP_FPS)
    i, last = 0, -1.0
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            t = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000.0
            source = "container"
            if i and t == 0:
                if not fps > 0:
                    raise ValueError("Missing timestamps and FPS")
                t, source = i / fps, "frame_idx/fps"
            if not np.isfinite(t) or t <= last:
                raise ValueError(f"Invalid presentation timestamp at frame {i}")
            yield i, t, source, frame
            last, i = t, i + 1
    finally:
        cap.release()


def read_tracks(root, video, calibration, weights=None, allow_manual_fallback=False, static_bus_poly=None):
    model = None
    if weights:
        # Require local assets. Never trigger the Ultralytics weights or LAP installer.
        os.environ.update(YOLO_OFFLINE="true", YOLO_AUTOINSTALL="false", YOLO_VERBOSE="false")
        try:
            if not Path(weights).is_file():
                raise FileNotFoundError(weights)
            try:
                import lap  # noqa: F401 - preinstalled ByteTrack assignment solver
            except ImportError:
                import lapx  # noqa: F401 - matches requirements-vision.txt
            from ultralytics import YOLO

            model = YOLO(str(Path(weights).resolve()), task="detect")
        except (ImportError, OSError, RuntimeError) as exc:
            if not allow_manual_fallback:
                raise RuntimeError(
                    f"auto_yolo backend unavailable ({exc}). Pass --allow-manual-fallback to use manual CSV."
                ) from exc
            print("Using manual CSV because local tracking is unavailable:", exc)
    times, sources, rows = [], set(), []
    for i, t, source, frame in frames(video):
        times.append(t)
        sources.add(source)
        if model is not None:
            result = model.track(
                frame,
                persist=True,
                tracker="bytetrack.yaml",
                device="cpu",
                classes=[2, 3, 5, 7],
                verbose=False,
            )[0]
            if result.boxes.id is None:
                continue
            for box in result.boxes:
                x, y, w, h = box.xywh[0].tolist()
                rows.append(
                    [
                        str(int(box.id.item())),
                        i,
                        t,
                        result.names[int(box.cls.item())],
                        x,
                        y + h / 2,
                        "auto_yolo",
                    ]
                )
    if len(times) < 2:
        raise ValueError("Empty or unreadable video")
    print("Timestamp source:", sorted(sources))
    if model is not None:
        raw = pd.DataFrame(
            rows,
            columns="track_id frame_idx timestamp_s vehicle_class u_ground v_ground source_tag".split(),
        )
        provenance = "auto_yolo"
    else:
        raw = pd.read_csv(root / "tracks_verified.csv", dtype={"track_id": str})
        provenance = "assisted_manual"
        if raw.empty or "source_tag" not in raw:
            raise ValueError("Populate tracks_verified.csv or supply local YOLO weights")
    bus_contour = (
        np.float32(static_bus_poly) if static_bus_poly is not None else None
    )
    valid, rejected = {}, dict(out_of_bounds=0, jump=0, short_tracks=0, static_bus_masked=0)
    for key, g in raw.sort_values("frame_idx").groupby("track_id"):
        points = []
        for p in g.itertuples():
            i = int(p.frame_idx)
            if i < 0 or i >= len(times) or not abs(p.timestamp_s - times[i]) <= 0.003:
                raise ValueError(f"Track {key}: timestamp disagrees with video at frame {i}")
            x, y = calibration.pixel_to_world(p.u_ground, p.v_ground)
            if not calibration.is_in_calibrated_bounds(x, y):
                rejected["out_of_bounds"] += 1
                continue
            if points:
                _, t0, x0, y0 = points[-1]
                dt, ds = times[i] - t0, np.hypot(x - x0, y - y0)
                if dt <= 0 or ds / dt > 160 / 3.6 or (dt <= 1 / 30 + 1e-6 and ds > 4):
                    rejected["jump"] += 1
                    continue
            points.append((i, times[i], x, y))
        if len(points) < 8:
            rejected["short_tracks"] += 1
            continue
        modes = g.vehicle_class.dropna().mode()
        kind = str(modes.iloc[0]) if not modes.empty else "unknown"
        data = np.array(points)
        if (
            bus_contour is not None
            and kind.lower() == "bus"
            and np.mean(
                [
                    cv2.pointPolygonTest(bus_contour, (float(px), float(py)), False) >= 0
                    for px, py in data[:, 2:]
                ]
            )
            >= 0.5
        ):
            rejected["static_bus_masked"] += 1
            continue
        # Local least-squares velocity over a short centred time window.
        v = []
        for i, t in enumerate(data[:, 1]):
            window = data[max(0, i - 4) : i + 5, 1:]
            centered = window - window.mean(axis=0)
            slope = centered[:, 0] @ centered[:, 1:] / (centered[:, 0] @ centered[:, 0])
            v.append(np.linalg.norm(slope))
        valid[str(key)] = dict(
            kind=kind,
            points=data,
            speed=np.asarray(v),
            direction=1 if data[-1, 2] > data[0, 2] else -1,
        )
    return (
        valid,
        times,
        provenance,
        dict(timing=sorted(sources), accepted_tracks=len(valid), **rejected),
    )
