"""Interactive local field setup. Terminal prompts accompany the OpenCV window."""

import argparse
import csv
from pathlib import Path
import shutil
import sys
import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import ROOT, read_json, write_json
from src.homography import Homography
from src.tracker import frames

WIN = "Ojhal | field survey"


def ask(label, default=None, cast=float):
    while True:
        text = input(label + (f" [{default}]" if default is not None else "") + " > ").strip()
        if not text and default is not None:
            return default
        try:
            if text:
                return cast(text)
        except ValueError:
            pass
        print("Enter a valid value.")


class Viewer:
    def __init__(self, video):
        self.times = []
        sources = set()
        for i, t, source, _ in frames(video):
            self.times.append(t)
            sources.add(source)
        print(len(self.times), "frames. Timestamp source", sorted(sources))
        self.cap = cv2.VideoCapture(str(video))
        self.index = 0
        cv2.namedWindow(WIN, cv2.WINDOW_NORMAL)
        cv2.resizeWindow(WIN, 1200, 675)
        cv2.setMouseCallback(WIN, self.click)

    def click(self, event, x, y, flags, param):
        if event == cv2.EVENT_LBUTTONDOWN:
            self.clicked = [x, y]

    def pick(self, title, mouse=True, marks=None):
        self.clicked = None
        while True:
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, self.index)
            success, img = self.cap.read()
            if not success:
                raise ValueError("Could not seek to requested frame")
            for p in marks or []:
                cv2.circle(img, tuple(p), 5, (0, 210, 255), 2)
            label = f"{title}   |   frame {self.index}   {self.times[self.index]:.3f} s"
            cv2.rectangle(img, (0, 0), (img.shape[1], 38), (25, 25, 25), -1)
            cv2.putText(
                img, label, (8, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (230, 250, 255), 1, cv2.LINE_AA
            )
            cv2.imshow(WIN, img)
            while True:
                k = cv2.waitKey(20) & 255
                if k == 27 or cv2.getWindowProperty(WIN, cv2.WND_PROP_VISIBLE) < 1:
                    raise SystemExit("Annotation stopped")
                if self.clicked and mouse:
                    return self.clicked
                if k == 32 and not mouse:
                    return self.index
                if k in b"adADj":
                    shift = {97: -1, 100: 1, 65: -30, 68: 30}
                    i = ask("Jump to frame", cast=int) if k == 106 else self.index + shift[k]
                    self.index = min(max(0, i), len(self.times) - 1)
                    break


def append(path, values):
    with path.open("a", encoding="utf8", newline="") as f:
        csv.writer(f).writerow(values)


def setup(view, root, cfg):
    points = []
    while len(points) < 8 or ask("More control points? y/n", "n", str) == "y":
        p = view.pick(
            "Click surveyed control " + str(len(points) + 1), marks=[r["pixel_xy"] for r in points]
        )
        x, y = ask("Survey X (m)"), ask("Survey Y (m)")
        split = ask("Split fit/val", "fit" if len(points) < 4 else "val", str)
        points.append(dict(id=len(points) + 1, pixel_xy=p, world_xy=[x, y], split=split))
    cfg.update(control_points=points, bounds=None)
    h = Homography(cfg)
    print("Held-out calibration", h.audit)
    write_json(root / "site_config.json", cfg)
    if not h.audit["passed"]:
        raise SystemExit("Calibration gates failed. Recheck independently surveyed coordinates.")
    xy = np.array([p["world_xy"] for p in points])
    cfg["bounds"] = [float(v) for j in (0, 1) for v in (xy[:, j].min(), xy[:, j].max())]
    print("Default rectangular coverage", cfg["bounds"], "Verify and narrow in site_config.json.")
    cfg["road_width_m"] = ask("Carriageway width in metres")
    d = int(ask("Bus facing +1 or -1", 1, int))
    if d not in (1, -1):
        raise ValueError("Direction must be +1 or -1")
    cfg["directions"] = [d]
    cfg["approach_y_m"][str(d)] = ask("Observed passing line Y (m)")
    cfg["grade_pct"] = ask("Signed grade (%) along +X", 0.0)
    cfg["posted_limit_kmh"] = ask("Verified applicable limit km/h, 0 if unverified", 0.0) or None
    corners = []
    for i in range(4):
        corners.append(view.pick(f"Click stopped bus ground corner {i + 1}", marks=corners))
    world = np.float32([h.pixel_to_world(*p) for p in corners])
    (cx, cy), (l, w), theta = cv2.minAreaRect(world)
    if w > l:
        l, w, theta = w, l, theta + 90
    bus = dict(
        cx=cx,
        cy=cy,
        length_m=l,
        width_m=w,
        heading_rad=float(np.deg2rad((theta + 90) % 180 - 90)),
        facing=d,
    )
    first = h.pixel_to_world(*view.pick("Crossing line: click emergence curb"))
    second = h.pixel_to_world(*view.pick("Crossing line: click opposite curb"))
    print("Crossing X mismatch (m)", abs(second[0] - first[0]))
    x = first[0]
    cfg.update(crossing=first, crossing_end=second)
    start = view.pick("SPACE at first stopped frame", False)
    end = view.pick("SPACE at last stopped frame", False)
    if end < start:
        raise ValueError("Bus interval ends before it starts")
    end_t = (
        view.times[end + 1]
        if end + 1 < len(view.times)
        else view.times[-1] + view.times[-1] - view.times[-2]
    )
    write_json(
        root / "bus_footprints.json", dict(bus=bus, intervals_s=[[view.times[start], end_t]])
    )
    for k, (a, b) in zip(cfg["zones"], [(-65, -40), (-20, -6), (5, 23)]):
        cfg["zones"][k] = [ask(k + " start X", x + d * a), ask(k + " end X", x + d * b)]
    cfg["reference_lines_x"] = [ask("Timing line 1 X (m)"), ask("Timing line 2 X (m)")]
    write_json(root / "site_config.json", cfg)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=ROOT / "data/field_site")
    parser.add_argument("--resume", action="store_true", help="Skip setup, append measurements")
    args = parser.parse_args()
    root = args.out.resolve()
    root.mkdir(parents=True, exist_ok=True)
    if args.video.resolve().parent != root:
        raise SystemExit("Put the local video inside --out before annotation")
    for file in (ROOT / "data/field_site").iterdir():
        if file.suffix in (".json", ".csv") and not (root / file.name).exists():
            shutil.copyfile(file, root / file.name)
    cfg = read_json(root / "site_config.json")
    if cfg["mode"] != "field":
        raise SystemExit("Use a field template")
    if (
        not args.resume
        and cfg["control_points"]
        and ask("Replace existing calibration? y/n", "n", str) != "y"
    ):
        return
    print("a/d step 1 frame, A/D step 30, j jump, Esc quit. Answer prompts in terminal.")
    view = Viewer(args.video)
    try:
        collect(args, view, root, cfg)
    finally:
        view.cap.release()
        cv2.destroyAllWindows()


