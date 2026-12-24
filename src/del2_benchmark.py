"""DataFromSky DEL2 bounded, ID-ordered prefix. Do not join unsynchronised row indices."""

import io
import numpy as np
import pandas as pd
from .datasets import verified, DEL, model, export
from .public_indian_benchmark import profiles, interpolation_errors, evaluate_episodes

HEADER = {
    "Track ID": "id",
    "Type": "vehicle_class",
    "Track Width [m]": "width_m",
    "Track Length [m]": "length_m",
    "x [m]": "x_m",
    "y [m]": "y_m",
    "Speed [km/h]": "speed_kmh",
    "Time [s]": "time_s",
}


def align_tracks(source, dt):
    """Sample every track on a common timestamp grid within its own support."""
    blocks = []
    for key, g in source.groupby("track_id"):
        g = g.sort_values("time_s")
        t = g.time_s.to_numpy()
        if np.any(np.diff(t) <= 0) or np.any(np.diff(t) > dt * 1.1):
            raise ValueError(f"Discontinuous time axis for {key}")
        grid = np.arange(np.ceil(t[0] / dt - 1e-6), np.floor(t[-1] / dt + 1e-6) + 1) * dt
        if len(grid) < 2:
            continue
        out = pd.DataFrame({k: np.interp(grid, t, g[k]) for k in ("x_m", "y_m", "speed_kmh")})
        out["time_s"] = np.round(grid, 6)
        for k in ("length_m", "width_m", "vehicle_class", "track_id", "part"):
            out[k] = g[k].iloc[0]
        out["flag"] = 0
        # Velocity magnitude is supplied, direction only used for the midpoint proxy.
        out["vx"] = out.speed_kmh / 3.6
        out["vy"] = 0.0
        blocks.append(out)
    return pd.concat(blocks, ignore_index=True)


def load():
    data = verified("del2_prefix.csv").read_bytes()
    body = data[: data.rfind(b"\n") + 1]
    a = pd.read_csv(io.BytesIO(body), sep=";", skipinitialspace=True, usecols=list(HEADER)).rename(
        columns=HEADER
    )
    if (
        a.isna().any().any()
        or a.duplicated(["id", "time_s"]).any()
        or (a[["length_m", "width_m"]] <= 0).any().any()
    ):
        raise ValueError("Unexpected DEL2 dimensions or timestamps")
    # Exclude the truncated last track and tracks outside the main unidirectional band.
    last = int(a.id.iloc[-1])
    a = a[(a.id != last) & (a.vehicle_class != "Pedestrian")].copy()
    a["part"] = 1
    a["track_id"] = "D-" + a.id.astype(str)
    g = a.groupby("id")
    selected = (g.y_m.median() >= 0) & (g.x_m.first() > g.x_m.last())
    fleet = profiles(a)[1]
    d = a[a.id.isin(selected[selected].index)].copy()
    d["vehicle_class"] = d.vehicle_class.replace({"Heavy Vehicle": "Truck"})
    # Centre coordinates from the record. Estimate front using a road-aligned footprint.
    d.x_m = -d.x_m + d.length_m / 2
    origin = float((d.y_m - d.width_m / 2).min())
    d.y_m -= origin
    return d, dict(
        all_vehicle_profiles=fleet,
        truncated_id=last,
        excluded_other_band_or_direction=int((~selected).sum()),
        source_y_origin=origin,
        sample_bytes=len(data),
        sample_rows=len(a),
        source_tracks=a.id.nunique(),
    )


def run():
    data, info = load()
    _, profile, road = profiles(data)
    dt = 0.1001
    aligned = align_tracks(data, dt)
    err = interpolation_errors(aligned, dt)
    events = evaluate_episodes(aligned, err, True, dt, True)
    passes = events["passes"]
    if not passes:
        raise ValueError("No observed DEL2 passes with both targets in coverage")
    v85 = float(np.percentile([p["speed_kmh"] for p in passes], 85))
    # Most simultaneous passing observations, tied by earliest episode.
    eligible = [
        e
        for e in events["episodes"]
        if e["median_front_m"] + 46 <= data.x_m.max()
        and e["median_front_m"] - 2 * e["bus"]["length_m"] - 16.5 >= data.x_m.min()
    ]
    ep = max(
        eligible,
        key=lambda e: (
            sum(p["bus_id"] == e["bus_id"] and p["start_s"] == e["start_s"] for p in passes),
            -e["start_s"],
        ),
    )
    bus = ep["bus"]
    lane = float(np.median([p["y_m"] for p in passes]))
    width = road["effective_width_m"]
    cfg, rows = model(
        "DEL2 · NCR",
        bus,
        v85,
        lane,
        width,
        DEL,
        ep["median_front_m"] + 1.0,
        bounds=[float(data.x_m.min()), float(data.x_m.max()), -3.0, width + 3.0],
        eps=(err["eps_d_m"], err["eps_v_mps"]),
    )
    r = dict(
        stamp=DEL,
        doi="10.5281/zenodo.17745348",
        license="CC BY 4.0",
        sample=info,
        notes="First 40 MB in ID order. Time and fleet selection bias. Last partial ID and pedestrian excluded. Main travel band uses median source Y >= 0 and decreasing X. Reverse X and add half length for the estimated front. Common 0.1001 s interpolation grid. Main-band body envelope is not survey width. Each pass is the first front-order change per vehicle and episode with positive clearance and both targets in support. Use the episode with most passes among those with room for all offsets and rail-end targets. 30 km/h is a ceiling, never an imposed speed increase.",
        trajectories=data.track_id.nunique(),
        samples=len(data),
        profiles=profile,
        road=road,
        interpolation_proxy=err,
        events=events,
        selected_episode=ep,
        scenario=cfg,
    )
    return export("del2", r, rows)
