import json
from src.stress_test import compare, scenarios, classify, NAMES, B
from src.homography import Homography
from src import ROOT, read_json


def example(bounds=(-100, 60, -6, 11), directions=(1,)):
    cfg = dict(
        bounds=bounds,
        directions=directions,
        road_width_m=7,
        crossing=[0, 0],
        approach_y_m={"1": 2.66, "-1": 5.25},
        grade_pct=0,
        driver_to_bumper_m=2,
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
    bus = dict(cx=-8, cy=0.1, width_m=2.5, length_m=11, facing=1)
    return compare(cfg, bus, {1: 50, -1: 50}, 0.15, 0.2)


def test_deterministic_matrix():
    assert len(scenarios()) == 24 and scenarios() == scenarios()
    summaries, rows = example(directions=(1, -1))
    assert len(rows) == 240 and len(summaries) == 10
    assert "SAFE" not in json.dumps([summaries, rows])
    assert {r["status"] for r in summaries} <= {
        "IMPROVED",
        "RESIDUAL_DEFICIT",
        "REJECTED",
        "INDETERMINATE",
    }


def test_prune():
    summaries, rows = example((-40, 30, -6, 11))
    assert (
        sum(r["pruned_count"] for r in summaries) == sum(bool(r["pruned_reason"]) for r in rows) > 0
    )
    assert all(r["pruned_count"] + r["valid_scenario_count"] == 24 for r in summaries)


def test_integrated_vs_sign_mode_b():
    summaries, rows = example()

    def margins(i):
        return [
            r["margin_m"] for r in rows if r["pedestrian_mode"] == B and r["candidate"] == NAMES[i]
        ]

    assert len(margins(1)) == 12
    assert min(margins(3)) > min(margins(1))
    assert summaries[3]["status"] == "RESIDUAL_DEFICIT"


def test_status_priority():
    base = dict(nominal_margin_m=-3, worst_case_margin_m=-5)

    def result(label="NO_DEFICIT", count=0, unknown=0):
        return classify(dict(margin_m=2, stopping_status=label), -1, base, count, unknown)

    assert result() == "IMPROVED"
    assert result(count=1) == "RESIDUAL_DEFICIT"
    assert result(unknown=1) == "INDETERMINATE"
    assert result("DEFICIT") == "REJECTED"
    assert result("INDETERMINATE") == "INDETERMINATE"


def test_validation_points_do_not_leak():
    cfg = read_json(ROOT / "data/sample_synthetic/site_config.json")
    h = Homography(cfg)
    assert h.audit["passed"] and not h.is_in_calibrated_bounds(200, 3)
    cfg["control_points"][-1]["world_xy"][0] += 5
    bad = Homography(cfg)
    assert not bad.audit["passed"]
    assert (h.H == bad.H).all()


def test_synthetic_manual_adapter_and_validation():
    from src.tracker import read_tracks
    from src.speed_validator import validate_speed, sight_checks, score

    root = ROOT / "data/sample_synthetic"
    cfg = read_json(root / "site_config.json")
    foot = read_json(root / "bus_footprints.json")
    h = Homography(cfg)
    tracks, times, origin, stats = read_tracks(
        root, root / cfg["video"], h, root / "missing-model.pt"
    )
    assert origin == "assisted_manual" and len(times) == 450 and stats["accepted_tracks"] == 15
    pairs, errors = validate_speed(root, cfg, tracks, times)
    assert len(pairs) == 15 and errors["mae_kmh"] < 0.001
    assert abs(errors["bias_kmh"]) < 0.0001
    rows, mae = sight_checks(root)
    assert len(rows) == 4 and mae <= 0.3
    events, segments, zones, exclusions, speeds = score(
        root, cfg, foot, tracks, h.audit["val_rmse_m"], errors["mae_kmh"] / 3.6
    )
    assert all(r["excluded"] == 0 for r in exclusions)
    assert len(zones) == 6 and abs(speeds[1] - 50) < 0.01
    passing = [e for e in events if e["direction"] == 1 and e["bus_present"]]
    assert len(passing) == 5
    assert all(
        e["posted_status"] == "WITHIN_VERIFIED_POSTED_LIMIT" and e["stopping_status"] == "DEFICIT"
        for e in passing
    )
    assert all(
        e["stopping_status"].startswith("INDETERMINATE") for e in events if not e["bus_present"]
    )


def test_zero_container_timestamp_fallback(monkeypatch):
    from src import tracker

    class Clock:
        def __init__(self, path):
            self.index = 0

        def isOpened(self):
            return True

        def get(self, prop):
            return 25 if prop == tracker.cv2.CAP_PROP_FPS else 0

        def read(self):
            self.index += 1
            return self.index <= 3, None

        def release(self):
            pass

    monkeypatch.setattr(tracker.cv2, "VideoCapture", Clock)
    output = list(tracker.frames("fixture"))
    assert output[-1][1:3] == (0.08, "frame_idx/fps")
