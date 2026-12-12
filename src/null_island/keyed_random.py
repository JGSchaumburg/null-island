"""Keyed random draws: the reference for specs/behaviors/determinism.md#randomness-is-keyed-never-sequential.

There is no random stream. Every draw is computed from a key: the request's seed, the factor's name, and
the identity and moment the draw applies to. The key is encoded as typed, length-prefixed fields, hashed
with SHA-256, and the digest gives up to four uniform numbers in [0, 1). The same key gives the same
numbers in any order, in any process, in any language that follows the spec.

    from null_island import keyed_random as kr
    u = kr.uniform(0, "dwell-scatter", "bus-7-wkd-0042", "20270301", 3)
    z = kr.normal(0, "dwell-scatter", "bus-7-wkd-0042", "20270301", 3)

Ids and names are strings, sequence numbers and times are integers, a service date is the string
YYYYMMDD (a datetime.date is written that way for you).
"""
import datetime
import hashlib
import math
import re

DOMAIN = "null-island/draw/v1"   # the first field of every key; a new encoding gets a new domain
SEED_MAX = 2**32 - 1
INT_MIN, INT_MAX = -(2**63), 2**63 - 1
NAME = re.compile(r"[a-z][a-z0-9]*(-[a-z0-9]+)*")
NAME_MAX = 32
TWO_PI = 6.283185307179586       # the double nearest 2 pi
UNIFORMS = 4                     # 64-bit words in a SHA-256 digest


def _field(value):
    if isinstance(value, bool):
        raise TypeError("a key field is a string or an integer, not a bool")
    if isinstance(value, int):
        if not INT_MIN <= value <= INT_MAX:
            raise ValueError(f"integer key field {value} is outside signed 64 bits")
        return b"i" + value.to_bytes(8, "big", signed=True)
    if isinstance(value, datetime.datetime):
        raise TypeError("write a moment as whole Unix seconds, an integer")
    if isinstance(value, datetime.date):
        value = value.strftime("%Y%m%d")
    if isinstance(value, str):
        b = value.encode("utf-8")
        if len(b) > 2**32 - 1:
            raise ValueError("string key field too long")
        return b"s" + len(b).to_bytes(4, "big") + b
    raise TypeError(f"a key field is a string or an integer, not {type(value).__name__}")


def key(seed, factor, *parts):
    """The bytes that are hashed: DOMAIN, the seed, the factor's name, then the parts, each a typed field."""
    if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed <= SEED_MAX:
        raise ValueError(f"seed must be an integer from 0 to {SEED_MAX}")
    if not isinstance(factor, str) or len(factor) > NAME_MAX or not NAME.fullmatch(factor):
        raise ValueError(f"not a factor name: {factor!r}")
    return b"".join(_field(f) for f in (DOMAIN, seed, factor, *parts))


def digest(seed, factor, *parts):
    """SHA-256 of the key."""
    return hashlib.sha256(key(seed, factor, *parts)).digest()


def uniforms(seed, factor, *parts):
    """Four independent uniform numbers in [0, 1) for one key.

    Word k is digest bytes 8k to 8k+7 read as an unsigned big-endian integer; its top 53 bits, divided
    by 2**53, are uniform k. Every value is a multiple of 2**-53, so it is exact in an IEEE 754 double.
    """
    return _uniforms(digest(seed, factor, *parts))


def _uniforms(d):
    return tuple((int.from_bytes(d[8 * k:8 * k + 8], "big") >> 11) / 2**53 for k in range(UNIFORMS))


class Prefix:
    """Many keys that share their leading fields, hashed once up to the shared part.

    Prefix(seed, factor, *parts).uniforms(*more) == uniforms(seed, factor, *parts, *more). It only saves
    hashing the shared bytes again; the numbers are the same.
    """

    def __init__(self, seed, factor, *parts):
        self._hash = hashlib.sha256(key(seed, factor, *parts))

    def uniforms(self, *more):
        h = self._hash.copy()
        h.update(b"".join(_field(f) for f in more))
        return _uniforms(h.digest())


def uniform(seed, factor, *parts):
    """Uniform 0 of the key: a number in [0, 1)."""
    return uniforms(seed, factor, *parts)[0]


def normal(seed, factor, *parts, mean=0.0, sd=1.0):
    """A normal draw by the Box-Muller cosine branch on uniforms 0 and 1:
    mean + sd * sqrt(-2 ln(1 - u0)) * cos(TWO_PI * u1)."""
    u0, u1, _, _ = uniforms(seed, factor, *parts)
    return mean + sd * (math.sqrt(-2.0 * math.log(1.0 - u0)) * math.cos(TWO_PI * u1))


def exponential(seed, factor, *parts, mean=1.0):
    """An exponential draw by inversion on uniform 0: -mean * ln(1 - u0)."""
    return -mean * math.log(1.0 - uniform(seed, factor, *parts))


def bernoulli(seed, factor, *parts, p):
    """True with probability p: uniform 0 < p."""
    return uniform(seed, factor, *parts) < p
