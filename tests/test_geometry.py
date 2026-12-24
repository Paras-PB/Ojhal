import pytest
from src.geometry import (
    A,
    B,
    segments_intersect,
    segment_intersects_polygon,
    bus_polygon,
    emergence,
    evaluate_conflict_event,
    make_oriented_rect,
)

BUS = dict(cx=-8, cy=0, length_m=10, width_m=2, facing=1)


def event(bus=BUS, mode=A, y=3, entry=-100, extra=(), bumper=0):
    target = emergence(mode, (0, 0), bus, {"mode_b_offset_m": -1})
    return evaluate_conflict_event(
        [(entry, y), (target[0], y)], 12, target, target[0], [bus_polygon(bus), *extra], bumper
    )


def test_mode_b_translational_invariance():
    a = event(mode=B)
    assert 0 < a["d_available_m"] < 10
    assert a["d_available_m"] == event(dict(BUS, cx=17), B)["d_available_m"]


def test_mode_a_fixed_crossing_relocation():
    assert event()["d_available_m"] < 10
    assert event(dict(BUS, cx=17))["d_available_m"] == 100


def test_no_bus_no_occlusion():
    ev = evaluate_conflict_event([(-100, 3), (0, 3)], 12, (0, 0), 0, [])
    assert ev["lower_bound"] and ev["stopping_status"] == "NO_DEFICIT"
    assert ev["reveal_status"] == "VISIBLE_AT_FOV_ENTRY_SUFFICIENT"


def test_double_bus_monotonicity():
    assert (
        event(extra=[bus_polygon(dict(BUS, cx=-19.5))])["d_available_m"] <= event()["d_available_m"]
    )


def test_reverse_traffic_direction():
    assert event(dict(BUS, cx=8, facing=-1), entry=100)["d_available_m"] == event()["d_available_m"]


def test_lateral_overtaking_shift():
    assert event(y=4)["d_available_m"] > event(y=2)["d_available_m"]


@pytest.mark.parametrize("lane", [2, 3.3, 4])
def test_similar_triangles_exact_analytical(lane):
    assert abs(event(y=lane)["d_available_m"] - lane * 3 / 1) <= 0.02


def test_overlay_vertical_tangent_and_boundary():
    from src.geometry import overlay

    res = overlay((0, 0), (0, 1), (0, 5), [])
    assert res["current_dist_to_conflict_m"] == 0.0
    ev_eq = evaluate_conflict_event([(-10, 0), (0, 0)], 0.0, (0, 1), 0.0, [], eps_d_m=10.0)
    assert ev_eq["stopping_status"] == "INDETERMINATE_FOV_LIMITED"


def test_fov_truncation_never_false_deficits():
    ev = evaluate_conflict_event([(-12, 2), (0, 2)], 20, (0, 0), 0, [])
    assert ev["stopping_status"] == ev["reveal_status"] == "INDETERMINATE_FOV_LIMITED"


def test_intersections_and_full_blockage():
    assert segments_intersect((0, 0), (3, 3), (2, 2), (4, 4))
    assert not segments_intersect((0, 0), (3, 3), (4, 4), (6, 6))
    assert segment_intersects_polygon((0, 0), (1, 1), make_oriented_rect(0, 0, 5, 4, 0.6))
    ev = event(dict(BUS, cx=0))
    assert ev["d_available_m"] == 0 and ev["stopping_status"] == "DEFICIT"


def test_eye_shift_and_arc_length():
    assert event(bumper=2)["d_available_m"] == event()["d_available_m"] - 2
    ev = evaluate_conflict_event([(-6, 3), (-3, 7), (3, 7)], [2, 3, 4], (0, 0), 0, [])
    assert ev["d_available_m"] == 8 and ev["v_reveal_kmh"] == 7.2
