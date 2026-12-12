"""Keyed random draws: the test vectors and the key rules of specs/behaviors/determinism.md."""
import datetime
import hashlib
import math

import pytest

from null_island import keyed_random as kr

TRIP = "route/bus-7/weekday/0/073000"

# (seed, factor, fields, SHA-256 of the key, u0, u1, normal(0, 1), exponential(mean 1)), as in the spec.
VECTORS = [
    (0, "dwell-scatter", (TRIP, "20270301", 3),
     "1060e765a184472275d91ce74e4e2099813c08624c97e3600f07e197ad83319e",
     0.06397863608573662, 0.46034413001171304, -0.3524101711365178, 0.06611697807029855),
    (0, "dwell-scatter", (TRIP, "20270301", 4),
     "d2eff3410e3d12e4406b8223ab1038c42f7d3b659180eba048b48faecde54c0d",
     0.8239738496615596, 0.25164044733816204, -0.0192116523410946, 1.7371227135127072),
    (1, "dwell-scatter", (TRIP, "20270301", 3),
     "0de51b92635c7d747189800bd33175e85d6b478cbfaef27ab5cceac366257b5f",
     0.0542771561043639, 0.44350433624930985, -0.313254931134855, 0.05580572971086915),
    (0, "signal-delays", (TRIP, "20270301", 3),
     "43772f7c68decb6e094e1131d627cce2e780e81727ceffda5fd679cba307080c",
     0.2635373762831207, 0.03634746042931092, 0.7618631923352447, 0.30589679288467714),
    (4294967295, "breakdowns", ("line/subway-v/weekday/3", "20270301", 1803972600),
     "595dca66137c10a187cc53332a2c9c70cbe8d909dc57f90859291f3d4c7ef4a9",
     0.34908738128750394, 0.5304615020669864, -0.9097712830109965, 0.42937987203080275),
    (0, "dwell-scatter", (),
     "234c899146a661e8dd0272d7a3937e81f0faee9580b0bbc2dde2267e6a39bde8",
     0.13788661762978327, 0.8633186127149893, 0.3559033779930769, 0.14836848289611435),
]

FIRST_KEY = ("73000000136e756c6c2d69736c616e642f647261772f7631" "690000000000000000"
             "730000000d6477656c6c2d73636174746572"
             "730000001c726f7574652f6275732d372f7765656b6461792f302f303733303030"
             "73000000083230323730333031" "690000000000000003")


def test_the_first_key_is_byte_for_byte():
    k = kr.key(0, "dwell-scatter", TRIP, "20270301", 3)
    assert k.hex() == FIRST_KEY and len(k) == 106


@pytest.mark.parametrize("seed,factor,fields,digest,u0,u1,z,x", VECTORS)
def test_vectors(seed, factor, fields, digest, u0, u1, z, x):
    assert kr.digest(seed, factor, *fields).hex() == digest
    assert hashlib.sha256(kr.key(seed, factor, *fields)).hexdigest() == digest
    us = kr.uniforms(seed, factor, *fields)
    assert us[:2] == (u0, u1)
    assert kr.uniform(seed, factor, *fields) == u0
    assert kr.normal(seed, factor, *fields) == z
    assert kr.exponential(seed, factor, *fields) == x
    assert kr.normal(seed, factor, *fields, mean=30, sd=2) == 30 + 2 * z
    assert kr.exponential(seed, factor, *fields, mean=60) == -60 * math.log(1 - u0)
    assert kr.bernoulli(seed, factor, *fields, p=u0) is False
    assert kr.bernoulli(seed, factor, *fields, p=math.nextafter(u0, 1)) is True


def test_uniforms_are_the_top_53_bits_of_each_word():
    d = kr.digest(0, "dwell-scatter", TRIP, "20270301", 3)
    for k, u in enumerate(kr.uniforms(0, "dwell-scatter", TRIP, "20270301", 3)):
        word = int.from_bytes(d[8 * k:8 * k + 8], "big")
        assert u == (word >> 11) * 2.0**-53 and 0 <= u < 1
        assert (u * 2**53).is_integer()


def test_fields_never_run_together():
    # Different field sequences with the same characters encode differently.
    keys = {
        kr.key(0, "f", "ab", "c"), kr.key(0, "f", "a", "bc"), kr.key(0, "f", "abc"),
        kr.key(0, "f", "abc", ""), kr.key(0, "f", 1), kr.key(0, "f", "1"), kr.key(0, "f", 1, 2),
        kr.key(0, "f", 258), kr.key(0, "f"), kr.key(0, "f", ""), kr.key(1, "f"), kr.key(0, "f-g"),
    }
    assert len(keys) == 12


def test_field_encoding():
    assert kr.key(0, "f", -1).endswith(b"i" + b"\xff" * 8)
    assert kr.key(0, "f", "é").endswith(b"s\x00\x00\x00\x02\xc3\xa9")
    assert kr.key(0, "f", datetime.date(2027, 3, 1)) == kr.key(0, "f", "20270301")
    assert kr.key(0, "f", 2**63 - 1) and kr.key(0, "f", -(2**63))


def test_bad_keys_are_refused():
    for seed in (-1, 2**32, 1.0, True, "0"):
        with pytest.raises(ValueError):
            kr.key(seed, "f")
    for factor in ("", "Dwell", "dwell_scatter", "-a", "a-", "a--b", "1a", "a" * 33, 3):
        with pytest.raises(ValueError):
            kr.key(0, factor)
    for field in (1.5, True, None, b"x", datetime.datetime(2027, 3, 1)):
        with pytest.raises(TypeError):
            kr.key(0, "f", field)
    for field in (2**63, -(2**63) - 1):
        with pytest.raises(ValueError):
            kr.key(0, "f", field)


def test_a_draw_depends_only_on_its_key():
    # No stream: drawing other keys first, in any order, changes nothing.
    first = kr.uniforms(5, "dwell-scatter", TRIP, "20270301", 9)
    for i in range(50):
        kr.uniforms(5, "signal-delays", TRIP, "20270301", i)
    assert kr.uniforms(5, "dwell-scatter", TRIP, "20270301", 9) == first


def test_uniforms_look_uniform():
    us = [kr.uniform(0, "dwell-scatter", "t", i) for i in range(20000)]
    assert abs(sum(us) / len(us) - 0.5) < 0.01
    counts = [0] * 10
    for u in us:
        counts[int(u * 10)] += 1
    assert all(1800 < c < 2200 for c in counts)
    zs = [kr.normal(0, "dwell-scatter", "t", i) for i in range(20000)]
    mean = sum(zs) / len(zs)
    assert abs(mean) < 0.03 and abs(sum((z - mean) ** 2 for z in zs) / len(zs) - 1) < 0.05
    xs = [kr.exponential(0, "dwell-scatter", "t", i, mean=3) for i in range(20000)]
    assert abs(sum(xs) / len(xs) - 3) < 0.1 and min(xs) >= 0
