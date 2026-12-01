"""Pure semantic checks of what the detached R3 recorder writes (payload/1).

Bounded child of the recorder line. The codec checks an event's syntax: its
envelope, allowed top-level fields and JSON domain. This module checks meaning:
the required fields of each recorder phase, their types and formats, and whether
the fields of one event and of one run agree with each other and with references
the caller supplies (a panel, a series array, source text, the key rule). Every
finding is a named ``PayloadProblem``; a problem in a payload never raises.
``PayloadCheckError`` is raised only for an unusable argument of the check
itself (prior events, outage records, evidence or the holdout boundary).

It classifies no trial, counts no N_raw or N_eff, verifies no chain, reads no
ledger, file, clock, environment or configuration, and changes no verdict. MD5
and SHA-256 equality is consistency with the supplied reference, not
authentication of it. The holdout boundary is not a constant of this module:
the caller supplies it, or the holdout flag is checked for type only.

The recorder calls ``check_event`` only when its adapter injects it
(``DetachedRecorder(payload_check=...)``); the default records exactly as before.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import math
import re

import numpy as np

from . import run_registry_codec as codec
from .run_registry_data_hash import DataHashError, data_md5
from .run_registry_fold import FINISHED_STATUSES, STAGES
from .run_registry_keys import KeyBuildError, lab_config_ids
from .run_registry_series_hash import SeriesHashError, series_sha256
from .run_registry_source_hash import (
    SourceHashError, source_bytes_hashes, source_text_hashes,
)


PROBLEM_CODES = frozenset((
    "ENVELOPE_INVALID", "EVENT_UNSUPPORTED", "ORDER_INVALID", "RUN_ID_MISMATCH",
    "TIME_ORDER", "FIELD_MISSING", "FIELD_UNEXPECTED", "FIELD_INVALID",
    "NONFINITE_VALUE", "KEYS_INCONSISTENT", "KEYS_REBUILD_MISMATCH",
    "SPAN_INCONSISTENT", "SYMBOLS_INCONSISTENT", "FLAG_INCONSISTENT",
    "COST_INCONSISTENT", "COUNTS_INCONSISTENT", "STAGE_INCONSISTENT",
    "DATA_MISMATCH", "SERIES_INCONSISTENT", "SERIES_MISMATCH",
    "SOURCE_HASH_MISMATCH", "LEDGER_LINK_INCONSISTENT", "EXISTING_INCONSISTENT",
    "FINISHED_INCONSISTENT", "OUTAGE_OUTSIDE_RUN", "OUTAGE_INCONSISTENT",
))
# Literal copies of the recorder's phase contract (tests pin the equality).
SOURCE_PATHS = (
    "core/quant/strategies.py", "core/quant/validate.py",
    "core/quant/history.py", "core/quant/gate_ledger.py",
    "core/research/strategy_workflow.py", "core/quant/optimize.py",
    "core/quant/risk.py",
)
STARTED_FIELDS = frozenset((
    "family", "family_id", "symbols_typed", "source_requested",
    "cost_bps_requested", "days", "bootstrap_B", "seed", "intent",
    "declaration_id", "planned", "fn_qualname", "fn_source_sha256",
    "fn_source_sha256_raw", "repo_anchor", "files", "gate_version",
    "canonical_panel", "env", "grid", "grid_sha256",
))
PNL_FIELDS = frozenset(("symbols_resolved", "per_symbol", "span", "sessions",
                        "data_md5", "synthetic", "holdout_touched", "cost",
                        "registered", "keys_changed_by_symbol_resolution"))
CLOSING_FIELDS = frozenset(("ledger_file", "ledger_stage", "bytes_before",
    "bytes_after", "rows_before", "rows_after", "hash_before", "hash_after",
    "market", "rows", "interleaved", "skipped", "stats", "sr_sd_daily",
    "oos_moments", "per_config", "chosen_last", "wf_note", "results_sha256",
    "series_ref", "series_error", "existing"))
FINISHED_FIELDS = frozenset(("status", "stage_reached", "error", "displayed",
                             "duration_s", "class_summary", "recorder_errors"))
COST_BASES = frozenset(("table", "typed_at_or_above_table",
                        "sensitivity_below_table", "no_cost_row"))
INTENTS = frozenset(("exploratory", "confirmatory"))

_ENV = ("machine", "numpy", "pandas", "python", "scipy", "system")
_EXISTING = ("decision", "reason", "revise_target", "n_trials", "withheld", "displayed_as")
_LEDGER_INTS = ("bytes_before", "bytes_after", "rows_before", "rows_after")
_SKIPPED = (None, "synthetic", "not reached")
_RUN_EVENTS = frozenset(("STARTED", "PROGRESS", "FINGERPRINT", "SHADOW", "FINISHED"))
_CHAIN = frozenset(("row_md5", "prev_row_md5"))
_ENVELOPE = frozenset(("schema", "event", "run_id", "recorded_utc", "writer",
                       "person", "parent_run_id", "nonfinite"))
_RANK = {stage: rank for rank, stage in enumerate(STAGES)}
_PNL = _RANK["PNL_COMPUTED"]
_SCORED = _RANK["SCORED"]
_HEX32 = re.compile(r"[0-9a-f]{32}")
_HEX64 = re.compile(r"[0-9a-f]{64}")
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_ANCHOR = re.compile(r"git:[0-9a-f]{40}")
_EPOCH = date(1970, 1, 1)
_FAMILY_START = len("LAB-YYYYMMDDTHHMMSSZ-")
_FAMILY_END = -len("-0123abcd")
# duration_s and both stamps come from one injected clock at microsecond precision.
_DURATION_TOLERANCE = 1e-6
_ABSENT = object()


class PayloadCheckError(ValueError):
    """An argument of the check itself (not a recorded payload) is unusable."""


@dataclass(frozen=True)
class PayloadProblem:
    """One named finding. ``pointer`` is an RFC 6901 pointer into the event or
    outage record ("" for the whole item). ``event_index`` and ``outage_index``
    name the item in ``check_run``'s inputs; ``check_event`` leaves them None."""
    code: str
    pointer: str
    message: str
    event_index: int | None = None
    outage_index: int | None = None


