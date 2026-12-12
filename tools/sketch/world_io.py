"""Read and write world files in the line form of specs/world/format.md.

A world file is a GeoJSON FeatureCollection with one feature per line, features sorted by id,
object keys sorted, coordinates rounded to 5 decimals and written without exponents.
"""
import json

HEADER = '{"type":"FeatureCollection","features":['
FOOTER = "]}"


def _num(x):
    if isinstance(x, bool):
        raise TypeError("booleans are not numbers here")
    if isinstance(x, int):
        return str(x)
    s = f"{round(x, 5):.5f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def _enc(v):
    if isinstance(v, dict):
        return "{" + ",".join(json.dumps(k) + ":" + _enc(v[k]) for k in sorted(v)) + "}"
    if isinstance(v, list):
        return "[" + ",".join(_enc(x) for x in v) + "]"
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return _num(v)
    return json.dumps(v, ensure_ascii=False)


def feature_line(f):
    """One feature as one line. Key order is fixed: type, id, properties, geometry."""
    return ('{"type":"Feature","id":' + json.dumps(f["id"]) + ',"properties":' + _enc(f["properties"]) +
            ',"geometry":' + _enc(f["geometry"]) + "}")


def dumps(features):
    lines = [feature_line(f) for f in sorted(features, key=lambda f: f["id"].encode())]
    return HEADER + "\n" + ",\n".join(lines) + "\n" + FOOTER + "\n"


def write(path, features):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(dumps(features))


def read(path):
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    return json.loads(text)["features"], text
