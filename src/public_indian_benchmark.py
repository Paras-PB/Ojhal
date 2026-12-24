"""Chennai front-bumper trajectories. Part identifiers and time origins are independent."""

import hashlib
import numpy as np
import pandas as pd
from . import PUBLIC, ROOT, read_json
from .geometry import A, B, bus_polygon, evaluate_conflict_event
from .physics import continuous_ssd_m, irc_table_ssd
from .stress_test import compare, candidates
from .cost_table import cost_table

DATA = ROOT / "data/public_indian_benchmark"
OUT = ROOT / "outputs/public_indian_benchmark"
CLASSES = {1: "Motorcycle", 2: "Car", 3: "Bus", 4: "Truck", 5: "LCV", 6: "Auto-rickshaw"}
# The dictionary uses generic labels, the actual reconstructed workbooks append SCSB.
COLUMNS = {
    "VehicleNumber": "id",
    "VehicleType": "code",
    "Time": "time_s",
    "LongPosSCSB": "x_m",
    "LatPosSCSB": "y_m",
    "Length": "length_m",
    "Width": "width_m",
    "LongVelSCSB": "vx",
    "LatVelSCSB": "vy",
    "Flag": "flag",
}
STATES = ("DEFICIT", "NO_DEFICIT", "INDETERMINATE", "INDETERMINATE_FOV_LIMITED")


def normalize(frame, part):
    missing = set(COLUMNS) - set(frame)
    if missing or frame.empty or not frame.columns.is_unique:
        raise ValueError(
            f"Unexpected Chennai schema. Missing {sorted(missing)} or empty/duplicate columns"
        )
    d = frame[list(COLUMNS)].rename(columns=COLUMNS).apply(pd.to_numeric, errors="raise")
    if not np.isfinite(d.to_numpy()).all() or (d[["width_m", "length_m"]] <= 0).any().any():
        raise ValueError("Non-finite observation or invalid dimensions")
    if not d.code.isin(CLASSES).all() or not d.flag.isin(range(8)).all() or (d.id % 1 != 0).any():
        raise ValueError("Unknown class, flag or vehicle ID")
    if d.duplicated(["id", "time_s"]).any():
        raise ValueError("Duplicate trajectory timestamp")
    if (d.groupby("id")[["code", "length_m", "width_m"]].nunique() > 1).any().any():
        raise ValueError("Inconsistent class or dimensions within a trajectory")
    d["track_id"] = str(part) + "-" + d.id.astype(int).astype(str)
    d["part"] = part
    d["vehicle_class"] = d.code.map(CLASSES)
    d["speed_kmh"] = 3.6 * np.hypot(d.vx, d.vy)
    return d.sort_values(["id", "time_s"]).reset_index(drop=True)


def load_data():
    manifest = read_json(DATA / "dataset_manifest.json")
    parts = []
    for item in manifest["files"]:
        f = DATA / "raw" / item["filename"]
        if not f.is_file():
            raise FileNotFoundError("Run python scripts/fetch_public_indian_data.py first")
        if hashlib.sha256(f.read_bytes()).hexdigest() != item["sha256"]:
            raise ValueError(f"Unverified input {f.name}")
        if f.suffix == ".xlsx":
            part = len(parts) + 1
            if f"Part {part} " not in f.name:
                raise ValueError("Workbook order changed")
            parts.append(normalize(pd.read_excel(f, engine="openpyxl"), part))
    if len(parts) != 2:
        raise ValueError("Expected both Chennai workbooks")
    return manifest, pd.concat(parts, ignore_index=True)


def profiles(d):
    # Each vehicle contributes one mean, irrespective of time spent in view.
    cars = d.groupby(["track_id", "vehicle_class"], as_index=False).speed_kmh.mean()
    records = []
    for label, v in [("Overall", cars), *cars.groupby("vehicle_class")]:
        v85 = float(v.speed_kmh.quantile(0.85))
        design, method = irc_table_ssd(v85) if 20 <= v85 <= 100 else (None, "Outside table")
        records.append(
            dict(
                vehicle_class=label,
                count=len(v),
                mean_kmh=float(v.speed_kmh.mean()),
                v85_kmh=v85,
                continuous_ssd_m=continuous_ssd_m(v85 / 3.6),
                design_ssd_m=design,
                design_source=method,
            )
        )
    edges = d.y_m - d.width_m / 2, d.y_m + d.width_m / 2
    lo, hi = float(edges[0].min()), float(edges[1].max())
    road = dict(
        extreme_edges_m=[lo, hi],
        effective_width_m=hi - lo,
        central_99_edges_m=[float(edges[0].quantile(0.005)), float(edges[1].quantile(0.995))],
        lateral_centres_m=[float(d.y_m.quantile(q)) for q in (1 / 6, 0.5, 5 / 6)],
    )
    return cars, records, road