@dataclass(frozen=True, eq=False)
class Evidence:
    """Optional caller-supplied references. Each is checked only when given.

    ``panel``: ``(dates, symbols, closes)`` in the domain of ``data_md5``.
    ``series``: the stored T x (G+1) float64 matrix (column 0: day numbers).
    ``fn_source``: the strategy function's source text.
    ``files``: Q12 path -> raw bytes, any subset of ``SOURCE_PATHS``.
    ``key_rule``: ``(rule, is_pairs)`` for ``run_registry_keys.lab_config_ids``.
    """
    panel: tuple | None = None
    series: np.ndarray | None = None
    fn_source: str | None = None
    files: Mapping | None = None
    key_rule: tuple | None = None


# ----------------------------------------------------------------- helpers --

def _part(name: str) -> str:
    return name.replace("~", "~0").replace("/", "~1")


def _iso(value) -> date | None:
    if type(value) is not str or _DATE.fullmatch(value) is None:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def _instant(text: str) -> datetime:
    # The codec has already checked the exact format and the calendar date.
    return datetime(int(text[0:4]), int(text[5:7]), int(text[8:10]), int(text[11:13]),
                    int(text[14:16]), int(text[17:19]), int(text[20:26]), tzinfo=timezone.utc)


def _nonempty(v):
    return type(v) is str and v != ""


def _is_str(v):
    return type(v) is str


def _int(v):
    return type(v) is int


def _count(v):
    return type(v) is int and v >= 0


def _positive(v):
    return type(v) is int and v >= 1


def _num(v):
    return type(v) in (int, float) and math.isfinite(v)


def _opt_num(v):
    return v is None or _num(v)


def _bool(v):
    return type(v) is bool


def _obj(v):
    return type(v) is dict


def _hex32(v):
    return type(v) is str and _HEX32.fullmatch(v) is not None


def _hex64(v):
    return type(v) is str and _HEX64.fullmatch(v) is not None


def _key(v):
    return (type(v) is dict and set(v) == {"theta_index", "config_id"}
            and type(v["theta_index"]) is int and v["theta_index"] >= 0
            and _hex32(v["config_id"]))


def _keys(v):
    return type(v) is list and all(_key(k) for k in v)


def _objects(v):
    return type(v) is list and all(type(x) is dict for x in v)


def _error_obj(v):
    return (type(v) is dict and set(v) == {"type", "message"}
            and all(type(x) is str for x in v.values()))


class _Report:
    def __init__(self):
        self.items = []
        self.event_index = None
        self.outage_index = None

    def add(self, code, pointer, message):
        self.items.append(PayloadProblem(code, pointer, message,
                                         self.event_index, self.outage_index))


def _field(rep, obj, base, name, valid, what, *, required=True):
    """Return the value, or _ABSENT after reporting it missing or invalid."""
    pointer = f"{base}/{_part(name)}"
    if name not in obj:
        if required:
            rep.add("FIELD_MISSING", pointer, f"{name} is missing")
        return _ABSENT
    if not valid(obj[name]):
        rep.add("FIELD_INVALID", pointer, f"{name} must be {what}")
        return _ABSENT
    return obj[name]


def _opt(rep, obj, base, name, valid, what):
    """An optional field where null means not recorded: _ABSENT when missing or null."""
    if obj.get(name) is None:
        return _ABSENT
    return _field(rep, obj, base, name, valid, what)


def _ok(*values):
    return all(v is not _ABSENT for v in values)


def _normalise(event):
    """The recorded form of an event: codec-encoded and decoded, chain removed."""
    if type(event) is not dict:
        return None, "event is not a dict"
    body = {k: v for k, v in event.items() if k not in _CHAIN}
    try:
        record = codec.decode_event_line(codec.encode_event_line(body))
    except (codec.CodecError, TypeError, ValueError, RecursionError) as exc:
        return None, f"the codec refuses the event: {exc}"
    del record["row_md5"], record["prev_row_md5"]
    return record, None


# ---------------------------------------------------------------- context --

class _Refs:
    """Validated evidence and boundary, computed once per call."""

    def __init__(self, evidence, holdout_start):
        if evidence is None:
            evidence = Evidence()
        if type(evidence) is not Evidence:
            raise PayloadCheckError("evidence must be an Evidence instance or None")
        self.holdout = None
        if holdout_start is not None:
            self.holdout = _iso(holdout_start)
            if self.holdout is None:
                raise PayloadCheckError("holdout_start must be an ISO date YYYY-MM-DD or None")
        self.panel = None
        if evidence.panel is not None:
            panel = evidence.panel
            if type(panel) is not tuple or len(panel) != 3:
                raise PayloadCheckError("panel evidence must be (dates, symbols, closes)")
            try:
                digest = data_md5(*panel)
            except DataHashError as exc:
                raise PayloadCheckError(f"panel evidence is unusable: {exc}") from exc
            self.panel = (tuple(panel[0]), tuple(panel[1]), digest)
        self.series = None
        if evidence.series is not None:
            try:
                digest = series_sha256(evidence.series)
            except SeriesHashError as exc:
                raise PayloadCheckError(f"series evidence is unusable: {exc}") from exc
            array = evidence.series
            days = np.array(array[:, 0], dtype=np.float64) if array.shape[1] else None
            self.series = (digest, list(array.shape), days)
        self.source = None
        if evidence.fn_source is not None:
            try:
                self.source = source_text_hashes(evidence.fn_source)
            except SourceHashError as exc:
                raise PayloadCheckError(f"fn_source evidence is unusable: {exc}") from exc
        self.files = None
        if evidence.files is not None:
            if not isinstance(evidence.files, Mapping):
                raise PayloadCheckError("files evidence must map Q12 paths to bytes")
            files = {}
            for path, content in evidence.files.items():
                if path not in SOURCE_PATHS:
                    raise PayloadCheckError("files evidence names a path outside the Q12 list")
                try:
                    files[path] = source_bytes_hashes(content)
                except SourceHashError as exc:
                    raise PayloadCheckError(f"files evidence is unusable: {exc}") from exc
            self.files = files
        self.key_rule = None
        if evidence.key_rule is not None:
            rule = evidence.key_rule
            if (type(rule) is not tuple or len(rule) != 2 or not _nonempty(rule[0])
                    or type(rule[1]) is not bool):
                raise PayloadCheckError("key_rule evidence must be (rule ID, is_pairs)")
            self.key_rule = rule


