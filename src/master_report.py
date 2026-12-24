"""Build the evidence view from verified Indian benchmark sources only."""

from html import escape
from . import ROOT, read_json, write_json
from .datasets import OUT
from .report_generator import table
from .interface import head, facts, fold
from .physics import parametric_sensitivity_sweep, SENSITIVITY_LABEL
from .geometry import A, B

BASE = ROOT / "outputs"
SUB = "public_indian_benchmark/"
FILES = dict(chennai="benchmark", nh65="nh65", del2="del2", crashes="nhai_evidence", osm="osm")
TITLES = {
    "chennai": "Chennai · Urban arterial",
    "del2": "DEL2 · Congested urban UAV stress test",
    "nh65": "NH-65 · Work zone and V-Box validation",
    "crashes": "Highway crash records (deduplicated)",
    "osm": "Tamil Nadu · Village stop sheets",
}
STYLE = """
.paper{margin-top:20px;padding-top:34px}
.paper h1{font-size:clamp(28px,3vw,39px)}
.compare{margin:23px 0}
.compare td,.compare th{text-align:left;min-width:95px;white-space:nowrap}
.compare td:first-child{min-width:155px;font-weight:600}
.compare td:first-child small{display:block;font-weight:400}
.compare td:nth-child(2),.compare td:nth-child(4){border-left:1px solid #e2e7ef}
.compare .bar{display:inline-block;width:clamp(40px,6vw,86px);background:#e6ebf2;height:7px;vertical-align:middle;margin-right:10px}
.bar i{height:100%;display:block;background:#7789a5}
.compare td:nth-child(n+4) i{background:var(--blue)}
.compare th[colspan]{color:var(--ink);font-size:14px}
.sheet{display:flex;justify-content:space-between;align-items:center;gap:10px;padding:12px 0;border-bottom:1px solid #e7edf3}
.sheet small{display:block}
.sheet:last-child{border:0}
details:target>summary{color:var(--blue)}
.compare{max-height:none}
.compare th{position:static}
.compare .bar i{background:#697374}
.compare td:nth-child(n+4) .bar i{background:#cf4b19}
.narrow{display:none}
@media(max-width:800px){
.narrow{display:inline}.wide{display:none}
.compare table{table-layout:fixed}.compare td,.compare th,.compare td:first-child,.compare th[colspan]{min-width:0;white-space:normal;padding:8px 3px;font-size:12px}
.compare th[rowspan]{width:34%}.compare .bar{display:block;width:90%;height:4px;margin:3px 0}
.compare small{font-size:11px}.paper{padding:17px 12px;margin-top:0;width:100%}
}
"""


def results():
    return {k: read_json(OUT / (v + "_summary.json")) for k, v in FILES.items()}


def comparison(r):
    return table(
        r["candidates"],
        "candidate speed_kmh nominal_margin_m worst_case_margin_m overall mode_A mode_B indeterminate_count pruned_count status cost_inr".split(),
    )


def offset_table(cands):
    rows = []
    for c in cands:
        mb = c.get("mode_b_by_offset") or {}
        rows.append(
            dict(
                candidate=c["candidate"],
                mode_B_overall=c["mode_B"],
                offset_minus_15=mb.get("minus_15", "—"),
                offset_zero=mb.get("zero", "—"),
                offset_plus_15=mb.get("plus_15", "—"),
            )
        )
    return table(rows, "candidate mode_B_overall offset_minus_15 offset_zero offset_plus_15".split())


