"""Project tagged stops onto connected two-lane ways in a local tangent plane."""

import json, math
from html import escape
import numpy as np
from .datasets import verified, OUT, OSM, model, export
from .report_generator import table
from .interface import head, facts, fold
from .stress_test import compare, NAMES

# Fixed OSM IDs keep the site selection reproducible when the surrounding map changes.
SITES = [(3120621130, 3122400853), (3120674422, 3122400851), (5338398529, 5338398528)]
APPROACH_UPSTREAM_M = 200.0
PARTIAL_CALMING_KMH = 40.0
PARTIAL_CALMING_LABEL = "PARTIAL-COMPLIANCE CALMING SENSITIVITY: 40 km/h"


def measure(elements, stop_id, place_id):
    nodes = {p["id"]: p for p in elements if p["type"] == "node"}
    stop, place = nodes[stop_id], nodes[place_id]
    if stop["tags"]["highway"] != "bus_stop" or place["tags"]["place"] not in ("village", "hamlet"):
        raise ValueError("Check village and stop tags before auditing this map revision")
    scale = math.pi * 6371008.8 / 180

    def local(p):
        return np.array(
            [
                (p["lon"] - stop["lon"]) * scale * math.cos(math.radians(stop["lat"])),
                (p["lat"] - stop["lat"]) * scale,
            ]
        )

    ways = [w for w in elements if w["type"] == "way"]
    choices = []
    for w in ways:
        t = w["tags"]
        if (
            t.get("highway") not in ("primary", "secondary", "trunk")
            or t.get("lanes") != "2"
            or t.get("oneway", "no") not in ("no", "0")
        ):
            continue
        xy = np.array([local(p) for p in w["geometry"]])
        diff = np.diff(xy, axis=0)
        lengths = np.linalg.norm(diff, axis=1)
        frac = np.clip(-(xy[:-1] * diff).sum(axis=1) / np.maximum(lengths**2, 1e-12), 0, 1)
        distances = np.linalg.norm(xy[:-1] + frac[:, None] * diff, axis=1)
        i = distances.argmin()
        cum = np.r_[0.0, np.cumsum(lengths)]
        along = cum[i] + frac[i] * lengths[i]
        if distances[i] <= 42:
            choices.append((float(distances[i]), w, xy, cum, along))
    offset, road, xy, cum, along = min(choices, key=lambda v: v[0])
    candidates = []
    for j, node in enumerate(road["nodes"]):
        for w in ways:
            if (
                w["id"] != road["id"]
                and node in w["nodes"]
                and w["tags"].get("ref") != road["tags"].get("ref")
            ):
                candidates.append((abs(cum[j] - along), j, w["id"], node))
        if node in nodes and nodes[node]["tags"].get("highway") == "crossing":
            candidates.append((abs(cum[j] - along), j, 0, node))
    dist, j, side, node = min(candidates)
    if dist > 150:
        raise ValueError("No junction within 150 m")
    direction = 1 if cum[j] > along else -1

    def interpolate(s):
        return np.array([np.interp(s, cum, col) for col in xy.T])

    left, right = max(0.0, along - 50), min(cum[-1], along + 50)
    delta = direction * (interpolate(right) - interpolate(left))
    tags = road["tags"]
    width = float(tags.get("width", 7))
    return dict(
        name=place["tags"]["name"],
        stop_id=stop_id,
        place_id=place_id,
        road=tags["name"],
        ref=tags["ref"],
        way_id=road["id"],
        junction_node=node,
        junction_way=side,
        lat=stop["lat"],
        lon=stop["lon"],
        lanes=2,
        width_m=width,
        width_assumed="width" not in tags,
        posted_tag=tags.get("maxspeed"),
        l_m=float(dist),
        straight_line_to_junction_m=float(np.linalg.norm(xy[j])),
        offset_to_road_m=offset,
        straightness=float(np.linalg.norm(delta) / (right - left)),
        straightness_span_m=float(right - left),
        bearing_deg=math.degrees(math.atan2(*delta)) % 360,
    )


