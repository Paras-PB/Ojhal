"""NH-65 validation uses only the four provider-specified work-zone lap pairs."""

from io import BytesIO
from zipfile import ZipFile
import pandas as pd
import numpy as np
from .datasets import verified, NH, model, export
from .del2_benchmark import align_tracks
from .public_indian_benchmark import interpolation_errors, evaluate_episodes
from .physics import continuous_ssd_m

PAIRS = [(2, 1), (3, 2), (5, 5), (6, 6)]
SPEED = "Filtered_Speed(km/h)"


def metrics(errors):
    errors = np.asarray(errors, float)
    return dict(
        n=len(errors),
        mae_kmh=float(abs(errors).mean()),
        bias_kmh=float(errors.mean()),
        rmse_kmh=float(np.sqrt((errors**2).mean())),
        max_error_kmh=float(abs(errors).max()),
    )


def align(a, b):
    x, y = a[SPEED].to_numpy(float), b.Velocity.to_numpy(float)
    t, u = a["Time(s)"].to_numpy(float), b.ElapsedTimeSeconds.to_numpy(float)
    if not (
        np.isfinite(x).all()
        and np.isfinite(y).all()
        and np.allclose(np.diff(t), 0.1, atol=0.011)
        and np.allclose(np.diff(u), 0.1, atol=0.011)
    ):
        raise ValueError("Review lap clock or missing measurements")

    # Estimate ONE time translation. No stretching, scaling or speed-offset fitting.
    def sample(k):
        times = (t - t[0]) + k / 10
        mask = (times >= -1e-6) & (times <= u[-1] - u[0] + 1e-6)
        return x[mask] - np.interp(times[mask], u - u[0], y)

    overlap = int(np.ceil(0.75 * min(len(x), len(y))))

    def rms(k):
        e = sample(k)
        return (e @ e / len(e)) if len(e) >= overlap else float("inf")

    k = min(range(overlap - len(x), len(y) - overlap + 1), key=rms)
    return k / 10, sample(k), sample(0)


def validate():
    pairs = []
    errors = []
    unadjusted = []
    with (
        ZipFile(verified("Drone_Laps_Work Zone Validation.zip")) as drone,
        ZipFile(verified("V-Box Laps_Work Zone Validation.zip")) as gps,
    ):
        for i, j in PAIRS:
            a = pd.read_excel(BytesIO(drone.read(f"Drone_Laps/Lap{i}.xlsx")))
            b = pd.read_excel(BytesIO(gps.read(f"V-Box Laps/Lap{j}_Vbox.xlsx")))
            lag, err, zero = align(a, b)
            # Check Velocity units against the physical acceleration channel.
            dv = b.Velocity.diff() / b.ElapsedTimeSeconds.diff()
            accel = b["Acceleration (m/s^2)"]
            check = [float((dv / factor - accel).abs().mean()) for factor in (3.6, 1)]
            if check[0] >= check[1]:
                raise ValueError("Velocity units need review")
            pairs.append(
                dict(
                    drone=i,
                    vbox=j,
                    lag_s=lag,
                    drone_samples=len(a),
                    vbox_samples=len(b),
                    drone_start_s=float(a["Time(s)"].iloc[0]),
                    vbox_start_s=float(b.ElapsedTimeSeconds.iloc[0]),
                    acceleration_mae_mps2_kmh_vs_mps=check,
                    **metrics(err),
                )
            )
            errors.extend(err)
            unadjusted.extend(zero)
    return dict(
        aligned=metrics(errors),
        equal_start=metrics(unadjusted),
        pairs=pairs,
        method="V-Box Velocity interpreted as km/h by acceleration consistency. Compare filtered UAV km/h minus V-Box. Clocks have different origins. One fitted 0.1 s lag per published pair minimizes speed RMSE with at least 75% of the shorter series retained. No dynamic warping. Results are conditional on in-sample alignment, not independent clock validation.",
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
                track_id="H-" + a.VehicleID.astype(str),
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
    d = align_tracks(pd.concat(parts), 0.1)
    err = interpolation_errors(d, 0.1)
    results = evaluate_episodes(d, err, True, 0.1, True)
    results["interpolation_proxy"] = err
    results["interpretation"] = (
        "CV is a commercial-vehicle obstruction proxy, not a confirmed heavy class. Separate entry/exit tracks rotated to median motion. Assume approximate centre contacts and interpolate to 0.1 s. Diversion curvature limits straight-axis interpretation."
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
        "NH-65 · Sangareddy", bus, v, 3.1, 7.0, NH, eps=(0.0, val["aligned"]["mae_kmh"] / 3.6)
    )
    video = "No eligible clip. Latest record lists two lap archives. Earlier archive videos are 1,363,174,181 to 3,760,708,550 bytes, above the 250 MB limit. No real-video FPS or privacy test."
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
        notes="The sample workbook uses per-vehicle average speeds. Work-zone V85 is not free-flow highway speed. Project its median CV dimensions and V85 onto an assumed level 7 m template, 3.1 m passing line, nose 2.5 m before crossing. Speed uncertainty is aligned lap MAE. No roadside position error measured. Campus validation files are separate and excluded.",
    )
    return export("nh65", r, rows)