def interpolation_errors(d, dt=0.5):
    """Internal resolution proxy, not an independent survey or confidence interval."""
    columns = ["time_s", "x_m", "y_m", "vx", "vy"]
    usable = d.loc[d.flag == 0]
    grouped = usable.groupby("track_id")[columns]
    a, b = grouped.shift(1), grouped.shift(-1)
    ok = np.isclose(usable.time_s - a.time_s, dt) & np.isclose(b.time_s - usable.time_s, dt)
    mid = (a + b) / 2
    dist = np.hypot(mid.x_m - usable.x_m, mid.y_m - usable.y_m)[ok]
    dv = (np.hypot(mid.vx, mid.vy) - usable.speed_kmh / 3.6)[ok]
    if not len(dist):
        raise ValueError("No continuous midpoint checks")
    return dict(
        n=len(dist), eps_d_m=float(np.sqrt((dist**2).mean())), eps_v_mps=float(abs(dv).mean())
    )


def episodes(d, clean=True, dt=0.5, both=False):
    for threshold, classes in [(5, ["Bus", "Truck"] if both else ["Bus"]), (15, ["Bus", "Truck"])]:
        low = d[d.vehicle_class.isin(classes) & (d.speed_kmh < threshold)]
        if clean:
            low = low[low.flag == 0]
        found = []
        for _, g in low.groupby("track_id"):
            for _, part in g.groupby((~np.isclose(g.time_s.diff(), dt)).cumsum()):
                if part.time_s.iloc[-1] - part.time_s.iloc[0] >= 2:
                    found.append(part)
        if found:
            return threshold, found
    return 15, []


def locate(delta):
    """Index after first positive crossing and fractional position on that edge."""
    indices = np.flatnonzero((delta[:-1] < 0) & (delta[1:] >= 0))
    if not len(indices):
        return None
    i = int(indices[0]) + 1
    return i, float(-delta[i - 1] / (delta[i] - delta[i - 1]))


def event(path, bus, mode, x_fixed, err, clean, dt=0.5):
    # Work only on the simultaneous portion. Never extrapolate beyond episode ends.
    delta = path.x_m.to_numpy() - (x_fixed if mode == A else path.front.to_numpy() + 1.0)
    hit = locate(delta)
    if hit is None:
        return None
    i, frac = hit
    before = path.iloc[: i + 1]
    start = 0
    if clean:
        gaps = np.flatnonzero((before.flag.to_numpy() != 0) | (before.bus_flag.to_numpy() != 0))
        if len(gaps):
            start = int(gaps[-1]) + 1
        if start >= i:
            return None
    block = before.iloc[start:]
    values = block[["time_s", "x_m", "y_m", "speed_kmh", "front", "bus_y"]].to_numpy(copy=True)
    values[-1] = values[-2] + frac * (values[-1] - values[-2])
    t, x, y, v, bx, by = values.T
    if np.any(np.diff(t) > dt * 1.1 + 1e-6) or x[-1] <= x[-2]:
        return None
    # Couple the bus centre and target to the same reverse arc-length coordinate
    # used by the core raycaster, including the exact fractional conflict sample.
    dist = np.r_[0.0, np.cumsum(np.hypot(np.diff(x), np.diff(y))[::-1])]

    def scene(s):
        front = float(np.interp(s, dist, bx[::-1]))
        centre = float(np.interp(s, dist, by[::-1]))
        rect = bus_polygon(dict(bus, cx=front - bus["length_m"] / 2, cy=centre))
        return ((x_fixed, 0.0) if mode == A else (front + 1.0, centre)), [rect]

    target, polys = scene(0.0)
    result = evaluate_conflict_event(
        list(zip(x, y)),
        v / 3.6,
        target,
        x[-1],
        polys,
        eps_d_m=err["eps_d_m"],
        eps_v_mps=err["eps_v_mps"],
        scene_at_distance=scene,
    )
    return dict(
        result,
        mode=mode,
        conflict_time_s=float(t[-1]),
        conflict_x_m=float(x[-1]),
        approach_m=float(dist[-1]),
        pass_y_m=float(y[-1]),
        pass_kmh=float(v[-1]),
        flagged_samples=int(((block.flag != 0) | (block.bus_flag != 0)).sum()),
    )


