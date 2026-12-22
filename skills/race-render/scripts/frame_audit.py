"""Read-only race frame audit and budget. Python 3.9+; no Blender or third-party imports."""
import argparse
import csv
import hashlib
import io
import json
import math
from pathlib import Path
import re
import shutil
import struct
import sys
import zlib


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def ranges(ids):
    result = []
    for n in sorted(ids):
        if result and n == result[-1][1] + 1:
            result[-1][1] = n
        else:
            result.append([n, n])
    return ",".join(str(a) if a == b else f"{a}-{b}" for a, b in result)


def selection(args):
    ids = set()

    def add(start, end):
        check(1 <= start <= end, f"invalid interval {start}-{end}")
        check(end - start < 1_000_000, "audit very long runs in smaller parts")
        ids.update(range(start, end + 1))

    if args.frames is not None:
        check(args.shot_ids is None, "--shot-ids requires --shots")
        for token in args.frames.split(","):
            m = re.fullmatch(r"(\d+)(?:-(\d+))?", token.strip())
            check(m, f"invalid frame range {token!r}")
            add(int(m[1]), int(m[2] or m[1]))
        return ids
    wanted = {s.strip() for s in args.shot_ids.split(",")} if args.shot_ids is not None else None
    seen = set()
    with args.shots.open("r", encoding="utf-8-sig", newline="") as src:
        rows = csv.DictReader(src)
        names = ("shot_id", "start_frame", "end_frame", "kind")
        if "镜号" in (rows.fieldnames or []):
            names = ("镜号", "首帧_1起", "末帧_含", "类型")
        check(set(names).issubset(rows.fieldnames or []), f"expected CSV fields: {names}")
        for row in rows:
            sid, start, end, kind = ((row[k] or "").strip() for k in names)
            kind = kind.upper()
            check(kind in {"CG", "LIVE", "FLOW", "TITLE", "TEMP"}, f"unknown kind at {sid}")
            if kind != "CG" or (wanted is not None and sid not in wanted):
                continue
            check(sid and sid not in seen, f"missing or duplicate CG shot id {sid!r}")
            seen.add(sid)
            before = len(ids)
            a, b = int(start), int(end)
            add(a, b)
            check(len(ids) - before == b - a + 1, f"overlap at CG shot {sid}; split layers")
    if wanted is not None:
        check(seen == wanted, f"not selected CG shots: {sorted(wanted - seen)}")
    check(ids, "no CG frames in selection")
    return ids


def exact(f, n):
    buf = f.read(n)
    check(len(buf) == n, "truncated file")
    return buf


def metadata(attrs, frame, samples):
    if "Frame" in attrs:
        check(int(attrs["Frame"]) == frame, "embedded frame number mismatch")
    if samples is not None:
        check("cycles.ViewLayer.samples" in attrs, "no cycles.ViewLayer.samples stamp")
        check(int(attrs["cycles.ViewLayer.samples"]) == samples, "sample count mismatch")


