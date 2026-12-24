"""Replay the field annotation flow against a temporary generated MP4 in pytest tmp_path."""

import os
import sys
import cv2
import numpy as np
import pandas as pd
import pytest
from scripts import annotate_site as ui
from src.geometry import bus_polygon
from src.homography import Homography
from src.speed_validator import frame_time
from src.stress_test import NAMES, compare, failure_split
from run_pipeline import validate_site

BUS = dict(cx=-8, cy=0.1, length_m=11.0, width_m=2.5, facing=1, heading_rad=0.0)


def _project(x, y):
    return 60.0 + (x + 70.0) * 5.0, 200.0 + y * 10.0


def test_subframe_timestamps():
    assert frame_time(1.5, [0, 0.04, 0.10]) == pytest.approx(0.07)
    assert frame_time(2, [0, 0.04, 0.10]) == 0.10
    with pytest.raises(ValueError):
        frame_time(2.2, [0, 0.04, 0.10])


def test_annotate_field_schema(tmp_path, monkeypatch):
    root = tmp_path / "Ojhal test site"
    root.mkdir()
    video = root / "sample clip.mp4"
    writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"mp4v"), 30.0, (640, 360))
    blank = np.zeros((360, 640, 3), dtype=np.uint8)
    for _ in range(180):
        writer.write(blank)
    writer.release()

    monkeypatch.setattr(
        sys, "argv", ["annotate_site.py", "--video", str(video), "--out", str(root)]
    )
    control_world = [
        (-70, -1, "fit"),
        (30, -1, "fit"),
        (30, 8, "fit"),
        (-70, 8, "fit"),
        (-45, -1, "val"),
        (15, -1, "val"),
        (15, 8, "val"),
        (-45, 8, "val"),
    ]
    answers, events = [], []
    for wx, wy, split in control_world:
        events.append(_project(wx, wy))
        answers.extend([wx, wy, split])
    answers.extend(["n", 7, 1, 2.66, 0, 60])
    events.extend("j")
    answers.append(30)
    events.extend(_project(*p) for p in bus_polygon(BUS))
    events.extend([_project(0, 0), _project(0, 7)])
    events.extend("adAD j j j ")
    answers.extend([120, *[""] * 6, -20, -6, "y", "1", "car", 12, 36, "n", "n"])
    replies = iter(answers)
    monkeypatch.setattr("builtins.input", lambda prompt: str(next(replies)))
    native = os.environ.get("OJHAL_NATIVE_GUI_TEST") == "1"
    wait = cv2.waitKey
    bind = cv2.setMouseCallback
    if not native:
        for name in ("namedWindow", "resizeWindow", "imshow", "destroyAllWindows"):
            monkeypatch.setattr(cv2, name, lambda *args: None)
        monkeypatch.setattr(cv2, "getWindowProperty", lambda *args: 1)

    def connect(win, callback):
        if native:
            bind(win, callback)
        expected_after_key = {"a": 29, "d": 30, "A": 0, "D": 30}
        previous = None

        def dispatch(ms):
            nonlocal previous
            if native:
                wait(ms)
            if previous in expected_after_key:
                assert callback.__self__.index == expected_after_key[previous]
            event = events.pop(0)
            if isinstance(event, str):
                previous = event
                return ord(event)
            callback(cv2.EVENT_LBUTTONDOWN, *map(round, event), 0, None)
            return -1

        monkeypatch.setattr(cv2, "waitKey", dispatch)

    monkeypatch.setattr(cv2, "setMouseCallback", connect)
    ui.main()
    assert not events
    import json

    cfg = json.loads((root / "site_config.json").read_text(encoding="utf8"))
    foot = json.loads((root / "bus_footprints.json").read_text(encoding="utf8"))
    assert cfg["mode"] == "field" and cfg["video"] == video.name
    h = Homography(cfg)
    assert h.audit["passed"] and len(cfg["control_points"]) == 8
    validate_site(cfg, foot, h)
    assert foot["intervals_s"][0] == pytest.approx([1.0, 4.0333], abs=0.05)
    assert foot["bus"]["length_m"] == pytest.approx(11, abs=0.25)
    assert foot["bus"]["width_m"] == pytest.approx(2.5, abs=0.1)
    df = pd.read_csv(root / "ground_truth_speeds.csv")
    assert list(df.line1_frame) == [12] and list(df.line2_frame) == [36]


def test_mode_breakdown():
    cfg = dict(
        bounds=[-100, 60, -6, 11],
        directions=[1],
        road_width_m=7.0,
        crossing=[0.0, 0.0],
        approach_y_m={"1": 2.66},
        grade_pct=0.0,
        driver_to_bumper_m=2.0,
        mode_b_offset_m=-1.85,
        candidates={
            n: dict(
                shift_m=26 if i in (1, 3, 4) else 0,
                recess_m=3 if i >= 3 else 0,
                guardrail_m=20 if i == 4 else 0,
                target_kmh=30 if i > 1 else None,
            )
            for i, n in enumerate(NAMES)
        },
    )
    summaries, rows = compare(cfg, BUS, {1: 50}, 0.146, 0)
    assert len(rows) == 120
    assert [(s["mode_A"], s["mode_B"]) for s in summaries[:5]] == [
        ("10/12", "12/12"),
        ("6/12", "12/12"),
        ("8/12", "12/12"),
        ("0/12", "12/12"),
        ("0/12", "8/12"),
    ]
    assert summaries[4]["mode_b_by_offset"] == {"minus_15": "4/4", "zero": "0/4", "plus_15": "4/4"}
    assert summaries[3]["overall"] == "12/24"
    assert summaries[3]["single_bus"] == summaries[3]["double_bus"] == "6/12"
    rows[0]["pruned_reason"] = "test"
    assert failure_split(rows[:24])["mode_A"] == "9/11"
