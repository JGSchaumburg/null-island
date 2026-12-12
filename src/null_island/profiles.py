"""Profiles: which disruption factors are on, with their settings (specs/behaviors/determinism.md#profiles).

    from null_island import profiles
    p = profiles.parse("baseline")              # a named profile
    p.canonical, p.factors, p.pinned_seed        # "baseline", (), 0

A profile string is a named profile or a list of factors with settings, such as
`signal-delays,dwell-scatter:scale=1.5`. parse() checks it against the grammar and the registry, and
returns the profile with its one canonical form. FACTORS holds the factors this build knows, each with
the module that computes it; tests may register factors of their own.
"""
import datetime
import re
from dataclasses import dataclass, field
from decimal import Decimal

from . import dwell_scatter

NAME = re.compile(r"[a-z][a-z0-9]*(-[a-z0-9]+)*")
VALUE = re.compile(r"[a-z0-9.-]{1,32}")
CHARS = re.compile(r"[a-z0-9,:=.-]*")
INTEGER = re.compile(r"-?[0-9]+")
DECIMAL = re.compile(r"-?[0-9]+(\.[0-9]+)?")
NAME_MAX = 32
PROFILE_MAX = 256
SEED_MAX = 2**32 - 1
SEED = "seed"            # the setting every factor accepts: its own seed (#factor-seed-override)


class BadProfile(ValueError):
    """The string breaks the grammar or its rules."""


class UnknownName(ValueError):
    """A name that is neither a named profile nor a known factor."""

    def __init__(self, name):
        super().__init__(name)
        self.name = name


@dataclass(frozen=True)
class Setting:
    """One setting a factor declares: integer, decimal or word, with a default, written canonically."""
    name: str
    kind: str                     # "integer", "decimal" or "word"
    default: str
    low: Decimal | None = None
    high: Decimal | None = None
    words: tuple = ()

    def canonical(self, factor, text):
        def bad():
            if self.kind == "word":
                return BadProfile(f"{factor}:{self.name} must be one of {', '.join(self.words)}")
            return BadProfile(f"{factor}:{self.name} must be {'an integer' if self.kind == 'integer' else 'a decimal'}"
                              f" from {self.low} to {self.high}")
        if self.kind == "word":
            if text not in self.words:
                raise bad()
            return text
        if not (INTEGER if self.kind == "integer" else DECIMAL).fullmatch(text):
            raise bad()
        d = Decimal(text)
        if (self.low is not None and d < self.low) or (self.high is not None and d > self.high):
            raise bad()
        return canonical_number(d)


@dataclass(frozen=True)
class Factor:
    name: str
    settings: tuple = ()          # Setting
    # What computes it: an object with extra(trip times, service date, seed, settings), the seconds it adds
    # to each stop's dwell, and cap(trip times, settings), the most it adds at any one stop. None for a
    # factor that only exists to test the grammar.
    impl: object = field(default=None, compare=False, repr=False)


@dataclass(frozen=True)
class Entry:
    """One dated entry of a factor in a profile (specs/behaviors/determinism.md#dated-entries).

    The factor applies, with these settings, to every trip whose service date is in [start, end). A
    missing start is the beginning of time and a missing end is open-ended. Dates are YYYY-MM-DD."""
    factor: str
    settings: tuple = ()          # ((setting, canonical value), ...), sorted by setting name
    start: str = None
    end: str = None

    def applies(self, ymd):
        """Whether the entry applies on a service date written YYYY-MM-DD."""
        return (self.start is None or self.start <= ymd) and (self.end is None or ymd < self.end)


@dataclass(frozen=True)
class Profile:
    canonical: str
    factors: tuple                # (factor name, ((setting, canonical value), ...)), sorted by name
    pinned_seed: int = 0
    entries: tuple = None         # Entry; a custom profile's are its factors, on for all time

    def __post_init__(self):
        if self.entries is None:
            object.__setattr__(self, "entries", tuple(Entry(name, settings) for name, settings in self.factors))

    def factor_seed(self, factor, seed):
        """The seed in a factor's keys: its own `seed` setting if given, else the request's seed."""
        for name, settings in self.factors:
            if name == factor:
                return int(dict(settings).get(SEED, seed))
        raise KeyError(factor)


DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def check_entries(name, entries, factors=None):
    """Raise BadProfile unless a named profile's dated entries are well formed: known factors, declared
    settings at canonical values other than defaults, real dates, start before end, and no two entries
    of one factor overlapping. Entries of one factor are listed in order of start."""
    factors = FACTORS if factors is None else factors
    by_factor = {}
    for e in entries:
        factor = factors.get(e.factor)
        if factor is None:
            raise BadProfile(f"{name}: no factor named {e.factor}")
        declared = {x.name: x for x in factor.settings}
        for key, value in e.settings:
            if key == SEED or key not in declared or declared[key].canonical(e.factor, value) != value \
                    or value == declared[key].default:
                raise BadProfile(f"{name}: {e.factor}:{key}={value} is not a canonical, declared setting")
        if list(e.settings) != sorted(e.settings):
            raise BadProfile(f"{name}: {e.factor}: settings out of order")
        for d in (e.start, e.end):
            if d is not None:
                if not DATE.fullmatch(d):
                    raise BadProfile(f"{name}: {e.factor}: {d} is not YYYY-MM-DD")
                datetime.date.fromisoformat(d)
        if e.start is not None and e.end is not None and not e.start < e.end:
            raise BadProfile(f"{name}: {e.factor}: start {e.start} is not before end {e.end}")
        by_factor.setdefault(e.factor, []).append(e)
    for factor, es in by_factor.items():
        for a, b in zip(es, es[1:]):
            if a.end is None or b.start is None or b.start < a.end:
                raise BadProfile(f"{name}: two entries of {factor} overlap, or are out of order")
    return entries