class _Run:
    """What the earlier events of one run recorded, read defensively."""

    def __init__(self):
        self.count = 0
        self.run_id = None
        self.started = self.started_at = None
        self.pnl = self.closing = None
        self.finished = self.finished_at = None
        self.last_stage = None
        self.last_at = None

    def add(self, record):
        kind = record["event"]
        at = _instant(record["recorded_utc"])
        self.count += 1
        self.last_at = at if self.last_at is None else max(self.last_at, at)
        if kind == "STARTED" and self.started is None:
            self.started, self.started_at, self.run_id = record, at, record["run_id"]
        elif kind == "PROGRESS":
            stage = record.get("stage")
            if type(stage) is str and stage in _RANK:
                self.last_stage = stage
            if "displayed" in record and self.closing is None:
                self.closing = record
            elif "displayed" not in record and self.pnl is None:
                self.pnl = record
        elif kind == "FINISHED" and self.finished is None:
            self.finished, self.finished_at = record, at

    def get(self, which, name, valid):
        event = getattr(self, which)
        if event is None or name not in event or not valid(event[name]):
            return _ABSENT
        return event[name]

    def grid_len(self):
        grid = self.get("started", "grid", _objects)
        return _ABSENT if grid is _ABSENT else len(grid)

    def registered(self):
        keys = self.get("pnl", "registered", _keys)
        return _ABSENT if keys is _ABSENT else [(k["theta_index"], k["config_id"]) for k in keys]

    def requested(self):
        """Typed cost: a number, None (table rate), or _ABSENT when unusable."""
        if self.started is None or "/cost_bps_requested" in self.started.get("nonfinite", ()):
            return _ABSENT
        return self.get("started", "cost_bps_requested", _opt_num)


def _positions(rep, pointer, keys, grid_len):
    if [k["theta_index"] for k in keys] != list(range(grid_len)):
        rep.add("KEYS_INCONSISTENT", pointer,
                "must hold one key per grid position, theta_index 0..G-1 in grid order")


def _rebuild(rep, pointer, rule, symbols, grid, cost, keys):
    try:
        expected = lab_config_ids(rule[0], rule[1], symbols, grid, cost)
    except KeyBuildError:
        rep.add("KEYS_REBUILD_MISMATCH", pointer, "keys cannot be rebuilt from the recorded inputs")
        return
    if expected != keys:
        rep.add("KEYS_REBUILD_MISMATCH", pointer,
                "differs from run_registry_keys.lab_config_ids on the recorded inputs")


def _in_registered(rep, pointer, theta, config, registered):
    if registered is not _ABSENT and (theta, config) not in registered:
        rep.add("KEYS_INCONSISTENT", pointer, "names a key the run did not register")


# ---------------------------------------------------------------- STARTED --

def _check_started(ev, at, refs, rep):
    family_id = _field(rep, ev, "", "family_id", _nonempty, "a nonempty string")
    if _ok(family_id) and family_id != ev["run_id"][_FAMILY_START:_FAMILY_END]:
        rep.add("RUN_ID_MISMATCH", "/family_id", "differs from the family segment of run_id")
    stamp = (f"{at.year:04d}{at.month:02d}{at.day:02d}T"
             f"{at.hour:02d}{at.minute:02d}{at.second:02d}Z")
    if ev["run_id"][4:20] != stamp:
        rep.add("RUN_ID_MISMATCH", "/run_id", "time segment differs from STARTED recorded_utc")
    _field(rep, ev, "", "family", _nonempty, "a nonempty string")
    symbols = _field(rep, ev, "", "symbols_typed",
                     lambda v: type(v) is list and all(type(s) is str for s in v),
                     "a list of strings")
    _field(rep, ev, "", "source_requested", _nonempty, "a nonempty string")
    nonfinite = ev.get("nonfinite", ())
    requested = _field(rep, ev, "", "cost_bps_requested", _opt_num, "null or a finite number")
    if "/cost_bps_requested" in nonfinite:
        rep.add("NONFINITE_VALUE", "/cost_bps_requested",
                "a nonfinite typed cost would read as null, which means the table rate")
        requested = _ABSENT
    _field(rep, ev, "", "days", _positive, "an int >= 1")
    _field(rep, ev, "", "bootstrap_B", _positive, "an int >= 1")
    _field(rep, ev, "", "seed", _int, "an int")
    _field(rep, ev, "", "intent", lambda v: type(v) is str and v in INTENTS,
           "exploratory or confirmatory")
    _field(rep, ev, "", "declaration_id", lambda v: v is None or _nonempty(v),
           "null or a nonempty string")
    grid = _field(rep, ev, "", "grid", _objects, "a list of objects")
    _field(rep, ev, "", "grid_sha256", _hex64, "64 lowercase hex")
    planned = _field(rep, ev, "", "planned", lambda v: v is None or _keys(v),
                     "null or a list of {theta_index, config_id}")
    if _ok(planned, grid) and planned is not None:
        _positions(rep, "/planned", planned, len(grid))
    if _ok(planned, requested) and planned is None and requested is not None:
        rep.add("KEYS_INCONSISTENT", "/planned",
                "planned is null only when the cost cannot be resolved; a typed cost resolves it")
    if (refs.key_rule is not None and _ok(planned, grid, symbols, requested)
            and planned is not None and requested is not None):
        _rebuild(rep, "/planned", refs.key_rule, symbols, grid, requested, planned)
    _field(rep, ev, "", "fn_qualname", _nonempty, "a nonempty string")
    lf = _field(rep, ev, "", "fn_source_sha256", _hex64, "64 lowercase hex")
    raw = _field(rep, ev, "", "fn_source_sha256_raw", _hex64, "64 lowercase hex")
    if refs.source is not None:
        if _ok(lf) and lf != refs.source["lf"]:
            rep.add("SOURCE_HASH_MISMATCH", "/fn_source_sha256", "differs from the supplied source")
        if _ok(raw) and raw != refs.source["raw"]:
            rep.add("SOURCE_HASH_MISMATCH", "/fn_source_sha256_raw", "differs from the supplied source")
    _field(rep, ev, "", "repo_anchor",
           lambda v: v == "UNVERSIONED" or (type(v) is str and _ANCHOR.fullmatch(v) is not None),
           "UNVERSIONED or git:<40 hex>")
    files = _field(rep, ev, "", "files", _obj, "an object of source digests")
    if _ok(files):
        if set(files) != set(SOURCE_PATHS):
            rep.add("FIELD_INVALID", "/files", "must name exactly the seven Q12 paths")
        for path in sorted(files):
            digests = files[path]
            if (type(digests) is not dict or set(digests) != {"lf", "raw"}
                    or not all(_hex64(d) for d in digests.values())):
                rep.add("FIELD_INVALID", f"/files/{_part(path)}", "must be {lf, raw} of 64 hex")
        for path, digests in sorted((refs.files or {}).items()):
            if files.get(path) != digests:
                rep.add("SOURCE_HASH_MISMATCH", f"/files/{_part(path)}",
                        "differs from the supplied file bytes")
    _field(rep, ev, "", "gate_version", _nonempty, "a nonempty string")
    panel = _field(rep, ev, "", "canonical_panel", _obj, "an object {path, sha256}")
    if _ok(panel):
        _field(rep, panel, "/canonical_panel", "path", _nonempty, "a nonempty string")
        _field(rep, panel, "/canonical_panel", "sha256", _hex64, "64 lowercase hex")
    env = _field(rep, ev, "", "env", _obj, "an object")
    if _ok(env):
        for name in _ENV:
            _field(rep, env, "/env", name, _is_str, "a string")