def png(f, width, height, bits, frame=None, samples=None):
    """Validate a non-interlaced RGB(A) PNG, including all compressed rows."""
    check(exact(f, 8) == b"\x89PNG\r\n\x1a\n", "PNG signature")
    attrs = {}
    stream = zlib.decompressobj()
    stride = total = 0
    closed = seen_data = False
    while True:
        length, tag = struct.unpack(">I4s", exact(f, 8))
        check(length <= 128 * 1024**2, "unsupported PNG chunk size")
        buf = exact(f, length)
        check(zlib.crc32(buf, zlib.crc32(tag)) == int.from_bytes(exact(f, 4), "big"), f"CRC {tag}")
        if tag == b"IHDR":
            check(not stride and length == 13, "PNG header")
            w, h, b, color, comp, filt, interlace = struct.unpack(">IIBBBBB", buf)
            check((w, h, b) == (width, height, bits), f"got {w}x{h} {b}-bit")
            check(color in (2, 6) and comp == filt == interlace == 0, "expected non-interlaced RGB(A)")
            stride = 1 + width * (3 if color == 2 else 4) * (b // 8)
        elif tag == b"IDAT":
            check(stride and not closed, "misplaced IDAT")
            seen_data = True
            data = stream.decompress(buf, stride * height - total + 1)
            check(total + len(data) <= stride * height and not stream.unused_data, "trailing PNG data")
            check(all(x < 5 for x in data[(-total) % stride::stride]), "bad PNG filter")
            total += len(data)
        elif tag == b"IEND":
            check(length == 0 and stream.eof and total == height * stride, "incomplete PNG")
            check(not f.read(1), "data after IEND")
            metadata(attrs, frame, samples)
            return
        else:
            check(stride and (tag[0] & 32 or tag == b"PLTE"), f"unsupported PNG chunk {tag}")
            closed |= seen_data
            if tag == b"tEXt":
                key, _, value = buf.partition(b"\0")
                if key in (b"Frame", b"cycles.ViewLayer.samples"):
                    attrs[key.decode()] = value


def cstr(f):
    chars = bytearray()
    while len(chars) <= 255:
        c = exact(f, 1)
        if c == b"\0":
            return chars.decode("utf-8")
        chars.extend(c)
    raise ValueError("long EXR field")


def exr(f, width, height, frame, samples=None):
    """Check Blender single-part ZIP float32 auxiliary scanline structure, not pixel values."""
    magic, version = struct.unpack("<II", exact(f, 8))
    check(magic == 20000630 and version in (2, 1026), "expected single-part scanline EXR v2")
    attrs = {}
    while True:
        key = cstr(f)
        if not key:
            break
        cstr(f)
        length, = struct.unpack("<I", exact(f, 4))
        check(key not in attrs and f.tell() + length <= 16 * 1024**2, "EXR header bounds")
        attrs[key] = exact(f, length)
    win = struct.pack("<4i", 0, 0, width - 1, height - 1)
    check(attrs.get("dataWindow") == win == attrs.get("displayWindow"), "EXR window")
    check(attrs.get("compression") == b"\x03" and attrs.get("lineOrder") == b"\0",
          "expected ZIP increasing-Y EXR")
    metadata(attrs, frame, samples)
    streams = io.BytesIO(attrs.get("channels", b""))
    names = set()
    while True:
        name = cstr(streams)
        if not name:
            break
        check(name not in names and len(names) < 128, "EXR duplicate or excessive channels")
        check(struct.unpack("<i4xii", exact(streams, 16)) == (2, 1, 1), "expected float32 channels")
        names.add(name)
    layers = {s[:-7] for s in names if s.endswith("Depth.Z")}
    check(not streams.read(1) and any(all(root + "Vector." + c in names for c in "XYZW")
                                    for root in layers), "missing Depth.Z or Vector.XYZW")
    blocks = (height + 15) // 16
    offsets = struct.unpack(f"<{blocks}Q", exact(f, blocks * 8))
    for i, off in enumerate(offsets):
        check(off == f.tell(), "bad or non-packed EXR block offset")
        y, size = struct.unpack("<iI", exact(f, 8))
        expected = min(16, height - i * 16) * width * len(names) * 4
        check(y == i * 16 and 0 < size <= expected, "bad EXR scanline block")
        buf = exact(f, size)
        if size < expected:
            z = zlib.decompressobj()
            check(len(z.decompress(buf, expected + 1)) == expected and z.eof and not z.unused_data,
                  "EXR ZIP stream length")
    check(not f.read(1), "data after last EXR block")


def read_manifest(args):
    if args.manifest is None:
        return None
    records = {}
    with args.manifest.open("r", encoding="utf-8-sig") as log:
        for line in log:
            if not line.strip():
                continue
            row = json.loads(line)
            check(isinstance(row, dict), "invalid manifest record")
            if row.get("scene_id") != args.scene_id:
                continue
            n, sha = row.get("frame"), row.get("sha256")
            check(type(n) is int and n > 0 and isinstance(sha, str)
                  and re.fullmatch("[0-9a-fA-F]{64}", sha), "invalid frame or SHA-256")
            check(n not in records, f"duplicate manifest frame {n}")
            records[n] = sha.lower()
    return records


def inspect(path, n, args, records):
    check(not path.is_symlink(), "symbolic link requires review")
    before = path.stat()
    check(path.is_file(), "expected a regular frame")
    with path.open("rb") as f:
        if path.suffix.lower() == ".png":
            png(f, *args.size, args.png_depth, n, args.samples)
        else:
            exr(f, *args.size, n, args.samples)
        if records is not None:
            check(n in records, "no entry for selected scene and frame")
            f.seek(0)
            digest = hashlib.sha256()
            for block in iter(lambda: f.read(1024 * 1024), b""):
                digest.update(block)
            check(digest.hexdigest() == records[n], "SHA-256 mismatch")
    after = path.stat()
    check((before.st_size, before.st_mtime_ns, before.st_ino) ==
          (after.st_size, after.st_mtime_ns, after.st_ino), "file changed during inspection")
    return after.st_size


def estimate(count, args):
    return dict(frames=count, hours=round(args.sec_per_frame * count / 3600, 5)
                if args.sec_per_frame is not None else None,
                GB=round(args.mb_per_frame * count / 1000, 6)
                if args.mb_per_frame is not None else None)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path, nargs="?")
    scope = p.add_mutually_exclusive_group(required=True)
    scope.add_argument("--frames", help="1-based inclusive e.g. 1-19,27,29-40")
    scope.add_argument("--shots", type=Path, help="UTF-8 csv, only kind CG")
    p.add_argument("--shot-ids", help="comma-separated CG ids, exact strings")
    p.add_argument("--pattern", default="{frame:04d}.png", help="single filename pattern")
    p.add_argument("--size", default="1920x1080")
    p.add_argument("--samples", type=int, help="require exact cycles.ViewLayer.samples metadata")
    p.add_argument("--png-depth", type=int, choices=(8, 16), default=16)
    p.add_argument("--estimate-only", action="store_true", help="do not read frames")
    p.add_argument("--sec-per-frame", type=float, help="measured seconds, one pass")
    p.add_argument("--mb-per-frame", type=float, help="measured decimal MB, one pass")
    p.add_argument("--manifest", type=Path, help="one JSONL ledger per pass: scene_id, frame, sha256")
    p.add_argument("--scene-id", help="expected scene/settings fingerprint in ledger")
    args = p.parse_args()
    try:
        check(re.fullmatch(r"[^{}:/\\]*\{frame(?::0?[1-9][0-9]?d)?\}[^{}:/\\]*\.(?i:png|exr)",
                           args.pattern), "use a basename like shot-{frame:04d}.png")
        check(bool(re.fullmatch(r"\d+x\d+", args.size)), "expected WIDTHxHEIGHT")
        args.size = tuple(int(x) for x in args.size.split("x"))
        check(all(1 <= x <= 8192 for x in args.size), "expected image dimensions 1..8192")
        check(args.samples is None or args.samples > 0, "samples must be positive")
        for x in (args.mb_per_frame, args.sec_per_frame):
            check(x is None or (math.isfinite(x) and x > 0), "rates must be positive finite")
        check((args.manifest is None) == (args.scene_id is None) and
              (args.scene_id is None or bool(args.scene_id.strip())), "pair --manifest with --scene-id")
        ids = selection(args)
        report = dict(pattern=args.pattern, selected=ranges(ids), full=estimate(len(ids), args))
        if args.estimate_only:
            check(args.manifest is None, "manifest requires frame audit")
            report["status"] = "estimate_only"
            print(json.dumps(report, indent=2))
            return 0
        check(args.folder and args.folder.is_dir(), "use an existing folder or --estimate-only")
        records = read_manifest(args)
        missing, issues, sizes = set(), {}, []
        for n in sorted(ids):
            filename = args.pattern.format(frame=n)
            try:
                sizes.append(inspect(args.folder / filename, n, args, records))
            except FileNotFoundError:
                missing.add(n)
            except (OSError, ValueError, struct.error, zlib.error) as err:
                issues[n] = str(err)
        review = set(issues)
        report.update(folder=str(args.folder.resolve()), size=args.size, required_samples=args.samples,
                      scene_id=args.scene_id,
                      check="structure+manifest" if records is not None else "structure_only",
                      passed=len(sizes), passed_bytes=sum(sizes), missing=ranges(missing),
                      review=ranges(review), issues=issues, free_GB=round(shutil.disk_usage(args.folder).free / 1e9, 3),
                      missing_only=estimate(len(missing), args),
                      if_review_rebuilt=estimate(len(missing | review), args),
                      status="needs_attention" if missing or review else "checks_passed")
        print(json.dumps(report, indent=2))
        return int(bool(missing or review))
    except (ValueError, OSError, csv.Error) as err:
        p.error(str(err))


if __name__ == "__main__":
    sys.exit(main())
