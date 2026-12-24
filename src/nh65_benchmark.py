"""NH-65 validation uses the four provider-specified work-zone lap pairs with split-half OOS checks."""

from io import BytesIO
from zipfile import ZipFile
import pandas as pd
import numpy as np
from .datasets import verified, NH, model, export
from .del2_benchmark import align_tracks, raw_interpolation_errors
from .public_indian_benchmark import evaluate_episodes
from .physics import continuous_ssd_m

PAIRS = [(2, 1), (3, 2), (5, 5), (6, 6)]
SPEED = "Filtered_Speed(km/h)"
VALIDATION_LABEL = "EXTERNAL UAV-VS-VBOX TELEMETRY VALIDATION (NOT OJHAL ROADSIDE CAMERA TRACKER VALIDATION)"


def metrics(errors):
    errors = np.asarray(errors, float)
    if not len(errors):
        return dict(n=0, mae_kmh=None, bias_kmh=None, rmse_kmh=None, max_error_kmh=None)
    return dict(
        n=len(errors),
        mae_kmh=float(abs(errors).mean()),
        bias_kmh=float(errors.mean()),
        rmse_kmh=float(np.sqrt((errors**2).mean())),
        max_error_kmh=float(abs(errors).max()),
    )


def _check_lap(a, b):
    x, y = a[SPEED].to_numpy(float), b.Velocity.to_numpy(float)
    t, u = a["Time(s)"].to_numpy(float), b.ElapsedTimeSeconds.to_numpy(float)
    if not (
        np.isfinite(x).all()
        and np.isfinite(y).all()
        and np.allclose(np.diff(t), 0.1, atol=0.011)
        and np.allclose(np.diff(u), 0.1, atol=0.011)
    ):
        raise ValueError("Review lap clock or missing measurements")
    return x, y, t, u


def _sample_err(x, y, t, u, t0, u0, k):
    times = (t - t0) + k / 10
    mask = (times >= -1e-6) & (times <= u[-1] - u0 + 1e-6)
    return x[mask] - np.interp(times[mask], u - u0, y)


def fit_offset(train_a, b, t0=None, min_overlap_frac=0.75):
    """Fit one constant 0.1 s time translation strictly on train_a against V-Box series b."""
    x, y, t, u = _check_lap(train_a, b)
    t0 = float(t[0]) if t0 is None else float(t0)
    u0 = float(u[0])
    overlap = int(np.ceil(min_overlap_frac * min(len(x), len(y))))
    span = u[-1] - u0
    k_lo = int(np.floor((0.0 - (t[-1] - t0)) * 10))
    k_hi = int(np.ceil((span - (t[0] - t0)) * 10))

    def rms(k):
        e = _sample_err(x, y, t, u, t0, u0, k)
        return float(e @ e / len(e)) if len(e) >= overlap else float("inf")

    k_best = min(range(k_lo, k_hi + 1), key=rms)
    if not np.isfinite(rms(k_best)):
        raise ValueError("Insufficient overlap to fit time offset")
    return k_best / 10


def score_offset(eval_a, b, lag_s, t0=None):
    """Evaluate a fixed time translation strictly on held-out eval_a."""
    x, y, t, u = _check_lap(eval_a, b)
    t0 = float(t[0]) if t0 is None else float(t0)
    u0 = float(u[0])
    k = round(lag_s * 10)
    return _sample_err(x, y, t, u, t0, u0, k)


def align(a, b):
    x, y, t, u = _check_lap(a, b)
    lag_s = fit_offset(a, b, t0=float(t[0]), min_overlap_frac=0.75)
    err = score_offset(a, b, lag_s, t0=float(t[0]))
    zero = score_offset(a, b, 0.0, t0=float(t[0]))
    return lag_s, err, zero