# --------------------------------------------------- PROGRESS PNL_COMPUTED --

def _check_cost(ev, cost, run, rep):
    base = "/cost"
    cost_bps = _field(rep, cost, base, "cost_bps", _num, "a finite number")
    floor = _field(rep, cost, base, "floor_bp", _opt_num, "null or a finite number")
    if "/cost/floor_bp" in ev.get("nonfinite", ()):
        rep.add("NONFINITE_VALUE", "/cost/floor_bp",
                "a nonfinite floor would read as null, which means no cost row")
        floor = _ABSENT
    _field(rep, cost, base, "classes",
           lambda v: type(v) is dict and all(c is None or type(c) is str for c in v.values()),
           "an object symbol -> class or null")
    basis = _field(rep, cost, base, "basis", lambda v: type(v) is str and v in COST_BASES,
                   "one of " + ", ".join(sorted(COST_BASES)))
    withheld = _field(rep, cost, base, "withheld", _bool, "a bool")
    _field(rep, cost, base, "stress_multiplier", _num, "a finite number")
    _field(rep, cost, base, "cash_daily", _num, "a finite number")
    if not _ok(cost_bps, floor, basis, withheld):
        return
    requested = run.requested()
    issues = []
    if basis == "no_cost_row":
        if floor is not None:
            issues.append("no_cost_row needs a null floor_bp")
        if not withheld:
            issues.append("without a cost row the verdict is withheld")
    elif floor is None:
        issues.append(f"{basis} needs a floor_bp")
    elif basis == "table":
        if cost_bps != floor:
            issues.append("the table basis applies cost_bps equal to floor_bp")
        if withheld:
            issues.append("the table basis does not withhold the verdict")
    elif basis == "typed_at_or_above_table":
        if cost_bps < floor:
            issues.append("typed_at_or_above_table needs cost_bps >= floor_bp")
        if withheld:
            issues.append("a typed cost at or above the table does not withhold the verdict")
    else:
        if cost_bps >= floor:
            issues.append("sensitivity_below_table needs cost_bps < floor_bp")
        if not withheld:
            issues.append("a typed cost below the table withholds the verdict")
    if requested is not _ABSENT:
        if basis == "table" and requested is not None:
            issues.append("the table basis needs a null cost_bps_requested")
        if basis != "table" and requested is None:
            issues.append(f"{basis} needs a typed cost_bps_requested")
        if basis != "table" and requested is not None and cost_bps != requested:
            issues.append("a typed cost is applied as typed: cost_bps must equal cost_bps_requested")
    for issue in issues:
        rep.add("COST_INCONSISTENT", "/cost/basis", issue)


