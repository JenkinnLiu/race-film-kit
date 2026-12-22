"""Read-only glTF 2.0 intake check. Reads JSON, skips geometry and never fetches URIs."""
import argparse
import base64
import json
import math
import struct
import sys
from pathlib import Path
from urllib.parse import unquote, unquote_to_bytes

JSON_LIMIT = 16 * 1024 * 1024


def require(test, message):
    if not test:
        raise ValueError(message)


def integer(v, label, minimum=0):
    require(type(v) is int and v >= minimum, f"invalid {label}")
    return v


def document(path):
    require(path.is_file(), "expected a local file")
    size = path.stat().st_size
    require(size, "empty file")
    suffix = path.suffix.lower()
    require(suffix in (".glb", ".gltf"), "expected .glb or .gltf; check download and unpack first")
    binary = None
    with path.open("rb") as stream:
        if suffix == ".gltf":
            require(size <= JSON_LIMIT, "JSON above 16 MiB inspection limit")
            payload = stream.read(JSON_LIMIT)
        else:
            require(size >= 20, "truncated GLB header")
            magic, version, total = struct.unpack("<4sII", stream.read(12))
            require((magic, version) == (b"glTF", 2), "expected GLB version 2")
            require(total == size, "GLB length mismatch; download may be incomplete")
            payload = None
            while stream.tell() < size:
                length, kind = struct.unpack("<I4s", stream.read(8))
                require(length % 4 == 0 and stream.tell()+length <= size, "bad GLB chunk length")
                if payload is None:
                    require(kind == b"JSON" and length <= JSON_LIMIT, "expected a first JSON chunk up to 16 MiB")
                    payload = stream.read(length)
                else:
                    require(kind != b"JSON", "duplicate JSON chunk")
                    if kind == b"BIN\x00":
                        require(binary is None, "duplicate BIN chunk")
                        binary = length
                    stream.seek(length, 1)
    data = json.loads(payload.decode("utf-8-sig"))
    require(isinstance(data, dict) and data.get("asset", {}).get("version") == "2.0", "expected glTF asset version 2.0")
    return data, binary


def external(uri, base):
    require(isinstance(uri, str) and uri, "empty URI")
    if uri.startswith("data:"):
        scheme, sep, payload = uri.partition(",")
        require(sep, "malformed data URI")
        data = unquote_to_bytes(payload)
        if scheme.lower().endswith(";base64"):
            data = base64.b64decode(data, validate=True)
        require(data, "empty data URI")
        return len(data), "data"
    # A sibling package only. Do not follow unrelated paths or network URLs.
    relative = unquote(uri).replace("\\", "/")
    require(not relative.startswith("/") and ":" not in relative and "\x00" not in relative, "non-local URI; not probed")
    path = (base / relative).resolve()
    require(path.is_relative_to(base), "URI outside model folder; not probed")
    require(path.is_file() and path.stat().st_size, "missing or empty external resource")
    return path.stat().st_size, "file"


def determinant(node):
    if "matrix" in node:
        m = node["matrix"]
        require(len(m) == 16, "bad node matrix length")
        return (m[0]*(m[5]*m[10]-m[6]*m[9]) - m[4]*(m[1]*m[10]-m[2]*m[9])
                + m[8]*(m[1]*m[6]-m[2]*m[5]))
    s = node.get("scale", [1,1,1])
    require(len(s) == 3, "bad node scale length")
    return math.prod(s)