def evaluate_episodes(d, err, clean, dt=0.5, both=False):
    threshold, windows = episodes(d, clean, dt, both)
    results, passes, windows_out, excluded = [], [], [], []
    for ep in windows:
        first = ep.iloc[0]
        start, end = float(first.time_s), float(ep.time_s.iloc[-1])
        front = float(ep.x_m.median())
        bus = dict(
            cx=front - float(first.length_m) / 2,
            cy=float(ep.y_m.median()),
            facing=1,
            length_m=float(first.length_m),
            width_m=float(first.width_m),
        )
        tag = dict(bus_id=first.track_id, start_s=start, end_s=end)
        windows_out.append(
            dict(
                tag,
                bus=bus,
                median_front_m=front,
                observations=len(ep),
                mean_speed_kmh=float(ep.speed_kmh.mean()),
                flagged=int((ep.flag != 0).sum()),
            )
        )
        aligned = d[
            (d.part == first.part) & d.time_s.between(start, end) & (d.track_id != first.track_id)
        ].merge(
            ep[["time_s", "x_m", "y_m", "flag"]].rename(
                columns={"x_m": "front", "y_m": "bus_y", "flag": "bus_flag"}
            ),
            on="time_s",
            validate="many_to_one",
        )
        for key, g in aligned.groupby("track_id"):
            g = g.sort_values("time_s")
            hit = locate((g.x_m - g.front).to_numpy())
            if hit is None:
                continue
            i, f = hit
            # All lateral bands on this weakly lane-disciplined carriageway are eligible.
            lateral = (g.y_m - g.bus_y).to_numpy()
            gap = (
                abs(lateral[i - 1] * (1 - f) + lateral[i] * f)
                - (bus["width_m"] + g.width_m.iloc[0]) / 2
            )
            ident = dict(
                tag, track_id=key, vehicle_class=g.vehicle_class.iloc[0], clearance_m=float(gap)
            )
            if gap < 0:
                excluded.append(dict(ident, reason="overlapping bodies"))
                continue
            pair = [event(g, bus, m, front + 1.0, err, clean, dt=dt) for m in (A, B)]
            if any(p is None for p in pair):
                excluded.append(
                    dict(ident, reason="flagged crossing or missing continuous approach")
                )
                continue
            passes.append(dict(ident, speed_kmh=pair[1]["pass_kmh"], y_m=pair[1]["pass_y_m"]))
            results.extend(dict(ident, **p) for p in pair)
    counts = {
        m: {s: sum(r["mode"] == m and r["stopping_status"] == s for r in results) for s in STATES}
        for m in (A, B)
    }
    return dict(
        threshold_kmh=threshold,
        episodes=windows_out,
        passes=passes,
        events=results,
        excluded=excluded,
        counts=counts,
        unique_vehicles=len({p["track_id"] for p in passes}),
    )


def benchmark(d, manifest):
    cars, profile, road = profiles(d)
    errors = interpolation_errors(d)
    primary = evaluate_episodes(d, errors, True)
    sensitivity = evaluate_episodes(d, errors, False)
    if not primary["passes"]:
        raise ValueError("No eligible unflagged passing sample. Cannot estimate passing V85")
    if len(primary["episodes"]) != 1:
        raise ValueError("Review the representative bus selection if the pinned sample changes")
    episode = primary["episodes"][0]
    bus = episode["bus"]
    lane = float(np.median([p["y_m"] for p in primary["passes"]]))
    v85 = float(np.percentile([p["speed_kmh"] for p in primary["passes"]], 85))
    # Add only a hypothetical 3 m recess to the lateral observation envelope.
    lo, hi = road["extreme_edges_m"]
    cfg = dict(
        directions=[1],
        bounds=[float(d.x_m.min()), float(d.x_m.max()), lo - 3.0, hi],
        approach_y_m={"1": lane},
        road_width_m=road["effective_width_m"],
        crossing=[episode["median_front_m"] + 1.0, 0.0],
        mode_b_offset_m=-bus["width_m"] / 2,
        grade_pct=0.0,
        driver_to_bumper_m=2.0,
        candidates=candidates(),
    )
    summaries, rows = compare(cfg, bus, {1: v85}, errors["eps_d_m"], errors["eps_v_mps"])
    costs, rates = cost_table(summaries)
    parts = [
        dict(
            part=int(k),
            vehicles=g.track_id.nunique(),
            timestamps=g.time_s.nunique(),
            samples=len(g),
        )
        for k, g in d.groupby("part")
    ]
    report = dict(
        watermark=PUBLIC,
        source={k: manifest[k] for k in ("title", "doi", "license", "creators", "files")},
        location="Chennai, India | six-lane divided urban arterial",
        parts=parts,
        trajectories=len(cars),
        samples=len(d),
        timestamps=sum(p["timestamps"] for p in parts),
        flagged_samples=int((d.flag != 0).sum()),
        sample_interval_s=0.5,
        profiles=profile,
        road=road,
        interpolation_proxy=errors,
        clean=primary,
        including_flagged=sensitivity,
        passing_v85_kmh=v85,
        passing_ssd_m=continuous_ssd_m(v85 / 3.6),
        passing_design_ssd_m=irc_table_ssd(v85)[0],
        scenario_assumptions=cfg,
        candidates=summaries,
        costs=costs,
        rates=rates,
    )
    return report, rows, cars