def _check_pnl(ev, run, refs, rep):
    if ev.get("stage") != "PNL_COMPUTED":
        rep.add("STAGE_INCONSISTENT", "/stage",
                "the in-run PROGRESS is written only at PNL_COMPUTED (owner ruling 9)")
    if run.pnl is not None:
        rep.add("ORDER_INVALID", "", "second PNL_COMPUTED PROGRESS of the run")
    if run.closing is not None:
        rep.add("ORDER_INVALID", "", "PNL_COMPUTED PROGRESS after the closing PROGRESS")
    for name in sorted(set(ev) - _ENVELOPE - PNL_FIELDS - {"stage"}):
        rep.add("FIELD_UNEXPECTED", f"/{_part(name)}", "field of another phase")
    symbols = _field(rep, ev, "", "symbols_resolved",
                     lambda v: type(v) is list and len(v) > 0 and all(_nonempty(s) for s in v),
                     "a nonempty list of nonempty strings")
    per_symbol = _field(rep, ev, "", "per_symbol", _objects, "a list of objects")
    span = _field(rep, ev, "", "span",
                  lambda v: type(v) is list and len(v) == 2 and all(_iso(d) for d in v),
                  "[first ISO date, last ISO date]")
    sessions = _field(rep, ev, "", "sessions", _positive, "an int >= 1")
    data = _field(rep, ev, "", "data_md5", _hex32, "32 lowercase hex")
    synthetic = _field(rep, ev, "", "synthetic", _bool, "a bool")
    holdout = _field(rep, ev, "", "holdout_touched", _bool, "a bool")
    cost = _field(rep, ev, "", "cost", _obj, "an object")
    registered = _field(rep, ev, "", "registered", _keys, "a list of {theta_index, config_id}")
    changed = _field(rep, ev, "", "keys_changed_by_symbol_resolution", _bool, "a bool")

    first = last = None
    if _ok(span):
        first, last = _iso(span[0]), _iso(span[1])
        if first > last:
            rep.add("SPAN_INCONSISTENT", "/span", "first date is after last date")
            first = last = None
    if first is not None and _ok(sessions):
        if sessions > (last - first).days + 1:
            rep.add("SPAN_INCONSISTENT", "/sessions", "more sessions than calendar days in span")
        if (sessions == 1) != (first == last):
            rep.add("SPAN_INCONSISTENT", "/sessions", "one session exactly when span is one day")

    if _ok(per_symbol):
        sources = []
        names = []
        for i, item in enumerate(per_symbol):
            base = f"/per_symbol/{i}"
            name = _field(rep, item, base, "symbol", _nonempty, "a nonempty string")
            source = _field(rep, item, base, "source", _is_str, "a string")
            for label in ("note", "adjustment", "status"):
                _field(rep, item, base, label, _is_str, "a string")
            own_first = _field(rep, item, base, "first", _iso, "an ISO date")
            own_last = _field(rep, item, base, "last", _iso, "an ISO date")
            own_sessions = _field(rep, item, base, "sessions", _positive, "an int >= 1")
            _field(rep, item, base, "close_md5", _hex32, "32 lowercase hex")
            names.append(name)
            sources.append(source)
            if _ok(own_first, own_last):
                f, l = _iso(own_first), _iso(own_last)
                if f > l:
                    rep.add("SPAN_INCONSISTENT", base, "first date is after last date")
                elif first is not None and (f > first or l < last):
                    rep.add("SPAN_INCONSISTENT", base,
                            "the aligned span must lie inside each symbol's dates (align_panel intersects)")
            if _ok(own_sessions, sessions) and own_sessions < sessions:
                rep.add("SPAN_INCONSISTENT", f"{base}/sessions",
                        "fewer sessions than the aligned panel")
        if _ok(symbols, *names) and names != symbols:
            rep.add("SYMBOLS_INCONSISTENT", "/per_symbol", "must list symbols_resolved, in order")
        if _ok(synthetic, *sources) and sources and synthetic != ("SYNTHETIC" in sources):
            rep.add("FLAG_INCONSISTENT", "/synthetic", "must be true exactly when a source is SYNTHETIC")
    if refs.holdout is not None and _ok(holdout) and last is not None:
        if holdout != (last >= refs.holdout):
            rep.add("FLAG_INCONSISTENT", "/holdout_touched",
                    "must be true exactly when span ends on or after the supplied holdout start")
    if _ok(cost):
        _check_cost(ev, cost, run, rep)

    grid_len = run.grid_len()
    if _ok(registered, grid_len):
        _positions(rep, "/registered", registered, grid_len)
    if run.started is not None and "planned" in run.started and _ok(changed, registered):
        if changed != (run.started["planned"] != registered):
            rep.add("KEYS_INCONSISTENT", "/keys_changed_by_symbol_resolution",
                    "must be true exactly when STARTED planned differs from registered")
    if (_ok(cost) and cost.get("basis") == "table" and run.started is not None
            and "planned" in run.started and run.started["planned"] is None):
        rep.add("KEYS_INCONSISTENT", "/registered",
                "STARTED planned is null although the table rate resolved the cost")

    if refs.panel is not None:
        dates, panel_symbols, digest = refs.panel
        if _ok(data) and data != digest:
            rep.add("DATA_MISMATCH", "/data_md5", "differs from data_md5 of the supplied panel")
        if _ok(span) and (dates[0] != span[0] or dates[-1] != span[1]):
            rep.add("DATA_MISMATCH", "/span", "differs from the supplied panel's first and last dates")
        if _ok(sessions) and len(dates) != sessions:
            rep.add("DATA_MISMATCH", "/sessions", "differs from the supplied panel's date count")
        if _ok(symbols) and list(panel_symbols) != symbols:
            rep.add("DATA_MISMATCH", "/symbols_resolved", "differs from the supplied panel's symbols")
        if any(a >= b for a, b in zip(dates, dates[1:])):
            rep.add("DATA_MISMATCH", "/span", "the supplied panel's dates do not increase strictly")
    if refs.key_rule is not None and _ok(registered, symbols, cost):
        grid = run.get("started", "grid", _objects)
        cost_bps = cost.get("cost_bps")
        if _ok(grid) and _num(cost_bps):
            _rebuild(rep, "/registered", refs.key_rule, symbols, grid, cost_bps, registered)


# ------------------------------------------------------ closing PROGRESS --

def _check_series(ref, rank, run, refs, rep):
    if type(ref) is not dict:
        rep.add("FIELD_INVALID", "/series_ref", "series_ref must be {sha256, shape, columns}")
        return
    base = "/series_ref"
    sha = _field(rep, ref, base, "sha256", _hex64, "64 lowercase hex")
    shape = _field(rep, ref, base, "shape",
                   lambda v: type(v) is list and len(v) == 2 and all(_count(x) for x in v),
                   "[rows, columns] of ints >= 0")
    columns = _field(rep, ref, base, "columns",
                     lambda v: type(v) is list and all(_hex32(c) for c in v),
                     "a list of config_id")
    if rank is not None and rank < _PNL:
        rep.add("STAGE_INCONSISTENT", base, "a series exists only from PNL_COMPUTED on")
    if _ok(shape, columns) and shape[1] != len(columns) + 1:
        rep.add("SERIES_INCONSISTENT", f"{base}/shape",
                "column 0 holds the day number, then one column per registered config")
    registered = run.registered()
    if _ok(columns, registered) and columns != [c for _, c in registered]:
        rep.add("SERIES_INCONSISTENT", f"{base}/columns",
                "must list the registered config_ids in grid order")
    sessions = run.get("pnl", "sessions", _positive)
    if _ok(shape, sessions) and shape[0] > sessions:
        rep.add("SERIES_INCONSISTENT", f"{base}/shape", "more rows than panel sessions")
    if refs.series is None:
        return
    digest, array_shape, days = refs.series
    if _ok(sha) and sha != digest:
        rep.add("SERIES_MISMATCH", f"{base}/sha256", "differs from series_sha256 of the supplied array")
    if _ok(shape) and shape != array_shape:
        rep.add("SERIES_MISMATCH", f"{base}/shape", "differs from the supplied array's shape")
    if days is None or days.size == 0:
        return
    if not (np.all(np.isfinite(days)) and np.all(days == np.floor(days))):
        rep.add("SERIES_MISMATCH", base, "column 0 must hold whole day numbers")
        return
    if days.size > 1 and np.any(np.diff(days) <= 0):
        rep.add("SERIES_MISMATCH", base, "column 0 day numbers must increase strictly")
    span = run.get("pnl", "span", lambda v: type(v) is list and len(v) == 2 and all(_iso(d) for d in v))
    if _ok(span):
        low = (_iso(span[0]) - _EPOCH).days
        high = (_iso(span[1]) - _EPOCH).days
        if days.min() < low or days.max() > high:
            rep.add("SERIES_MISMATCH", base, "column 0 days must lie inside the recorded span")


