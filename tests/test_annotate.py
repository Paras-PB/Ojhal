"""Replay the normal annotation flow against actual MP4 frames in a temporary site."""

import os
import sys
import shutil
import cv2
import pandas as pd
import pytest
from scripts import annotate_site as ui
from scripts.generate_synthetic_demo import project, BUS
from src import ROOT, read_json
from src.geometry import bus_polygon
from src.homography import Homography
from src.tracker import read_tracks
from src.speed_validator import validate_speed, frame_time
from run_pipeline import validate_site


def test_subframe_timestamps():
    assert frame_time(1.5, [0, 0.04, 0.10]) == pytest.approx(0.07)
    assert frame_time(2, [0, 0.04, 0.10]) == 0.10
    with pytest.raises(ValueError):
        frame_time(2.2, [0, 0.04, 0.10])


def test_annotate_field_schema(tmp_path, monkeypatch):
    root = tmp_path / "Ojhal test site"
    root.mkdir()
    sample = ROOT / "data/sample_synthetic"
    src = read_json(sample / "site_config.json")
    video = root / "sample clip.mp4"
    shutil.copyfile(sample / src["video"], video)
    # A private temporary fixture only. No field evidence or field reports emitted.
    monkeypatch.setattr(
        sys, "argv", ["annotate_site.py", "--video", str(video), "--out", str(root)]
    )
    answers, events = [], []
    for pt in src["control_points"]:
        events.append(pt["pixel_xy"])
        answers.extend([*pt["world_xy"], pt["split"]])
    answers.extend(["n", 7, 1, 2.66, 0, 60])
    events.extend("j")
    answers.append(150)
    events.extend(project(*p) for p in bus_polygon(BUS))
    events.extend([project(0, 0), project(0, 7)])
    events.extend("adAD j j j ")
    answers.extend([449, *[""] * 6, -20, -6, "y", "1", "car", 12, 36, "n", "n"])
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
        expected_after_key = {"a": 149, "d": 150, "A": 120, "D": 150}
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
    cfg = read_json(root / "site_config.json")
    foot = read_json(root / "bus_footprints.json")
    assert cfg["mode"] == "field" and cfg["video"] == video.name
    h = Homography(cfg)
    assert h.audit["passed"] and len(cfg["control_points"]) == 8
    validate_site(cfg, foot, h)
    assert foot["intervals_s"][0] == pytest.approx([5.0, 15.0])
    assert foot["bus"]["length_m"] == pytest.approx(11, abs=0.25)
    assert foot["bus"]["width_m"] == pytest.approx(2.5, abs=0.1)
    assert len(bus_polygon(foot["bus"])) == 4
    df = pd.read_csv(root / "ground_truth_speeds.csv")
    assert list(df.line1_frame) == [12] and list(df.line2_frame) == [36]
    assert df.iloc[0].line1_time_s == pytest.approx(0.4)
    shutil.copyfile(sample / "tracks_verified.csv", root / "tracks_verified.csv")
    tracks, times, _, _ = read_tracks(root, video, h)
    _, stats = validate_speed(root, cfg, tracks, times)
    assert stats["N"] == 1


def test_mode_breakdown():
    from src.stress_test import compare, failure_split

    root = ROOT / "data/sample_synthetic"
    cfg = read_json(root / "site_config.json")
    bus = read_json(root / "bus_footprints.json")["bus"]
    summaries, rows = compare(cfg, bus, {1: 50}, 0.146, 0)
    assert len(rows) == 120
    assert [(s["mode_A"], s["mode_B"]) for s in summaries[:4]] == [
        ("10/12", "12/12"),
        ("6/12", "12/12"),
        ("8/12", "12/12"),
        ("0/12", "12/12"),
    ]
    assert summaries[3]["overall"] == "12/24"
    assert summaries[3]["single_bus"] == summaries[3]["double_bus"] == "6/12"
    rows[0]["pruned_reason"] = "test"
    assert failure_split(rows[:24])["mode_A"] == "9/11"
