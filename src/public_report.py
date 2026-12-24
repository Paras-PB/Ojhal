"""Self-contained benchmark publications. Share tables and text across both formats."""

import base64
from html import escape
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
from matplotlib.patches import Patch
import numpy as np
from . import PUBLIC
from .interface import head, facts
from .geometry import A, B
from .public_indian_benchmark import STATES

NAVY = "#102f40"
BLUE = "#246e9b"
TEAL = "#00867c"
GOLD = "#ffba54"
RED = "#c94339"
GREY = "#546875"
LABELS = ["Baseline", "Farside + signs", "Calming only", "Bay + calming", "Bay + rail"]
FIG1 = "fig_public_speed_and_margins.png"
FIG2 = "fig_public_stress_heatmap.png"
PAPER = "https://www.sciencedirect.com/science/article/pii/S0968090X26002366"


def plot(out, r, rows, cars):
    plt.rcParams.update(
        {
            "font.size": 10,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.edgecolor": "#c8d5d9",
            "text.color": NAVY,
            "axes.labelcolor": GREY,
            "xtick.color": GREY,
            "ytick.color": GREY,
            "axes.titleweight": "bold",
        }
    )

    def finish(fig, title, subtitle, foot, file):
        fig.text(0.04, 0.925, title, fontsize=19, weight="bold")
        fig.text(0.04, 0.868, subtitle, color=GREY, fontsize=11)
        fig.text(0.04, 0.082, foot, color=GREY, fontsize=9)
        fig.text(
            0.04,
            0.052,
            "Chennai, India · divided urban arterial · 10.5281/zenodo.18341896",
            fontsize=8,
            color=GREY,
        )
        fig.text(0.04, 0.015, PUBLIC, color=RED, fontsize=9, weight="bold")
        fig.savefig(out / file, dpi=300, facecolor="white", metadata={"Description": PUBLIC})
        plt.close(fig)

    fig, (left, right) = plt.subplots(1, 2, figsize=(14, 6.7))
    fig.subplots_adjust(left=0.13, right=0.97, top=0.74, bottom=0.23, wspace=0.38)
    prof = sorted(r["profiles"][1:], key=lambda p: -p["count"])
    for i, p in enumerate(prof):
        group = cars[cars.vehicle_class == p["vehicle_class"]].speed_kmh
        q = np.percentile(group, [5, 25, 50, 75, 85, 95])
        left.plot(q[[0, 5]], [i, i], color=GREY, lw=1.4)
        left.plot(q[[1, 3]], [i, i], color=TEAL, lw=10, solid_capstyle="butt")
        left.plot(q[2], i, marker="|", color="white", ms=10, mew=2)
        left.scatter(q[4], i, s=43, color=NAVY, zorder=4, marker="D")
        left.text(66, i, f"{q[4]:.1f}", va="center", weight="bold")
    left.set_yticks(range(len(prof)), [f"{p['vehicle_class']}  ({p['count']:,})" for p in prof])
    left.set(
        xlim=(10, 73), ylim=(len(prof) - 0.5, -0.5), xlabel="Mean speed of each trajectory (km/h)"
    )
    left.set_title("Fleet distribution     /     ◆  V85", loc="left", pad=15)
    events = r["clean"]["events"]
    for i, e in enumerate(events):
        right.plot([e["v_ref_kmh"], e["v_reveal_kmh"]], [i, i], lw=2, color="#c0cfd4")
        right.scatter(
            e["v_ref_kmh"], i, s=34, color=TEAL, zorder=3, label="V_ref" if not i else None
        )
        right.scatter(
            e["v_reveal_kmh"], i, s=34, color=RED, zorder=3, label="At reveal" if not i else None
        )
        right.text(
            51, i, f"{e['margin_m']:+.1f} m", va="center", color=RED, weight="bold", fontsize=9
        )
        if i % 2:
            right.axhline(i + 0.5, color="#e5ecef", lw=1)
    right.set_yticks(
        range(len(events)), [f"{e['track_id']}   {'A' if e['mode'] == A else 'B'}" for e in events]
    )
    right.set(
        xlim=(-1, 63), ylim=(len(events) - 0.5, -0.5), xlabel="Reference and observed speeds (km/h)"
    )
    right.set_title("Clean passes     /     modelled margin", loc="left", pad=15)
    right.legend(ncol=2, frameon=False, loc="lower right", bbox_to_anchor=(1, -0.29))
    for ax in (left, right):
        ax.set_axisbelow(True)
        ax.grid(axis="x", color="#e7eff1")
    finish(
        fig,
        "Chennai   /   How speeds compare with sight distance",
        f"{r['trajectories']:,} tracks across two recordings   •   {len(events) // 2} clean passes around one bus   •   Hypothetical pedestrian locations",
        "Left   5th–95th percentiles, central 50% in teal, median in white.     Right   A = fixed curb, B = moving bus front. Each pair is one vehicle.",
        FIG1,
    )

    fig, axes = plt.subplots(1, 2, figsize=(14, 6.0), sharey=True)
    fig.subplots_adjust(left=0.14, right=0.97, top=0.65, bottom=0.33, wspace=0.085)
    palette = [RED, TEAL, GOLD, "#c6d2d7"]
    for ax, m, title in zip(axes, (A, B), ("A     Fixed curb", "B     Bus-front emergence")):
        data = [r for r in rows if r["pedestrian_mode"] == m]
        vals = [
            {"DEFICIT": 0, "NO_DEFICIT": 1}.get(
                s.get("stopping_status"), 3 if s["pruned_reason"] else 2
            )
            for s in data
        ]
        ax.imshow(
            np.reshape(vals, (len(LABELS), 12)),
            cmap=ListedColormap(palette),
            vmin=0,
            vmax=3,
            aspect="auto",
        )
        ax.set_title(title, pad=37, loc="left", fontsize=13)
        for j, offset in enumerate(("−15 m", "0 m", "+15 m")):
            ax.text((j + 0.5) / 3, 1.05, offset, transform=ax.transAxes, ha="center", weight="bold")
        for i in range(1, 12):
            ax.axvline(i - 0.5, color="white", lw=4 if i % 4 == 0 else 1)
        for j in range(1, len(LABELS)):
            ax.axhline(j - 0.5, color="white", lw=1.6)
        ax.set_xticks(range(12), [str(s["scenario"]) for s in data[:12]])
        ax.set_yticks(range(len(LABELS)), LABELS)
        for j in range(len(LABELS)):
            for i in range(12):
                val = vals[j * 12 + i]
                ax.text(
                    i,
                    j,
                    ["D", "N", "?", "–"][val],
                    ha="center",
                    va="center",
                    weight="bold",
                    color=NAVY if val >= 2 else "white",
                )
    fig.legend(
        handles=[
            Patch(color=c, label=l)
            for c, l in zip(
                palette, ["D   Deficit", "N   No deficit", "?   Indeterminate", "–   Pruned"]
            )
        ],
        loc="lower center",
        bbox_to_anchor=(0.5, 0.145),
        ncol=4,
        frameon=False,
    )
    finish(
        fig,
        "Chennai   /   Stress tests by pedestrian location",
        f"Scenario IDs match the CSV   •   Passing V85 {r['passing_v85_kmh']:.2f} km/h   •   Calming hypothesis 30 km/h   •   24 checks per layout",
        "Within each offset, read left to right as single and double bus at 0 m encroachment, then single and double at 1 m. These layouts are counterfactual.",
        FIG2,
    )


