"""Local 300 dpi plots and a timestamp-synchronised, two-panel MP4."""

import cv2
import imageio_ffmpeg
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
from matplotlib.patches import Patch
import numpy as np
from .geometry import A, B, bus_polygon, overlay, evaluate_conflict_event
from .tracker import frames
from .speed_validator import interval_at
from .stress_test import layout, NAMES, scenarios

INK, TEAL, RED, GOLD, SLATE = "#142c3a", "#007e79", "#c43f36", "#f5bc57", "#536f80"
LABELS = ["Baseline", "Farside + signs", "Calming", "Bay + calming", "Bay + rail"]
FIGS = [
    "fig1_bus_absent_vs_stopped",
    "fig2_mode_a_vs_mode_b_geometry",
    "fig3_stress_matrix_heatmap",
    "fig4_validation_audit",
]


def figures(out, result, cfg, footprint):
    out.mkdir(exist_ok=True)
    plt.rcParams.update(
        {
            "font.size": 10,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.edgecolor": "#c6d3d9",
            "text.color": INK,
            "axes.labelcolor": SLATE,
            "xtick.color": SLATE,
            "ytick.color": SLATE,
            "axes.titleweight": "bold",
        }
    )

    def save(i, fig, title, note):
        fig.suptitle(title, x=0.055, y=0.96, ha="left", fontsize=17, weight="bold")
        fig.text(0.055, 0.09, note, fontsize=9, color=SLATE)
        fig.text(
            0.055,
            0.025,
            result["watermark"] + "   /   " + result["provenance"],
            color=RED,
            weight="bold",
            fontsize=9,
        )
        fig.savefig(out / (FIGS[i] + ".png"), dpi=300, facecolor="white")
        plt.close(fig)

    d = cfg["directions"][0]
    lane = cfg["approach_y_m"][str(d)]
    x0, x1, _, _ = cfg["bounds"]
    entry = x0 if d == 1 else x1
    bus = footprint["bus"]
    fig, axes = plt.subplots(1, 3, figsize=(12, 4.8))
    fig.subplots_adjust(left=0.08, right=0.97, top=0.75, bottom=0.24, wspace=0.32)
    metrics = []
    for present in (False, True):
        group = [r for r in result["events"] if r["direction"] == d and r["bus_present"] == present]
        zone = next(
            (
                r
                for r in result["zones"]
                if r["direction"] == d
                and r["bus_present"] == present
                and r["zone"] == "conflict_zone"
            ),
            None,
        )
        # Longest observed approach in each condition, never count a bound as an exact reveal.
        event = max(group, key=lambda r: r["d_available_m"], default=None)
        metrics.append((zone["v85_kmh"] if zone else None, event))
    for i, (ax, title) in enumerate(
        zip(axes, ["Conflict V85 · km/h", "Available distance · m", "Stopping margin · m"])
    ):
        ax.set_title(title, loc="left", pad=16)
        ax.axhline(0, color=SLATE, lw=0.8)
        for j, (v, event) in enumerate(metrics):
            value = v if not i else event and event[("", "d_available_m", "margin_m")[i]]
            bound = bool(i and event and event["lower_bound"])
            bar = ax.bar(
                j, value or 0, color=[TEAL, RED][j], width=0.56, hatch="//" if bound else ""
            )
            label = "No data" if value is None else ("≥ " if bound else "") + f"{value:.1f}"
            ax.bar_label(bar, [label], padding=5, weight="bold")
        ax.set_xticks([0, 1], ["Absent", "Stopped"])
        ax.margins(y=0.25)
    save(
        0,
        fig,
        "01    Crossing speed and sight distance",
        f"Direction {d:+d}   /   Largest observed distance in each group and its event margin. Hatched bounds include limited camera coverage.",
    )

    fig, axes = plt.subplots(2, 2, figsize=(12, 6))
    fig.subplots_adjust(left=0.07, right=0.97, top=0.79, bottom=0.23, wspace=0.15, hspace=0.57)
    for i, mode in enumerate((A, B)):
        for j, name in enumerate(NAMES[:2]):
            ax = axes[i, j]
            poly, target = layout(
                cfg, bus, cfg["candidates"][name], dict(scenarios()[8], pedestrian_mode=mode)
            )
            tx, ty = target
            ev = evaluate_conflict_event(
                [(entry, lane), (tx, lane)], 10, target, tx, poly, cfg["driver_to_bumper_m"]
            )
            ax.axhspan(0, cfg["road_width_m"], color="#e1e9ec")
            ax.axhline(lane, color=SLATE, ls="--", lw=1)
            for rect in poly:
                ax.fill(*zip(*rect), color=GOLD)
            eye = tx - d * (ev["d_available_m"] + cfg["driver_to_bumper_m"])
            ax.plot([eye, tx], [lane, ty], color=TEAL, lw=2, marker="o")
            ax.axvline(tx, color=TEAL, lw=0.8)
            ax.set_xlim(
                max(x0, min(bus["cx"], cfg["crossing"][0]) - 22),
                min(
                    x1,
                    max(
                        bus["cx"] + cfg["candidates"][NAMES[1]]["shift_m"] * bus["facing"],
                        tx,
                        cfg["crossing"][0],
                    )
                    + 14,
                ),
            )
            ax.set_ylim(min(-2, ty - 1, bus["cy"] - 2), max(cfg["road_width_m"] + 1, ty + 1))
            label = "≥ " if ev["lower_bound"] else ""
            ax.set_title(
                f"{'AB'[i]}   /   {LABELS[j]}     ·     {label}{ev['d_available_m']:.2f} m",
                loc="left",
                fontsize=11,
            )
    save(
        1,
        fig,
        "02    Fixed crossing (A) and bus-relative emergence (B)",
        "Axes in metres, lateral scale expanded. Amber shows bus. Teal joins eye to target at sustained reveal or the coverage limit.",
    )

    dirs = cfg["directions"]
    fig, axes = plt.subplots(len(dirs), 1, figsize=(13, 2.7 + 2.5 * len(dirs)), squeeze=False)
    fig.subplots_adjust(left=0.15, right=0.97, top=0.76, bottom=0.32, hspace=0.65)
    colors = [RED, GOLD, TEAL, "#cbd4d9"]
    for ax, direction in zip(axes.flat, dirs):
        data = [r for r in result["scenarios"] if r["direction"] == direction]
        vals = [
            {"DEFICIT": 0, "NO_DEFICIT": 2}.get(
                r.get("stopping_status"), 3 if r["pruned_reason"] else 1
            )
            for r in data
        ]
        ax.imshow(
            np.reshape(vals, (len(LABELS), 24)),
            aspect="auto",
            cmap=ListedColormap(colors),
            vmin=0,
            vmax=3,
        )
        ax.set_xticks(range(24), range(1, 25))
        ax.set_yticks(range(len(LABELS)), LABELS)
        ax.text(
            -0.02, 1.07, f"Travel {direction:+d}", transform=ax.transAxes, ha="right", weight="bold"
        )
        for j, offset in enumerate(("−15 m", "0 m", "+15 m")):
            ax.text((j + 0.5) / 3, 1.07, offset, transform=ax.transAxes, ha="center", weight="bold")
        for y in (0.5, 1.5, 2.5, 3.5):
            ax.axhline(y, color="white", lw=1)
        for x in range(1, 24):
            ax.axvline(x - 0.5, color="white", lw=3 if x % 8 == 0 else 1)
    fig.legend(
        handles=[
            Patch(color=c, label=l)
            for c, l in zip(colors, ["Deficit", "Indeterminate", "No deficit", "Pruned"])
        ],
        loc="lower center",
        bbox_to_anchor=(0.5, 0.14),
        ncol=4,
        frameon=False,
    )
    save(
        2,
        fig,
        "03    Stopping margin across 24 scenarios",
        "Each offset has 0 then 1 m encroachment. Within each group of four, A single, A double, B single, B double. Scenario 9 is nominal.",
    )

    fig, axes = plt.subplots(1, 3, figsize=(13, 5))
    fig.subplots_adjust(left=0.065, right=0.98, top=0.75, bottom=0.26, wspace=0.4)
    for ax, rows, x, y, label, err in [
        (
            axes[0],
            result["speed_pairs"],
            "v_ref_gt_kmh",
            "tracked_kmh",
            "Speed · km/h",
            result["speed"]["mae_kmh"],
        ),
        (
            axes[1],
            result["sight_checks"],
            "measured_reveal_m",
            "predicted_reveal_m",
            "Reveal · m",
            result["sight_mae_m"],
        ),
    ]:
        a, b = np.array([(r[x], r[y]) for r in rows]).T
        lim = [min(a.min(), b.min()) * 0.94, max(a.max(), b.max()) * 1.05 + 0.01]
        ax.plot(lim, lim, "--", color=SLATE, lw=1)
        ax.scatter(a, b, color=TEAL, s=60, alpha=0.68)
        ax.set(xlabel="Reference", ylabel="Model", xlim=lim, ylim=lim)
        ax.set_title(f"{label}    MAE {err:.3g}", loc="left", fontsize=11)
    ax = axes[2]
    ex = result["exclusions"]
    rates = [r["exclusion_rate_pct"] for r in ex]
    bars = ax.bar(range(4), [v or 0 for v in rates], color=GOLD)
    ax.bar_label(bars, ["n/a" if v is None else f"{v:.1f}%" for v in rates], padding=4)
    ax.set_xticks(range(4), ["Clear", "Bus", "Pass", "Moto"])
    ax.set_ylim(0, 110)
    ax.set_title("Excluded tracks · %", loc="left", fontsize=11)
    save(
        3,
        fig,
        "04    Measurement checks and track exclusions",
        f"{len(result['speed_pairs'])} matched speeds and {len(result['sight_checks'])} sightline checks. Coincident observations overlap. Dashed lines show equality.",
    )


