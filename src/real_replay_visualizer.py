"""Time-interpolated overhead replays. Every vehicle pose comes from the pinned sample."""

import cv2
import numpy as np
from . import ROOT
from .visualizer import BrowserVideo, label, dashed, AQUA, AMBER, WHITE, MUTED, CORAL, GREEN
from .geometry import overlay, bus_polygon, A
from .public_indian_benchmark import load_data
from .del2_benchmark import load, align_tracks

DARK = (43, 35, 17)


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
        city = "DEL2   /   NCR urban UAV midblock"
        doi = "10.5281/zenodo.17745348"
    else:
        _, d = load_data()
        events = r["clean"]
        ep = events["episodes"][0]
        road = r["road"]["effective_width_m"]
        city = "Chennai   /   urban arterial"
        doi = "10.5281/zenodo.18341896"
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

    def xy(x, y):
        return round(547 + 12 * (x - target[0])), round(453 - y * 274 / road)

    for frame in range(int((end - start) * 30) + 1):
        t = start + frame / 30
        im = np.full((720, 1280, 3), DARK, np.uint8)
        im[100:637, 755:] = (54, 46, 28)
        label(im, "OJHAL    /    TRAJECTORY REPLAY", 28, 42, 0.72, AQUA, 2)
        label(im, city, 28, 79, 0.67, WHITE, 1)
        label(im, "DOI  " + doi, 780, 42, 0.63, WHITE, 1)
        label(im, f"Source time   {t:06.2f} s     /     1x", 780, 79, 0.57, MUTED)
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
        canvas = im[:, 0:755]
        cv2.rectangle(canvas, (0, 179), (754, 453), (89, 81, 59), -1)
        for z in [0, road]:
            cv2.line(canvas, xy(target[0] - 47, z), xy(target[0] + 19, z), MUTED, 2)
        for m in range(-40, 16, 10):
            x = xy(target[0] + m, 0)[0]
            cv2.line(canvas, (x, 179), (x, 453), (105, 95, 70), 1)
            label(canvas, str(m) + " m", x - 17, 526, 0.43, MUTED)
        # Project the extreme rays away from the curb target.
        angles = sorted(rect, key=lambda a: np.arctan2(a[1], target[0] - a[0]))
        u, v = angles[0], angles[-1]

        def far(q):
            return tuple(np.array(target) + 70 * (np.array(q) - target))

        shade = canvas.copy()
        cv2.fillConvexPoly(shade, np.int32([xy(*p) for p in (u, v, far(v), far(u))]), CORAL)
        cv2.addWeighted(shade[179:476], 0.32, canvas[179:476], 0.68, 0, canvas[179:476])
        cv2.line(canvas, xy(*target), xy(target[0], road), AQUA, 2)
        cv2.circle(canvas, xy(*target), 8, AQUA, -1)
        label(canvas, "01    /    FIXED CURB CROSSING   -   MODELLED", 28, 140, 0.53, AQUA, 2)
        for k, (x, y, speed, l, w, kind) in poses.items():
            if x < target[0] - 50 or x - l > target[0] + 20:
                continue
            p, q = xy(x - l, y - w / 2), xy(x, y + w / 2)
            color = (
                AMBER
                if k == ep["bus_id"]
                else WHITE
                if focus and k == focus["track_id"]
                else (176, 157, 115)
            )
            cv2.rectangle(canvas, p, q, color, -1)
            if l >= 3:
                cv2.rectangle(canvas, (p[0] + 6, p[1] - 3), (q[0] - 8, q[1] + 3), (90, 75, 47), -1)
            if k == ep["bus_id"]:
                label(canvas, "BUS", p[0] + 12, p[1] - 9, 0.45, AMBER, 1)
        label(canvas, "Amber   Stopped / slow bus", 28, 578, 0.51, AMBER)
        label(canvas, "Red   Occluded region", 372, 578, 0.51, CORAL)
        label(
            canvas,
            "Vehicle fronts interpolated at 30 fps   /   Lateral scale expanded",
            28,
            615,
            0.49,
            MUTED,
        )
        label(im, "02    /    OBSERVED AND REFERENCE SPEED", 782, 140, 0.52, AQUA, 2)
        if focus:
            key = focus["track_id"]
            x, y, v, l, w, kind = poses[key]
            a = pool[key][0]
            i = min(len(a) - 1, max(1, int(np.searchsorted(a[:, 0], t))))
            delta = a[i, 1:3] - a[i - 1, 1:3]
            tangent = delta / np.linalg.norm(delta) if delta[0] > 0 else (1, 0)
            o = overlay((x, y), tangent, target, [rect])
            p = xy(*o["eye"])
            q = xy(*target)
            if o["is_sightline_blocked"]:
                dashed(canvas, p, q, CORAL)
            else:
                cv2.line(canvas, p, q, GREEN, 3, cv2.LINE_AA)
            cv2.circle(canvas, p, 6, WHITE, -1)
            anchor = max(5, min(492, p[0] - 100))
            base = max(175, p[1] - round(w * 137 / road) - 11)
            cv2.rectangle(canvas, (anchor, base - 22), (anchor + 242, base + 5), DARK, -1)
            label(canvas, f"{kind}  {key}   {v:.1f} km/h", anchor + 7, base, 0.5, WHITE, 1, 228)
            ref = o["v_ref_kmh"]
            hist.append((t, v, ref))
            label(im, f"V_obs  {v:.1f} km/h", 782, 196, 0.66, AQUA, 2)
            label(im, f"V_ref  {ref:.1f} km/h", 1030, 196, 0.63, AMBER, 2)
            top = 20 if delhi else 60
            for z in (0, top // 2, top):
                yy = 395 - round(z / top * 155)
                cv2.line(im, (825, yy), (1245, yy), (91, 77, 57), 1)
                label(im, str(z), 782, yy + 5, 0.46, MUTED)
            for j, col in ((1, AQUA), (2, AMBER)):
                pts = np.int32(
                    [
                        (1245 - round((t - h[0]) * 105), 395 - round(min(h[j] / top, 1) * 155))
                        for h in hist
                        if t - h[0] <= 4
                    ]
                )
                cv2.polylines(im, [pts], False, col, 3, cv2.LINE_AA)
                cv2.circle(im, pts[-1], 4, col, -1)
            label(im, "-4 s", 821, 425, 0.42, MUTED)
            label(im, "NOW", 1204, 425, 0.42, MUTED)
            label(
                im,
                "WITHIN 60 km/h SCENARIO" if v <= 60 else "ABOVE 60 km/h SCENARIO",
                782,
                476,
                0.61,
                WHITE,
                2,
            )
            label(im, "Posted limit unverified", 782, 505, 0.49, MUTED)
            state = focus["stopping_status"]
            label(
                im,
                "EVENT   /   " + state.replace("_", " "),
                782,
                555,
                0.67,
                CORAL if state == "DEFICIT" else AMBER,
                2,
                455,
            )
            sign = ">= " if focus["lower_bound"] else ""
            label(
                im,
                f"Reveal {sign}{focus['d_available_m']:.2f} m    Margin {sign}{focus['margin_m']:+.2f} m",
                782,
                601,
                0.53,
                WHITE,
                1,
                451,
            )
        else:
            label(im, "Awaiting next eligible approach", 782, 343, 0.73, MUTED)
        label(
            im,
            "URBAN DOMAIN TRANSFER TEST   /   NOT RURAL FIELD EVIDENCE",
            27,
            674,
            0.64,
            AMBER,
            2,
            1200,
        )
        label(
            im,
            "Observed vehicle trajectories     |     No recorded pedestrian event     |     Modelled sightlines and stopping margins",
            27,
            705,
            0.51,
            WHITE,
            1,
            1210,
        )
        writer.write(im)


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
