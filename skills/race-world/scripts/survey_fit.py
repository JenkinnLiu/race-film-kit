"""Fit orthographic map pixels to a local metric XY plane. Read-only, Python 3.9+."""
import argparse
import csv
import json
import math
import sys
from pathlib import Path

FIELDS = ("landmark", "u_px", "v_px", "x_m", "y_m", "role")


def number(value):
    f = float(value)
    if not math.isfinite(f) or abs(f) > 1e9:
        raise ValueError("expected finite local coordinates or pixels")
    return f


def read_points(stream):
    data = csv.DictReader(stream)
    if not data.fieldnames or not set(FIELDS).issubset(data.fieldnames):
        raise ValueError("CSV columns: " + ",".join(FIELDS))
    names, pixels, surveyed, rows = set(), set(), set(), []
    for n, d in enumerate(data, 2):
        if None in d or any(d[key] is None for key in FIELDS):
            raise ValueError(f"line {n}: unexpected column count")
        name, mode = d["landmark"].strip(), d["role"].strip()
        if mode not in ("fit", "check", "query"):
            raise ValueError(f"line {n}: role must be fit, check or query")
        if not name or name in names:
            raise ValueError(f"line {n}: missing or duplicate landmark")
        names.add(name)
        try:
            p = complex(number(d["u_px"]), -number(d["v_px"]))
            q = None if mode == "query" else complex(number(d["x_m"]), number(d["y_m"]))
        except ValueError as exc:
            raise ValueError(f"line {n}: {exc}") from exc
        if q is not None:
            if p in pixels or q in surveyed:
                raise ValueError(f"line {n}: fit/check points must be independent")
            pixels.add(p)
            surveyed.add(q)
        rows.append((name, mode, p, q))
    return rows


def solve(rows):
    anchors = [(p, q) for _, mode, p, q in rows if mode == "fit"]
    n = len(anchors)
    if n < 2:
        raise ValueError("need at least two distinct fit points")
    p0, q0 = [sum(vals) / n for vals in zip(*anchors)]
    spread = sum(abs(p-p0)**2 for p, _ in anchors)
    if spread < 1e-12:
        raise ValueError("fit points have no pixel baseline")
    # q = a * (u - i*v) + b. Fixed handedness avoids silently mirroring a circuit.
    a = sum((p-p0).conjugate()*(q-q0) for p, q in anchors) / spread
    b = q0 - a*p0
    if abs(a) < 1e-12:
        raise ValueError("degenerate scale; check axes or landmark pairing")
    warnings = []
    # Eigenvalue ratio of the centred 2D scatter matrix; only a shape diagnostic.
    skew = min(1.0, abs(sum((p-p0)**2 for p, _ in anchors))/spread)
    ratio = (1-skew)/(1+skew)
    if ratio < 0.01:
        warnings.append("weak cross-track coverage; spread anchors over the map")
    out = {
        "model": "similarity, input u right v down, output local metres XY",
        "matrix_uv1_to_xy_m": [[a.real, a.imag, b.real], [a.imag, -a.real, b.imag]],
        "metres_per_pixel": abs(a),
        "angle_u_to_world_deg": math.degrees(math.atan2(a.imag, a.real)),
        "pixel_coverage_ratio": ratio,
        "warnings": warnings,
        "landmarks": [],
    }
    groups = {"fit": [], "check": []}
    for name, mode, p, q in rows:
        loc = p*a+b
        item = dict(landmark=name, role=mode, fitted_x_m=loc.real, fitted_y_m=loc.imag)
        if q is not None:
            err = abs(loc-q)
            item.update(error_m=err, error_px=err/abs(a))
            groups[mode].append(err)
        out["landmarks"].append(item)
    for k, values in groups.items():
        out[k] = {
            "count": len(values),
            "max_error_m": max(values, default=None),
            "rms_error_m": math.sqrt(sum(x*x for x in values)/len(values)) if values else None,
        }
    if not groups["check"]:
        warnings.append("no independent check; fitted error alone cannot verify accuracy")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("points", type=Path, help="UTF-8 CSV: " + ",".join(FIELDS))
    ap.add_argument("--max-check-m", type=float, help="fail with status 1 if untested or above the chosen limit")
    args = ap.parse_args()
    if args.max_check_m is not None and (not math.isfinite(args.max_check_m) or args.max_check_m < 0):
        ap.error("--max-check-m must be finite and nonnegative")
    try:
        with args.points.open("r", encoding="utf-8-sig", newline="") as f:
            report = solve(read_points(f))
    except (OSError, ValueError, csv.Error) as exc:
        ap.error(str(exc))
    err = report["check"]["max_error_m"]
    passed = args.max_check_m is None or (err is not None and err <= args.max_check_m+1e-10)
    if args.max_check_m is not None:
        report.update(check_limit_m=args.max_check_m, within_limit=passed)
    print(json.dumps(report, indent=2, allow_nan=False))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