def _check_existing(existing, run, rep):
    base = "/existing"
    if type(existing) is not dict:
        rep.add("FIELD_INVALID", base, "existing must be an object")
        return
    for name in _EXISTING:
        if name not in existing:
            rep.add("FIELD_MISSING", f"{base}/{name}", f"{name} is missing")
    n_trials = _field(rep, existing, base, "n_trials", _count, "an int >= 0", required=False)
    # Design 5.4 gives existing.withheld no type; run_family's own value is a
    # sentence ("" when not withheld). A bool or a str is accepted, and its
    # truthiness is the flag compared below.
    withheld = _field(rep, existing, base, "withheld", lambda v: type(v) in (bool, str),
                      "a bool or a string", required=False)
    shown = _field(rep, existing, base, "displayed_as", _is_str, "a string", required=False)
    grid_len = run.grid_len()
    if _ok(n_trials, grid_len) and n_trials != grid_len:
        rep.add("EXISTING_INCONSISTENT", f"{base}/n_trials", "n_trials is len(grid)")
    if _ok(withheld, shown) and "decision" in existing:
        expected = "WITHHELD" if withheld else existing["decision"]
        if shown != expected:
            rep.add("EXISTING_INCONSISTENT", f"{base}/displayed_as",
                    "displayed_as is the decision, or WITHHELD when withheld")
    cost = run.get("pnl", "cost", _obj)
    if (_ok(withheld, cost) and type(cost.get("withheld")) is bool
            and cost["withheld"] != bool(withheld)):
        rep.add("EXISTING_INCONSISTENT", f"{base}/withheld", "differs from the PNL cost block's withheld")


def _check_ledger(ev, run, rep):
    ints = {name: _opt(rep, ev, "", name, _count, "an int >= 0") for name in _LEDGER_INTS}
    for name in ("ledger_file", "ledger_stage", "market"):
        _opt(rep, ev, "", name, _nonempty, "a nonempty string")
    before = _opt(rep, ev, "", "hash_before", _hex32, "32 lowercase hex")
    after = _opt(rep, ev, "", "hash_after", _hex32, "32 lowercase hex")
    interleaved = _opt(rep, ev, "", "interleaved", _bool, "a bool")
    skipped = _field(rep, ev, "", "skipped", lambda v: v is None or (type(v) is str and v in _SKIPPED),
                     "null, synthetic or not reached", required=False)
    rows = _opt(rep, ev, "", "rows", _objects, "a list of objects")
    bb, ba, rb, ra = (ints[name] for name in _LEDGER_INTS)
    if _ok(bb, ba) and ba < bb:
        rep.add("LEDGER_LINK_INCONSISTENT", "/bytes_after", "the ledger is append-only: bytes cannot shrink")
    if _ok(rb, ra) and ra < rb:
        rep.add("LEDGER_LINK_INCONSISTENT", "/rows_after", "the ledger is append-only: rows cannot shrink")
    if _ok(bb, ba, rb, ra) and bb == ba and rb != ra:
        rep.add("LEDGER_LINK_INCONSISTENT", "/rows_after", "an unchanged byte prefix has unchanged rows")
    if _ok(bb, ba, before, after) and bb == ba and before != after:
        rep.add("LEDGER_LINK_INCONSISTENT", "/hash_after", "an unchanged byte prefix has an unchanged hash")
    if not _ok(rows):
        return
    registered = run.registered()
    appended = set()
    rows_ok = True
    for i, row in enumerate(rows):
        base = f"/rows/{i}"
        theta = _field(rep, row, base, "theta_index", _count, "an int >= 0")
        config = _field(rep, row, base, "config_id", _hex32, "32 lowercase hex")
        _field(rep, row, base, "row_md5", _hex32, "32 lowercase hex")
        flag = _field(rep, row, base, "appended", _bool, "a bool")
        rows_ok = rows_ok and _ok(theta, config, flag)
        if _ok(theta, config):
            _in_registered(rep, base, theta, config, registered)
        if _ok(config, flag) and flag:
            appended.add(config)
    if rows_ok and interleaved is False and _ok(rb, ra) and ra - rb != len(appended):
        rep.add("LEDGER_LINK_INCONSISTENT", "/rows_after",
                "without interleaving, the new rows are exactly this run's appended config_ids")
    if _ok(skipped) and skipped is not None and appended:
        rep.add("LEDGER_LINK_INCONSISTENT", "/skipped", "a skipped registration appends no rows")
    synthetic = run.get("pnl", "synthetic", _bool)
    if _ok(skipped, synthetic) and skipped == "synthetic" and not synthetic:
        rep.add("FLAG_INCONSISTENT", "/skipped", "skipped=synthetic needs a synthetic panel")
    if _ok(synthetic) and synthetic and appended:
        rep.add("FLAG_INCONSISTENT", "/rows", "a synthetic run registers no ledger rows")