def split_half_align(a, b):
    """Split drone lap chronologically into H1 and H2, fit on each half, score on the disjoint half."""
    _check_lap(a, b)
    mid = len(a) // 2
    if mid < 10 or len(a) - mid < 10:
        raise ValueError("Lap too short for split-half validation")
    t0 = float(a["Time(s)"].iloc[0])
    h1, h2 = a.iloc[:mid], a.iloc[mid:]
    delta_t_h1 = fit_offset(h1, b, t0=t0, min_overlap_frac=0.75)
    err_h1_to_h2 = score_offset(h2, b, delta_t_h1, t0=t0)
    delta_t_h2 = fit_offset(h2, b, t0=t0, min_overlap_frac=0.75)
    err_h2_to_h1 = score_offset(h1, b, delta_t_h2, t0=t0)
    return dict(
        delta_t_h1_s=delta_t_h1,
        delta_t_h2_s=delta_t_h2,
        offset_stability_s=abs(delta_t_h1 - delta_t_h2),
        err_h1_to_h2=err_h1_to_h2,
        err_h2_to_h1=err_h2_to_h1,
        h1_to_h2=metrics(err_h1_to_h2),
        h2_to_h1=metrics(err_h2_to_h1),
    )


def validate():
    pairs = []
    oos_fwd = []
    oos_rev = []
    errors = []
    unadjusted = []
    with (
        ZipFile(verified("Drone_Laps_Work Zone Validation.zip")) as drone,
        ZipFile(verified("V-Box Laps_Work Zone Validation.zip")) as gps,
    ):
        for i, j in PAIRS:
            a = pd.read_excel(BytesIO(drone.read(f"Drone_Laps/Lap{i}.xlsx")))
            b = pd.read_excel(BytesIO(gps.read(f"V-Box Laps/Lap{j}_Vbox.xlsx")))
            # Check Velocity units against the physical acceleration channel.
            dv = b.Velocity.diff() / b.ElapsedTimeSeconds.diff()
            accel = b["Acceleration (m/s^2)"]
            check = [float((dv / factor - accel).abs().mean()) for factor in (3.6, 1)]
            if check[0] >= check[1]:
                raise ValueError("Velocity units need review")
            sh = split_half_align(a, b)
            lag, err, zero = align(a, b)
            pairs.append(
                dict(
                    drone=i,
                    vbox=j,
                    delta_t_h1_s=sh["delta_t_h1_s"],
                    delta_t_h2_s=sh["delta_t_h2_s"],
                    offset_stability_s=sh["offset_stability_s"],
                    oos_h1_to_h2=sh["h1_to_h2"],
                    oos_h2_to_h1=sh["h2_to_h1"],
                    lag_s=lag,
                    drone_samples=len(a),
                    vbox_samples=len(b),
                    drone_start_s=float(a["Time(s)"].iloc[0]),
                    vbox_start_s=float(b.ElapsedTimeSeconds.iloc[0]),
                    acceleration_mae_mps2_kmh_vs_mps=check,
                    **metrics(err),
                )
            )
            oos_fwd.extend(sh["err_h1_to_h2"])
            oos_rev.extend(sh["err_h2_to_h1"])
            errors.extend(err)
            unadjusted.extend(zero)
    return dict(
        label=VALIDATION_LABEL,
        out_of_sample=metrics(oos_fwd),
        out_of_sample_reverse=metrics(oos_rev),
        aligned=metrics(errors),
        equal_start=metrics(unadjusted),
        max_offset_drift_s=max(p["offset_stability_s"] for p in pairs),
        pairs=pairs,
        method=(
            "V-Box Velocity interpreted as km/h by acceleration consistency. Each lap is split "
            "chronologically into H1 and H2. Primary metrics fit one 0.1 s lag strictly on H1 and "
            "evaluate strictly on held-out H2 (reverse H2 to H1 also logged with |delta_t_h1 - delta_t_h2|). "
            "Full-lap in-sample alignment is retained as a secondary diagnostic only."
        ),
    )


