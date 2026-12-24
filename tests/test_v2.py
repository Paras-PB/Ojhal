"""Parity and source-integrity checks also run from the lightweight archive."""

import json
import shutil
import subprocess
import numpy as np
import pandas as pd
import pytest
from src import ROOT, read_json
from src.datasets import OUT, MAN, verified, RAW
from src.physics import (
    continuous_ssd_m,
    sight_limited_ref_speed_kmh,
    parametric_sensitivity_sweep,
    SENSITIVITY_LABEL,
)
from src.stress_test import candidates, compare, B
from src.nh65_benchmark import align, SPEED
from src.workbench_generator import presets
from src.master_report import results


def test_channelization_changes_geometry_and_preserves_early_gap():
    cfg = read_json(ROOT / "data/sample_synthetic/site_config.json")
    bus = read_json(ROOT / "data/sample_synthetic/bus_footprints.json")["bus"]
    summaries, rows = compare(cfg, bus, {1: 50}, 0.15, 0)
    m = [r for r in rows[-24:] if r["pedestrian_mode"] == B]
    assert sum(r["redirected"] for r in m) == 8
    assert all(r["target_x"] == pytest.approx(43.5) for r in m if r["redirected"])
    assert all(not r["redirected"] for r in m if r["longitudinal_offset_m"] < 0)
    assert 0 < summaries[4]["deficit_count"] < summaries[3]["deficit_count"]
    assert summaries[4]["status"] == "RESIDUAL_DEFICIT"


def test_sensitivity_kept_separate():
    rows = parametric_sensitivity_sweep(40)
    assert len(rows) == 18 and all(r["label"] == SENSITIVITY_LABEL for r in rows)
    for i in range(6):
        assert rows[i]["margin_m"] < rows[i + 6]["margin_m"] < rows[i + 12]["margin_m"]
        assert rows[i + 12]["ssd_m"] == continuous_ssd_m(rows[i]["speed_kmh"] / 3.6)


def test_javascript_parity():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node is required for the independent JS parity check")
    core = (ROOT / "src/raycast.js").read_text(encoding="utf8")
    assert core in (ROOT / "outputs/ojhal_interactive_workbench.html").read_text(encoding="utf8")
    ps = presets(results())
    requests = []
    expected = []
    for p in ps:
        assert -30 <= p["shift"] <= 30
        for direction in [1, -1]:
            cfg = dict(
                candidates=candidates(p["shift"]),
                road_width_m=p["road"],
                bounds=p["bounds"],
                directions=[direction],
                grade_pct=0.0,
                crossing=[p["crossing"], 0.0],
                driver_to_bumper_m=2.0,
                approach_y_m={"1": p["lane"], "-1": p["road"] * 0.75},
                mode_b_offset_m=p["offset"],
            )
            bus = dict(cx=p["x"], cy=p["y"], length_m=p["length"], width_m=p["width"], facing=1)
            _, rows = compare(cfg, bus, {direction: p["speed"]}, p["ed"], p["ev"])
            for change in cfg["candidates"].values():
                requests.append(
                    dict(
                        p,
                        dir=direction,
                        dx=change["shift_m"],
                        dy=-change["recess_m"],
                        rail=bool(change["guardrail_m"]),
                        speed=min(p["speed"], change["target_kmh"] or p["speed"]),
                        f=0.35,
                    )
                )
            expected.extend(rows)
    js = (
        core
        + """
const requests=JSON.parse(require('fs').readFileSync(0,'utf8'));
const anchors=[.25,.30,.35].flatMap(f=>[0,10,20,25].map(v=>[stopping(v,f),inverse(v,f)]));
console.log(JSON.stringify([requests.flatMap(p=>matrix(p)),anchors]));
"""
    )
    actual, anchors = json.loads(
        subprocess.run(
            [node, "-e", js], input=json.dumps(requests), text=True, capture_output=True, check=True
        ).stdout
    )
    assert len(actual) == len(expected) == 1680
    for a, e in zip(actual, expected):
        assert a["state"] == e.get("stopping_status", "PRUNED")
        if not e["pruned_reason"]:
            assert a["margin"] == pytest.approx(e["margin_m"], abs=1e-7)
    for a, (f, v) in zip(anchors, [(f, v) for f in [0.25, 0.30, 0.35] for v in (0, 10, 20, 25)]):
        assert a == pytest.approx([continuous_ssd_m(v, f=f), sight_limited_ref_speed_kmh(v, f=f)])


