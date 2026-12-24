"""Verified local inputs, provenance and shared counterfactual configuration."""

import hashlib
import pandas as pd
from . import ROOT, read_json, write_json
from .stress_test import compare, candidates
from .cost_table import cost_table
from .physics import parametric_sensitivity_sweep

DATA = ROOT / "data/public_indian_benchmark"
RAW = DATA / "raw"
OUT = ROOT / "outputs/public_indian_benchmark"
MAN = DATA / "dataset_manifest.json"
OSM = "REAL OSM RURAL VILLAGE GEOMETRY + PARAMETRIC OPERATING-SPEED SWEEP (LOCAL CAMERA SPEED SURVEY REQUIRED BEFORE CONSTRUCTION)"
DEL = "DOI 10.5281/zenodo.17745348 | DEL2, National Capital Region, India | urban three-lane UAV midblock | bounded sample, not rural field evidence"
NH = "DOI 10.5281/zenodo.20398272 (v2 10.5281/zenodo.21343860, v1 10.5281/zenodo.20398273) | NH-65 Sangareddy, Telangana | highway work zone UAV, not village bus-stop evidence"
CRASH = "DOI 10.5281/zenodo.16946653 | Pune–Solapur, Barwa Adda–Panagarh, Chengapally–Walayar and Nagpur | national highways, retrospective records, no site-level attribution"


def verified(name):
    m = read_json(MAN)
    items = m["files"] + [f for s in m["sources"].values() for f in s["files"]]
    item = next((i for i in items if i["filename"] == name), None)
    path = RAW / name
    if not item or not path.exists():
        raise FileNotFoundError(name)
    if hashlib.sha256(path.read_bytes()).hexdigest() != item["sha256"]:
        raise ValueError(f"SHA-256 mismatch for {name}")
    return path


def model(
    name,
    bus,
    velocity,
    lane,
    width,
    stamp,
    crossing=0.0,
    bounds=None,
    shift=26.0,
    eps=(0.0, 0.0),
    offset=None,
):
    cfg = dict(
        directions=[1],
        approach_y_m={"1": lane},
        road_width_m=width,
        crossing=[crossing, 0.0],
        driver_to_bumper_m=2.0,
        grade_pct=0.0,
        mode_b_offset_m=-bus["width_m"] / 2 if offset is None else offset,
        bounds=bounds or [-130.0, 110.0, -8.0, width + 4.0],
        candidates=candidates(shift),
    )
    results, rows = compare(cfg, bus, {1: velocity}, *eps)
    cost, rates = cost_table(results)
    nom = rows[8]
    return dict(
        name=name,
        stamp=stamp,
        bus=bus,
        speed_kmh=velocity,
        config=cfg,
        uncertainty=eps,
        candidates=results,
        items=cost,
        rates_source=rates["source"],
        sensitivity=parametric_sensitivity_sweep(nom["d_available_m"])
        if not nom["pruned_reason"]
        else [],
    ), rows


def export(key, report, rows):
    OUT.mkdir(parents=True, exist_ok=True)
    write_json(OUT / (key + "_summary.json"), report)
    pd.DataFrame(rows).assign(source=report["stamp"]).to_csv(
        OUT / (key + "_scenarios.csv"), index=False
    )
    return report
