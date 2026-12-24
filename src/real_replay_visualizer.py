"""Time-interpolated overhead replays styled to match the Ojhal v2.2 workbench."""

from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from . import ROOT
from .visualizer import BrowserVideo, dashed
from .geometry import overlay, bus_polygon, A
from .public_indian_benchmark import load_data
from .del2_benchmark import load, align_tracks

# Palette mirrored from src/interface.css, src/workbench.css, and src/road_plan.js (BGR for cv2).
def _bgr(hex_color):
    h = hex_color.lstrip("#")
    return (int(h[4:6], 16), int(h[2:4], 16), int(h[0:2], 16))


PAPER = _bgr("#f4f4f1")
CANVAS = _bgr("#e9ece8")
MAST = _bgr("#1b1f22")
WHITE = (255, 255, 255)
INK = _bgr("#202326")
MUTED = _bgr("#5e6266")
LINE = _bgr("#d6d8d8")
ROAD = _bgr("#51575a")
KERB = _bgr("#c9cecb")
LANE = _bgr("#f7f5e7")
ACCENT = _bgr("#ff713d")
ORANGE = _bgr("#ae390d")
RED = _bgr("#b92e21")
CORAL = _bgr("#dc4824")
TEAL = _bgr("#006f55")
AMBER = _bgr("#ffba32")
GLASS = _bgr("#243238")

_FONT_CACHE = {}


def _font(size, bold=False):
    key = (size, bold)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    candidates = (
        ["C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf"]
        if bold
        else ["C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf"]
    )
    for path in candidates:
        if Path(path).is_file():
            f = ImageFont.truetype(path, size=size)
            _FONT_CACHE[key] = f
            return f
    f = ImageFont.load_default()
    _FONT_CACHE[key] = f
    return f


def _rgb(bgr):
    return (bgr[2], bgr[1], bgr[0])


def _draw_texts(im, items):
    """Draw crisp anti-aliased text in one PIL pass per frame."""
    pil = Image.fromarray(cv2.cvtColor(im, cv2.COLOR_BGR2RGB))
    draw = ImageDraw.Draw(pil)
    for text, x, y, size, bgr, bold, anchor in items:
        draw.text((x, y), text, font=_font(size, bold), fill=_rgb(bgr), anchor=anchor)
    return cv2.cvtColor(np.asarray(pil), cv2.COLOR_RGB2BGR)


def _draw_logo(im, x0, y0):
    pts1 = np.int32([(x0, y0 + 25), (x0 + 13, y0 + 3), (x0 + 20, y0 + 3), (x0 + 7, y0 + 25)])
    pts2 = np.int32([(x0 + 13, y0 + 25), (x0 + 26, y0 + 3), (x0 + 33, y0 + 3), (x0 + 20, y0 + 25)])
    cv2.fillConvexPoly(im, pts1, ACCENT, cv2.LINE_AA)
    cv2.fillConvexPoly(im, pts2, ACCENT, cv2.LINE_AA)
    dashed(im, (x0 + 11, y0 + 24), (x0 + 23, y0 + 4), WHITE)


def _rounded_rect(im, p, q, color, radius=5, border=None, thickness=1):
    x0, y0 = min(p[0], q[0]), min(p[1], q[1])
    x1, y1 = max(p[0], q[0]), max(p[1], q[1])
    if x1 - x0 < 2 or y1 - y0 < 2:
        cv2.rectangle(im, (x0, y0), (x1, y1), color, -1)
        return
    r = max(1, min(radius, (x1 - x0) // 3, (y1 - y0) // 3))
    cv2.rectangle(im, (x0 + r, y0), (x1 - r, y1), color, -1)
    cv2.rectangle(im, (x0, y0 + r), (x1, y1 - r), color, -1)
    for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r), (x0 + r, y1 - r), (x1 - r, y1 - r)):
        cv2.circle(im, (cx, cy), r, color, -1, cv2.LINE_AA)
    if border is not None:
        cv2.rectangle(im, (x0, y0), (x1, y1), border, thickness)


