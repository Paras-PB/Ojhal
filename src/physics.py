"""Level-site reference model. Grade is signed in the travel direction."""

from math import sqrt, isfinite

REACTION_TIME_S = 2.5
GRAVITY_MPS2 = 9.81
F_REFERENCE = 0.35
IRC_EYE_HEIGHT_M = 1.20
IRC_SSD_OBJECT_HEIGHT_M = 0.15
DEFAULT_DRIVER_TO_BUMPER_M = 2.0
IRC_TABLE_5_2 = [
    (20, 0.40, 20.0),
    (25, 0.40, 25.0),
    (30, 0.40, 30.0),
    (40, 0.38, 45.0),
    (50, 0.37, 60.0),
    (60, 0.36, 80.0),
    (65, 0.36, 90.0),
    (80, 0.35, 130.0),
    (100, 0.35, 180.0),
]


def irc_table_ssd(speed_kmh):
    """Return distance and provenance. Do not extrapolate the design table."""
    for i, (speed, _, distance) in enumerate(IRC_TABLE_5_2):
        if speed_kmh == speed:
            return distance, "Exact IRC:73-2023 Table 5.2"
        if i and speed_kmh < speed:
            lo, _, prev = IRC_TABLE_5_2[i - 1]
            if speed_kmh >= lo:
                return (
                    prev + (distance - prev) * (speed_kmh - lo) / (speed - lo),
                    f"Linearly interpolated between {lo} and {speed} km/h",
                )
            break
    raise ValueError("Design speed outside 20-100 km/h")


def acceleration(f, grade_pct):
    a = GRAVITY_MPS2 * (f + grade_pct / 100.0)
    if not isfinite(a) or a <= 0:
        raise ValueError("Require positive effective deceleration")
    return a


def continuous_ssd_m(v_mps, T=REACTION_TIME_S, f=F_REFERENCE, grade_pct=0.0):
    if v_mps < 0 or not isfinite(v_mps):
        raise ValueError("Expected nonnegative speed")
    return v_mps * T + v_mps**2 / (2 * acceleration(f, grade_pct))


def sight_limited_ref_speed_kmh(d_avail_m, T=REACTION_TIME_S, f=F_REFERENCE, grade_pct=0.0):
    a = acceleration(f, grade_pct)
    if d_avail_m <= 0:
        return 0.0
    return 3.6 * (sqrt((a * T) ** 2 + 2 * a * d_avail_m) - a * T)


def classify_margin(
    d_avail_m,
    v_reveal_mps,
    eps_d_m=0.0,
    eps_v_mps=0.0,
    T=REACTION_TIME_S,
    f=F_REFERENCE,
    grade_pct=0.0,
):
    if min(eps_d_m, eps_v_mps) < 0:
        raise ValueError("Uncertainty must be nonnegative")
    ssd = continuous_ssd_m(v_reveal_mps, T, f, grade_pct)
    margin = d_avail_m - ssd
    eps = eps_d_m + (T + v_reveal_mps / acceleration(f, grade_pct)) * eps_v_mps
    status = "DEFICIT" if margin < -eps else "NO_DEFICIT" if margin > eps else "INDETERMINATE"
    return dict(ssd_m=ssd, margin_m=margin, eps_margin_m=eps, stopping_status=status)


def posted_status(v_mps, posted_limit_kmh):
    if posted_limit_kmh is None:
        return "APPLICABLE_LIMIT_UNVERIFIED"
    return (
        "WITHIN_VERIFIED_POSTED_LIMIT"
        if v_mps * 3.6 <= posted_limit_kmh
        else "ABOVE_VERIFIED_POSTED_LIMIT"
    )


SENSITIVITY_LABEL = "PARAMETRIC SENSITIVITY ONLY - NOT IRC TABLE 5.2"


def parametric_sensitivity_sweep(d_available_m):
    """Fixed independent scenarios only. No weather or tyre measurements assumed."""
    if d_available_m < 0 or not isfinite(d_available_m):
        raise ValueError("Invalid reveal distance")
    rows = []
    for f in (0.25, 0.30, 0.35):
        for v in (25, 30, 40, 50, 60, 80):
            ssd = continuous_ssd_m(v / 3.6, f=f)
            rows.append(
                dict(
                    label=SENSITIVITY_LABEL,
                    f=f,
                    speed_kmh=v,
                    d_available_m=d_available_m,
                    ssd_m=ssd,
                    margin_m=d_available_m - ssd,
                )
            )
    return rows