def publish(out, r):
    html = [head("Chennai trajectory benchmark", "../", replay=False), '<main class="paper">']
    md = [f"**{PUBLIC}**"]

    def section(text):
        if not text.startswith("01"):
            html.append("</details>")
        html.append(f"<details><summary>{escape(text.split('/')[-1].strip())}</summary>")
        md.append("## " + text)

    def para(text):
        html.append("<p>" + escape(text) + "</p>")
        md.append(text)

    def link(caption, url):
        html.append(f'<p><a href="{escape(url)}">{escape(caption)}</a></p>')
        md.append(f"[{caption}]({url})")

    def figure(file, alt):
        uri = "data:image/png;base64," + base64.b64encode((out / file).read_bytes()).decode()
        html.append(f'<img alt="{alt}" src="{uri}">')
        md.append(f"![{alt}]({uri})")

    def table(head, rows):
        lines = [head, *(list(map(str, row)) for row in rows)]
        html.append("<div class=scroll tabindex=0><table>")
        for j, row in enumerate(lines):
            tag = "th" if not j else "td"
            html.append(
                "<tr>" + "".join(f"<{tag}>{escape(cell)}</{tag}>" for cell in row) + "</tr>"
            )
        html.append("</table></div>")
        lines.insert(1, ["---"] * len(head))
        md.append("\n".join("| " + " | ".join(row) + " |" for row in lines))

    title = "Chennai mixed-traffic benchmark"
    html.append(
        f'<header><div class="eyebrow">Chennai · Urban arterial</div><h1>{title}</h1><aside>{PUBLIC} · DOI {r["source"]["doi"]}</aside></header>'
    )
    md.append("# " + title)
    sample = r["clean"]
    ep = sample["episodes"][0]
    bus = ep["bus"]
    full = r["including_flagged"]
    raw = full["episodes"][0]
    n = sample["unique_vehicles"]
    html.append(
        facts(
            [
                ("Tracks", f"{r['trajectories']:,}"),
                ("Unflagged passes", n),
                ("Passing V85", f"{r['passing_v85_kmh']:.2f} km/h"),
                ("Stopping distance", f"{r['passing_ssd_m']:.2f} m"),
            ]
        )
    )
    para(
        f"One slow bus provided {n} unflagged passes for paired sightline tests. The integrated layout returned {r['candidates'][3]['mode_A']} fixed-crossing deficits and {r['candidates'][3]['mode_B']} bus-front deficits. Neither pedestrian location was observed. Counts describe scenarios, not collision rates."
    )
    html.append("<h2>Layout comparison</h2>")
    md.append("## Layout comparison")
    para(
        "Deficits per valid scenario. A uses the fixed crossing. B uses the bus front or the end of the guardrail."
    )
    table(
        ["Layout", "Deficits", "A", "B", "Uncertain", "Pruned", "INR", "Status"],
        [
            [
                LABELS[i],
                s["overall"],
                s["mode_A"],
                s["mode_B"],
                s["indeterminate_count"],
                s["pruned_count"],
                f"{s['cost_inr']:,}",
                s["status"],
            ]
            for i, s in enumerate(r["candidates"])
        ],
    )
    section("01   /   Data and fleet")
    source = r["source"]
    link(
        f"{source['creators'][0]['name']} · {source['title']} · DOI {source['doi']}",
        "https://doi.org/" + source["doi"],
    )
    link(
        "Creative Commons Attribution 4.0 · source reconstructed from Tomer Toledo’s Chennai data",
        "https://creativecommons.org/licenses/by/4.0/",
    )
    link("Related peer-reviewed analysis by Azam et al. · Transportation Research Part C", PAPER)
    para(
        "Two 15-minute workbooks from 13 February 2014 cover one direction of a six-lane divided urban arterial in Chennai. The journal study uses the Chennai collection. Its publication does not establish separate review of this exact repository revision. IDs and local clocks restart between workbooks."
    )
    para(
        f"We analysed {r['samples']:,} vehicle-time rows, {r['timestamps']:,} part-specific time instants at 0.5 s spacing and {r['trajectories']:,} track IDs. These are trajectory samples, not a count of original video frames. Fleet metrics include {r['flagged_samples']:,} manually adjusted rows. Each track contributes one mean of the resultant speed in km/h. V85 is its across-track 85th percentile."
    )
    table(
        ["Vehicle", "Tracks", "Mean km/h", "V85 km/h", "Continuous SSD m", "Design SSD m"],
        [
            [
                p["vehicle_class"],
                p["count"],
                *[
                    f"{p[k]:.2f}"
                    for k in ["mean_kmh", "v85_kmh", "continuous_ssd_m", "design_ssd_m"]
                ],
            ]
            for p in r["profiles"]
        ],
    )
    road = r["road"]
    para(
        f"Vehicle edges span {road['effective_width_m']:.2f} m including shoulder incursions. The 0.5th to 99.5th percentile edges are {road['central_99_edges_m'][0]:.2f} and {road['central_99_edges_m'][1]:.2f} m. Typical lateral coordinates are {', '.join(f'{v:.2f}' for v in road['lateral_centres_m'])} m (one-sixth, median and five-sixths quantiles). These are empirical positions, not surveyed lane markings or a measured pavement width."
    )
    figure(FIG1, "Class-wise speeds and paired margins")
    section("02   /   Observed passes and modelled sightlines")
    para(
        f"Bus {ep['bus_id']} measured {bus['length_m']:.2f} × {bus['width_m']:.2f} m in the source. It stayed below {sample['threshold_kmh']} km/h for {raw['end_s'] - raw['start_s']:.1f} s ({raw['start_s']:.1f}–{raw['end_s']:.1f} s in Part 2), exceeding the two-second threshold. No 15 km/h fallback was needed. Removing flags 1–7 left {ep['start_s']:.1f}–{ep['end_s']:.1f} s. Of {n + len(sample['excluded'])} passes in this window, {len(sample['excluded'])} lacked clean crossing brackets. Flagged results below include the clean sample and should not be added to it."
    )
    para(
        "A pass requires the vehicle front to move from behind to ahead of the bus front at positive lateral clearance on the same carriageway. All lateral bands are included because the data lack lane labels. The calculation interpolates the observed path, velocity, bus position and crossing time. A flag or gap truncates the clean history. The bus rectangle remains road-aligned."
    )
    para(
        f"Mode A places a hypothetical curb crossing at X = {ep['median_front_m'] + 1:.3f} m and Y = 0. Mode B follows 1 m ahead of the bus front at its lateral centre. Sightlines are sampled every 0.25 m with a 2 m driver setback. A short, always-clear approach is FOV-limited. Visibility depends on the modelled bus alone."
    )
    table(
        ["Sample", "Mode", "Deficit", "No deficit", "Indeterminate", "FOV limited"],
        [
            [label, m, *[s["counts"][mode][state] for state in STATES]]
            for label, s in [("Unflagged", sample), ("Including flags", full)]
            for m, mode in [("A", A), ("B", B)]
        ],
    )
    table(
        [
            "Track",
            "Mode",
            "Reveal m",
            "Observed km/h",
            "V_ref km/h",
            "SSD m",
            "Margin m",
            "± gate m",
        ],
        [
            [
                e["track_id"],
                "A" if e["mode"] == A else "B",
                *[
                    f"{e[k]:.2f}"
                    for k in [
                        "d_available_m",
                        "v_reveal_kmh",
                        "v_ref_kmh",
                        "ssd_m",
                        "margin_m",
                        "eps_margin_m",
                    ]
                ],
            ]
            for e in sample["events"]
        ],
    )
    err = r["interpolation_proxy"]
    para(
        f"Position RMSE {err['eps_d_m']:.3f} m and speed MAE {err['eps_v_mps']:.3f} m/s come from {err['n']:,} unflagged midpoint checks against linear interpolation of neighbouring samples. These are internal consistency proxies, not survey accuracy. The margin gate uses RMSE + (2.5 + v / 3.4335) × MAE. V_ref inverts the continuous stopping distance at reveal."
    )
    section("03   /   Intervention stress test")
    para(
        f"At the unflagged passing V85 of {r['passing_v85_kmh']:.2f} km/h, level-road continuous SSD is {r['passing_ssd_m']:.2f} m (2.5 s, friction 0.35, gravity 9.81 m/s²). The interpolated IRC:73-2023 Table 5.2 comparison is {r['passing_design_ssd_m']:.2f} m. The fixed-speed scenarios use median bus position, median passing Y = {r['scenario_assumptions']['approach_y_m']['1']:.2f} m, the full observed longitudinal extent and a hypothetical 3 m recess beyond lateral coverage."
    )
    para(
        "Option 4 adds an open 20 m guardrail from the design bus nose. Where it covers front emergence, Mode B walks around its downstream end. A bus stopping short can leave an upstream gap. The model tests a 26 m relocation, a 30 km/h calming target and an integrated option with both changes and a 3 m bay. Offsets are −15, 0 and +15 m, encroachment 0 or 1 m, with one or two buses (1.5 m gap). Each layout uses both pedestrian modes. The two-lane pruning rule is a screening assumption on this divided carriageway. Costs use editable indicative quantities and rates, including planning estimates."
    )
    link("Puducherry PWD schedule 2024–25 · signs and markings", r["rates"]["source"])
    figure(FIG2, "Deterministic stress matrix by mode")
    section("04   /   Scope and limitations")
    para(
        "This verifies ingestion and computation on real heterogeneous speeds, lateral paths and bus dimensions. Four clean passes at one bus are too few for a stable passing percentile or a generalisation to other sites. The source records no pedestrian emergence, ground-truth visibility, independent survey errors or verified reason for the stop. Reconstructed half-second samples limit timing precision. No rural roadside homography, village bus-stop behaviour, actual intervention effect or crash reduction has been validated."
    )
    para(
        "Reproduce from the repository root with python scripts/fetch_public_indian_data.py then python scripts/run_public_benchmark.py. File hashes, individual events and model inputs are recorded in benchmark_summary.json."
    )
    (out / "public_indian_benchmark_report.html").write_text(
        "\n".join(html) + "</details></main></body></html>", encoding="utf-8"
    )
    (out / "public_indian_benchmark_report.md").write_text("\n\n".join(md) + "\n", encoding="utf-8")
