"""Run one local audit. No network services or external video processing."""

import argparse
from math import isfinite
from pathlib import Path
import pandas as pd
from src import ROOT, MARK, read_json, write_json
from src.homography import Homography
from src.geometry import bus_polygon
from src.tracker import read_tracks
from src.speed_validator import validate_speed, sight_checks, score
from src.stress_test import compare
from src.cost_table import cost_table
from src.visualizer import video, figures
from src.report_generator import report


def validate_site(cfg, foot, h):
    x0, x1, y0, y1 = cfg["bounds"]
    if not (x0 < x1 and y0 < y1 and cfg["road_width_m"] > 0):
        raise ValueError("Check surveyed bounds and carriageway width")
    if not cfg["directions"] or any(d not in (-1, 1) for d in cfg["directions"]):
        raise ValueError("Expected travel directions +1 and/or -1")
    if not all(
        cfg["approach_y_m"].get(str(d)) is not None and y0 <= cfg["approach_y_m"][str(d)] <= y1
        for d in cfg["directions"]
    ):
        raise ValueError("Approach outside surveyed bounds")
    if not cfg["crossing"] or not h.is_in_calibrated_bounds(*cfg["crossing"]):
        raise ValueError("Crossing outside calibrated area")
    if cfg["driver_to_bumper_m"] < 0 or not isfinite(cfg["grade_pct"]):
        raise ValueError("Check setback and grade")
    for name, span in dict(cfg["zones"], reference=cfg["reference_lines_x"]).items():
        if not span or span[0] == span[1] or not all(x0 <= x <= x1 for x in span):
            raise ValueError(f"Check calibrated line coordinates for {name}")
    bus = foot["bus"]
    if bus["facing"] not in (-1, 1) or min(bus["length_m"], bus["width_m"]) <= 0:
        raise ValueError("Check bus geometry")
    if not foot["intervals_s"] or any(not 0 <= a < b for a, b in foot["intervals_s"]):
        raise ValueError("Specify the stopped bus time intervals")


def run(args):
    root = ROOT / "data" / "field_site"
    out = ROOT / "outputs/field"
    cfg = read_json(root / "site_config.json")
    foot = read_json(root / "bus_footprints.json")
    if cfg["mode"] != "field" or cfg.get("watermark") == MARK:
        raise ValueError("Expected a field survey config")
    if not cfg["control_points"] or not foot["bus"] or not cfg["bounds"]:
        raise ValueError("Incomplete field site. Run scripts/annotate_site.py first")
    path = (root / cfg["video"]).resolve()
    if path.parent != root.resolve() or not path.is_file():
        raise ValueError("Expected a local video file inside the selected dataset")
    h = Homography(cfg)
    print("Calibration", "PASS" if h.audit["passed"] else "FAIL", h.audit)
    if not h.audit["passed"]:
        raise ValueError("Calibration gates failed. Correct controls before screening")
    validate_site(cfg, foot, h)
    weights = args.weights if args.backend == "auto_yolo" else None
    tracks, times, provenance, audit = read_tracks(
        root,
        path,
        h,
        weights,
        allow_manual_fallback=args.allow_manual_fallback,
        static_bus_poly=bus_polygon(foot["bus"]),
    )
    pairs, speed = validate_speed(root, cfg, tracks, times)
    checks, sight_mae = sight_checks(root)
    errors = h.audit["val_rmse_m"], speed["mae_kmh"] / 3.6
    events, segments, zones, exclusions, v = score(root, cfg, foot, tracks, *errors)
    summaries, rows = compare(cfg, foot["bus"], v, *errors, h)
    costs, rates = cost_table(summaries)
    meta = dict(watermark="FIELD SCREENING", provenance=provenance)
    result = dict(
        meta,
        mode="field",
        tracking=audit,
        calibration=h.audit,
        speed=speed,
        speed_pairs=pairs,
        sight_checks=checks,
        sight_mae_m=sight_mae,
        events=events,
        segments=segments,
        zones=zones,
        exclusions=exclusions,
        candidates=summaries,
        scenarios=rows,
        costs=costs,
        rates=rates,
        site=cfg,
        footprints=foot,
        privacy_blur=args.privacy_blur,
    )
    print(meta, speed, "Sightline MAE (m)", sight_mae)
    print(pd.DataFrame(summaries).to_string(index=False))
    out.mkdir(parents=True, exist_ok=True)
    figures(out / "figures", result, cfg, foot)
    report(out, result, cfg)
    for name, values in result.items():
        if isinstance(values, list):
            pd.DataFrame(values).assign(**meta).to_csv(out / (name + ".csv"), index=False)
    result["demo_frames"] = video(
        out / "ojhal_demo.mp4", path, cfg, foot, tracks, h, result, args.privacy_blur
    )
    write_json(out / "summary.json", result)
    print("Wrote", result["demo_frames"], "demo frames and audit to", out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["field"], default="field")
    parser.add_argument("--backend", choices=["manual_csv", "auto_yolo"], default="manual_csv")
    parser.add_argument("--weights", type=Path, default=ROOT / "yolov8n.pt")
    parser.add_argument("--allow-manual-fallback", action="store_true")
    parser.add_argument("--privacy-blur", action="store_true")
    try:
        run(parser.parse_args())
    except (ValueError, FileNotFoundError, KeyError, TypeError) as exc:
        parser.error(str(exc))