def overview(reports):
    rows = []
    for key, name, context in [
        ("chennai", "Chennai", "Urban arterial"),
        ("del2", "DEL2", "Congested crawl stress test"),
        ("nh65", "NH-65", "Highway work zone"),
    ]:
        if key in reports:
            r = reports[key]
            m = r.get("scenario", r)
            v = m["speed_kmh"] if "scenario" in r else r["passing_v85_kmh"]
            rows.append((name, context, v, m["candidates"], "#" + key))
    for s in reports.get("osm", {}).get("sites", []):
        m = next(x for x in s["sweeps"] if x["speed_kmh"] == 50)
        rows.append(
            (
                s["name"],
                s["ref"] + " · Mapped",
                50,
                m["candidates"],
                f"{SUB}site_{s['stop_id']}.html",
            )
        )
    grid = [
        """<div class="scroll compare" tabindex="0"><table aria-label="Deficits by layout and pedestrian position"><thead>
    <tr><th rowspan="2">Site / speed</th><th colspan="2">3 · Bay<span class="wide"> and calming</span></th><th colspan="2">4 · <span class="wide">Add 20 m guardrail</span><span class="narrow">Add rail</span></th></tr>
    <tr><th>A<span class="wide"> · Crossing</span></th><th>B<span class="wide"> · Bus front</span></th><th>A<span class="wide"> · Crossing</span></th><th>B<span class="wide"> · Rail end or gap</span></th></tr></thead><tbody>"""
    ]
    for name, context, v, layouts, url in rows:
        grid.append(
            f'<tr><td><a href="{url}">{escape(name)}</a><small>{context} · {v:.1f} km/h</small></td>'
        )
        for layout in layouts[3:5]:
            for mode in ("mode_A", "mode_B"):
                label = layout[mode]
                n, d = map(int, label.split("/"))
                grid.append(
                    f'<td><span class="bar"><i style="width:{100 * n / max(1, d):.3f}%"></i></span>{label}</td>'
                )
        grid.append("</tr>")
    return "".join(grid) + "</tbody></table></div>"