def test_known_lap_translation():
    x = np.sin(np.arange(120) / 10) * 4 + 20
    a = pd.DataFrame({SPEED: x, "Time(s)": np.arange(120) / 10 + 3})
    b = pd.DataFrame(
        {"Velocity": np.r_[np.zeros(15), x], "ElapsedTimeSeconds": np.arange(135) / 10 + 40}
    )
    lag, e, zero = align(a, b)
    assert lag == 1.5 and abs(e).max() < 1e-8 and abs(zero).mean() > 1


def test_source_counts_and_disclosure():
    r = results()
    assert r["nh65"]["validation"]["aligned"]["n"] == 833
    assert r["del2"]["sample"]["sample_bytes"] < 200_000_000
    crash = r["crashes"]
    assert crash["duplicate_rows"] == 4063 and sum(crash["reported_corridors"].values()) == 8116
    assert crash["source_rows"]["severe"] == 3612 and crash["distinct_rows"]["rows"] == 4053
    assert "corridor-specific severity" in crash["unavailable"]
    for name in ["chennai", "del2"]:
        e = r[name].get("clean", r[name].get("events"))
        assert all(sum(count.values()) == len(e["passes"]) for count in e["counts"].values())
    for site in r["osm"]["sites"]:
        assert site["lanes"] == 2 and site["width_assumed"] and 0 < site["l_m"] < 150
        assert len(site["sweeps"]) == 4 and 0 < site["straightness"] <= 1
        assert all(
            s["candidates"][4]["cost_inr"] - s["candidates"][3]["cost_inr"] == 50000
            for s in site["sweeps"]
        )


def test_manifest_and_outputs():
    m = read_json(MAN)
    for entry in m["files"] + [f for s in m["sources"].values() for f in s["files"]]:
        assert len(entry["sha256"]) == 64 and entry["size_bytes"] < 350_000_000
        if (RAW / entry["filename"]).exists():
            assert verified(entry["filename"]).stat().st_size == entry["size_bytes"]
    for name, n in [("benchmark", 120), ("nh65", 120), ("del2", 120), ("osm", 1440)]:
        assert len(pd.read_csv(OUT / f"{name}_scenarios.csv")) == n


def test_workbench_bundle_is_current_and_self_contained():
    page = (ROOT / "outputs/ojhal_interactive_workbench.html").read_text(encoding="utf8")
    for name in ["workbench.css", "road_plan.js", "workbench.js", "raycast.js"]:
        assert (ROOT / "src" / name).read_text(encoding="utf8") in page
    assert "data:font/woff2;base64," in page and "SIL OPEN FONT LICENSE" in page.upper()
    assert "<script src" not in page and "<link rel=" not in page
    engine = page.split("const presets=", 1)[1]
    items, end = json.JSONDecoder().raw_decode(engine)
    assert items == presets(results())
    assert len({item["key"] for item in items}) == 7
    costs, _ = json.JSONDecoder().raw_decode(engine[end:].split("costs=", 1)[1])
    assert costs == [s["cost_inr"] for s in read_json(ROOT / "outputs/summary.json")["candidates"]]
    node = shutil.which("node")
    if node:
        subprocess.run(
            [node, "--check", "-"],
            input=page.split("<script>")[1].split("</script>")[0],
            encoding="utf8",
            check=True,
        )