def collect(args, view, root, cfg):
    if not args.resume:
        cfg["video"] = args.video.name
        setup(view, root, cfg)
    elif cfg["video"] != args.video.name:
        raise ValueError("Resume with original site video")
    while ask("Add a timing pair? y/n", "y", str) == "y":
        key, kind = ask("Matched track ID", cast=str), ask("Vehicle class", "car", str)
        a = view.pick("SPACE on first line crossing", False)
        b = view.pick("SPACE on second line crossing", False)
        if a >= b:
            print("Skipped invalid time order")
            continue
        x, y = cfg["reference_lines_x"]
        append(
            root / "ground_truth_speeds.csv",
            [key, kind, a, view.times[a], b, view.times[b], abs(y - x), key],
        )
    while ask("Add manual approach track? y/n", "n", str) == "y":
        key, kind = ask("Track ID", cast=str), ask("Vehicle class", "car", str)
        n = ask("Number of ground contacts (8 or more)", cast=int)
        if n < 8:
            continue
        for j in range(n):
            u, v = view.pick(f"{key} | advance then click front ground point {j + 1}/{n}")
            i = view.index
            append(
                root / "tracks_verified.csv", [key, i, view.times[i], kind, u, v, "assisted_manual"]
            )


if __name__ == "__main__":
    main()
