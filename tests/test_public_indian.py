"""Schema and deterministic thresholds, plus a pinned-data check when fetched."""

import numpy as np
import pandas as pd
import pytest
from src import PUBLIC
from src.public_indian_benchmark import (
    DATA,
    A,
    B,
    normalize,
    episodes,
    load_data,
    benchmark,
    locate,
)


def sample():
    return pd.DataFrame(
        dict(
            VehicleNumber=[1] * 5,
            VehicleType=[3] * 5,
            Time=[0, 0.5, 1, 1.5, 2],
            Length=12.0,
            Width=2.5,
            LongPosSCSB=20.0,
            LatPosSCSB=1.0,
            LongVelSCSB=0.0,
            LatVelSCSB=0.0,
            Flag=0,
        )
    )


def test_workbook_units_and_part_ids():
    raw = sample()
    raw["LongVelSCSB"] = 3.0
    raw["LatVelSCSB"] = 4.0
    d = normalize(raw, 1)
    assert d.track_id.iloc[0] != normalize(raw, 2).track_id.iloc[0]
    assert d.vehicle_class.iloc[0] == "Bus"
    assert d.speed_kmh.iloc[0] == 18
    assert d.x_m.iloc[0] == 20 and d.y_m.iloc[0] == 1


@pytest.mark.parametrize("fault", ["missing", "duplicate", "class", "size", "nonfinite", "flag"])
def test_reject_invalid_schema(fault):
    a = sample()
    if fault == "missing":
        a = a.rename(columns={"LongPosSCSB": "LongPos"})
    if fault == "duplicate":
        a.loc[1, "Time"] = 0
    if fault == "class":
        a.loc[0, "VehicleType"] = 99
    if fault == "size":
        a.loc[0, "Length"] = 0
    if fault == "nonfinite":
        a.loc[1, "LongVelSCSB"] = np.nan
    if fault == "flag":
        a.loc[0, "Flag"] = 8
    with pytest.raises(ValueError):
        normalize(a, 1)


def test_episode_duration_flags_threshold_and_fallback():
    df = normalize(sample(), 1)
    threshold, windows = episodes(df)
    assert threshold == 5 and len(windows) == 1
    assert not episodes(df.iloc[:4])[1]
    df.loc[2, "flag"] = 1
    assert not episodes(df)[1]
    assert len(episodes(df, False)[1]) == 1
    df["flag"] = 0
    df["speed_kmh"] = 5.0
    assert episodes(df)[0] == 15 and len(episodes(df)[1]) == 1
    df["vehicle_class"] = "Truck"
    assert len(episodes(df)[1]) == 1
    df["speed_kmh"] = 15.0
    assert not episodes(df)[1]


def test_pass_requires_observed_order_change():
    assert locate(np.array([-3.0, 1.0])) == (1, 0.75)
    assert locate(np.array([5.0, 2.0, -1.0])) is None


def test_chennai_bundled_excerpt_offline():
    from src.public_indian_benchmark import evaluate_episodes, interpolation_errors

    excerpt = DATA / "chennai_episode_excerpt.csv"
    assert excerpt.is_file() and excerpt.stat().st_size < 1_000_000
    d = pd.read_csv(excerpt)
    err = interpolation_errors(d)
    ev = evaluate_episodes(d, err, True)
    assert ev["unique_vehicles"] == 4
    assert all(ev["counts"][m]["DEFICIT"] == 4 for m in (A, B))


@pytest.mark.skipif(
    not list((DATA / "raw").glob("*.xlsx")),
    reason="Run fetch_public_indian_data.py to test pinned workbooks",
)
def test_pinned_workbooks_end_to_end():
    manifest, d = load_data()
    r, rows, _ = benchmark(d, manifest)
    assert r["watermark"] == PUBLIC and r["trajectories"] == 3004 and r["samples"] == 112650
    assert sum(p["count"] for p in r["profiles"][1:]) == 3004
    assert r["clean"]["unique_vehicles"] == 4
    assert r["including_flagged"]["unique_vehicles"] == 11
    assert all(e["flagged_samples"] == 0 for e in r["clean"]["events"])
    assert all(r["clean"]["counts"][m]["DEFICIT"] == 4 for m in (A, B))
    assert r["passing_v85_kmh"] == pytest.approx(44.67331665)
    assert len({(row["candidate"], row["scenario"]) for row in rows}) == 120
    assert [(s["mode_A"], s["mode_B"]) for s in r["candidates"][:4]] == [
        ("8/12", "12/12"),
        ("6/12", "12/12"),
        ("6/12", "12/12"),
        ("0/12", "12/12"),
    ]