def run():
    OUT.mkdir(parents=True, exist_ok=True)
    elements = json.loads(verified("osm.json").read_bytes())["elements"]
    sites = []
    rows = []
    for stop, place in SITES:
        site = measure(elements, stop, place)
        name = site["name"]
        stamp = f"{OSM} | Tamil Nadu, India | {name} {site['ref']} two-lane way {site['way_id']} / node {stop} | © OpenStreetMap contributors, ODbL 1.0"
        bus = dict(cx=-site["l_m"] - 5.5, cy=0.1, length_m=11.0, width_m=2.5, facing=1)
        shift = min(30.0, 18.0 - bus["cx"])
        bounds = [-APPROACH_UPSTREAM_M, 110.0, -8.0, site["width_m"] + 4.0]
        site.update(
            stamp=stamp,
            sweeps=[],
            relocation_m=shift,
            approach_upstream_m=APPROACH_UPSTREAM_M,
            partial_calming_sensitivity=[],
        )
        for v in (40, 50, 60, 80):
            scenario, items = model(
                name, bus, v, 2.66, site["width_m"], stamp, bounds=bounds, shift=shift
            )
            rows.extend(dict(s, site=name, node=stop, sweep_kmh=v, stamp=stamp) for s in items)
            site["sweeps"].append(scenario)
        # Partial-compliance sensitivity: Candidates 3 and 4 at 40 km/h calming ceiling.
        base_cfg = dict(site["sweeps"][0]["config"])
        sens_cands = {k: dict(v) for k, v in base_cfg["candidates"].items()}
        for idx in (3, 4):
            sens_cands[NAMES[idx]]["target_kmh"] = PARTIAL_CALMING_KMH
        sens_cfg = dict(base_cfg, candidates=sens_cands)
        sens_summaries, _ = compare(sens_cfg, bus, {1: 50.0}, 0.0, 0.0)
        for idx in (3, 4):
            entry = dict(sens_summaries[idx], label=PARTIAL_CALMING_LABEL)
            site["partial_calming_sensitivity"].append(entry)
        sites.append(site)
        replay_exists = (OUT.parent / "ojhal_real_indian_demo.mp4").is_file()
        info = head(name, "../", replay=replay_exists)
        info += f"""<main class="paper"><div class="eyebrow">Tamil Nadu · {escape(site["ref"])} · Mapped stop</div>
        <h1>{escape(name)}</h1><p>{escape(site["road"])}</p>
        {facts([("Along road to junction", f"{site['l_m']:.2f} m"), ("Assumed width", f"{site['width_m']:.1f} m"), ("Proposed shift", f"{shift:.2f} m"), ("Approach corridor", f"{APPROACH_UPSTREAM_M:.0f} m")])}
        <div class="actions"><a href="../ojhal_interactive_workbench.html#{stop}">Inspect in workbench</a></div>
        <small class="source">{escape(stamp)}</small>
        <h2>Margins and deficits by approach speed</h2>
        <p>A fixes the crossing. B follows the bus front or the end of the guardrail. The upstream corridor spans {APPROACH_UPSTREAM_M:.0f} m so unobstructed 80 km/h approaches (127.47 m SSD) avoid artificial FOV truncation. Calming assumes a 30 km/h ceiling unless marked as partial-compliance sensitivity.</p>"""
        for sample in site["sweeps"]:
            info += fold(
                f"{sample['speed_kmh']} km/h",
                table(
                    sample["candidates"],
                    "candidate nominal_margin_m worst_case_margin_m mode_A mode_B overall indeterminate_count pruned_count status cost_inr".split(),
                ),
                sample["speed_kmh"] in (40, 80),
            )
        info += fold(
            PARTIAL_CALMING_LABEL,
            table(
                site["partial_calming_sensitivity"],
                "candidate speed_kmh nominal_margin_m worst_case_margin_m mode_A mode_B overall indeterminate_count status".split(),
            ),
        )
        geometry = f"""
        <p><a href="https://www.openstreetmap.org/node/{stop}">Stop {stop}</a> at {site["lat"]}, {site["lon"]} on {escape(site["road"])}.
        From the stop projected onto the centreline, junction {site["junction_node"]} is {site["l_m"]:.2f} m along the way. The direct distance is {site["straight_line_to_junction_m"]:.2f} m.
        Bearing toward the junction is {site["bearing_deg"]:.1f} degrees, chord over path over {site["straightness_span_m"]:.1f} m is {site["straightness"]:.4f}.</p>
        <p>Assumptions include a {site["width_m"]:.1f} m road without tagged width, an 11 by 2.5 m bus with nose at the projected stop, a 2.66 m passing line, level approach from {APPROACH_UPSTREAM_M:.0f} m upstream and a potential crossing at the junction. The relocation moves the bus {shift:.2f} m, placing its centre {bus["cx"] + shift:.2f} m beyond the junction (18 m target, 30 m maximum shift). Neither travel direction nor stop side is verified. Mapped distances do not establish sight distance.</p>
        <p><a href="https://www.openstreetmap.org/copyright">© OpenStreetMap contributors, ODbL 1.0</a></p>"""
        info += fold("Coordinates and geometry", geometry)
        info += fold(
            "Quantities and unit rates",
            "<p>Check planning estimates against the local state schedule.</p>"
            + table(site["sweeps"][0]["items"]),
        )
        info += '<div class="actions"><a href="../ojhal_master_report.html#osm">All mapped stops</a></div></main></body></html>'
        (OUT / f"site_{stop}.html").write_text(info, encoding="utf8")
    return export(
        "osm",
        dict(
            stamp=OSM
            + " | Tamil Nadu, India | two-lane SH95 and NH381B | © OpenStreetMap contributors, ODbL 1.0",
            sites=sites,
        ),
        rows,
    )