def _check_closing(ev, run, refs, rep):
    stage = _field(rep, ev, "", "stage", lambda v: type(v) is str and v in _RANK, "a known stage")
    displayed = _field(rep, ev, "", "displayed", _bool, "a bool")
    rank = _RANK[stage] if _ok(stage) else None
    if run.closing is not None:
        rep.add("ORDER_INVALID", "", "second closing PROGRESS of the run")
    if rank is not None and run.last_stage is not None and rank < _RANK[run.last_stage]:
        rep.add("ORDER_INVALID", "/stage", "PROGRESS stage decreases")
    if displayed is True and run.pnl is None:
        rep.add("ORDER_INVALID", "/displayed", "a displayed result needs the PNL_COMPUTED PROGRESS")
    if _ok(stage, displayed) and displayed != (stage == "DISPLAYED"):
        rep.add("STAGE_INCONSISTENT", "/stage", "stage DISPLAYED and displayed=true go together")
    for name in sorted(set(ev) - _ENVELOPE - CLOSING_FIELDS - {"stage", "displayed"}):
        rep.add("FIELD_UNEXPECTED", f"/{_part(name)}", "field of another phase")

    if "stats" in ev:
        stats = ev["stats"]
        if stats is not None and type(stats) is not dict:
            rep.add("FIELD_INVALID", "/stats", "stats must be null or an object")
        elif stats is not None and rank is not None and rank < _SCORED:
            rep.add("STAGE_INCONSISTENT", "/stats", "stats are null below SCORED")
    _opt(rep, ev, "", "results_sha256", _hex64, "64 lowercase hex")
    _opt(rep, ev, "", "sr_sd_daily", lambda v: _num(v) and v >= 0, "a finite number >= 0")
    _opt(rep, ev, "", "chosen_last", _obj, "an object")
    _opt(rep, ev, "", "wf_note", _is_str, "a string")
    for name in ("oos_moments", "per_config"):
        if ev.get(name) is not None and rank is not None and rank < _PNL:
            rep.add("STAGE_INCONSISTENT", f"/{name}", f"{name} exists only from PNL_COMPUTED on")
    oos = _opt(rep, ev, "", "oos_moments", _obj, "an object")
    if _ok(oos):
        t_oos = _field(rep, oos, "/oos_moments", "T_oos", _count, "an int >= 0")
        t_full = _field(rep, oos, "/oos_moments", "T_full", _count, "an int >= 0")
        for name in ("sr_daily", "g3", "g4"):
            _field(rep, oos, "/oos_moments", name, _opt_num, "null or a finite number")
        if _ok(t_oos, t_full) and t_oos > t_full:
            rep.add("COUNTS_INCONSISTENT", "/oos_moments/T_oos", "T_oos cannot exceed T_full")
        sessions = run.get("pnl", "sessions", _positive)
        if _ok(t_full, sessions) and t_full > sessions:
            rep.add("COUNTS_INCONSISTENT", "/oos_moments/T_full", "T_full cannot exceed panel sessions")
    per_config = _opt(rep, ev, "", "per_config", _objects, "a list of objects")
    if _ok(per_config):
        pairs = []
        for i, item in enumerate(per_config):
            base = f"/per_config/{i}"
            theta = _field(rep, item, base, "theta_index", _count, "an int >= 0")
            config = _field(rep, item, base, "config_id", _hex32, "32 lowercase hex")
            _field(rep, item, base, "full_sr_daily", _opt_num, "null or a finite number")
            _field(rep, item, base, "result_fingerprint", _hex64, "64 lowercase hex")
            pairs.append((theta, config))
        registered = run.registered()
        if all(_ok(*p) for p in pairs) and _ok(registered) and pairs != registered:
            rep.add("KEYS_INCONSISTENT", "/per_config", "must list the registered keys in grid order")
    series_ref, series_error = ev.get("series_ref"), ev.get("series_error")
    if series_ref is not None and series_error is not None:
        rep.add("SERIES_INCONSISTENT", "/series_ref", "series_ref and series_error are exclusive")
    if series_ref is not None:
        _check_series(series_ref, rank, run, refs, rep)
    if series_error is not None and not _error_obj(series_error):
        rep.add("FIELD_INVALID", "/series_error", "series_error must be {type, message} strings")
    if ev.get("existing") is not None:
        _check_existing(ev["existing"], run, rep)
    elif displayed is True:
        rep.add("FIELD_MISSING", "/existing", "a displayed result records the existing verdict")
    _check_ledger(ev, run, rep)


# ------------------------------------------------------ post-run events --

def _check_fingerprint(ev, run, rep):
    if run.closing is None:
        rep.add("ORDER_INVALID", "", "FINGERPRINT needs the closing PROGRESS")
    fingerprints = _opt(rep, ev, "", "fingerprints", _objects, "a list of objects")
    _opt(rep, ev, "", "cache_key", _obj, "an object")
    if not _ok(fingerprints):
        return
    registered = run.registered()
    for i, item in enumerate(fingerprints):
        base = f"/fingerprints/{i}"
        theta = _field(rep, item, base, "theta_index", _count, "an int >= 0")
        config = _field(rep, item, base, "config_id", _hex32, "32 lowercase hex")
        if "code_identity" not in item:
            rep.add("FIELD_MISSING", f"{base}/code_identity", "code_identity is missing")
        _field(rep, item, base, "behaviour_sha256", _hex64, "64 lowercase hex")
        if _ok(theta, config):
            _in_registered(rep, base, theta, config, registered)


def _check_shadow(ev, run, rep):
    if run.closing is None:
        rep.add("ORDER_INVALID", "", "SHADOW needs the closing PROGRESS")
    _opt(rep, ev, "", "counts", _obj, "an object")
    _opt(rep, ev, "", "rows", lambda v: type(v) is list, "a list")
    _opt(rep, ev, "", "diagnostics", _obj, "an object")
    _opt(rep, ev, "", "error", _error_obj, "null or {type, message}")
    _opt(rep, ev, "", "classifier_version", _nonempty, "a nonempty string")
    classes = _opt(rep, ev, "", "classes", _objects, "a list of objects")
    if not _ok(classes):
        return
    registered = run.registered()
    thetas = None if registered is _ABSENT else {theta for theta, _ in registered}
    for i, item in enumerate(classes):
        theta = _field(rep, item, f"/classes/{i}", "theta_index", _count, "an int >= 0")
        if _ok(theta) and thetas is not None and theta not in thetas:
            rep.add("KEYS_INCONSISTENT", f"/classes/{i}", "names a theta_index the run did not register")


def _check_finished(ev, at, run, rep):
    status = _field(rep, ev, "", "status", lambda v: type(v) is str and v in FINISHED_STATUSES,
                    "a terminal status")
    reached = _field(rep, ev, "", "stage_reached", lambda v: type(v) is str and v in _RANK,
                     "a known stage")
    displayed = _field(rep, ev, "", "displayed", _bool, "a bool")
    duration = _field(rep, ev, "", "duration_s", lambda v: _num(v) and v >= 0,
                      "a finite number >= 0")
    error = _field(rep, ev, "", "error",
                   lambda v: v is None or (_error_obj(v) and len(v["message"]) <= 500),
                   "null or {type, message} with at most 500 characters")
    _field(rep, ev, "", "class_summary",
           lambda v: type(v) is dict and all(_count(n) for n in v.values()),
           "an object class -> int >= 0")
    _field(rep, ev, "", "recorder_errors",
           lambda v: type(v) is list and all(
               type(e) is dict and set(e) == {"hook", "type", "message"}
               and all(type(x) is str for x in e.values()) for e in v),
           "a list of {hook, type, message}")
    if run.closing is None:
        rep.add("ORDER_INVALID", "", "FINISHED needs the closing PROGRESS")
    issues = []
    if _ok(reached) and run.last_stage is not None and reached != run.last_stage:
        issues.append(("/stage_reached", "differs from the last PROGRESS stage"))
    closing_displayed = run.get("closing", "displayed", _bool)
    if _ok(displayed, closing_displayed) and displayed != closing_displayed:
        issues.append(("/displayed", "differs from the closing PROGRESS"))
    if _ok(status, reached, displayed, error):
        if status == "COMPLETED" and not (displayed and reached == "DISPLAYED" and error is None):
            issues.append(("/status", "COMPLETED needs a display at DISPLAYED and no error"))
        if status == "FAILED_BEFORE_STATS" and _RANK[reached] >= _PNL:
            issues.append(("/status", "FAILED_BEFORE_STATS needs a stage below PNL_COMPUTED"))
        if status == "FAILED_AFTER_STATS" and _RANK[reached] < _PNL:
            issues.append(("/status", "FAILED_AFTER_STATS needs PNL_COMPUTED or later"))
        if status.startswith("FAILED") and displayed and error is None:
            issues.append(("/status", "a displayed run without error and abort is COMPLETED"))
    if _ok(duration) and run.started_at is not None:
        expected = (at - run.started_at).total_seconds()
        if abs(duration - expected) > _DURATION_TOLERANCE:
            issues.append(("/duration_s", "differs from FINISHED minus STARTED recorded_utc"))
    for pointer, message in issues:
        rep.add("FINISHED_INCONSISTENT", pointer, message)


