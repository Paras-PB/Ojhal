import pytest
from src.physics import (
    irc_table_ssd,
    continuous_ssd_m,
    sight_limited_ref_speed_kmh,
    posted_status,
    classify_margin,
)


@pytest.mark.parametrize(
    "v,d",
    [(20, 20), (25, 25), (30, 30), (40, 45), (50, 60), (60, 80), (65, 90), (80, 130), (100, 180)],
)
def test_table(v, d):
    assert irc_table_ssd(v)[0] == d


def test_interpolation():
    d, note = irc_table_ssd(55)
    assert d == 70 and "interpolated" in note
    with pytest.raises(ValueError):
        irc_table_ssd(125)


@pytest.mark.parametrize("d", [10, 20, 50, 80, 150])
def test_inverse(d):
    assert abs(continuous_ssd_m(sight_limited_ref_speed_kmh(d) / 3.6) - d) < 1e-6
    assert sight_limited_ref_speed_kmh(-1) == 0


def test_grade_sign():
    assert (
        continuous_ssd_m(15, grade_pct=3)
        < continuous_ssd_m(15)
        < continuous_ssd_m(15, grade_pct=-3)
    )
    with pytest.raises(ValueError):
        continuous_ssd_m(3, grade_pct=-35)


def test_uncertainty_gate():
    d = continuous_ssd_m(10)
    for delta, label in [
        (-2, "DEFICIT"),
        (-1, "INDETERMINATE"),
        (0, "INDETERMINATE"),
        (1, "INDETERMINATE"),
        (2, "NO_DEFICIT"),
    ]:
        assert classify_margin(d + delta, 10, 1, 0)["stopping_status"] == label
    assert classify_margin(d - 2, 10, 1, 1)["stopping_status"] == "INDETERMINATE"


def test_posted_is_independent():
    assert posted_status(20, None) == "APPLICABLE_LIMIT_UNVERIFIED"
    assert posted_status(20, 72) == "WITHIN_VERIFIED_POSTED_LIMIT"
    assert posted_status(20, 60) == "ABOVE_VERIFIED_POSTED_LIMIT"