def named(name, entries, pinned_seed=0, factors=None):
    """A named profile from its committed, dated entries."""
    check_entries(name, entries, factors)
    flat = tuple(sorted(((e.factor, e.settings) for e in entries), key=lambda fs: fs[0].encode()))
    return Profile(name, flat, pinned_seed, tuple(entries))


def canonical_number(d):
    """Decimal without leading or trailing zeros, and without a point when nothing follows it."""
    if d == 0:
        return "0"
    return format(d.normalize(), "f")


DWELL_SCATTER = Factor(dwell_scatter.NAME, (
    Setting("scale", "decimal", dwell_scatter.SCALE_DEFAULT, Decimal(dwell_scatter.SCALE_MIN),
            Decimal(dwell_scatter.SCALE_MAX)),), dwell_scatter)

FACTORS = {f.name: f for f in (DWELL_SCATTER,)}   # name -> Factor
# The named profiles, as committed dated entries. A change to a named profile is a new entry whose start
# is no earlier than the day it merges, never an edit of an entry that has started: past moments keep
# their bytes (specs/behaviors/determinism.md#dated-entries). tests/test_frozen_history.py holds them to it.
BASELINE = named("baseline", ())
REALISTIC = named("realistic", (
    Entry(dwell_scatter.NAME, (), start="2026-12-13"),
))
NAMED = {"baseline": BASELINE, "realistic": REALISTIC}
DEFAULT = "realistic"            # the profile a request gets when it names none


def definitions():
    """The named profiles' committed definitions, as /version reports them."""
    return {name: {"pinned_seed": p.pinned_seed,
                   "entries": [{"factor": e.factor, "settings": dict(e.settings), "start": e.start, "end": e.end}
                               for e in p.entries]}
            for name, p in sorted(NAMED.items())}


def default():
    return NAMED[DEFAULT]


def parse(text, factors=None):
    """The profile a string names, in canonical form. Raises BadProfile or UnknownName."""
    factors = FACTORS if factors is None else factors
    if text == "":
        raise BadProfile("the profile is empty")
    if len(text) > PROFILE_MAX:
        raise BadProfile(f"the profile is longer than {PROFILE_MAX} characters")
    if not CHARS.fullmatch(text):
        raise BadProfile("a profile has only a to z, 0 to 9 and the characters , : = . -")
    items = [item.split(":") for item in text.split(",")]
    # The grammar first, for the whole string, so a syntax error is reported before an unknown name.
    for name, *settings in items:
        if name == "":
            raise BadProfile("the profile has an empty item or a setting with no factor")
        if len(name) > NAME_MAX or not NAME.fullmatch(name):
            raise BadProfile(f"{name!r} is not a name: a to z first, then a to z, 0 to 9 and single hyphens,"
                             f" at most {NAME_MAX} characters")
        for setting in settings:
            key, eq, value = setting.partition("=")
            if not eq or "=" in value or not VALUE.fullmatch(value):
                raise BadProfile(f"{name}: a setting is name=value, a value 1 to 32 of a to z, 0 to 9, . and -")
            if len(key) > NAME_MAX or not NAME.fullmatch(key):
                raise BadProfile(f"{name}: {key!r} is not a setting name")
    out = {}
    for name, *settings in items:
        if name in NAMED:
            if len(items) > 1 or settings:
                raise BadProfile(f"the named profile {name} stands alone, with no settings or factors")
            return NAMED[name]
        factor = factors.get(name)
        if factor is None:
            raise UnknownName(name)
        if name in out:
            raise BadProfile(f"the factor {name} is given more than once")
        declared = {s.name: s for s in factor.settings}
        values = {}
        for setting in settings:
            key, _, value = setting.partition("=")
            if key in values:
                raise BadProfile(f"{name}:{key} is given more than once")
            if key == SEED:
                if not INTEGER.fullmatch(value) or not 0 <= int(value) <= SEED_MAX:
                    raise BadProfile(f"{name}:seed must be an integer from 0 to {SEED_MAX}")
                values[key] = str(int(value))
            elif key in declared:
                v = declared[key].canonical(name, value)
                values[key] = v
            else:
                raise BadProfile(f"the factor {name} has no setting {key}")
        kept = tuple(sorted((k, v) for k, v in values.items() if k == SEED or v != declared[k].default))
        out[name] = kept
    ordered = tuple(sorted(out.items(), key=lambda kv: kv[0].encode()))
    canonical = ",".join(name + "".join(f":{k}={v}" for k, v in s) for name, s in ordered)
    return Profile(canonical, ordered, 0)