# OpenCV uses BGR.
WHITE, MUTED, AQUA, AMBER, CORAL, GREEN = (
    (244, 247, 249),
    (178, 172, 144),
    (236, 216, 65),
    (70, 194, 255),
    (92, 103, 255),
    (147, 227, 80),
)


def label(im, s, x, y, size=0.55, color=WHITE, thick=1, width=590):
    font = cv2.FONT_HERSHEY_SIMPLEX
    size = min(size, size * width / max(1, cv2.getTextSize(s, font, size, thick)[0][0]))
    cv2.putText(im, s, (x, y), font, size, color, thick, cv2.LINE_AA)


def dashed(im, a, b, color):
    a, b = np.array(a), np.array(b)
    n = max(1, int(np.linalg.norm(b - a) / 13))
    for j in range(n):
        cv2.line(
            im,
            tuple(np.int32(a + (b - a) * j / n)),
            tuple(np.int32(a + (b - a) * (j + 0.58) / n)),
            color,
            2,
            cv2.LINE_AA,
        )


class BrowserVideo:
    """Stream BGR frames to the locally bundled encoder for browser playback."""

    def __init__(self, path):
        self.pipe = imageio_ffmpeg.write_frames(
            str(path),
            (1280, 720),
            fps=30,
            codec="libx264",
            pix_fmt_in="bgr24",
            pix_fmt_out="yuv420p",
            quality=None,
            output_params=["-crf", "17", "-preset", "veryfast", "-movflags", "+faststart"],
        )
        self.pipe.send(None)

    def write(self, frame):
        self.pipe.send(np.ascontiguousarray(frame))

    def release(self):
        self.pipe.close()


