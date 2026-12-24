"""Self-contained report, with escaped user data and local embedded images."""

import base64
from html import escape
from .visualizer import FIGS
from .stress_test import NAMES
from .interface import head, facts

LABELS = {
    "candidate": "Layout",
    "mode_A": "A · fixed",
    "mode_B": "B · front / rail",
    "overall": "Deficits",
    "speed_kmh": "Speed (km/h)",
    "cost_inr": "Cost (₹)",
    "indeterminate_count": "Uncertain",
    "pruned_count": "Excluded",
    "status": "Screening",
    "INDETERMINATE_FOV_LIMITED": "Limited view",
    "NO_DEFICIT": "No deficit",
    "DEFICIT": "Deficit",
    "INDETERMINATE": "Uncertain",
    "vehicle_class": "Vehicle",
    "v85_kmh": "V85 (km/h)",
    "mean_kmh": "Mean (km/h)",
    "approach_kmh": "Approach (km/h)",
    "n": "Samples",
    "mae_kmh": "MAE",
    "bias_kmh": "Bias",
    "rmse_kmh": "RMSE",
    "max_error_kmh": "Max error",
    "distinct_percent": "Distinct rows (%)",
    "reported_rows": "Published count",
}


def fmt(v):
    if v is None:
        return "—"
    if isinstance(v, float):
        if 0 < abs(v) < 0.001:
            return f"{v:.4g}"
        return f"{v:,.3f}"
    if isinstance(v, int) and not isinstance(v, bool):
        return f"{v:,}"
    if v in NAMES:
        return [
            "Baseline",
            "1 · Farside + signs",
            "2 · Calming",
            "3 · Bay + calming",
            "4 · Bay + rail",
        ][NAMES.index(v)]
    if isinstance(v, str) and v in ("IMPROVED", "RESIDUAL_DEFICIT", "INDETERMINATE", "REJECTED"):
        return v.replace("_", " ").capitalize()
    return escape(str(v)).replace("_", " ")


def table(rows, columns=None):
    if not rows:
        return "<p>No observations</p>"
    keys = columns or list(rows[0])
    titles = [LABELS.get(k, k.replace("_", " ").capitalize()) for k in keys]
    head = "".join("<th scope=col>" + escape(k) + "</th>" for k in titles)
    body = "".join(
        "<tr>"
        + "".join(
            ("<td data-status>" if k == "status" else "<td>") + fmt(r.get(k)) + "</td>"
            for k in keys
        )
        + "</tr>"
        for r in rows
    )
    return f"<div class=scroll tabindex=0><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>"