def trajectories(d, episode):
    a, b = episode["start_s"], episode["end_s"]
    pool = d[
        (d.part == d[d.track_id == episode["bus_id"]].part.iloc[0])
        & d.time_s.between(a - 0.55, b + 0.55)
    ]
    return {
        k: (
            g[["time_s", "x_m", "y_m", "speed_kmh"]].to_numpy(),
            g.length_m.iloc[0],
            g.width_m.iloc[0],
            g.vehicle_class.iloc[0],
        )
        for k, g in pool.groupby("track_id")
        if len(g) > 1
    }


def clip(writer, r, delhi):
    if delhi:
        d = align_tracks(load()[0], 0.1001)
        ep = r["selected_episode"]
        events = r["events"]
        road = r["road"]["effective_width_m"]
        city = "DEL2, NCR  |  Congested urban UAV midblock"
        doi = "10.5281/zenodo.17745348"
        band_note = "NON-LANE-BASED CONGESTED CRAWL STRESS TEST  |  NOT RURAL FIELD EVIDENCE"
    else:
        _, d = load_data()
        events = r["clean"]
        ep = events["episodes"][0]
        road = r["road"]["effective_width_m"]
        city = "Chennai  |  Six-lane urban arterial"
        doi = "10.5281/zenodo.18341896"
        band_note = "URBAN DOMAIN TRANSFER TEST  |  NOT RURAL FIELD EVIDENCE"
    pool = trajectories(d, ep)
    target = (ep["median_front_m"] + 1, 0.0)
    selected = sorted(
        [
            e
            for e in events["events"]
            if e["mode"] == A and e["bus_id"] == ep["bus_id"] and e["start_s"] == ep["start_s"]
        ],
        key=lambda e: e["conflict_time_s"],
    )
    start = ep["start_s"]
    end = min(ep["end_s"], selected[-1]["conflict_time_s"])
    focus = None
    hist = []

    # Layout boxes: 1280 x 720
    # Masthead: 0..64, Main content: 64..656, Footer: 656..720
    px0, py0, px1, py1 = 24, 118, 816, 610
    rx0, ry0, rx1, ry1 = 836, 118, 1256, 610
    road_top, road_bot = 216, 514

    def xy(x, y):
        return round(px0 + 575 + 12.2 * (x - target[0])), round(road_bot - y * (road_bot - road_top) / road)

    for frame in range(int((end - start) * 30) + 1):
        t = start + frame / 30
        im = np.full((720, 1280, 3), PAPER, np.uint8)
        texts = []

        # Masthead
        im[:64, :] = MAST
        _draw_logo(im, 24, 18)
        texts.append(("Ojhal", 68, 32, 23, WHITE, True, "lm"))
        texts.append(("Trajectory Replay", 162, 33, 14, _bgr("#c2c6c9"), False, "lm"))
        texts.append((f"DOI {doi}", 1256, 24, 12, WHITE, True, "rm"))
        texts.append((f"Source time {t:06.2f} s  |  1x", 1256, 44, 11, _bgr("#c2c6c9"), False, "rm"))

        # Header strip under masthead
        texts.append((city, 24, 92, 18, INK, True, "lm"))
        texts.append(("Observed vehicle tracks, modelled crossing sightlines", 1256, 92, 12, MUTED, False, "rm"))

        # Left drafting card
        cv2.rectangle(im, (px0, py0), (px1, py1), CANVAS, -1)
        cv2.rectangle(im, (px0, py0), (px1, py1), LINE, 1)

        # Subtle drafting grid
        for m in range(-45, 20, 5):
            gx = xy(target[0] + m, 0)[0]
            if px0 < gx < px1:
                col = _bgr("#cfd4d0") if m % 10 == 0 else _bgr("#dde1dd")
                cv2.line(im, (gx, py0 + 1), (gx, py1 - 1), col, 1)
        for gy in range(py0 + 24, py1, 24):
            cv2.line(im, (px0 + 1, gy), (px1 - 1, gy), _bgr("#e0e4e0"), 1)

        # Road surface, kerbs, lane markings
        cv2.rectangle(im, (px0 + 1, road_top - 10), (px1 - 1, road_top), KERB, -1)
        cv2.rectangle(im, (px0 + 1, road_bot), (px1 - 1, road_bot + 10), KERB, -1)
        cv2.rectangle(im, (px0 + 1, road_top), (px1 - 1, road_bot), ROAD, -1)
        cv2.line(im, (px0 + 1, road_top + 6), (px1 - 1, road_top + 6), _bgr("#e1e3dd"), 1)
        cv2.line(im, (px0 + 1, road_bot - 6), (px1 - 1, road_bot - 6), _bgr("#e1e3dd"), 1)
        for b in (1, 2):
            ly = round(road_top + b * (road_bot - road_top) / 3)
            for sx in range(px0 + 10, px1 - 10, 42):
                cv2.line(im, (sx, ly), (min(sx + 24, px1 - 2), ly), _bgr("#d8d9ce"), 1)

        # Distance ruler along bottom of left card
        cv2.line(im, (px0 + 16, 560), (px1 - 16, 560), _bgr("#aab3af"), 1)
        for m in range(-40, 16, 10):
            gx = xy(target[0] + m, 0)[0]
            if px0 + 20 < gx < px1 - 20:
                cv2.line(im, (gx, 555), (gx, 566), _bgr("#6d7572"), 1)
                texts.append((f"{m} m", gx, 577, 11, MUTED, False, "mm"))

        # Vehicle poses
        poses = {}
        for k, (a, l, w, kind) in pool.items():
            if a[0, 0] <= t <= a[-1, 0]:
                x, y, v = [float(np.interp(t, a[:, 0], a[:, j])) for j in (1, 2, 3)]
                poses[k] = (x, y, v, l, w, kind)
        front, cy, _, l, w, _ = poses[ep["bus_id"]]
        rect = bus_polygon(dict(cx=front - l / 2, cy=cy, length_m=l, width_m=w))

        choices = [
            e
            for e in selected
            if e["track_id"] in poses
            and t <= e["conflict_time_s"]
            and poses[e["track_id"]][0] > target[0] - 44
        ]
        if focus not in choices:
            focus = next(
                (e for e in choices if e["conflict_time_s"] >= t + 1.6), next(iter(choices), None)
            )
            hist = []

        # Occlusion shadow cone (bus-centered sort avoids +-pi wraparound)
        base_angle = np.arctan2(cy - target[1], front - l / 2 - target[0])

        def _rel_angle(pt):
            a = np.arctan2(pt[1] - target[1], pt[0] - target[0]) - base_angle
            return np.arctan2(np.sin(a), np.cos(a))

        angles = sorted(rect, key=_rel_angle)
        u, v_pt = angles[0], angles[-1]

        def far(q):
            return tuple(np.array(target) + 70 * (np.array(q) - target))

        roi = im[road_top:road_bot + 10, px0 + 1:px1 - 1]
        shade = im.copy()
        poly_pts = np.int32([xy(*pt) for pt in (u, v_pt, far(v_pt), far(u))])
        cv2.fillConvexPoly(shade, poly_pts, CORAL, cv2.LINE_AA)
        cv2.addWeighted(
            shade[road_top:road_bot + 10, px0 + 1:px1 - 1],
            0.30,
            roi,
            0.70,
            0,
            roi,
        )

        # Crossing line and pedestrian marker
        tx_px, ty_px = xy(*target)
        for sy in range(road_top + 10, road_bot - 10, 14):
            cv2.rectangle(im, (tx_px - 10, sy), (tx_px + 10, sy + 7), _bgr("#dfe3df"), -1)
        cv2.line(im, (tx_px, road_top), (tx_px, road_bot), _bgr("#7b8580"), 1, cv2.LINE_AA)

        # Vehicles (clipped to panel horizontally)
        for k, (x, y, speed, vl, vw, kind) in poses.items():
            if x < target[0] - 48 or x - vl > target[0] + 19:
                continue
            p1, q1 = xy(x - vl, y - vw / 2), xy(x, y + vw / 2)
            p1 = (max(px0 + 2, min(px1 - 2, p1[0])), p1[1])
            q1 = (max(px0 + 2, min(px1 - 2, q1[0])), q1[1])
            if k == ep["bus_id"]:
                _rounded_rect(im, p1, q1, GLASS, radius=5)
                _rounded_rect(im, (p1[0] + 2, min(p1[1], q1[1]) + 2), (q1[0] - 2, max(p1[1], q1[1]) - 2), AMBER, radius=4)
                mx = (p1[0] + q1[0]) // 2
                my = (p1[1] + q1[1]) // 2
                if q1[0] - p1[0] > 48:
                    texts.append(("BUS", mx, my, 11, _bgr("#482c08"), True, "mm"))
            elif focus and k == focus["track_id"]:
                _rounded_rect(im, p1, q1, GLASS, radius=4)
                _rounded_rect(im, (p1[0] + 2, min(p1[1], q1[1]) + 2), (q1[0] - 2, max(p1[1], q1[1]) - 2), WHITE, radius=3)
            else:
                _rounded_rect(im, p1, q1, _bgr("#a9b0ae"), radius=3)

        # Pedestrian marker on top
        cv2.circle(im, (tx_px, ty_px), 9, WHITE, -1, cv2.LINE_AA)
        cv2.circle(im, (tx_px, ty_px), 7, _bgr("#103837"), -1, cv2.LINE_AA)
        cv2.circle(im, (tx_px, ty_px), 3, _bgr("#82ffd0"), -1, cv2.LINE_AA)

        texts.append(("01  FIXED CURB CROSSING (MODELLED)", px0 + 18, py0 + 24, 11, ORANGE, True, "lm"))
        texts.append(("Amber: slow/stopped bus    Red: occluded zone    Lateral scale expanded", px0 + 18, py1 - 16, 11, MUTED, False, "lm"))

        # Right white engineering readout card
        cv2.rectangle(im, (rx0, ry0), (rx1, ry1), WHITE, -1)
        cv2.rectangle(im, (rx0, ry0), (rx1, ry1), LINE, 1)
        texts.append(("02  OBSERVED AND REFERENCE SPEED", rx0 + 22, ry0 + 24, 11, ORANGE, True, "lm"))

        if focus:
            key = focus["track_id"]
            x, y, v, vl, vw, kind = poses[key]
            a = pool[key][0]
            i = min(len(a) - 1, max(1, int(np.searchsorted(a[:, 0], t))))
            delta = a[i, 1:3] - a[i - 1, 1:3]
            tangent = delta / np.linalg.norm(delta) if delta[0] > 0 else (1, 0)
            o = overlay((x, y), tangent, target, [rect])
            ep_px = xy(*o["eye"])
            if o["is_sightline_blocked"]:
                cv2.line(im, ep_px, (tx_px, ty_px), _bgr("#1f2728"), 3, cv2.LINE_AA)
                dashed(im, ep_px, (tx_px, ty_px), ACCENT)
            else:
                cv2.line(im, ep_px, (tx_px, ty_px), _bgr("#1f2728"), 4, cv2.LINE_AA)
                cv2.line(im, ep_px, (tx_px, ty_px), _bgr("#65f4bd"), 2, cv2.LINE_AA)
            cv2.circle(im, ep_px, 5, INK, -1, cv2.LINE_AA)
            cv2.circle(im, ep_px, 2, WHITE, -1, cv2.LINE_AA)

            # Floating label above focal vehicle
            lx = max(px0 + 12, min(px1 - 196, ep_px[0] - 88))
            ly = max(py0 + 44, min(road_bot - 28, ep_px[1] - 34))
            _rounded_rect(im, (lx, ly - 13), (lx + 184, ly + 13), MAST, radius=4)
            texts.append((f"{kind} {key}  {v:.1f} km/h", lx + 92, ly, 11, WHITE, True, "mm"))

            ref = o["v_ref_kmh"]
            hist.append((t, v, ref))
            texts.append(("V_obs", rx0 + 22, ry0 + 62, 11, MUTED, False, "lm"))
            texts.append((f"{v:.1f} km/h", rx0 + 22, ry0 + 88, 24, INK, True, "lm"))
            texts.append(("V_ref (sight-limited)", rx0 + 216, ry0 + 62, 11, MUTED, False, "lm"))
            texts.append((f"{ref:.1f} km/h", rx0 + 216, ry0 + 88, 24, ORANGE, True, "lm"))

            # Speed chart
            cx0, cy0, cx1, cy1 = rx0 + 48, ry0 + 128, rx1 - 24, ry0 + 288
            cv2.rectangle(im, (cx0, cy0), (cx1, cy1), _bgr("#f7f8f6"), -1)
            cv2.rectangle(im, (cx0, cy0), (cx1, cy1), LINE, 1)
            top = 20 if delhi else 60
            for z in (0, top // 2, top):
                yy = cy1 - round(z / top * (cy1 - cy0))
                cv2.line(im, (cx0, yy), (cx1, yy), _bgr("#e3e5e3"), 1)
                texts.append((str(z), cx0 - 8, yy, 11, MUTED, False, "rm"))
            for j, col in ((1, INK), (2, ORANGE)):
                pts = np.int32(
                    [
                        (
                            cx1 - round((t - h[0]) * (cx1 - cx0) / 4.0),
                            cy1 - round(min(h[j] / top, 1.0) * (cy1 - cy0)),
                        )
                        for h in hist
                        if t - h[0] <= 4.0
                    ]
                )
                if len(pts) > 1:
                    cv2.polylines(im, [pts], False, col, 2, cv2.LINE_AA)
                cv2.circle(im, tuple(pts[-1]), 4, col, -1, cv2.LINE_AA)
            texts.append(("-4 s", cx0, cy1 + 16, 11, MUTED, False, "lm"))
            texts.append(("Now", cx1, cy1 + 16, 11, MUTED, False, "rm"))

            # Divider and status block
            cv2.line(im, (rx0 + 22, ry0 + 328), (rx1 - 22, ry0 + 328), LINE, 1)
            state = focus["stopping_status"]
            state_col = RED if state == "DEFICIT" else (TEAL if state == "NO_DEFICIT" else ORANGE)
            regime_txt = (
                "BELOW 20 km/h IRC REGIME"
                if delhi and v < 20
                else ("WITHIN 60 km/h SCENARIO" if v <= 60 else "ABOVE 60 km/h SCENARIO")
            )
            texts.append((regime_txt, rx0 + 22, ry0 + 354, 12, ORANGE if delhi and v < 20 else INK, True, "lm"))
            texts.append(("Posted limit unverified", rx0 + 22, ry0 + 374, 11, MUTED, False, "lm"))
            texts.append(("EVENT STATUS", rx0 + 22, ry0 + 408, 11, MUTED, False, "lm"))
            texts.append((state.replace("_", " "), rx0 + 22, ry0 + 432, 18, state_col, True, "lm"))
            sign = ">= " if focus["lower_bound"] else ""
            texts.append(
                (
                    f"Reveal {sign}{focus['d_available_m']:.2f} m    Margin {sign}{focus['margin_m']:+.2f} m",
                    rx0 + 22,
                    ry0 + 464,
                    13,
                    INK,
                    True,
                    "lm",
                )
            )
        else:
            texts.append(("Awaiting next eligible approach", rx0 + 22, ry0 + 220, 14, MUTED, False, "lm"))

        # Bottom disclosure bar
        im[642:, :] = MAST
        cv2.line(im, (0, 642), (1280, 642), ACCENT, 3)
        texts.append((band_note, 24, 668, 13, ACCENT, True, "lm"))
        texts.append(
            ("Observed vehicle trajectories  |  No recorded pedestrian event  |  Modelled sightlines and stopping margins (bisection < 0.004 m)", 24, 695, 11, _bgr("#d6d8d8"), False, "lm")
        )

        writer.write(_draw_texts(im, texts))


def generate(reports):
    path = ROOT / "outputs/ojhal_real_indian_demo.mp4"
    available = [s for s in ("chennai", "del2") if s in reports]
    if not available:
        raise ValueError("No verified trajectory sample")
    writer = BrowserVideo(path)
    try:
        for s in available:
            clip(writer, reports[s], s == "del2")
    finally:
        writer.release()
