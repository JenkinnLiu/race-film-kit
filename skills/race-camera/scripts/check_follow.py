"""Read-only audit for one continuous racing shot, using evaluated transforms.

Input format and acceptance limits: ../references/verify.md.
Python 3.9+ standard library. No Blender session or scene execution.
"""
import argparse
import csv
import json
import math
from fractions import Fraction
from pathlib import Path


def multiply(q, r):
    w, x, y, z = q
    a, b, c, d = r
    return (w*a-x*b-y*c-z*d, w*b+x*a+y*d-z*c,
            w*c-x*d+y*a+z*b, w*d+x*c-y*b+z*a)


def inverse(q):
    w, x, y, z = q
    return w, -x, -y, -z


def turn_angle(q, r):
    # q and -q describe the same orientation.
    v = multiply(inverse(q), r)
    return math.degrees(2*math.atan2(math.hypot(*v[1:]), abs(v[0])))


def body(yaw, roll, pitch):
    c, s = math.cos, math.sin
    a, b, d = yaw/2, roll/2, pitch/2
    return multiply(multiply((c(a), 0, 0, s(a)), (c(d), 0, s(d), 0)), (c(b), s(b), 0, 0))


def sub(x, y):
    return tuple(a-b for a, b in zip(x, y))


def read_csv(path, frames, fields, column_group, fps):
    """Support the repeated x,y,z,... headings in the film's two-car position.csv."""
    data, shots = {}, set()
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f, strict=True)
        header = [s.lstrip("# ").strip() for s in next(reader, [])]
        frame_col = header.index("frame")
        cols = []
        for key in fields:
            ids = [i for i, field in enumerate(header) if key == field]
            if not 1 <= column_group <= len(ids):
                raise ValueError(f"{path}: missing {key} in column group {column_group}")
            cols.append(ids[column_group-1])
        for row in reader:
            if not row:
                continue
            where = f"{path}:{reader.line_num}"
            number = float(row[frame_col])
            if not number.is_integer() or number < 1:
                raise ValueError(f"{where}: invalid frame")
            n = int(number)
            if n not in frames:
                continue
            if n in data:
                raise ValueError(f"{where}: duplicate frame {n}")
            if "shot" in header:
                shots.add(row[header.index("shot")].strip())
                if len(shots) != 1 or "" in shots:
                    raise ValueError(f"{where}: check one continuous take at a time")
            if "t" in header:
                t = float(row[header.index("t")])
                if not math.isclose(t, (n-1)/fps, abs_tol=0.00001):
                    raise ValueError(f"{where}: t and fps disagree")
            values = tuple(float(row[i]) for i in cols)
            if not all(map(math.isfinite, values)):
                raise ValueError(f"{where}: non-finite sample")
            data[n] = values
    for n in frames:
        if n not in data:
            raise ValueError(f"{path}: missing frame {n}")
    return data


OPTICS = ("mm", "focus", "fstop", "sx", "sy")


def sample(paths, frames, car, fps):
    pos = read_csv(paths[0], frames, ("x", "y", "z", "yaw", "roll", "pitch"), car, fps)
    cam = read_csv(paths[1], frames, ("x", "y", "z", "qw", "qx", "qy", "qz") + OPTICS, 1, fps)
    result = {}
    for n in frames:
        p, c = pos[n], cam[n]
        inv = inverse(body(*p[3:]))
        norm = math.hypot(*c[3:7])
        if abs(norm-1) > 0.001 or min(c[7:10]) <= 0:
            raise ValueError(f"{paths[1]}: invalid unit quaternion, lens, focus or fstop at {n}")
        q = tuple(v/norm for v in c[3:7])
        rel = multiply(multiply(inv, (0, *sub(c[:3], p[:3]))), inverse(inv))[1:]
        result[n] = dict(car=p[:3], eye=c[:3], q=q, rel=rel, rel_q=multiply(inv, q), optics=c[7:])
    return result


def steps(data, key, frames):
    return [math.dist(data[n-1][key], data[n][key]) for n in frames[1:]]


