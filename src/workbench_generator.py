"""Assemble the static offline workbench using verified Indian benchmark presets."""

import json
from pathlib import Path
from . import ROOT
from .stress_test import NAMES
from .cost_table import cost_table
from .interface import head
from .physics import SENSITIVITY_LABEL

HERE = Path(__file__).parent


def presets(reports):
    items = []

    def add(key, name, stamp, bus, cfg, speed, eps=(0.0, 0.0), limit=None):
        items.append(
            dict(
                key=key,
                name=name,
                stamp=stamp,
                domain=(
                    "Mapped two-lane road · Tamil Nadu · Assumed speed"
                    if stamp.startswith("REAL OSM")
                    else "Six-lane urban arterial · Reconstructed trajectories"
                    if name == "Chennai"
                    else "Urban midblock · Non-lane-based congested UAV sample"
                    if name.startswith("DEL2")
                    else "Highway work zone · Speed from UAV tracks"
                    if name.startswith("NH-65")
                    else "Field survey"
                ),
                x=bus["cx"],
                y=bus["cy"],
                length=bus["length_m"],
                width=bus["width_m"],
                road=cfg["road_width_m"],
                lane=cfg["approach_y_m"]["1"],
                laneNeg=cfg["approach_y_m"].get("-1", cfg["road_width_m"] * 0.75),
                grade=cfg.get("grade_pct", 0.0),
                crossing=cfg["crossing"][0],
                speed=speed,
                offset=cfg["mode_b_offset_m"],
                curb=bool(cfg.get("mode_b_curb", False)),
                bounds=cfg["bounds"],
                ed=eps[0],
                ev=eps[1],
                shift=cfg["candidates"][NAMES[3]]["shift_m"],
                limit=limit,
            )
        )

    if "chennai" in reports:
        r = reports["chennai"]
        ep = r["clean"]["episodes"][0]
        err = r["interpolation_proxy"]
        add(
            "chennai",
            "Chennai",
            r["watermark"] + " · 10.5281/zenodo.18341896 · Chennai, six-lane urban arterial",
            ep["bus"],
            r["scenario_assumptions"],
            r["passing_v85_kmh"],
            (err["eps_d_m"], err["eps_v_mps"]),
        )
    for key in ("del2", "nh65"):
        if key in reports:
            m = reports[key]["scenario"]
            add(key, m["name"], m["stamp"], m["bus"], m["config"], m["speed_kmh"], m["uncertainty"])
    for site in reports.get("osm", {}).get("sites", []):
        m = next(x for x in site["sweeps"] if x["speed_kmh"] == 50)
        add(str(site["stop_id"]), m["name"], m["stamp"], m["bus"], m["config"], 50)
    return items


def _default_costs(reports):
    for key in ("chennai", "del2", "nh65"):
        if key in reports:
            cands = reports[key].get("candidates") or reports[key]["scenario"]["candidates"]
            return [c["cost_inr"] for c in cands[:5]]
    summaries = [dict(candidate=n, guardrail_m=20 if i == 4 else 0) for i, n in enumerate(NAMES)]
    cost_table(summaries)
    return [s["cost_inr"] for s in summaries]


def generate(reports):
    template = (HERE / "workbench.html").read_text(encoding="utf8")
    js = (HERE / "raycast.js").read_text(encoding="utf8")
    layout_costs = _default_costs(reports)
    data = json.dumps(presets(reports), allow_nan=False).replace("<", r"\u003c")
    header = head(
        "Workbench", active="Workbench", replay=bool({"chennai", "del2"} & reports.keys())
    )
    style = (HERE / "workbench.css").read_text(encoding="utf8")
    header = header.replace("</style>", style + "</style>")
    page = (
        template.replace("{{HEAD}}", header)
        .replace("/*CORE*/", js)
        .replace("/*PRESETS*/", data)
        .replace("/*COSTS*/", json.dumps(layout_costs))
        .replace("/*SCENE*/", (HERE / "road_plan.js").read_text(encoding="utf8"))
        .replace("/*APP*/", (HERE / "workbench.js").read_text(encoding="utf8"))
        .replace("{{SENSITIVITY}}", SENSITIVITY_LABEL)
    )
    (ROOT / "outputs/ojhal_interactive_workbench.html").write_text(page, encoding="utf8")