def source(key, r):
    stamp = r.get("stamp") or f"{r['location']} · DOI {r['source']['doi']} · {r['watermark']}"
    body = [f'<small class="source">{escape(stamp)}</small>']
    if key in ("chennai", "del2", "nh65"):
        e = r.get("events", r.get("clean"))
        if key == "nh65":
            v = r["validation"]
            body += [
                f'<p><strong>{escape(v["label"])}</strong></p>',
                "<h3>Held-out split-half validation (UAV minus V-Box, km/h)</h3>",
                table(
                    [
                        dict(check="Primary H1 fit to H2 eval", **v["out_of_sample"]),
                        dict(check="Reverse H2 fit to H1 eval", **v["out_of_sample_reverse"]),
                        dict(check="Secondary full-lap in-sample", **v["aligned"]),
                        dict(check="Unadjusted equal start", **v["equal_start"]),
                    ]
                ),
                f"<p>{escape(v['method'])} Maximum offset drift across laps is {v['max_offset_drift_s']:.1f} s.</p><p>{escape(r['video'])}</p>",
                fold(
                    "Four matched lap pairs",
                    table(
                        [
                            dict(
                                drone=p["drone"],
                                vbox=p["vbox"],
                                delta_t_h1_s=p["delta_t_h1_s"],
                                delta_t_h2_s=p["delta_t_h2_s"],
                                offset_stability_s=p["offset_stability_s"],
                                h1_to_h2_n=p["oos_h1_to_h2"]["n"],
                                h1_to_h2_mae=p["oos_h1_to_h2"]["mae_kmh"],
                                h1_to_h2_rmse=p["oos_h1_to_h2"]["rmse_kmh"],
                                h2_to_h1_mae=p["oos_h2_to_h1"]["mae_kmh"],
                            )
                            for p in v["pairs"]
                        ]
                    ),
                ),
                f"<p>{escape(e['interpretation'])}</p>",
            ]
        if key == "del2":
            rs = e["regime_summary"]
            sens = e["urban_congestion_sensitivity"]
            body += [
                f'<p><strong>{escape(r["frame_label"])}</strong></p>',
                facts(
                    [
                        ("Crawl passes (<20 km/h)", f"{rs['congested_crawl_passes']} ({rs['congested_crawl_pct']:.1f}%)"),
                        ("Free-flow passes (>=20 km/h)", f"{rs['free_flow_passes']} ({rs['free_flow_pct']:.1f}%)"),
                        ("IRC SSD at passing V85 (T=2.5 s)", f"{r['irc_v85_ssd_m']:.2f} m"),
                        ("Sensitivity SSD (T=1.0 s)", f"{r['t1_v85_ssd_m']:.2f} m"),
                    ]
                ),
                f"<p>At passing V85 {r['scenario']['speed_kmh']:.2f} km/h, IRC T = 2.5 s demands {r['irc_v85_ssd_m']:.2f} m stopping distance. Reaction travel alone dominates low-speed crawl traffic and inflates deficits outside the IRC highway design regime.</p>",
                fold(
                    sens["label"],
                    table(
                        [
                            dict(mode=m, **sens["counts"][k])
                            for m, k in [("A · Crossing", A), ("B · Bus front", B)]
                        ]
                    ),
                    opened=True,
                ),
            ]
        body += [
            facts(
                [
                    ("Tracks", f"{r['profiles'][0]['count']:,}"),
                    ("Slow episodes", len(e["episodes"])),
                    ("Paired passes", len(e["passes"])),
                    ("Vehicles passing", e["unique_vehicles"]),
                ]
            ),
            f"<p>Below {e['threshold_kmh']} km/h for at least two seconds. {len(e['excluded'])} comparisons excluded. Pedestrian positions are hypothetical. Interpolation errors approximate uncertainty.</p>",
            table(
                [
                    dict(mode=m, **e["counts"][k])
                    for m, k in [("A · Crossing", A), ("B · Bus front", B)]
                ]
            ),
            comparison(r.get("scenario", r)),
            fold(
                "Offset-stratified Mode B breakdown",
                offset_table((r.get("scenario", r))["candidates"]),
            ),
            fold(
                "Vehicle speeds by class",
                table(r["profiles"], "vehicle_class count mean_kmh v85_kmh".split()),
            ),
        ]
        if key == "chennai":
            body.append(
                f'<p>Unflagged passes only. <a href="{SUB}public_indian_benchmark_report.html">Chennai report with adjusted records</a></p>'
            )
        else:
            body.append("<p>" + escape(r["notes"]) + "</p>")
    elif key == "crashes":
        primary = r["distinct_rows"]
        raw = r["source_rows"]
        body += [
            f'<img src="{SUB}fig_nhai_crash_evidence.png" alt="Deduplicated severity and factor shares.">',
            f"<p><strong>Data hygiene:</strong> {escape(r['data_hygiene_note'])}</p>",
            f"<p>{escape(r['notes'])}</p>",
            table([dict(corridor=k, reported_rows=v) for k, v in r["reported_corridors"].items()]),
            table(
                [
                    dict(sample="Distinct rows (primary)", **primary["severity"]),
                    dict(sample="Raw source rows (audit)", **raw["severity"]),
                ]
            ),
            table(
                [
                    dict(
                        factor=k,
                        distinct_rows=s["rows"],
                        distinct_percent=s["percent"],
                        raw_rows=raw["shares"][k]["rows"],
                        raw_percent=raw["shares"][k]["percent"],
                    )
                    for k, s in primary["shares"].items()
                ]
            ),
        ]
    else:
        body.append(
            "<p>Distances follow the mapped road to the nearest connected junction. Each sheet assumes 7 m width, a 200 m upstream approach corridor, and tests 40, 50, 60 and 80 km/h.</p>"
        )
        sweep_rows = []
        sens_rows = []
        for site in r["sites"]:
            body.append(
                f'<div class="sheet"><a href="{SUB}site_{site["stop_id"]}.html">{escape(site["name"])} · {escape(site["ref"])}<small>Stop {site["stop_id"]}</small></a><span>{site["l_m"]:.2f} m to junction</span></div>'
            )
            for sw in site["sweeps"]:
                for c in sw["candidates"]:
                    sweep_rows.append(
                        dict(
                            site=site["name"],
                            approach_kmh=sw["speed_kmh"],
                            candidate=c["candidate"],
                            nominal_margin_m=c["nominal_margin_m"],
                            worst_case_margin_m=c["worst_case_margin_m"],
                            mode_A=c["mode_A"],
                            mode_B=c["mode_B"],
                            indeterminate_count=c["indeterminate_count"],
                        )
                    )
            for s in site.get("partial_calming_sensitivity", []):
                sens_rows.append(
                    dict(
                        site=site["name"],
                        candidate=s["candidate"],
                        calming_kmh=s["speed_kmh"],
                        nominal_margin_m=s["nominal_margin_m"],
                        worst_case_margin_m=s["worst_case_margin_m"],
                        mode_A=s["mode_A"],
                        mode_B=s["mode_B"],
                        status=s["status"],
                    )
                )
        body.append(
            fold(
                "OSM speed-sweep margins (40 to 80 km/h, 200 m corridor)",
                table(
                    sweep_rows,
                    "site approach_kmh candidate nominal_margin_m worst_case_margin_m mode_A mode_B indeterminate_count".split(),
                ),
                opened=True,
            )
        )
        if sens_rows:
            body.append(
                fold(
                    "Partial-compliance calming sensitivity (40 km/h)",
                    table(
                        sens_rows,
                        "site candidate calming_kmh nominal_margin_m worst_case_margin_m mode_A mode_B status".split(),
                    ),
                )
            )
    body.append(f'<div class="actions"><a href="{SUB}{FILES[key]}_summary.json">Results JSON</a>')
    if key in ("chennai", "del2", "nh65"):
        body.append(f'<a href="ojhal_interactive_workbench.html#{key}">Inspect in workbench</a>')
    if key != "crashes":
        body.append(f'<a href="{SUB}{FILES[key]}_scenarios.csv">Scenarios CSV</a>')
    body.append("</div>")
    return f'<details id="{key}"><summary>{TITLES[key]}</summary>' + "".join(body) + "</details>"


