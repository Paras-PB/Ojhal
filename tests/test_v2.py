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
from src.nh65_benchmark import align, fit_offset, score_offset, split_half_align, SPEED
from src.del2_benchmark import raw_interpolation_errors, IRC_HIGHWAY_MIN_SPEED_KMH
from src.workbench_generator import presets, _default_costs
from src.master_report import results


def test_channelization_changes_geometry_and_preserves_early_gap():
    cfg = dict(
        bounds=[-100, 60, -6, 11],
        directions=[1],
        road_width_m=7.0,
        crossing=[0.0, 0.0],
        approach_y_m={"1": 2.66},
        grade_pct=0.0,
        driver_to_bumper_m=2.0,
        mode_b_offset_m=-1.85,
        candidates=candidates(26),
    )
    bus = dict(cx=-8, cy=0.1, length_m=11.0, width_m=2.5, facing=1, heading_rad=0.0)
    summaries, rows = compare(cfg, bus, {1: 50}, 0.15, 0)
    m = [r for r in rows[-24:] if r["pedestrian_mode"] == B]
    assert sum(r["redirected"] for r in m) == 8
    assert all(r["target_x"] == pytest.approx(43.5) for r in m if r["redirected"])
    assert all(not r["redirected"] for r in m if r["longitudinal_offset_m"] < 0)
    assert 0 < summaries[4]["deficit_count"] < summaries[3]["deficit_count"]
    assert summaries[4]["status"] == "RESIDUAL_DEFICIT"
    assert summaries[4]["mode_b_by_offset"] == {"minus_15": "4/4", "zero": "0/4", "plus_15": "4/4"}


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
                grade_pct=p.get("grade", 0.0),
                crossing=[p["crossing"], 0.0],
                driver_to_bumper_m=2.0,
                approach_y_m={"1": p["lane"], "-1": p.get("laneNeg", p["road"] * 0.75)},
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
const dragCheck=evaluate({x:-8,y:0.1,length:11,width:2.5,road:7,lane:2.66,bounds:[-100,100,-10,10],speed:30,f:0.35,dir:1,offset:-1.85,shift:26,dx:11,dy:-3,rail:true,double:false,mode:'B',crossing:0,ed:0,ev:0});
const gradeNeg=evaluate({x:-8,y:0.1,length:11,width:2.5,road:7,lane:2.66,laneNeg:5.6,grade:-5,bounds:[-100,100,-10,10],speed:50,f:0.35,dir:-1,offset:-1.85,shift:26,dx:0,dy:0,rail:false,double:false,mode:'A',crossing:0,ed:0,ev:0});
const gradePos=evaluate({x:-8,y:0.1,length:11,width:2.5,road:7,lane:2.66,laneNeg:5.6,grade:5,bounds:[-100,100,-10,10],speed:50,f:0.35,dir:-1,offset:-1.85,shift:26,dx:0,dy:0,rail:false,double:false,mode:'A',crossing:0,ed:0,ev:0});
console.log(JSON.stringify([requests.flatMap(p=>matrix(p)),anchors,dragCheck,gradeNeg,gradePos]));
"""
    )
    actual, anchors, drag_check, grade_neg, grade_pos = json.loads(
        subprocess.run(
            [node, "-e", js], input=json.dumps(requests), text=True, capture_output=True, check=True
        ).stdout
    )
    assert len(actual) == len(expected) == len(ps) * 2 * 5 * 24
    for a, e in zip(actual, expected):
        assert a["state"] == e.get("stopping_status", "PRUNED")
        if not e["pruned_reason"]:
            assert a["margin"] == pytest.approx(e["margin_m"], abs=1e-7)
    for a, (f, v) in zip(anchors, [(f, v) for f in [0.25, 0.30, 0.35] for v in (0, 10, 20, 25)]):
        assert a == pytest.approx([continuous_ssd_m(v, f=f), sight_limited_ref_speed_kmh(v, f=f)])
    assert drag_check["rail"] == pytest.approx(23.5)
    assert drag_check["redirected"] is False
    assert drag_check["state"] == "DEFICIT"
    assert drag_check["d"] == pytest.approx(1.328125, abs=1e-6)
    assert drag_check["margin"] == pytest.approx(-29.61798603, abs=1e-6)
    # Asymmetric laneNeg (5.6 vs 0.75*7=5.25) and signed grade flipped for dir=-1
    assert grade_neg["lane"] == pytest.approx(5.6)
    assert grade_neg["ssd"] == pytest.approx(continuous_ssd_m(50 / 3.6, grade_pct=5.0))
    assert grade_pos["ssd"] == pytest.approx(continuous_ssd_m(50 / 3.6, grade_pct=-5.0))
    assert all(p["limit"] is None for p in ps)


def test_known_lap_translation_and_split_half():
    x = np.sin(np.arange(120) / 10) * 4 + 20
    a = pd.DataFrame({SPEED: x, "Time(s)": np.arange(120) / 10 + 3})
    b = pd.DataFrame(
        {"Velocity": np.r_[np.zeros(15), x], "ElapsedTimeSeconds": np.arange(135) / 10 + 40}
    )
    lag, e, zero = align(a, b)
    assert lag == 1.5 and abs(e).max() < 1e-8 and abs(zero).mean() > 1
    # Verify fit_offset on H1 is evaluated strictly on disjoint H2.
    h1, h2 = a.iloc[:60], a.iloc[60:]
    k1 = fit_offset(h1, b, t0=float(a["Time(s)"].iloc[0]))
    e_h2 = score_offset(h2, b, k1, t0=float(a["Time(s)"].iloc[0]))
    assert k1 == 1.5 and len(e_h2) == len(h2) and abs(e_h2).max() < 1e-8
    sh = split_half_align(a, b)
    assert sh["delta_t_h1_s"] == sh["delta_t_h2_s"] == 1.5
    assert sh["offset_stability_s"] == 0.0
    assert sh["h1_to_h2"]["n"] == 60 and sh["h2_to_h1"]["n"] == 60


def test_raw_interpolation_errors_nonzero_on_curved_track():
    t = np.arange(10) * 0.1
    df = pd.DataFrame(
        dict(track_id="T1", time_s=t, x_m=t**2, y_m=0.0, speed_kmh=t * 10)
    )
    err = raw_interpolation_errors(df, 0.1)
    assert err["source"] == "raw_pre_resample" and err["eps_d_m"] > 0.005


def test_source_counts_and_disclosure():
    r = results()
    assert r["nh65"]["validation"]["aligned"]["n"] == 833
    assert r["nh65"]["validation"]["out_of_sample"]["n"] > 0
    assert "NOT OJHAL ROADSIDE CAMERA TRACKER" in r["nh65"]["validation"]["label"]
    assert r["del2"]["sample"]["sample_bytes"] < 200_000_000
    rs = r["del2"]["events"]["regime_summary"]
    assert rs["irc_min_speed_kmh"] == IRC_HIGHWAY_MIN_SPEED_KMH
    assert rs["congested_crawl_passes"] + rs["free_flow_passes"] == rs["total_passes"]
    assert "urban_congestion_sensitivity" in r["del2"]["events"]
    crash = r["crashes"]
    assert crash["primary_sample"] == "distinct_rows"
    assert crash["distinct_rows"]["rows"] == 4053
    assert crash["duplicate_rows"] == 4063
    assert crash["source_rows"]["rows"] == 8116
    assert "4,063" in crash["data_hygiene_note"]
    assert "corridor-specific severity" in crash["unavailable"]
    for name in ["chennai", "del2"]:
        e = r[name].get("clean", r[name].get("events"))
        assert all(sum(count.values()) == len(e["passes"]) for count in e["counts"].values())
    for site in r["osm"]["sites"]:
        assert site["lanes"] == 2 and site["width_assumed"] and 0 < site["l_m"] < 150
        assert site["approach_upstream_m"] >= 200.0
        assert len(site["sweeps"]) == 4 and 0 < site["straightness"] <= 1
        s40 = next(s for s in site["sweeps"] if s["speed_kmh"] == 40)
        s80 = next(s for s in site["sweeps"] if s["speed_kmh"] == 80)
        for idx in (0, 1):
            assert s80["candidates"][idx]["worst_case_margin_m"] < s40["candidates"][idx]["worst_case_margin_m"] - 70.0
            assert s80["candidates"][idx]["indeterminate_count"] == 0
        assert all(
            s["candidates"][4]["cost_inr"] - s["candidates"][3]["cost_inr"] == 50000
            for s in site["sweeps"]
        )
        assert len(site["partial_calming_sensitivity"]) == 2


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
    assert 'id="provenance"' in page
    assert "data:font/woff2;base64," in page and "SIL OPEN FONT LICENSE" in page.upper()
    assert "<script src" not in page and "<link rel=" not in page
    engine = page.split("const presets=", 1)[1]
    items, end = json.JSONDecoder().raw_decode(engine)
    assert items == presets(results())
    assert len({item["key"] for item in items}) == 6
    assert all(item["key"] != "synthetic" for item in items)
    costs, _ = json.JSONDecoder().raw_decode(engine[end:].split("costs=", 1)[1])
    assert costs == _default_costs(results())
    node = shutil.which("node")
    if node:
        subprocess.run(
            [node, "--check", "-"],
            input=page.split("<script>")[1].split("</script>")[0],
            encoding="utf8",
            check=True,
        )


def test_core_guards_and_strict_tracker(tmp_path):
    from src.homography import Homography
    from src.tracker import read_tracks
    from src.speed_validator import validate_speed
    import numpy as np

    # Homography rejects z <= 0 behind vanishing line and checks hull even with bounds
    M = np.array([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 1.0, -5.0]])
    with pytest.raises(ValueError):
        Homography.project(M, 0.0, 2.0)
    pts = [
        dict(id=1, pixel_xy=[0, 0], world_xy=[0, 0], split="fit"),
        dict(id=2, pixel_xy=[100, 0], world_xy=[20, 0], split="fit"),
        dict(id=3, pixel_xy=[100, 50], world_xy=[10, 7], split="fit"),
        dict(id=4, pixel_xy=[0, 50], world_xy=[0, 7], split="fit"),
        dict(id=5, pixel_xy=[25, 0], world_xy=[5, 0], split="val"),
        dict(id=6, pixel_xy=[75, 0], world_xy=[15, 0], split="val"),
        dict(id=7, pixel_xy=[50, 50], world_xy=[5, 7], split="val"),
        dict(id=8, pixel_xy=[25, 50], world_xy=[2.5, 7], split="val"),
    ]
    h = Homography(dict(bounds=[0, 20, 0, 7], control_points=pts))
    assert not h.is_in_calibrated_bounds(19.0, 6.5)

    # Strict auto_yolo failure without allow_manual_fallback
    with pytest.raises(RuntimeError, match="auto_yolo"):
        read_tracks(tmp_path, tmp_path / "missing.mp4", h, weights=tmp_path / "missing.pt")

    # validate_speed rejects NaN segment_length_m
    gt = tmp_path / "ground_truth_speeds.csv"
    gt.write_text(
        "vehicle_id,matched_track_id,line1_frame,line1_time_s,line2_frame,line2_time_s,segment_length_m\n"
        "V1,1,0,0.0,1,0.1,nan\n",
        encoding="utf8",
    )
    with pytest.raises(ValueError):
        validate_speed(tmp_path, {"reference_lines_x": [0.0, 10.0]}, {}, [0.0, 0.1])
