"""DataFromSky DEL2 bounded, ID-ordered prefix. Do not join unsynchronised row indices."""

import io
import numpy as np
import pandas as pd
from .datasets import verified, DEL, model, export
from .geometry import A, B
from .physics import classify_margin, continuous_ssd_m
from .public_indian_benchmark import profiles, evaluate_episodes, STATES

IRC_HIGHWAY_MIN_SPEED_KMH = 20.0
FRAME_LABEL = "NON-LANE-BASED CONGESTED TRAFFIC INGESTION STRESS TEST"
CONGESTION_SENSITIVITY_LABEL = "NON-IRC URBAN CONGESTION SENSITIVITY: T = 1.0 s"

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


def raw_interpolation_errors(source, dt):
    """Midpoint linear-interpolation proxy computed on raw observations before resampling."""
    usable = source.sort_values(["track_id", "time_s"])
    grouped = usable.groupby("track_id")[["time_s", "x_m", "y_m", "speed_kmh"]]
    a, b = grouped.shift(1), grouped.shift(-1)
    tol = max(0.015, dt * 0.15)
    ok = (
        np.isclose(usable.time_s - a.time_s, dt, atol=tol)
        & np.isclose(b.time_s - usable.time_s, dt, atol=tol)
    )
    mid = (a + b) / 2
    dist = np.hypot(mid.x_m - usable.x_m, mid.y_m - usable.y_m)[ok]
    dv = ((mid.speed_kmh - usable.speed_kmh) / 3.6)[ok]
    if not len(dist):
        raise ValueError("No continuous raw midpoint checks")
    return dict(
        n=int(len(dist)),
        source="raw_pre_resample",
        eps_d_m=float(np.sqrt((dist**2).mean())),
        eps_v_mps=float(abs(dv).mean()),
    )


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


def annotate_regime_and_sensitivity(events, err):
    """Tag passing events against IRC minimum design speed and add T = 1.0 s sensitivity."""
    for e in events["events"]:
        e["regime_flag"] = (
            "CONGESTED_CRAWL_OUT_OF_IRC_REGIME"
            if e["pass_kmh"] < IRC_HIGHWAY_MIN_SPEED_KMH
            else "WITHIN_IRC_SPEED_REGIME"
        )
    for p in events["passes"]:
        p["regime_flag"] = (
            "CONGESTED_CRAWL_OUT_OF_IRC_REGIME"
            if p["speed_kmh"] < IRC_HIGHWAY_MIN_SPEED_KMH
            else "WITHIN_IRC_SPEED_REGIME"
        )
    total_passes = len(events["passes"])
    crawl_passes = sum(p["speed_kmh"] < IRC_HIGHWAY_MIN_SPEED_KMH for p in events["passes"])
    free_passes = total_passes - crawl_passes
    regime_counts = {}
    for flag in ("CONGESTED_CRAWL_OUT_OF_IRC_REGIME", "WITHIN_IRC_SPEED_REGIME"):
        regime_counts[flag] = {
            m: sum(
                1 for e in events["events"] if e["mode"] == m and e["regime_flag"] == flag
            )
            for m in (A, B)
        }
    t1_counts = {m: {s: 0 for s in STATES} for m in (A, B)}
    for e in events["events"]:
        res = classify_margin(
            e["d_available_m"],
            e["v_reveal_kmh"] / 3.6,
            err["eps_d_m"],
            err["eps_v_mps"],
            T=1.0,
        )
        if e["reveal_status"] == "OCCLUDED_TO_CONFLICT":
            st = "DEFICIT"
        elif e["lower_bound"]:
            st = "NO_DEFICIT" if res["margin_m"] > res["eps_margin_m"] else "INDETERMINATE_FOV_LIMITED"
        else:
            st = res["stopping_status"]
        t1_counts[e["mode"]][st] += 1
    events["regime_summary"] = dict(
        irc_min_speed_kmh=IRC_HIGHWAY_MIN_SPEED_KMH,
        total_passes=total_passes,
        congested_crawl_passes=crawl_passes,
        congested_crawl_pct=100.0 * crawl_passes / total_passes if total_passes else 0.0,
        free_flow_passes=free_passes,
        free_flow_pct=100.0 * free_passes / total_passes if total_passes else 0.0,
        by_mode=regime_counts,
    )
    events["urban_congestion_sensitivity"] = dict(
        label=CONGESTION_SENSITIVITY_LABEL,
        reaction_time_s=1.0,
        counts=t1_counts,
    )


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
    err = raw_interpolation_errors(data, dt)
    aligned = align_tracks(data, dt)
    events = evaluate_episodes(aligned, err, True, dt, True)
    annotate_regime_and_sensitivity(events, err)
    passes = events["passes"]
    if not passes:
        raise ValueError("No observed DEL2 passes with both targets in coverage")
    v85 = float(np.percentile([p["speed_kmh"] for p in passes], 85))
    ssd_irc_v85 = continuous_ssd_m(v85 / 3.6, T=2.5)
    ssd_t1_v85 = continuous_ssd_m(v85 / 3.6, T=1.0)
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
        frame_label=FRAME_LABEL,
        doi="10.5281/zenodo.17745348",
        license="CC BY 4.0",
        sample=info,
        irc_v85_ssd_m=ssd_irc_v85,
        t1_v85_ssd_m=ssd_t1_v85,
        notes=(
            f"{FRAME_LABEL}. First 40 MB in ID order introduces time and fleet selection bias. "
            "The last partial ID and pedestrians are excluded. Main travel band uses median source Y >= 0 and decreasing X. "
            "X is reversed and half length is added to estimate the front bumper. Interpolation uncertainty is computed on raw "
            "observations before 0.1001 s resampling. Main-band body envelope is not survey width. "
            f"At passing V85 {v85:.2f} km/h, IRC T=2.5 s requires {ssd_irc_v85:.2f} m SSD, inflating crawl-regime deficits. "
            "30 km/h is a ceiling, never an imposed speed increase."
        ),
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