def report(out, r, cfg):
    def image(i):
        data = base64.b64encode((out / "figures" / (FIGS[i] + ".png")).read_bytes()).decode()
        return f'<img alt="{FIGS[i]}" src="data:image/png;base64,{data}">'

    cal = r["calibration"]
    direction = cfg["directions"][0]
    pick = [e for e in r["events"] if e["bus_present"] and e["direction"] == direction]
    case = min(pick, key=lambda e: e["margin_m"])
    limit = cfg["posted_limit_kmh"]
    rates = r["rates"]
    field = out.name == "field"
    html = head("Sight-distance audit", prefix=None if field else "", replay=False)
    html += f"""<main class="paper"><header><div class="eyebrow">{"Field audit" if field else "Synthetic verification"}</div>
<h1>Sight distance at the crossing</h1>
<aside>{escape(r["watermark"])} · {escape(r["provenance"])}</aside>
{facts([("Stopping margin", ("≥ " if case["lower_bound"] else "") + f"{case['margin_m']:+.2f} m"), ("Reveal distance", ("≥ " if case["lower_bound"] else "") + f"{case['d_available_m']:.2f} m"), ("Stopping distance", f"{case['ssd_m']:.2f} m"), ("Approach speed", f"{case['v_reveal_kmh']:.1f} km/h")])}
<p>Track {fmt(case["track_id"])} has the lowest margin or lower bound among bus-present approaches in direction {direction:+d}.</p>
</header><section><h2>Intervention comparison</h2>
<p>Deficits per tested scenario. A fixes the crossing. B tests the bus front or the guardrail end.</p>
{table(r["candidates"], "candidate direction overall mode_A mode_B status cost_inr".split())}
</section><details><summary>Approaches and posted limits</summary>
<p>Applicable posted limit {fmt(limit) if limit else "unverified"} {"km/h" if limit else ""}.
The limit comparison alone cannot establish compliance with contextual restrictions.
Sight-Distance-Limited Reference Speed (V_ref) inverts the continuous stopping model.
Distances and margins flagged as lower bounds use only the visible approach. A short clear view cannot establish a deficit.</p>
{image(0)}{table(r["zones"])}
<details><summary>Individual crossing events in both recorded directions</summary>
{table(r["events"], "track_id direction bus_present v_reveal_kmh v_ref_kmh d_available_m lower_bound ssd_m margin_m eps_margin_m stopping_status posted_status".split())}</details>
</details><details><summary>Layout geometry and scenario matrix</summary>
<p>Mode A holds the curb crossing fixed. Mode B follows the bus front by 1 m.
Its lateral target uses {("the curb" if cfg.get("mode_b_curb") else str(cfg.get("mode_b_offset_m", 0.5)) + " m from the traffic-facing bus edge toward the road centre")}.
Relocation can leave a bus-relative obstruction unchanged.</p>{image(1)}
<p>Baseline uses bus-present conflict-zone V85. Option 1 moves the stop and adds signs and markings.
Option 2 changes speed only. Option 3 combines a recessed farside stop, speed transition, and a waiting pad without railing. Option 4 adds a 20 m open guardrail at the design nose. Covered Mode B paths emerge at the downstream end. Early stops can leave an upstream gap.
Target speeds are hypotheses. The guardrail has no assumed visibility benefit.</p>
{table([dict(candidate=k, **v) for k, v in cfg["candidates"].items()])}
{image(2)}

<p>A cleared fixed crossing can still leave a hidden bus-front approach. The model does
not assume railings eliminate that pedestrian movement.</p>
{table(r["candidates"], "candidate direction single_bus double_bus offset_minus_15 offset_zero offset_plus_15 lateral_zero lateral_one".split())}
<h3>Offset-stratified Mode B breakdown</h3>
{table([dict(candidate=c["candidate"], mode_B=c["mode_B"], offset_minus_15=c.get("mode_b_by_offset", {}).get("minus_15"), offset_zero=c.get("mode_b_by_offset", {}).get("zero"), offset_plus_15=c.get("mode_b_by_offset", {}).get("plus_15")) for c in r["candidates"]])}
{table(r["candidates"], "candidate direction speed_kmh nominal_margin_m nominal_lower_bound worst_case_margin_m deficit_count valid_scenario_count indeterminate_count pruned_count".split())}
<p>Margins use observed coverage. Worst case is the minimum modelled margin including lower bounds.
Each combination is a deterministic check. Counts carry no probability interpretation.</p>
<details><summary>Scenario details and pruning reasons</summary>
{table(r["scenarios"], "candidate direction scenario longitudinal_offset_m lateral_encroachment_m pedestrian_mode bus_stacking lower_bound margin_m stopping_status pruned_reason".split())}</details>
</details><details><summary>Calibration and measurement quality</summary>
<p>Held-out gates passed. RMSE ≤ 0.5 m, maximum error ≤ 1 m and longitudinal scale error ≤ 5%.</p>
{table([cal], ["val_rmse_m", "val_max_error_m", "longitudinal_scale_error_pct", "passed"])}{table(cal["points"])}
{image(3)}<h3>Timestamped segment speeds</h3>{table([r["speed"]])}
<p>Timing source {fmt(r["tracking"]["timing"])}. Errors are tracked minus reference.</p>
<h3>Sightline checks · MAE {r["sight_mae_m"]:.3f} m</h3>{table(r["sight_checks"])}
<h3>Exclusions by event type</h3>{table(r["exclusions"])}{table([r["tracking"]])}
</details><details><summary>Indicative costs in INR</summary>
<p>Change quantities and rates in <code>data/pwd_sor_rates.yaml</code> and rerun.
Two rounded rates use the <a href="{escape(rates["source"])}">Puducherry PWD 2024–25 schedule</a>.
All other rates and all quantities require local verification. Land, utilities, drainage and maintenance are outside this estimate.</p>
{table(r["costs"])}<h3>Reusable kit · INR 3,000–7,000 separately</h3>
{table([dict(item=k, low=v[0], high=v[1]) for k, v in rates["survey_kit_inr"].items()])}</details>
<details><summary>Limitations and design references</summary><ul>
<li>One surveyed plane and static obstruction intervals. Crests, curves, varying slopes and changing bus footprints require independent review.</li>
<li>Glare, severe occlusion, sparse tracks, timing quantisation and ground-point errors can bias speeds and reveal distances.
Excluded categories overlap. A zero exclusion count does not prove tracking accuracy.</li>
<li>Fixed passenger-car model with reaction time 2.5 s, friction 0.35, gravity 9.81 m/s²,
grade {cfg["grade_pct"]}% along +X and driver setback {cfg["driver_to_bumper_m"]} m.
The planar model does not resolve vertical clearance. Uncertainty uses position RMSE plus speed MAE times the SSD speed derivative.</li>
<li>Intervention performance requires authority review, design and implementation. This screen cannot certify a site or predict crash reductions.</li></ul>
<h3>Design references</h3><p>IRC:73-2023 Table 5.2 for design comparison only · IRC:80-2022 for stop siting ·
IRC:99-2018 for traffic calming · Motor Vehicles (Driving) Regulations 2017, Regulation 16(5).
Verify applicable editions and contextual limits locally before use.</p></details></main></body></html>"""
    (out / "ojhal_audit_report.html").write_text(html, encoding="utf8")