# ------------------------------------------------------------- dispatch --

def _check(event, run, refs, rep):
    record, error = _normalise(event)
    if record is None:
        rep.add("ENVELOPE_INVALID", "", error)
        return None
    kind = record["event"]
    if kind not in _RUN_EVENTS:
        rep.add("EVENT_UNSUPPORTED", "/event", f"{kind} is not an event the recorder writes")
        return None
    at = _instant(record["recorded_utc"])
    if kind == "STARTED":
        if run.count:
            rep.add("ORDER_INVALID", "", "STARTED must be the first event of its run")
    else:
        if run.started is None:
            rep.add("ORDER_INVALID", "", f"{kind} before STARTED")
        elif record["run_id"] != run.run_id:
            rep.add("RUN_ID_MISMATCH", "/run_id", "differs from the run's STARTED")
        if run.finished is not None:
            rep.add("ORDER_INVALID", "", f"{kind} after FINISHED")
    if run.last_at is not None and at < run.last_at:
        rep.add("TIME_ORDER", "/recorded_utc", "earlier than a previous event of the run")
    if kind == "STARTED":
        _check_started(record, at, refs, rep)
    elif kind == "PROGRESS" and "displayed" in record:
        _check_closing(record, run, refs, rep)
    elif kind == "PROGRESS":
        _check_pnl(record, run, refs, rep)
    elif kind == "FINGERPRINT":
        _check_fingerprint(record, run, rep)
    elif kind == "SHADOW":
        _check_shadow(record, run, rep)
    else:
        _check_finished(record, at, run, rep)
    return record


def _outage_instant(stamp):
    if type(stamp) is not str or not stamp.endswith("Z"):
        return None
    try:
        at = datetime.fromisoformat(stamp[:-1] + "+00:00")
    except ValueError:
        return None
    if at.tzinfo is None or at.utcoffset() != timedelta(0):
        return None
    return at.astimezone(timezone.utc)


def _check_outages(outages, run, rep):
    if run.run_id is None:
        return
    mine = [(i, o) for i, o in enumerate(outages) if o.get("run_id") == run.run_id]
    for index, record in mine:
        rep.outage_index = index
        if index != mine[0][0]:
            rep.add("OUTAGE_INCONSISTENT", "", "the recorder writes at most one outage record per run")
        stamp = record.get("recorded_utc")
        if stamp is not None:
            at = _outage_instant(stamp)
            if at is None:
                rep.add("OUTAGE_INCONSISTENT", "/recorded_utc", "must be null or an aware UTC instant ending in Z")
            elif run.started_at is not None and at < run.started_at:
                rep.add("OUTAGE_OUTSIDE_RUN", "/recorded_utc", "earlier than the run's STARTED")
            elif run.finished_at is not None and at > run.finished_at:
                rep.add("OUTAGE_OUTSIDE_RUN", "/recorded_utc", "later than the run's FINISHED")
        started = run.started
        family = record.get("family_id")
        if started is not None and family is not None and family != started.get("family_id"):
            rep.add("OUTAGE_INCONSISTENT", "/family_id", "differs from the run's STARTED")
        if started is not None and "symbols_typed" in record and record["symbols_typed"] != started.get("symbols_typed"):
            rep.add("OUTAGE_INCONSISTENT", "/symbols_typed", "differs from the run's STARTED")
        stage = record.get("stage")
        if type(stage) is not str or stage not in _RANK:
            rep.add("OUTAGE_INCONSISTENT", "/stage", "must be a known stage")
        elif run.last_stage is not None and _RANK[stage] < _RANK[run.last_stage]:
            rep.add("OUTAGE_INCONSISTENT", "/stage", "below the run's last recorded PROGRESS stage")
    rep.outage_index = None


# ------------------------------------------------------------------ API --

def check_event(event, *, prior=(), evidence=None, holdout_start=None) -> list[PayloadProblem]:
    """Return the named problems of one event, given the run's earlier events.

    ``event`` is an event dict as the recorder writes it, with or without chain
    fields (they are ignored, not verified). ``prior`` is a list or tuple of the
    same run's earlier events in chain order; each must be readable by the codec.
    Problems are returned in a fixed order; the inputs are never modified.
    This is the callable a recorder adapter may inject as ``payload_check``.
    """
    refs = _Refs(evidence, holdout_start)
    if type(prior) not in (list, tuple):
        raise PayloadCheckError("prior must be a list or tuple of events")
    run = _Run()
    for index, item in enumerate(prior):
        record, error = _normalise(item)
        if record is None or record["event"] not in _RUN_EVENTS:
            raise PayloadCheckError(f"prior event {index} is not a recorded run event")
        run.add(record)
    rep = _Report()
    _check(event, run, refs, rep)
    return rep.items


def check_run(events, *, outages=(), evidence=None, holdout_start=None) -> list[PayloadProblem]:
    """Return the named problems of one run's events and its outage records.

    ``events``: one run's events in chain order (for example its rows of
    ``SingleSegmentStore.read()``). ``outages``: outage records as
    ``OutageWriter`` stores them; only those naming this run's ID are checked.
    A record with a null ``run_id`` is not associated with the run and is not
    checked. A record with a null time cannot be placed in the run window, so
    only its window check is skipped; its other checks still apply.
    """
    refs = _Refs(evidence, holdout_start)
    if type(events) not in (list, tuple):
        raise PayloadCheckError("events must be a list or tuple of event dicts")
    if type(outages) not in (list, tuple) or any(type(o) is not dict for o in outages):
        raise PayloadCheckError("outages must be a list or tuple of outage records")
    run = _Run()
    rep = _Report()
    for index, event in enumerate(events):
        rep.event_index = index
        record = _check(event, run, refs, rep)
        if record is not None:
            run.add(record)
    rep.event_index = None
    _check_outages(outages, run, rep)
    return rep.items