def generate(reports, issues):
    if "chennai" in reports:
        ref_d = reports["chennai"]["clean"]["events"][0]["d_available_m"]
        sweep = parametric_sensitivity_sweep(ref_d)
        write_json(
            BASE / "sensitivity.json",
            dict(
                source="Chennai unflagged track " + reports["chennai"]["clean"]["events"][0]["track_id"],
                label=SENSITIVITY_LABEL,
                rows=sweep,
            ),
        )
    else:
        sweep = []
    header = head("Evidence", replay=bool({"chennai", "del2"} & reports.keys())).replace(
        "</style>", STYLE + "</style>"
    )
    page = [
        header,
        """<main class="paper"><div class="eyebrow">Intervention comparison</div>
    <h1>Stopping deficits by Indian site</h1>
    <p>Each bar shows deficits in up to 12 scenarios. A tests the fixed crossing. B tests the bus front or the end of a guardrail. Select a site for the full audit.</p>""",
        overview(reports),
        '<p class="muted">Layouts 3 and 4 assume a 3 m recess and a 30 km/h speed ceiling. Mapped stops use a 50 km/h approach for comparison. No local rural camera survey has been conducted.</p>',
        fold(
            "How to read the scenarios",
            """<p>A fixes the crossing. B follows the bus front unless a fixed guardrail sends the passenger to its downstream end. Each mode combines three stop offsets (-15, 0, +15 m), two lateral positions (0, 1 m), and one or two buses. Counts include indeterminate cases in the denominator and exclude pruned cases. These screening results cannot certify a layout.</p>
    <p>The level-road passenger car model uses 2.5 s reaction time, friction 0.35, gravity 9.81 m/s², 2 m eye setback, 0.25 m coarse scan, and 6 bisection iterations (under 0.004 m reveal precision). A short clear approach can leave visibility indeterminate. The IRC:73-2023 Table 5.2 design comparison is separate.</p>""",
        ),
        "<h2>Evidence and site sheets</h2>",
    ]
    for key, msg in issues.items():
        page.append(f"<p>{TITLES[key]} unavailable · {escape(msg)}</p>")
    for key, r in reports.items():
        page.append(source(key, r))
    if sweep:
        page.append(
            fold(
                "Friction sensitivity (Chennai baseline reveal distance)",
                f"<small>{SENSITIVITY_LABEL}</small>"
                + table(sweep, "f speed_kmh d_available_m ssd_m margin_m".split()),
            )
        )
    page.append("""</main><script>
    function jump(){const target=document.getElementById(location.hash.slice(1));if(target){target.open=true;target.scrollIntoView()}}
    addEventListener("hashchange",jump);
    document.querySelectorAll('a[href^="#"]').forEach(a=>a.onclick=()=>{if(a.hash===location.hash)jump()});
    jump()</script></body></html>""")
    (BASE / "ojhal_master_report.html").write_text("\n".join(page), encoding="utf8")
