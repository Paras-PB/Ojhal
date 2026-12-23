"""Self-contained report, with escaped user data and local embedded images."""

import base64
from html import escape
from .visualizer import FIGS
from .stress_test import NAMES


def fmt(v):
    if v is None:
        return "—"
    if isinstance(v, float):
        if 0 < abs(v) < 0.001:
            return f"{v:.4g}"
        return f"{v:,.3f}"
    if v in NAMES:
        return ["Baseline", "1 · Farside + signs", "2 · Calming", "3 · Integrated"][NAMES.index(v)]
    return escape(str(v)).replace("_", " ")


def table(rows, columns=None):
    if not rows:
        return "<p>No observations</p>"
    keys = columns or list(rows[0])
    head = "".join("<th>" + fmt(k) + "</th>" for k in keys)
    body = "".join(
        "<tr>" + "".join("<td>" + fmt(r.get(k)) + "</td>" for k in keys) + "</tr>" for r in rows
    )
    return f"<div class=scroll><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>"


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
    html = """<!DOCTYPE html><html lang=en><meta charset=utf-8>
<meta name=viewport content="width=device-width, initial-scale=1">
<title>Ojhal | Sight-distance audit</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#eff4f5;color:#162e3e;font:16px/1.55 system-ui}
main{max-width:1150px;margin:auto;background:white}header,section{padding:34px 5%}
header{background:#102c3d;color:#fff}header p{color:#cbe1e5}small{letter-spacing:.1em;font-weight:700}
aside{background:#ffd682;color:#402f15;text-align:center;padding:10px;font-weight:bold;position:sticky;top:0}
h1{font-size:clamp(30px,4vw,50px);line-height:1.1;letter-spacing:-.03em;margin:20px 0}
h2{margin:0 0 12px;letter-spacing:-.025em}section+section{border-top:1px solid #dde6ec}
.scroll{overflow:auto;margin:18px 0}table{border-collapse:collapse;font-size:13px;width:100%;font-variant-numeric:tabular-nums}
th,td{text-align:left;padding:9px;border-bottom:1px solid #e6ecec}th{background:#ecf5f3;color:#135951;text-transform:capitalize}
img{width:100%;margin:14px 0}summary{cursor:pointer;color:#00655d;font-weight:bold}
b{color:#00766d}header b{color:#6fdfd5}a{color:#00655d}li{margin:6px 0}
@media print{aside{position:static}img,table{break-inside:avoid}table{font-size:9px}th,td{padding:4px}}
</style><main>"""
    html += f"""<aside>{escape(r["watermark"])}</aside>
<header><small>OJHAL &nbsp; / &nbsp; RURAL ROAD AUDIT &nbsp; · &nbsp; {escape(r["provenance"])}</small>
<h1>Can the driver stop after the crossing comes into view?</h1>
<p>Lowest recorded margin or bound among bus-present approaches in direction {direction:+d}.
Track {fmt(case["track_id"])} at {case["v_reveal_kmh"]:.1f} km/h had
<b>{"at least " if case["lower_bound"] else ""}{case["d_available_m"]:.2f} m</b> of visibility
against {case["ssd_m"]:.2f} m of modelled stopping distance.</p>
<p>{fmt(case["posted_status"])} &nbsp; / &nbsp; {fmt(case["stopping_status"])}</p></header>
<section><h2>01 &nbsp; Observed approaches</h2>
<p>Applicable posted limit {fmt(limit) if limit else "unverified"} {"km/h" if limit else ""}.
The limit comparison alone cannot establish compliance with contextual restrictions.
Sight-Distance-Limited Reference Speed (V_ref) inverts the continuous stopping model.
Distances and margins flagged as lower bounds use only the visible approach. A short clear view cannot establish a deficit.</p>
{image(0)}{table(r["zones"])}
<details><summary>Individual crossing events in both recorded directions</summary>
{table(r["events"], "track_id direction bus_present v_reveal_kmh v_ref_kmh d_available_m lower_bound ssd_m margin_m eps_margin_m stopping_status posted_status".split())}</details>
</section><section><h2>02 &nbsp; Move the stop or slow the approach?</h2>
<p>Mode A holds the curb crossing fixed. Mode B follows the bus front by 1 m.
Its lateral target uses {("the curb" if cfg.get("mode_b_curb") else str(cfg.get("mode_b_offset_m", 0.5)) + " m from the traffic-facing bus edge toward the road centre")}.
Relocation can leave a bus-relative obstruction unchanged.</p>{image(1)}
<p>Baseline uses bus-present conflict-zone V85. Option 1 moves the stop and adds signs and markings.
Option 2 changes speed only. Option 3 combines a recessed farside stop, speed transition, waiting pad and railing.
Target speeds are hypotheses. The guardrail has no assumed visibility benefit.</p>
{table([dict(candidate=k, **v) for k, v in cfg["candidates"].items()])}
{image(2)}
<h3>Mode A vs. Mode B · deficits / valid scenarios</h3>
{table(r["candidates"], "candidate direction overall mode_A mode_B status cost_inr".split())}
<p>A cleared fixed crossing can still leave a hidden bus-front approach. The model does
not assume railings eliminate that pedestrian movement.</p>
{table(r["candidates"], "candidate direction single_bus double_bus offset_minus_15 offset_zero offset_plus_15 lateral_zero lateral_one".split())}
{table(r["candidates"], "candidate direction speed_kmh nominal_margin_m nominal_lower_bound worst_case_margin_m deficit_count valid_scenario_count indeterminate_count pruned_count".split())}
<p>Margins use observed coverage. Worst case is the minimum modelled margin including lower bounds.
Each combination is a deterministic check. Counts carry no probability interpretation.</p>
<details><summary>Scenario details and pruning reasons</summary>
{table(r["scenarios"], "candidate direction scenario longitudinal_offset_m lateral_encroachment_m pedestrian_mode bus_stacking lower_bound margin_m stopping_status pruned_reason".split())}</details>
</section><section><h2>03 &nbsp; Calibration and measurement quality</h2>
<p>Held-out gates passed. RMSE ≤ 0.5 m, maximum error ≤ 1 m and longitudinal scale error ≤ 5%.</p>
{table([cal], ["val_rmse_m", "val_max_error_m", "longitudinal_scale_error_pct", "passed"])}{table(cal["points"])}
{image(3)}<h3>Timestamped segment speeds</h3>{table([r["speed"]])}
<p>Timing source {fmt(r["tracking"]["timing"])}. Errors are tracked minus reference.</p>
<h3>Sightline checks · MAE {r["sight_mae_m"]:.3f} m</h3>{table(r["sight_checks"])}
<h3>Exclusions by event type</h3>{table(r["exclusions"])}{table([r["tracking"]])}
</section><section><h2>04 &nbsp; Indicative costs in INR</h2>
<p>Change quantities and rates in <code>data/pwd_sor_rates.yaml</code> and rerun.
Two rounded rates use the <a href="{escape(rates["source"])}">Puducherry PWD 2024–25 schedule</a>.
All other rates and all quantities require local verification. Land, utilities, drainage and maintenance are outside this estimate.</p>
{table(r["costs"])}<h3>Reusable kit · INR 3,000–7,000 separately</h3>
{table([dict(item=k, low=v[0], high=v[1]) for k, v in rates["survey_kit_inr"].items()])}</section>
<section><h2>05 &nbsp; Known limitations &amp; failure modes</h2><ul>
<li>One surveyed plane and static obstruction intervals. Crests, curves, varying slopes and changing bus footprints require independent review.</li>
<li>Glare, severe occlusion, sparse tracks, timing quantisation and ground-point errors can bias speeds and reveal distances.
Excluded categories overlap. A zero exclusion count does not prove tracking accuracy.</li>
<li>Fixed passenger-car model with reaction time 2.5 s, friction 0.35, gravity 9.81 m/s²,
grade {cfg["grade_pct"]}% along +X and driver setback {cfg["driver_to_bumper_m"]} m.
The planar model does not resolve vertical clearance. Uncertainty uses position RMSE plus speed MAE times the SSD speed derivative.</li>
<li>Intervention performance requires authority review, design and implementation. This screen cannot certify a site or predict crash reductions.</li></ul>
<h3>Design references</h3><p>IRC:73-2023 Table 5.2 for design comparison only · IRC:80-2022 for stop siting ·
IRC:99-2018 for traffic calming · Motor Vehicles (Driving) Regulations 2017, Regulation 16(5).
Verify applicable editions and contextual limits locally before use.</p></section></main></html>"""
    (out / "ojhal_audit_report.html").write_text(html, encoding="utf8")
