"""Segment timing uses interpolated crossings of the surveyed longitudinal lines."""

import numpy as np
import pandas as pd
from . import read_json
from .geometry import bus_polygon, evaluate_conflict_event
from .physics import posted_status, irc_table_ssd


def crossing_time(track, line):
    p = track["points"]
    d = track["direction"]
    for a, b in zip(p, p[1:]):
        if d * a[2] <= d * line <= d * b[2] and a[2] != b[2]:
            return float(a[1] + (line - a[2]) * (b[1] - a[1]) / (b[2] - a[2]))


def segment_speed(track, lines):
    x, y = lines
    a, b = crossing_time(track, x), crossing_time(track, y)
    if a is not None and b is not None and a != b:
        return abs((y - x) / (b - a))


def frame_time(index, times):
    """Interpolate fractional reference indices on the actual presentation clock."""
    if not 0 <= index <= len(times) - 1:
        raise ValueError("Reference frame outside recording")
    left = int(index)
    if index == left:
        return times[left]
    return times[left] + (index - left) * (times[left + 1] - times[left])


def validate_speed(root, cfg, tracks, times):
    rows = []
    data = pd.read_csv(root / "ground_truth_speeds.csv", dtype={"matched_track_id": str})
    lines = cfg["reference_lines_x"]
    for p in data.itertuples():
        for i, t in ((p.line1_frame, p.line1_time_s), (p.line2_frame, p.line2_time_s)):
            if not abs(frame_time(i, times) - t) <= 0.003:
                raise ValueError(f"Reference timestamp mismatch for {p.vehicle_id}")
        if (
            not np.isfinite(p.segment_length_m)
            or p.segment_length_m <= 0
            or p.line2_time_s <= p.line1_time_s
            or abs(abs(lines[0] - lines[1]) - p.segment_length_m) > 0.01
        ):
            raise ValueError("Reference time or longitudinal span invalid")
        tr = tracks.get(str(p.matched_track_id))
        v = segment_speed(tr, lines) if tr else None
        if v is None:
            continue
        gt = p.segment_length_m / (p.line2_time_s - p.line1_time_s)
        rows.append(
            dict(
                vehicle_id=str(p.vehicle_id),
                track_id=str(p.matched_track_id),
                v_ref_gt_kmh=3.6 * gt,
                tracked_kmh=3.6 * v,
                error_kmh=3.6 * (v - gt),
            )
        )
    if not rows:
        raise ValueError("No matched reference speeds. Check timing lines and track IDs")
    err = np.array([r["error_kmh"] for r in rows])
    return rows, dict(
        N=len(err),
        unmatched=len(data) - len(err),
        mae_kmh=float(abs(err).mean()),
        bias_kmh=float(err.mean()),
        max_abs_error_kmh=float(abs(err).max()),
        rmse_kmh=float((err @ err / len(err)) ** 0.5),
    )


def sight_checks(root):
    rows = []
    for r in pd.read_csv(root / "sightline_validation.csv").to_dict("records"):
        x, y = r["target_x"], r["lane_y"]
        ev = evaluate_conflict_event(
            [(r["entry_x"], y), (x, y)],
            0.0,
            (x, r["target_y"]),
            x,
            [bus_polygon(r)],
            r["driver_to_bumper_m"],
        )
        if ev["lower_bound"]:
            raise ValueError("Extend sightline check approach to include obstruction")
        pred = ev["d_available_m"]
        rows.append(dict(r, predicted_reveal_m=pred, error_m=pred - r["measured_reveal_m"]))
    if len(rows) < 3:
        raise ValueError("Enter at least three physical checks in sightline_validation.csv")
    return rows, float(np.mean([abs(r["error_m"]) for r in rows]))


def interval_at(t, footprint):
    start = 0.0
    for a, b in sorted(footprint["intervals_s"]):
        if a <= t < b:
            return True, a
        if b <= t:
            start = max(start, b)
    return False, start


def score(root, cfg, footprint, tracks, eps_d, eps_v):
    crossing = cfg["crossing"]
    observed = read_json(root / "manual_event_counts.json")
    counts = dict.fromkeys(
        ("unobstructed_vehicles", "bus_present_events", "overtaking_events", "motorcycles"), 0
    )
    events, segments = [], []
    others = [bus_polygon(o) for o in cfg.get("other_obstructions", [])]
    for key, tr in tracks.items():
        d = tr["direction"]
        if d not in cfg["directions"]:
            continue
        t = crossing_time(tr, crossing[0])
        if t is None:
            continue
        present, start = interval_at(t, footprint)
        path = tr["points"]
        mask = path[:, 1] >= start
        if mask.sum() < 2 or path[mask][0, 1] >= t:
            continue
        counts["bus_present_events" if present else "unobstructed_vehicles"] += 1
        counts["motorcycles"] += int(tr["kind"] == "motorcycle")
        counts["overtaking_events"] += int(key in cfg["overtaking_track_ids"])
        for zone, lines in cfg["zones"].items():
            speed = segment_speed(tr, lines)
            if speed is not None:
                segments.append(
                    dict(
                        track_id=key,
                        direction=d,
                        bus_present=present,
                        zone=zone,
                        speed_kmh=speed * 3.6,
                    )
                )
        obs = others + ([bus_polygon(footprint["bus"])] if present else [])
        event = evaluate_conflict_event(
            path[mask, 2:],
            tr["speed"][mask],
            crossing,
            crossing[0],
            obs,
            cfg["driver_to_bumper_m"],
            eps_d_m=eps_d,
            eps_v_mps=eps_v,
            grade_pct=d * cfg["grade_pct"],
        )
        v = event["v_reveal_kmh"]
        table, note = irc_table_ssd(v) if 20 <= v <= 100 else (None, "Outside table")
        events.append(
            dict(
                event,
                track_id=key,
                direction=d,
                bus_present=present,
                vehicle_class=tr["kind"],
                crossing_s=t,
                window_start_s=start,
                posted_status=posted_status(v / 3.6, cfg["posted_limit_kmh"]),
                design_ssd_m=table,
                design_source=note,
            )
        )
    exclusions = []
    for category, n in counts.items():
        total = observed[category]
        if total is None or total < n:
            raise ValueError(
                f"Check manual_event_counts.json for {category}: accepted {n}, total {total}"
            )
        exclusions.append(
            dict(
                category=category,
                total_observed=total,
                accepted=n,
                excluded=total - n,
                exclusion_rate_pct=100 * (total - n) / total if total else None,
            )
        )
    summaries, speeds = [], {}
    limit = cfg["posted_limit_kmh"]
    for d in cfg["directions"]:
        for present in (False, True):
            for zone in cfg["zones"]:
                values = np.array(
                    [
                        r["speed_kmh"]
                        for r in segments
                        if (r["direction"], r["bus_present"], r["zone"]) == (d, present, zone)
                    ]
                )
                if not len(values):
                    continue
                v85 = float(np.percentile(values, 85))
                summaries.append(
                    dict(
                        direction=d,
                        bus_present=present,
                        zone=zone,
                        N=len(values),
                        mean_speed_kmh=float(values.mean()),
                        v85_kmh=v85,
                        pct_above_posted_limit=float((values > limit).mean() * 100)
                        if limit
                        else None,
                    )
                )
                if present and zone == "conflict_zone":
                    speeds[d] = v85
        if d not in speeds:
            raise ValueError(f"No complete bus-present conflict segments for direction {d}")
    return events, segments, summaries, exclusions, speeds
