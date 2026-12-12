"""Read and write world GeoJSON files in the canonical form of specs/world/format.md.

One feature per line, features sorted by id, keys in a fixed order, numbers in plain decimal.
The writer does not round: an editor rounds coordinates to 5 decimals, and the validator checks it.
"""
import json
from decimal import Decimal

HEADER = '{"type":"FeatureCollection","features":['
FOOTER = "]}"


def number(x):
    """A number in plain decimal: no exponent, no trailing zeros, no -0, whole numbers without a point."""
    if isinstance(x, bool):
        raise TypeError("booleans are not numbers here")
    if isinstance(x, int):
        return str(x)
    s = format(Decimal(repr(x)), "f")
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def _enc(v):
    if isinstance(v, dict):
        return "{" + ",".join(json.dumps(k, ensure_ascii=False) + ":" + _enc(v[k]) for k in sorted(v)) + "}"
    if isinstance(v, list):
        return "[" + ",".join(_enc(x) for x in v) + "]"
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return number(v)
    return json.dumps(v, ensure_ascii=False)


def feature_line(f):
    """One feature as one line. Key order is fixed: type, id, properties, geometry."""
    return ('{"type":"Feature","id":' + json.dumps(f["id"], ensure_ascii=False) +
            ',"properties":' + _enc(f.get("properties")) + ',"geometry":' + _enc(f.get("geometry")) + "}")


def dumps(features):
    """The canonical text of a feature collection."""
    lines = [feature_line(f) for f in sorted(features, key=lambda f: str(f["id"]).encode())]
    return HEADER + "\n" + ",\n".join(lines) + "\n" + FOOTER + "\n"


def write(path, features):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(dumps(features))


def read(path):
    """The features of a world file, and its text. Raises ValueError if it is not a feature collection."""
    with open(path, "rb") as fh:
        data = fh.read()
    text = data.decode("utf-8")
    doc = json.loads(text)
    if not isinstance(doc, dict) or doc.get("type") != "FeatureCollection" or not isinstance(doc.get("features"), list):
        raise ValueError("not a GeoJSON FeatureCollection")
    return doc["features"], text
