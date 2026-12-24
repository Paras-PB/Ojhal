"""Exhaustive finite comparison, with an audit trail for every rejected geometry."""

from itertools import product
from math import sin, cos
from .geometry import A, B, bus_polygon, emergence, evaluate_conflict_event

NAMES = [
    "Baseline",
    "Candidate_1_Sign_And_Farside_Stop",
    "Candidate_2_Calming_Only",
    "Candidate_3_Integrated_Bay_And_Calming",
    "Candidate_4_Bay_Calming_And_Channelization",
]


def candidates(shift=26):
    return {
        name: dict(
            shift_m=shift if i in (1, 3, 4) else 0,
            recess_m=3 if i >= 3 else 0,
            target_kmh=30 if i >= 2 else None,
            guardrail_m=20 if i == 4 else 0,
        )
        for i, name in enumerate(NAMES)
    }


def scenarios():
    return [
        dict(
            scenario=i,
            longitudinal_offset_m=x,
            lateral_encroachment_m=y,
            pedestrian_mode=m,
            bus_stacking=n,
        )
        for i, (x, y, m, n) in enumerate(
            product((-15.0, 0.0, 15.0), (0.0, 1.0), (A, B), ("single_bus", "double_bus")), 1
        )
    ]


def layout(config, base, changes, scenario):
    d = base["facing"]
    bus = dict(
        base,
        cx=base["cx"] + d * (changes["shift_m"] + scenario["longitudinal_offset_m"]),
        cy=base["cy"] + d * (scenario["lateral_encroachment_m"] - changes["recess_m"]),
    )
    polys = [bus_polygon(bus)]
    if scenario["bus_stacking"] == "double_bus":
        gap = d * (base["length_m"] + 1.5)
        h = base.get("heading_rad", 0.0)
        polys.append(
            bus_polygon(dict(bus, cx=bus["cx"] - gap * cos(h), cy=bus["cy"] - gap * sin(h)))
        )
    polys.extend(bus_polygon(p) for p in config.get("other_obstructions", []))
    x, y = emergence(scenario["pedestrian_mode"], config["crossing"], bus, config)
    if scenario["pedestrian_mode"] == B and changes.get("guardrail_m", 0) > 0:
        # Fixed infrastructure starts at the DESIGN nose. A bus stopping short can
        # expose an unprotected path upstream. Open rail is not a sight obstruction.
        start = max(d * px for px, _ in polys[0]) - scenario["longitudinal_offset_m"]
        end = start + changes["guardrail_m"]
        if start <= d * x < end:
            x = d * end
    return polys, (x, y)


def classify(nominal, worst, baseline, count, unknown):
    if not nominal or nominal["stopping_status"].startswith("INDETERMINATE"):
        return "INDETERMINATE"
    if nominal["stopping_status"] == "DEFICIT":
        return "REJECTED"
    if baseline["nominal_margin_m"] is None:
        return "INDETERMINATE"
    improved = nominal["margin_m"] > baseline["nominal_margin_m"] + 1e-8
    if not improved:
        return "REJECTED" if worst < baseline["worst_case_margin_m"] else "INDETERMINATE"
    if count:
        return "RESIDUAL_DEFICIT"
    return "INDETERMINATE" if unknown else "IMPROVED"


def failure_split(rows):
    """Only valid scenarios enter denominators. A pruned case never counts as a pass."""

    def ratio(group):
        valid = [r for r in group if not r["pruned_reason"]]
        count = sum(r["stopping_status"] == "DEFICIT" for r in valid)
        return f"{count}/{len(valid)}"

    result = {"overall": ratio(rows)}
    for label, key, value in [
        ("mode_A", "pedestrian_mode", A),
        ("mode_B", "pedestrian_mode", B),
        ("single_bus", "bus_stacking", "single_bus"),
        ("double_bus", "bus_stacking", "double_bus"),
        ("offset_minus_15", "longitudinal_offset_m", -15),
        ("offset_zero", "longitudinal_offset_m", 0),
        ("offset_plus_15", "longitudinal_offset_m", 15),
        ("lateral_zero", "lateral_encroachment_m", 0),
        ("lateral_one", "lateral_encroachment_m", 1),
    ]:
        result[label] = ratio([r for r in rows if r[key] == value])
    result["mode_b_by_offset"] = {
        label: ratio(
            [r for r in rows if r["pedestrian_mode"] == B and r["longitudinal_offset_m"] == off]
        )
        for label, off in [("minus_15", -15), ("zero", 0), ("plus_15", 15)]
    }
    return result