def inspect(path):
    obj, binary = document(path)
    root = path.resolve().parent
    tables = ("buffers", "bufferViews", "images", "textures", "materials", "meshes", "nodes")
    report = {"file":path.name, "counts":{k:len(obj.get(k, [])) for k in tables},
              "required_extensions":obj.get("extensionsRequired", []), "images_by_storage":{},
              "negative_determinant_nodes":[], "zero_scale_nodes":[], "issues":[]}
    issues = report["issues"]
    meta = obj["asset"].get("extras", {})
    if isinstance(meta, dict):
        report["metadata_hints"] = {k:v[:400] for k,v in meta.items()
                                    if k.lower() in ("author", "license", "source", "title") and isinstance(v, str)}
    declared = []
    for i, buffer in enumerate(obj.get("buffers", [])):
        b = integer(buffer["byteLength"], "buffer byteLength", 1)
        declared.append(b)
        try:
            if "uri" in buffer:
                require(external(buffer["uri"],root)[0] >= b, "short external buffer")
            else:
                require(i == 0 and binary is not None and b <= binary <= b+3, "missing or mismatched BIN")
        except (ValueError, OSError, RuntimeError) as exc:
            issues.append(f"buffer[{i}] {exc}")
    views = obj.get("bufferViews", [])
    for i, entry in enumerate(views):
        index = integer(entry["buffer"], "buffer index")
        stop = integer(entry.get("byteOffset",0),"view offset")+integer(entry["byteLength"],"view length",1)
        if index >= len(declared) or stop > declared[index]:
            issues.append(f"bufferView[{i}] outside buffer")
    images = obj.get("images", [])
    for i, img in enumerate(images):
        try:
            require(("uri" in img) != ("bufferView" in img), "expected one URI or bufferView")
            if "uri" in img:
                _, key = external(img["uri"],root)
            else:
                require(integer(img["bufferView"], "image view") < len(views) and img.get("mimeType"), "bad image view or missing MIME")
                key = "view"
        except (ValueError, OSError, RuntimeError) as exc:
            key = "unresolved"
            issues.append(f"image[{i}] {exc}")
        kinds = report["images_by_storage"]
        kinds[key] = kinds.get(key, 0) + 1
    textures = obj.get("textures", [])
    for i,t in enumerate(textures):
        sources = [x["source"] for x in [t,*t.get("extensions",{}).values()] if isinstance(x,dict) and "source" in x]
        if not sources or any(integer(k,"texture source") >= len(images) for k in sources):
            issues.append(f"texture[{i}] missing image reference")
    materials = obj.get("materials", [])
    for i,material in enumerate(materials):
        pbr = material.get("pbrMetallicRoughness", {})
        for slot in ("baseColorTexture", "metallicRoughnessTexture", "normalTexture",
                     "emissiveTexture", "occlusionTexture"):
            group = pbr if slot in ("baseColorTexture", "metallicRoughnessTexture") else material
            if slot in group and integer(group[slot]["index"], slot) >= len(textures):
                issues.append(f"material[{i}].{slot} missing texture reference")
    for i,node in enumerate(obj.get("nodes", [])):
        d = determinant(node)
        require(math.isfinite(d), "nonfinite transform")
        if d < 0:
            report["negative_determinant_nodes"].append(i)
        elif d == 0:
            report["zero_scale_nodes"].append(i)
    prim = [p for mesh in obj.get("meshes",[]) for p in mesh["primitives"]]
    report["primitives"] = len(prim)
    report["primitives_without_uv0"] = sum("TEXCOORD_0" not in p["attributes"] for p in prim)
    if not prim:
        issues.append("no mesh primitives for a circuit or car")
    for i,p in enumerate(prim):
        if "material" in p and integer(p["material"], "material index") >= len(materials):
            issues.append(f"primitive[{i}] missing material")
        accessor = p["attributes"].get("POSITION")
        if accessor is None or integer(accessor, "position accessor") >= len(obj.get("accessors", [])):
            issues.append(f"primitive[{i}] missing position accessor")
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("path", type=Path)
    args = p.parse_args()
    try:
        result = inspect(args.path)
    except (OSError, ValueError, AttributeError, KeyError, TypeError, IndexError, OverflowError, RecursionError, struct.error) as exc:
        p.error(str(exc))
    print(json.dumps(result, indent=2, allow_nan=False))
    return int(bool(result["issues"]))


if __name__ == "__main__":
    sys.exit(main())