def video(out, path, cfg, footprint, tracks, h, result, privacy):
    writer = BrowserVideo(out)
    d = cfg["directions"][0]
    target = cfg["crossing"]
    x0, x1, y0, y1 = cfg["bounds"]
    road = cfg["road_width_m"]
    events = [e for e in result["events"] if e["direction"] == d]
    # Follow one complete approach at a time, prioritising the longest visible history.
    history = []
    active = None
    frame_no = 0
    lookup = {}
    for key, tr in tracks.items():
        tangents = np.gradient(tr["points"][:, 2:], axis=0)
        for (frame, t, x, y), v, tangent in zip(tr["points"], tr["speed"], tangents):
            tangent = (
                tangent / np.linalg.norm(tangent)
                if abs(tangent[0]) > 1e-7
                else (tr["direction"], 0)
            )
            lookup.setdefault(int(frame), []).append((key, x, y, v, tangent))

    def plan(x, y):
        return round(672 + 572 * (x - x0) / (x1 - x0)), round(297 - 198 * (y - y0) / (y1 - y0))

    def pix(x, y):
        return tuple(round(a) for a in h.world_to_pixel(x, y))

    bus = bus_polygon(footprint["bus"])
    static = [bus_polygon(s) for s in cfg.get("other_obstructions", [])]
    try:
        for i, t, _, source in frames(path):
            if t + 1e-6 < frame_no / 30:
                continue
            present, start = interval_at(t, footprint)
            obs = static + ([bus] if present else [])
            positions = {key: (x, y, v, tangent) for key, x, y, v, tangent in lookup.get(i, [])}
            options = [
                e
                for e in events
                if e["track_id"] in positions
                and e["window_start_s"] == start
                and e["bus_present"] == present
                and e["crossing_s"] >= t
            ]
            if active not in options:
                active = max(
                    options,
                    key=lambda e: e["crossing_s"] - tracks[e["track_id"]]["points"][0, 1],
                    default=None,
                )
                history = []
            im = np.full((720, 1280, 3), (43, 32, 19), np.uint8)
            im[:360, 640:] = (56, 44, 28)
            im[360:, 640:] = (48, 37, 23)
            label(im, "OJHAL   /   01", 26, 48, 0.85, AQUA, 2)
            label(
                im, f"{t:05.2f} s    /    {result['provenance']}", 301, 45, 0.54, MUTED, width=311
            )
            label(im, "Bus stopped" if present else "No stopped bus", 26, 107, 1.14, WHITE, 2)
            label(im, result["watermark"], 26, 144, 0.61, AMBER, 1)
            if cfg["mode"] == "synthetic":
                # Replace the duplicate caption in the source with the calibrated feed label.
                source[:53] = (43, 32, 19)
                label(
                    source, "PROJECTED ROAD VIEW     /     30 FPS", 48, 35, 0.74, MUTED, width=900
                )
            if privacy:
                # Full-frame anonymisation also covers untracked pedestrians and missed detections.
                source = cv2.resize(
                    cv2.GaussianBlur(
                        cv2.resize(source, (40, 24), interpolation=cv2.INTER_AREA), (7, 7), 1.7
                    ),
                    (source.shape[1], source.shape[0]),
                )
            grid = source.copy()
            for x in range(int(x0), int(x1) + 1, 10):
                cv2.line(grid, pix(x, 0), pix(x, road), AQUA, 2, cv2.LINE_AA)
            for y in (0, road / 2, road):
                cv2.line(grid, pix(x0, y), pix(x1, y), AQUA, 2, cv2.LINE_AA)
            cv2.addWeighted(grid, 0.32, source, 0.68, 0, source)
            for poly in obs:
                cv2.polylines(
                    source, [np.int32([pix(*a) for a in poly])], True, AMBER, 5, cv2.LINE_AA
                )
            cv2.circle(source, pix(*target), 14, AQUA, 5, cv2.LINE_AA)
            label(im, "02   /   SIGHTLINE", 670, 45, 0.62, AQUA, 2)
            label(im, "X in metres   /   Y expanded", 977, 44, 0.48, MUTED, width=276)
            cv2.rectangle(im, plan(x0, 0), plan(x1, road), (90, 82, 67), -1)
            dashed(im, plan(x0, road / 2), plan(x1, road / 2), MUTED)
            for x in range(int(np.ceil(x0 / 20)) * 20, int(x1) + 1, 20):
                px = plan(x, 0)[0]
                label(im, str(x), px - 12, 318, 0.4, MUTED)
            for poly in obs:
                cv2.fillConvexPoly(im, np.int32([plan(*a) for a in poly]), AMBER)
            cv2.circle(im, plan(*target), 7, AQUA, -1, cv2.LINE_AA)
            for key, (x, y, v, tangent) in positions.items():
                a, b = plan(x, y)
                focus = active and key == active["track_id"]
                cv2.rectangle(im, (a - 7, b - 5), (a + 7, b + 5), WHITE if focus else MUTED, -1)
                if focus:
                    u, w = pix(x, y)
                    cv2.rectangle(source, (u - 70, w - 82), (u + 70, w - 30), (44, 33, 22), -1)
                    label(source, f"{v * 3.6:.0f} km/h", u - 59, w - 47, 0.8, AQUA, 2)
                    info = overlay(
                        (x, y),
                        tangent,
                        target,
                        obs,
                        cfg["driver_to_bumper_m"],
                        d * cfg["grade_pct"],
                    )
                    blocked = info["is_sightline_blocked"]
                    rays = (im, plan(*info["eye"]), plan(*target))
                    if blocked:
                        dashed(*rays, CORAL)
                    else:
                        cv2.line(*rays, GREEN, 2, cv2.LINE_AA)
                    history.append((t, v * 3.6, info["v_ref_kmh"]))
                    label(
                        im,
                        "BLOCKED" if blocked else "VISIBLE",
                        670,
                        82,
                        0.54,
                        CORAL if blocked else GREEN,
                        2,
                    )
                    label(
                        im,
                        f"D_reveal  {'>= ' if active['lower_bound'] else ''}{active['d_available_m']:.2f} m",
                        965,
                        82,
                        0.55,
                        WHITE,
                        1,
                        width=280,
                    )
            sh, sw = source.shape[:2]
            ratio = min(640 / sw, 360 / sh)
            tile = cv2.resize(
                source, (round(sw * ratio), round(sh * ratio)), interpolation=cv2.INTER_AREA
            )
            th, tw = tile.shape[:2]
            im[338 - th // 2 : 338 - th // 2 + th, 320 - tw // 2 : 320 - tw // 2 + tw] = tile
            label(im, "10 m grid     /     Bus footprint", 26, 549, 0.49, AMBER)
            label(im, "Emergence point", 450, 549, 0.49, AQUA)
            if active:
                label(im, "03   /   APPROACH     km/h", 670, 393, 0.52, WHITE, 2)
                label(im, "V_obs", 1004, 393, 0.55, AQUA, 2)
                label(im, "V_ref", 1124, 393, 0.55, AMBER, 2)
                _, v, ref = history[-1]
                m = active["margin_m"]
                label(im, f"{v:.1f} km/h", 26, 620, 1.05, WHITE, 2)
                label(
                    im,
                    f"{'>= ' if active['lower_bound'] else ''}{m:+.2f} m",
                    330,
                    620,
                    0.96,
                    WHITE,
                    2,
                    width=275,
                )
                label(im, "CURRENT SPEED", 26, 653, 0.48, MUTED)
                label(im, "EVENT MARGIN", 330, 653, 0.48, MUTED)
                label(
                    im,
                    "EVENT   /   Track "
                    + active["track_id"]
                    + "   /   "
                    + active["reveal_status"].replace("_", " "),
                    26,
                    694,
                    0.5,
                    AQUA,
                )
                for k in (0, 40, 80):
                    yy = 548 - round(k * 1.45)
                    cv2.line(im, (705, yy), (1246, yy), (77, 63, 48), 1)
                    label(im, str(k), 668, yy + 5, 0.4, MUTED)

                def graph(a):
                    return (
                        round(1245 - 108 * (t - a[0])),
                        round(548 - 1.45 * min(90, a[1])),
                        round(548 - 1.45 * min(90, a[2])),
                    )

                history = [a for a in history if t - a[0] <= 5]
                pts = list(map(graph, history))
                for left, right in zip(pts, pts[1:]):
                    if left[1] < left[2] and right[1] < right[2]:
                        cv2.fillConvexPoly(
                            im,
                            np.int32(
                                [
                                    (left[0], left[1]),
                                    (right[0], right[1]),
                                    (right[0], right[2]),
                                    (left[0], left[2]),
                                ]
                            ),
                            (65, 52, 127),
                        )
                for k, col in [(1, AQUA), (2, AMBER)]:
                    cv2.polylines(
                        im, [np.int32([(pt[0], pt[k]) for pt in pts])], False, col, 2, cv2.LINE_AA
                    )
                label(
                    im,
                    "-5 s     /     Shaded where V_obs exceeds instantaneous V_ref",
                    670,
                    575,
                    0.43,
                    MUTED,
                )
                label(im, "POSTED LIMIT", 670, 618, 0.47, MUTED)
                limit = cfg["posted_limit_kmh"]
                comparison = (
                    "UNVERIFIED"
                    if limit is None
                    else ("WITHIN" if v <= limit else "ABOVE") + f"  {limit:g} km/h"
                )
                label(im, comparison, 860, 618, 0.63, WHITE, 2)
                status = active["stopping_status"]
                label(im, "STOPPING MARGIN", 670, 674, 0.47, MUTED)
                label(
                    im,
                    status.replace("_", " "),
                    860,
                    674,
                    0.63,
                    CORAL if status == "DEFICIT" else AMBER,
                    2,
                    width=390,
                )
            else:
                completed = [e for e in events if e["crossing_s"] <= t]
                if completed:
                    last = max(completed, key=lambda e: e["crossing_s"])
                    label(im, "03   /   LAST COMPLETED APPROACH", 670, 405, 0.6, AQUA, 2)
                    label(
                        im,
                        "Track " + last["track_id"] + f"    /    {last['v_reveal_kmh']:.1f} km/h",
                        26,
                        622,
                        0.82,
                        WHITE,
                        2,
                    )
                    label(im, "AT REVEAL OR FIRST OBSERVATION", 26, 660, 0.5, MUTED)
                    label(im, "POSTED LIMIT", 670, 464, 0.48, MUTED)
                    label(im, last["posted_status"].replace("_", " "), 670, 505, 0.69, WHITE, 2)
                    label(im, "STOPPING MARGIN", 670, 565, 0.48, MUTED)
                    label(im, last["stopping_status"].replace("_", " "), 670, 604, 0.72, AMBER, 2)
                    label(
                        im,
                        f"{'>= ' if last['lower_bound'] else ''}{last['margin_m']:+.2f} m",
                        670,
                        657,
                        0.95,
                        WHITE,
                        2,
                    )
                else:
                    label(im, "Waiting for an observed approach", 26, 623, 0.72, MUTED)
            while frame_no / 30 <= t + 1e-6:
                writer.write(im)
                frame_no += 1
    finally:
        writer.release()
    return frame_no