def compare(config, bus, speeds, eps_d, eps_v, calibration=None):
    rows, summaries = [], []
    x0, x1, y0, y1 = config["bounds"]
    opposing = config["road_width_m"] * (0.75 if bus["facing"] == 1 else 0.25)
    for direction in config["directions"]:
        entry = x0 if direction == 1 else x1
        lane = config["approach_y_m"][str(direction)]
        for name in NAMES:
            changes = config["candidates"].get(name)
            if name == NAMES[4] and changes is None:
                changes = dict(config["candidates"][NAMES[3]], guardrail_m=20)
            v = min(changes.get("target_kmh") or speeds[direction], speeds[direction])
            valid, nominal = [], None
            first_row = len(rows)
            for scenario in scenarios():
                polys, (x, y) = layout(config, bus, changes, scenario)
                row = dict(
                    scenario,
                    candidate=name,
                    direction=direction,
                    target_x=x,
                    target_y=y,
                    guardrail_m=changes.get("guardrail_m", 0),
                    redirected=bool(
                        changes.get("guardrail_m")
                        and scenario["pedestrian_mode"] == B
                        and bus["facing"] * x
                        > max(bus["facing"] * px for px, _ in polys[0]) + 1.000001
                    ),
                    speed_kmh=v,
                    pruned_reason="",
                )
                rows.append(row)
                n = 2 if scenario["bus_stacking"] == "double_bus" else 1
                if any((py - opposing) * bus["facing"] >= 0 for p in polys[:n] for _, py in p):
                    row["pruned_reason"] = "opposing lane centre"
                elif any(
                    not (x0 <= px <= x1 and y0 <= py <= y1)
                    or (calibration and not calibration.is_in_calibrated_bounds(px, py))
                    for p in polys + [[(x, y)]]
                    for px, py in p
                ):
                    row["pruned_reason"] = "outside map"
                elif (x - entry) * direction <= 0:
                    row["pruned_reason"] = "no approach"
                else:
                    row.update(
                        evaluate_conflict_event(
                            [(entry, lane), (x, lane)],
                            v / 3.6,
                            (x, y),
                            x,
                            polys,
                            config["driver_to_bumper_m"],
                            eps_d_m=eps_d,
                            eps_v_mps=eps_v,
                            grade_pct=direction * config["grade_pct"],
                        )
                    )
                    valid.append(row)
                    if scenario["scenario"] == 9:
                        nominal = row
            count = sum(r["stopping_status"] == "DEFICIT" for r in valid)
            unknown = sum(r["stopping_status"].startswith("INDETERMINATE") for r in valid)
            worst = min((r["margin_m"] for r in valid), default=None)
            summary = dict(
                direction=direction,
                candidate=name,
                speed_kmh=v,
                guardrail_m=changes.get("guardrail_m", 0),
                nominal_margin_m=nominal["margin_m"] if nominal else None,
                nominal_lower_bound=nominal["lower_bound"] if nominal else None,
                worst_case_margin_m=worst,
                deficit_count=count,
                valid_scenario_count=len(valid),
                indeterminate_count=unknown,
                pruned_count=24 - len(valid),
                **failure_split(rows[first_row:]),
            )
            if name == NAMES[0]:
                baseline = summary
            summary["status"] = classify(nominal, worst, baseline, count, unknown)
            summaries.append(summary)
    return summaries, rows