def inspect(args):
    start, end = args.start_frame, args.end_frame
    fps = float(Fraction(args.fps))
    if not (1 <= start < end and fps > 0 and math.isfinite(fps)):
        raise ValueError("require 1 <= start_frame < end_frame and finite positive fps")
    if args.ratio is not None and not (args.against and args.mode == "follow"
                                       and math.isfinite(args.ratio) and args.ratio > 0):
        raise ValueError("a positive --ratio requires --against in follow mode")
    frames = range(start, end+1)
    if args.lock_car_frame and (not args.against or any(n not in frames for n in args.lock_car_frame)):
        raise ValueError("--lock-car-frame requires --against and frame numbers within this take")
    new = sample([args.position, args.cameras], frames, args.car, fps)
    old = sample(args.against, frames, args.car, fps) if args.against else None
    report = dict(start_frame=start, end_frame=end, fps=fps, mode=args.mode, checks={})
    travel = steps(new, "car", frames)
    camera = steps(new, "eye", frames)
    report["speed_range_kmh"] = [v*fps*3.6 for v in (min(travel), max(travel))]
    report["camera_speed_range_mps"] = [v*fps for v in (min(camera), max(camera))]
    near = min(frames, key=lambda n: math.hypot(*new[n]["rel"]))
    report["nearest_car_origin"] = dict(frame=near, time_s=(near-1)/fps, metres=math.hypot(*new[near]["rel"]))

    def check(name, values, limit, first=start):
        frame, value = max(enumerate(values, first), key=lambda k: k[1])
        report["checks"][name] = dict(peak=value, frame=frame, limit=limit, ok=value <= limit)

    for n in args.lock_car_frame:
        check(f"world_car_position_f{n}_m", [math.dist(new[n]["car"], old[n]["car"])], .001, n)
    if args.mode == "axis":
        a, b = new[start]["eye"], new[end]["eye"]
        span = math.dist(a, b)
        if span < 1e-9:
            raise ValueError("stationary or closed path has no forward axis")
        axis = tuple(x/span for x in sub(b, a))
        offsets = [sub(new[n]["eye"], a) for n in frames]
        s = [sum(d*u for d, u in zip(p, axis)) for p in offsets]
        check("axis_error_m", (math.dist(d, [u*t for u in axis]) for d, t in zip(offsets, s)), .001)
        check("orientation_change_deg", (turn_angle(new[start]["q"], new[n]["q"]) for n in frames), .01)
        check("stopped_or_reversed", (int(y <= x) for x, y in zip(s, s[1:])), 0, start+1)
        if old:
            check("step_error_m", (abs(v-u) for v, u in zip(camera, steps(old, "eye", frames))), .001, start+1)
    elif old:
        check("relative_position_m", (math.dist(new[n]["rel"], old[n]["rel"]) for n in frames), .001)
        check("relative_rotation_deg", (turn_angle(new[n]["rel_q"], old[n]["rel_q"]) for n in frames), .01)
        for i, name in enumerate(OPTICS):
            check("diff_"+name, (abs(new[n]["optics"][i]-old[n]["optics"][i]) for n in frames),
                  (.001, .001, .001, .00001, .00001)[i])
        previous = steps(old, "car", frames)
        if sum(previous) > 1e-9:
            report["distance_ratio"] = sum(travel)/sum(previous)
        if args.ratio is not None:
            if "distance_ratio" not in report:
                raise ValueError("stationary reference cannot verify speed ratio")
            check("speed_error_mps", (abs(v-args.ratio*u)*fps for v, u in zip(travel, previous)), .05, start+1)
    report["ok"] = all(c["ok"] for c in report["checks"].values()) if report["checks"] else None
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("position")
    p.add_argument("cameras")
    p.add_argument("--start-frame", type=int, required=True, help="1-based inclusive frame")
    p.add_argument("--end-frame", type=int, required=True, help="1-based inclusive frame")
    p.add_argument("--fps", default="24", help="number or ratio, e.g. 24000/1001")
    p.add_argument("--car", type=int, default=1, help="1-based column group in position file")
    p.add_argument("--mode", choices=("axis", "follow"), default="follow")
    p.add_argument("--against", nargs=2, metavar=("OLD_POSITION", "OLD_CAMERAS"))
    p.add_argument("--lock-car-frame", action="append", type=int, default=[], metavar="F",
                   help="also match the original car-root world XYZ on frame F; repeatable")
    p.add_argument("--ratio", type=float, help="constant per-step car speed ratio to check")
    args = p.parse_args()
    try:
        report = inspect(args)
        print(json.dumps(report, indent=2, allow_nan=False))
    except (OSError, ValueError, IndexError, csv.Error, ArithmeticError) as err:
        p.error(str(err))
    return 1 if report["ok"] is False else 0


if __name__ == "__main__":
    raise SystemExit(main())
