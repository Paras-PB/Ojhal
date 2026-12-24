"""Planar intersection, path sampling and sustained visibility."""

from math import cos, sin, hypot
from numbers import Real
from .physics import classify_margin, sight_limited_ref_speed_kmh

A = "mode_a_fixed_crossing"
B = "mode_b_bus_adjacent"
EPS = 1e-9


def make_oriented_rect(cx, cy, length_m, width_m, heading_rad=0.0):
    c, s = cos(heading_rad), sin(heading_rad)
    return [
        (
            cx + i * length_m * c / 2 - j * width_m * s / 2,
            cy + i * length_m * s / 2 + j * width_m * c / 2,
        )
        for i, j in [(-1, -1), (1, -1), (1, 1), (-1, 1)]
    ]


def bus_polygon(bus):
    return make_oriented_rect(
        bus["cx"], bus["cy"], bus["length_m"], bus["width_m"], bus.get("heading_rad", 0.0)
    )


def emergence(mode, crossing, bus, config):
    if mode == A:
        return tuple(crossing)
    if mode != B:
        raise ValueError(mode)
    d = bus["facing"]
    front = max(d * x for x, _ in bus_polygon(bus)) * d
    inner = max(d * y for _, y in bus_polygon(bus)) * d
    y = crossing[1] if config.get("mode_b_curb") else inner + d * config.get("mode_b_offset_m", 0.5)
    return front + d, y


def cross(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def segments_intersect(a, b, c, d):
    for k in (0, 1):
        if max(min(a[k], b[k]), min(c[k], d[k])) > min(max(a[k], b[k]), max(c[k], d[k])) + EPS:
            return False
    for p, q, r, s in ((a, b, c, d), (c, d, a, b)):
        u, v = cross(p, q, r), cross(p, q, s)
        if min(u, v) > EPS or max(u, v) < -EPS:
            return False
    return True


def segment_intersects_polygon(p1, p2, poly_vertices):
    inside = False
    x, y = p1
    for i, b in enumerate(poly_vertices):
        a = poly_vertices[i - 1]
        if segments_intersect(p1, p2, a, b):
            return True
        if (a[1] > y) != (b[1] > y) and x < a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1]):
            inside = not inside
    return inside


def _build_edges(trajectory, speeds, conflict_x):
    if len(trajectory) < 2:
        raise ValueError("Need a positive sampling step and approaching path")
    if isinstance(speeds, Real):
        speeds = [speeds] * len(trajectory)
    if len(speeds) != len(trajectory):
        raise ValueError("Expect one speed per path point")
    edges = []
    for i, ((x, y), (xx, yy)) in enumerate(zip(trajectory, trajectory[1:])):
        dx, dy = xx - x, yy - y
        length = hypot(dx, dy)
        if not length:
            continue
        t = (conflict_x - x) / dx if dx else 2.0
        hit = 0 <= t <= 1
        edges.append((x, y, dx, dy, length, t if hit else 1.0, speeds[i], speeds[i + 1]))
        if hit:
            return edges
    raise ValueError("Trajectory does not reach the conflict")


def _pose_at_distance(rev_edges, distance):
    offset = 0.0
    for i, (x, y, dx, dy, length, t, v, w) in enumerate(rev_edges):
        end = offset + length * t
        if distance <= end + EPS or i == len(rev_edges) - 1:
            u = max(0.0, min(t, t - (distance - offset) / length))
            return (x + dx * u, y + dy * u), (dx / length, dy / length), v + (w - v) * u
        offset = end


def sample_path(trajectory, speeds, conflict_x, step):
    """Clip at first crossing, walk in reverse arc length, include exact entry."""
    if step <= 0:
        raise ValueError("Need a positive sampling step and approaching path")
    edges = _build_edges(trajectory, speeds, conflict_x)
    distance = offset = 0.0
    for i, (x, y, dx, dy, length, t, v, w) in enumerate(reversed(edges)):
        end = offset + length * t
        while distance <= end + EPS:
            u = max(0.0, t - (distance - offset) / length)
            yield distance, (x + dx * u, y + dy * u), (dx / length, dy / length), v + (w - v) * u
            distance += step
        if i == len(edges) - 1 and end - (distance - step) > EPS:
            yield end, (x, y), (dx / length, dy / length), v
        offset = end


