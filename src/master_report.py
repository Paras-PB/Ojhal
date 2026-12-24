"""Build the evidence view from the completed sources in this run only."""

from html import escape
from . import ROOT, read_json, write_json, MARK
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
    "del2": "DEL2 · Urban UAV sample",
    "nh65": "NH-65 · Work zone and V-Box validation",
    "crashes": "Highway crash records",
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
        "candidate speed_kmh overall mode_A mode_B indeterminate_count pruned_count status cost_inr".split(),
    )


def overview(reports, synth):
    rows = []
    for key, name, context in [
        ("chennai", "Chennai", "Urban arterial"),
        ("del2", "DEL2", "Urban midblock"),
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
    rows.append(("Synthetic", "Test fixture", 50, synth["candidates"], "ojhal_audit_report.html"))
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
                "<h3>UAV minus V-Box speed · km/h</h3>",
                table([dict(clock=k, **v[k]) for k in ("aligned", "equal_start")]),
                f"<p>{escape(v['method'])}</p><p>{escape(r['video'])}</p>",
                fold(
                    "Four matched lap pairs",
                    table(
                        v["pairs"],
                        "drone vbox lag_s n mae_kmh bias_kmh rmse_kmh max_error_kmh".split(),
                    ),
                ),
                f"<p>{escape(e['interpretation'])}</p>",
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
            f"<p>Below {e['threshold_kmh']} km/h for at least two seconds. {len(e['excluded'])} comparisons excluded. The pedestrian positions are hypothetical. Interpolation errors approximate uncertainty.</p>",
            table(
                [
                    dict(mode=m, **e["counts"][k])
                    for m, k in [("A · Crossing", A), ("B · Bus front", B)]
                ]
            ),
            comparison(r.get("scenario", r)),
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
        body += [
            f'<img src="{SUB}fig_nhai_crash_evidence.png" alt="Severity and recorded factors. Detailed counts follow.">',
            f"<p>{escape(r['notes'])}</p>",
            table([dict(corridor=k, reported_rows=v) for k, v in r["reported_corridors"].items()]),
            table([dict(sample=k, **r[k]["severity"]) for k in ("source_rows", "distinct_rows")]),
            table(
                [
                    dict(factor=k, **s, distinct_percent=r["distinct_rows"]["shares"][k]["percent"])
                    for k, s in r["source_rows"]["shares"].items()
                ]
            ),
        ]
    else:
        body.append(
            "<p>Distances follow the mapped road to the nearest connected junction. Each sheet assumes 7 m width and tests 40, 50, 60 and 80 km/h.</p>"
        )
        for site in r["sites"]:
            body.append(
                f'<div class="sheet"><a href="{SUB}site_{site["stop_id"]}.html">{escape(site["name"])} · {escape(site["ref"])}<small>Stop {site["stop_id"]}</small></a><span>{site["l_m"]:.2f} m to junction</span></div>'
            )
    body.append(f'<div class="actions"><a href="{SUB}{FILES[key]}_summary.json">Results JSON</a>')
    if key in ("chennai", "del2", "nh65"):
        body.append(f'<a href="ojhal_interactive_workbench.html#{key}">Inspect in workbench</a>')
    if key != "crashes":
        body.append(f'<a href="{SUB}{FILES[key]}_scenarios.csv">Scenarios CSV</a>')
    body.append("</div>")
    return f'<details id="{key}"><summary>{TITLES[key]}</summary>' + "".join(body) + "</details>"


def generate(reports, issues):
    synth = read_json(BASE / "summary.json")
    sweep = parametric_sensitivity_sweep(synth["scenarios"][8]["d_available_m"])
    write_json(BASE / "sensitivity.json", dict(watermark=MARK, label=SENSITIVITY_LABEL, rows=sweep))
    header = head("Evidence", replay=bool({"chennai", "del2"} & reports.keys())).replace(
        "</style>", STYLE + "</style>"
    )
    page = [
        header,
        """<main class="paper"><div class="eyebrow">Intervention comparison</div>
    <h1>Stopping deficits by site</h1>
    <p>Each bar shows deficits in up to 12 scenarios. A tests the fixed crossing. B tests the bus front or the end of a guardrail. Select a site for the full audit.</p>""",
        overview(reports, synth),
        '<p class="muted">Both layouts assume a 3 m recess and a 30 km/h speed ceiling. Mapped stops use a 50 km/h approach for comparison. No local camera survey has been conducted.</p>',
        fold(
            "How to read the scenarios",
            """<p>A fixes the crossing. B follows the bus front unless a fixed guardrail sends the passenger to its downstream end. Each mode combines three stop offsets, two lateral positions and one or two buses. Counts include indeterminate cases in the denominator and exclude pruned cases. These screening results cannot certify a layout.</p>
    <p>The level-road passenger car model uses 2.5 s reaction time, friction 0.35, gravity 9.81 m/s² and a 2 m eye setback. A short clear approach can leave visibility indeterminate. The IRC:73-2023 Table 5.2 design comparison is separate.</p>""",
        ),
        "<h2>Evidence and site sheets</h2>",
    ]
    for key, msg in issues.items():
        page.append(f"<p>{TITLES[key]} unavailable · {escape(msg)}</p>")
    for key, r in reports.items():
        page.append(source(key, r))
    page.append(
        fold(
            "Synthetic verification and friction sensitivity",
            f"<small>{MARK}</small>"
            + comparison(synth)
            + '<div class="actions"><a href="ojhal_audit_report.html">Audit report</a><a href="ojhal_interactive_workbench.html#synthetic">Inspect in workbench</a><a href="ojhal_demo.mp4">Synthetic demo</a></div>'
            + fold(
                "Friction sensitivity",
                f"<small>{SENSITIVITY_LABEL}</small>"
                + table(sweep, "f speed_kmh d_available_m ssd_m margin_m".split()),
            ),
        )
    )
    page.append("""</main><script>
    function jump(){const target=document.getElementById(location.hash.slice(1));if(target){target.open=true;target.scrollIntoView()}}
    addEventListener("hashchange",jump);
    document.querySelectorAll('a[href^="#"]').forEach(a=>a.onclick=()=>{if(a.hash===location.hash)jump()});
    jump()</script></body></html>""")
    (BASE / "ojhal_master_report.html").write_text("\n".join(page), encoding="utf8")