def heavy_passes(file):
    d = pd.read_excel(file, sheet_name="Filtered Frame-by-Frame Data")
    parts = []
    for lane, a in d.groupby("Lane"):
        g = a.groupby("VehicleID")[["Position_X_m", "Position_Y_m"]]
        dx, dy = (g.last() - g.first()).median()
        c, s = dx / np.hypot(dx, dy), dy / np.hypot(dx, dy)
        x, y = a.Position_X_m, a.Position_Y_m
        transverse = -s * x + c * y
        p = pd.DataFrame(
            dict(
                part=lane,
                track_id=f"H-{lane}-" + a.VehicleID.astype(str),
                vehicle_class=a.VehicleType.replace({"CV": "Truck"}),
                time_s=a["Time(s)"],
                x_m=x * c + y * s + a.Vehicle_Length_m / 2,
                y_m=transverse - transverse.min() + 0.5,
                speed_kmh=a[SPEED],
                length_m=a.Vehicle_Length_m,
                width_m=a.Vehicle_Width_m,
            )
        )
        parts.append(p)
    raw = pd.concat(parts, ignore_index=True)
    err = raw_interpolation_errors(raw, 0.1)
    d = align_tracks(raw, 0.1)
    results = evaluate_episodes(d, err, True, 0.1, True)
    results["interpolation_proxy"] = err
    results["interpretation"] = (
        "CV is a commercial-vehicle obstruction proxy, not a confirmed heavy class. Separate entry and exit tracks are rotated to median motion. Approximate centre contacts are interpolated to 0.1 s. Diversion curvature limits straight-axis interpretation."
    )
    return results


def run():
    val = validate()
    file = verified("sample trajectory output.xlsx")
    summary = pd.read_excel(file, sheet_name="Vehicle Summary (Filtered)")
    dims = (
        pd.read_excel(file, sheet_name="Vehicle Dimension Statistics")
        .set_index("Vehicle Type")
        .loc["CV"]
    )
    profiles = []
    for name, df in [("Overall", summary), *summary.groupby("VehicleType")]:
        v = df.AverageSpeed_kmh
        profiles.append(
            dict(
                vehicle_class=name,
                count=len(v),
                mean_kmh=float(v.mean()),
                v85_kmh=float(v.quantile(0.85)),
            )
        )
    v = profiles[0]["v85_kmh"]
    bus = dict(
        cx=-2.5 - float(dims["Median Length"]) / 2,
        cy=0.1,
        length_m=float(dims["Median Length"]),
        width_m=float(dims["Median Width"]),
        facing=1,
    )
    cfg, rows = model(
        "NH-65 · Sangareddy", bus, v, 3.1, 7.0, NH, eps=(0.0, val["out_of_sample"]["mae_kmh"] / 3.6)
    )
    video = "No eligible clip. Latest record lists two lap archives. Earlier archive videos are 1,363,174,181 to 3,760,708,550 bytes, above the 350 MB limit. No real-video FPS or privacy test."
    r = dict(
        stamp=NH,
        license="CC BY 4.0",
        concept_doi="10.5281/zenodo.20398272",
        lap_doi="10.5281/zenodo.21343860",
        sample_doi="10.5281/zenodo.20398273",
        validation=val,
        video=video,
        profiles=profiles,
        continuous_ssd_m=continuous_ssd_m(v / 3.6),
        scenario=cfg,
        events=heavy_passes(file),
        notes=(
            "The sample workbook uses per-vehicle average speeds. Work-zone V85 is not free-flow highway speed. "
            "Median CV dimensions and V85 are projected onto an assumed level 7 m template with a 3.1 m passing line and nose 2.5 m before crossing. "
            "Speed uncertainty uses held-out split-half (H1 to H2) UAV minus V-Box MAE. No roadside position error is measured. Campus validation files are excluded."
        ),
    )
    return export("nh65", r, rows)