def evaluate_conflict_event(
    trajectory_xy,
    speed_mps_at_points,
    target_xy,
    conflict_x,
    obstructions,
    driver_to_bumper_m=2.0,
    step_m=0.25,
    eps_d_m=0.0,
    eps_v_mps=0.0,
    grade_pct=0.0,
    scene_at_distance=None,
    bisect_iters=6,
):
    """Optionally interpolate an observed moving scene at each reversed path distance."""
    if step_m <= 0:
        raise ValueError("Need a positive sampling step and approaching path")
    edges = _build_edges(trajectory_xy, speed_mps_at_points, conflict_x)
    rev_edges = list(reversed(edges))

    def is_blocked(dist):
        (px, py), (ptx, pty), spd = _pose_at_distance(rev_edges, dist)
        eye = px - ptx * driver_to_bumper_m, py - pty * driver_to_bumper_m
        target, polys = scene_at_distance(dist) if scene_at_distance else (target_xy, obstructions)
        return any(segment_intersects_polygon(eye, target, p) for p in polys), spd

    previous = None
    for d, (x, y), (tx, ty), speed in sample_path(
        trajectory_xy, speed_mps_at_points, conflict_x, step_m
    ):
        eye = x - tx * driver_to_bumper_m, y - ty * driver_to_bumper_m
        target, polys = scene_at_distance(d) if scene_at_distance else (target_xy, obstructions)
        if any(segment_intersects_polygon(eye, target, p) for p in polys):
            if previous is None:
                status = "OCCLUDED_TO_CONFLICT"
            else:
                lo, lo_speed = previous
                hi = d
                for _ in range(bisect_iters):
                    mid = (lo + hi) / 2.0
                    blocked_mid, mid_speed = is_blocked(mid)
                    if blocked_mid:
                        hi = mid
                    else:
                        lo, lo_speed = mid, mid_speed
                d, speed = lo, lo_speed
                status = "REVEALED_IN_FOV"
            break
        previous = d, speed
    else:
        status = "VISIBLE_AT_FOV_ENTRY_SUFFICIENT"
    result = classify_margin(d, speed, eps_d_m, eps_v_mps, grade_pct=grade_pct)
    bound = status == "VISIBLE_AT_FOV_ENTRY_SUFFICIENT"
    if bound:
        if result["margin_m"] > result["eps_margin_m"]:
            result["stopping_status"] = "NO_DEFICIT"
        else:
            status = result["stopping_status"] = "INDETERMINATE_FOV_LIMITED"
    elif status == "OCCLUDED_TO_CONFLICT":
        result["stopping_status"] = "DEFICIT"
    return dict(
        result,
        reveal_status=status,
        d_available_m=d,
        lower_bound=bound,
        v_reveal_kmh=speed * 3.6,
        v_ref_kmh=sight_limited_ref_speed_kmh(d, grade_pct=grade_pct),
    )


def overlay(position, tangent, target, obstructions, driver_to_bumper_m=2.0, grade_pct=0.0):
    """Instantaneous plotting values only. Do not classify a track from these."""
    eye = tuple(a - b * driver_to_bumper_m for a, b in zip(position, tangent))
    blocked = any(segment_intersects_polygon(eye, target, p) for p in obstructions)
    d = 0.0 if abs(tangent[0]) < EPS else max(0.0, (target[0] - position[0]) / tangent[0])
    return dict(
        is_sightline_blocked=blocked,
        current_dist_to_conflict_m=d,
        eye=eye,
        v_ref_kmh=sight_limited_ref_speed_kmh(0 if blocked else d, grade_pct=grade_pct),
    )
