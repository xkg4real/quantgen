"""Synthetic semantic payload checks for the R3 recorder; no Lab, ledger or user state."""
import ast
import builtins
import copy
from dataclasses import FrozenInstanceError
from datetime import date, datetime, timedelta, timezone
import functools
import inspect
import os
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from core.quant import run_registry_codec as codec
from core.quant import run_registry_payload as payload
from core.quant import run_registry_recorder as recorder
from core.quant.run_registry_data_hash import data_md5
from core.quant.run_registry_fold import fold_runs
from core.quant.run_registry_keys import lab_config_ids
from core.quant.run_registry_series_hash import series_sha256
from core.quant.run_registry_source_hash import source_bytes_hashes, source_text_hashes
from core.quant.run_registry_store import SingleSegmentStore


AT = datetime(2026, 12, 1, 3, 4, 5, 678901, tzinfo=timezone.utc)
# The design's holdout start (4.2 row 16), supplied by the caller: the module
# under test holds no holdout constant.
HOLDOUT = "2027-01-01"
RULE = ("fixture_trend", False)
GRID = [{"length": 2}, {"length": 3}]
TYPED = ["tst", "dmo"]
RESOLVED = ["TST", "DMO"]
FLOOR = 5.0
DATES = tuple((date(2020, 1, 1) + timedelta(days=i)).isoformat() for i in range(70))
CLOSES = np.linspace(100.0, 140.0, 140).reshape(70, 2)
SOURCE = "def fixture(prices):\r\n    return prices\r\n"
FILE_BYTES = {path: f"# synthetic {path}\r\n".encode() for path in payload.SOURCE_PATHS}
PLANNED = lab_config_ids(RULE[0], RULE[1], TYPED, GRID, FLOOR)
REGISTERED = lab_config_ids(RULE[0], RULE[1], RESOLVED, GRID, FLOOR)


def day_number(text):
    return (date.fromisoformat(text) - date(1970, 1, 1)).days


SERIES = np.column_stack([np.array([day_number(d) for d in DATES[1:]], dtype=np.float64),
                          np.linspace(-0.01, 0.01, 138).reshape(69, 2)])
EVIDENCE = payload.Evidence(panel=(DATES, list(RESOLVED), CLOSES), series=SERIES,
                            fn_source=SOURCE, files=FILE_BYTES, key_rule=RULE)
CHECK = functools.partial(payload.check_event, evidence=EVIDENCE, holdout_start=HOLDOUT)


def request():
    source = source_text_hashes(SOURCE)
    return {"family": "synthetic trend", "family_id": "E1", "symbols_typed": list(TYPED),
            "source_requested": "auto", "cost_bps_requested": None, "days": 70,
            "bootstrap_B": 10, "seed": 11, "intent": "exploratory", "declaration_id": None,
            "planned": copy.deepcopy(PLANNED), "fn_qualname": "fixture.trend",
            "fn_source_sha256": source["lf"], "fn_source_sha256_raw": source["raw"],
            "repo_anchor": "UNVERSIONED",
            "files": {p: source_bytes_hashes(b) for p, b in FILE_BYTES.items()},
            "gate_version": "fixture",
            "canonical_panel": {"path": "fixture-only.npy", "sha256": "6" * 64},
            "env": {k: "fixture" for k in ("python", "numpy", "scipy", "pandas", "system", "machine")},
            "grid": copy.deepcopy(GRID), "grid_sha256": "7" * 64}


def pnl():
    return {"symbols_resolved": list(RESOLVED),
            "per_symbol": [
                {"symbol": "TST", "source": "YFINANCE", "note": "", "adjustment": "total",
                 "status": "", "first": "2019-12-01", "last": "2020-03-31", "sessions": 100,
                 "close_md5": "a" * 32},
                {"symbol": "DMO", "source": "YFINANCE", "note": "", "adjustment": "split",
                 "status": "", "first": DATES[0], "last": DATES[-1], "sessions": 70,
                 "close_md5": "b" * 32}],
            "span": [DATES[0], DATES[-1]], "sessions": 70,
            "data_md5": data_md5(DATES, list(RESOLVED), CLOSES), "synthetic": False,
            "holdout_touched": False,
            "cost": {"cost_bps": FLOOR, "floor_bp": FLOOR, "classes": {"tst": "equity", "dmo": "equity"},
                     "basis": "table", "withheld": False, "stress_multiplier": 2.0,
                     "cash_daily": 0.03 / 252},
            "registered": copy.deepcopy(REGISTERED), "keys_changed_by_symbol_resolution": False}


def closing():
    return {"ledger_file": "ledgers/E1.jsonl", "ledger_stage": "after_walk_forward",
            "bytes_before": 120, "bytes_after": 480, "rows_before": 1, "rows_after": 3,
            "hash_before": "c" * 32, "hash_after": "d" * 32, "market": "US",
            "rows": [{"theta_index": k["theta_index"], "config_id": k["config_id"],
                      "row_md5": "e" * 32, "appended": True} for k in REGISTERED],
            "interleaved": False, "skipped": None,
            "stats": {"sharpe": 0.4, "bench_p": float("nan")}, "sr_sd_daily": 0.02,
            "oos_moments": {"T_oos": 30, "T_full": 69, "sr_daily": 0.01, "g3": -0.2, "g4": 3.1},
            "per_config": [{"theta_index": k["theta_index"], "config_id": k["config_id"],
                            "full_sr_daily": 0.01, "result_fingerprint": "f" * 64} for k in REGISTERED],
            "chosen_last": {"length": 3}, "wf_note": "fixture", "results_sha256": "1" * 64,
            "series_ref": {"sha256": series_sha256(SERIES), "shape": [69, 3],
                           "columns": [k["config_id"] for k in REGISTERED]},
            "existing": {"decision": "REJECT", "reason": "fixture", "revise_target": None,
                         "n_trials": 2, "withheld": False, "displayed_as": "REJECT"}}


def fingerprint():
    return {"fingerprints": [{"theta_index": 0, "config_id": REGISTERED[0]["config_id"],
                              "code_identity": "fixture", "behaviour_sha256": "2" * 64}],
            "cache_key": {"fixture": True}}


def shadow():
    return {"counts": {}, "classes": [{"theta_index": 0, "class": "SEARCH", "flags": [],
                                       "reason": "fixture"}],
            "rows": [], "diagnostics": {}, "error": None, "classifier_version": "fixture"}


class Harness:
    """One recorder run on a fresh temporary store."""

    def __init__(self, directory, check=None):
        self.path = Path(directory) / "synthetic.jsonl"
        self.store = SingleSegmentStore(self.path, lock_timeout=2)
        self.at = AT
        self.outages = []
        self.rec = recorder.DetachedRecorder(
            in_run_store=self.store, after_run_store=SingleSegmentStore(self.path, lock_timeout=10),
            clock=lambda: self.at, monotonic=lambda: 0.0, token_source=lambda: "0123abcd",
            outage_sink=self.outages.append, writer="synthetic test caller", payload_check=check)

    def tick(self, seconds=1):
        self.at += timedelta(seconds=seconds)

    def full_run(self, inputs=None):
        inputs = inputs or {"request": request(), "pnl": pnl(), "closing": closing(),
                            "fingerprint": fingerprint(), "shadow": shadow()}
        rec = self.rec
        results = [rec.started(inputs["request"])]
        self.tick()
        rec.advance("COST_RESOLVED")
        rec.advance("DATA_LOADED")
        results.append(rec.pnl_computed(inputs["pnl"]))
        for stage in ("WALK_FORWARD_DONE", "LEDGER_REGISTERED", "SCORED"):
            rec.advance(stage)
        self.tick(2)
        results.append(rec.after_run(inputs["closing"], displayed=True))
        self.tick()
        results.append(rec.fingerprint(inputs["fingerprint"]))
        results.append(rec.shadow(inputs["shadow"]))
        self.tick()
        results.append(rec.finish(class_summary={"SEARCH": 2}))
        return results

    def rows(self):
        return list(self.store.read())


def codes(problems):
    return {p.code for p in problems}


def stamp(at):
    return at.isoformat(timespec="microseconds").replace("+00:00", "Z")


class _Recorded(unittest.TestCase):
    """Record the valid synthetic run once per class."""

    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        harness = Harness(temp.name)
        assert harness.full_run() == [True] * 6
        cls.events = tuple(harness.rows())
        cls.run_id = cls.events[0]["run_id"]

    def mutated(self, change):
        events = copy.deepcopy(list(self.events))
        change(events)
        return events

    def check(self, events, **kwargs):
        kwargs.setdefault("evidence", EVIDENCE)
        kwargs.setdefault("holdout_start", HOLDOUT)
        return payload.check_run(events, **kwargs)


class ValidRunTests(_Recorded):
    def test_valid_recorded_run_has_no_problem_with_all_evidence(self):
        self.assertEqual([e["event"] for e in self.events],
                         ["STARTED", "PROGRESS", "PROGRESS", "FINGERPRINT", "SHADOW", "FINISHED"])
        self.assertEqual(self.check(self.events), [])
        # The design's own example of a legitimate null: bench_p without a benchmark.
        self.assertEqual(self.events[2]["nonfinite"], ["/stats/bench_p"])

    def test_valid_run_without_evidence_or_boundary_has_no_problem(self):
        self.assertEqual(payload.check_run(self.events), [])

    def test_check_event_with_prior_agrees_with_check_run(self):
        for index, event in enumerate(self.events):
            self.assertEqual(CHECK(event, prior=self.events[:index]), [])
        events = self.mutated(lambda e: e[2]["existing"].update(n_trials=5))
        whole = [p for p in self.check(events) if p.event_index == 2]
        single = CHECK(events[2], prior=events[:2])
        self.assertEqual([(p.code, p.pointer, p.message) for p in whole],
                         [(p.code, p.pointer, p.message) for p in single])
        self.assertTrue(all(p.event_index is None and p.outage_index is None for p in single))

    def test_chain_fields_are_optional_and_not_verified(self):
        unchained = [{k: v for k, v in e.items() if k not in ("row_md5", "prev_row_md5")}
                     for e in self.events]
        self.assertEqual(self.check(unchained), [])

    def test_inputs_and_evidence_are_not_modified(self):
        events = copy.deepcopy(list(self.events))
        outages = [{"recorded_utc": stamp(AT + timedelta(seconds=1)), "run_id": self.run_id,
                    "family_id": "E1", "symbols_typed": list(TYPED), "stage": "DISPLAYED",
                    "error": {"hook": "x", "type": "y", "message": "z"}}]
        before = copy.deepcopy((events, outages))
        series_before, closes_before = SERIES.copy(), CLOSES.copy()
        self.check(events, outages=outages)
        self.assertEqual((events, outages), before)
        self.assertTrue(np.array_equal(SERIES, series_before))
        self.assertTrue(np.array_equal(CLOSES, closes_before))

    def test_problems_are_frozen_named_and_ordered(self):
        events = self.mutated(lambda e: (e[1].pop("data_md5"), e[2]["existing"].update(n_trials=5)))
        problems = self.check(events)
        self.assertEqual([(p.code, p.event_index, p.pointer) for p in problems],
                         [("FIELD_MISSING", 1, "/data_md5"),
                          ("EXISTING_INCONSISTENT", 2, "/existing/n_trials")])
        self.assertEqual(problems, self.check(events))
        with self.assertRaises(FrozenInstanceError):
            problems[0].code = "OTHER"


class ProblemCodeTests(_Recorded):
    """Each named problem, from one change to the valid recorded run."""

    def outage(self, **changes):
        record = {"recorded_utc": stamp(AT + timedelta(seconds=2)), "run_id": self.run_id,
                  "family_id": "E1", "symbols_typed": list(TYPED), "stage": "DISPLAYED",
                  "error": {"hook": "fixture", "type": "OSError", "message": "fixture"}}
        record.update(changes)
        return record

    def cases(self):
        def segment(events):
            events.append({"schema": codec.SCHEMA, "event": "SEGMENT_START",
                           "recorded_utc": events[-1]["recorded_utc"], "writer": "fixture"})
        risk = "core/quant/risk.py"
        return [
            ("ENVELOPE_INVALID", lambda e: e[5].update(schema="other"), {}, None),
            ("EVENT_UNSUPPORTED", segment, {}, None),
            ("ORDER_INVALID", lambda e: e.append(dict(copy.deepcopy(e[3]),
                                                      recorded_utc=e[5]["recorded_utc"])), {}, None),
            ("RUN_ID_MISMATCH", lambda e: e[3].update(run_id="LAB-20261201T030405Z-E1-ffffffff"), {}, None),
            ("TIME_ORDER", lambda e: e[3].update(recorded_utc=e[0]["recorded_utc"]), {}, None),
            ("FIELD_MISSING", lambda e: e[1].pop("data_md5"), {}, None),
            ("FIELD_UNEXPECTED", lambda e: e[1].update(wf_note="x"), {}, None),
            ("FIELD_INVALID", lambda e: e[0].update(intent="maybe"), {}, None),
            ("NONFINITE_VALUE", lambda e: e[0].update(cost_bps_requested=float("nan")), {}, None),
            ("KEYS_INCONSISTENT",
             lambda e: e[1].update(keys_changed_by_symbol_resolution=True), {}, None),
            ("KEYS_REBUILD_MISMATCH", lambda e: None,
             {"evidence": payload.Evidence(key_rule=("other_rule", False))}, None),
            ("SPAN_INCONSISTENT", lambda e: e[1]["per_symbol"][1].update(last="2020-03-01"), {}, None),
            ("SYMBOLS_INCONSISTENT", lambda e: e[1]["per_symbol"].reverse(), {}, None),
            ("FLAG_INCONSISTENT", lambda e: e[1].update(holdout_touched=True), {}, None),
            ("COST_INCONSISTENT", lambda e: e[1]["cost"].update(cost_bps=4.0),
             {"evidence": None}, None),
            ("COUNTS_INCONSISTENT", lambda e: e[2]["oos_moments"].update(T_oos=70), {}, None),
            ("STAGE_INCONSISTENT", lambda e: e[1].update(stage="DATA_LOADED"), {}, None),
            ("DATA_MISMATCH", lambda e: e[1].update(data_md5="0" * 32), {}, None),
            ("SERIES_INCONSISTENT", lambda e: e[2]["series_ref"]["columns"].reverse(),
             {"evidence": None}, None),
            ("SERIES_MISMATCH", lambda e: e[2]["series_ref"].update(sha256="0" * 64), {}, None),
            ("SOURCE_HASH_MISMATCH", lambda e: e[0]["files"][risk].update(lf="0" * 64), {}, None),
            ("LEDGER_LINK_INCONSISTENT", lambda e: e[2].update(rows_after=4), {}, None),
            ("EXISTING_INCONSISTENT", lambda e: e[2]["existing"].update(n_trials=3), {}, None),
            ("FINISHED_INCONSISTENT", lambda e: e[5].update(duration_s=1.0), {}, None),
            ("OUTAGE_OUTSIDE_RUN", lambda e: None,
             {"outages": [self.outage(recorded_utc=stamp(AT - timedelta(seconds=1)))]}, None),
            ("OUTAGE_INCONSISTENT", lambda e: None,
             {"outages": [self.outage(stage="REQUESTED")]}, None),
        ]

    def test_every_named_problem_is_produced_alone(self):
        seen = set()
        for code, change, kwargs, extra in self.cases():
            with self.subTest(code=code):
                found = codes(self.check(self.mutated(change), **kwargs))
                self.assertEqual(found, {code} | (extra or set()))
                seen.add(code)
        self.assertEqual(seen, payload.PROBLEM_CODES)

    def test_each_required_field_is_named_when_missing(self):
        phases = [(0, payload.STARTED_FIELDS), (1, payload.PNL_FIELDS), (5, payload.FINISHED_FIELDS)]
        for index, required in phases:
            for name in sorted(required):
                with self.subTest(event=index, field=name):
                    found = [(p.code, p.pointer) for p in payload.check_event(
                        {k: v for k, v in self.events[index].items() if k != name},
                        prior=self.events[:index])]
                    self.assertIn(("FIELD_MISSING", "/" + name), found)
        for name in ("stage", "displayed"):
            event = {k: v for k, v in self.events[2].items() if k != name}
            if name == "displayed":
                # Without displayed it reads as an in-run PROGRESS of the wrong phase.
                found = codes(payload.check_event(event, prior=self.events[:2]))
                self.assertTrue({"FIELD_UNEXPECTED", "ORDER_INVALID"} <= found)
            else:
                found = [(p.code, p.pointer) for p in payload.check_event(event, prior=self.events[:2])]
                self.assertIn(("FIELD_MISSING", "/stage"), found)

    def test_owner_ruling_9_in_run_progress_below_pnl_is_named(self):
        for stage in ("REQUESTED", "COST_RESOLVED", "DATA_LOADED"):
            events = self.mutated(lambda e: e[1].update(stage=stage))
            problems = [p for p in self.check(events) if p.code == "STAGE_INCONSISTENT"]
            self.assertEqual([(p.event_index, p.pointer) for p in problems], [(1, "/stage")])


class ConsistencyTests(_Recorded):
    def test_cost_bases_follow_the_run_family_rules(self):
        def run(requested, cost):
            start = dict(self.events[0], cost_bps_requested=requested)
            event = copy.deepcopy(self.events[1])
            event["cost"].update(cost)
            return codes(payload.check_event(event, prior=[start]))

        valid = [
            (None, {"basis": "table", "cost_bps": 5.0, "floor_bp": 5.0, "withheld": False}),
            (6.0, {"basis": "typed_at_or_above_table", "cost_bps": 6.0, "floor_bp": 5.0, "withheld": False}),
            (5.0, {"basis": "typed_at_or_above_table", "cost_bps": 5.0, "floor_bp": 5.0, "withheld": False}),
            (4.0, {"basis": "sensitivity_below_table", "cost_bps": 4.0, "floor_bp": 5.0, "withheld": True}),
            (4.0, {"basis": "no_cost_row", "cost_bps": 4.0, "floor_bp": None, "withheld": True}),
        ]
        for requested, cost in valid:
            with self.subTest(basis=cost["basis"], requested=requested):
                self.assertEqual(run(requested, cost), set())
        broken = [
            (6.0, {"basis": "table", "cost_bps": 5.0, "floor_bp": 5.0, "withheld": False}),
            (None, {"basis": "table", "cost_bps": 5.0, "floor_bp": 5.0, "withheld": True}),
            (4.0, {"basis": "typed_at_or_above_table", "cost_bps": 4.0, "floor_bp": 5.0, "withheld": False}),
            (6.0, {"basis": "typed_at_or_above_table", "cost_bps": 7.0, "floor_bp": 5.0, "withheld": False}),
            (4.0, {"basis": "sensitivity_below_table", "cost_bps": 4.0, "floor_bp": 5.0, "withheld": False}),
            (5.0, {"basis": "sensitivity_below_table", "cost_bps": 5.0, "floor_bp": 5.0, "withheld": True}),
            (None, {"basis": "sensitivity_below_table", "cost_bps": 4.0, "floor_bp": 5.0, "withheld": True}),
            (4.0, {"basis": "no_cost_row", "cost_bps": 4.0, "floor_bp": 5.0, "withheld": True}),
            (4.0, {"basis": "no_cost_row", "cost_bps": 4.0, "floor_bp": None, "withheld": False}),
        ]
        for requested, cost in broken:
            with self.subTest(basis=cost["basis"], requested=requested, cost=cost):
                self.assertEqual(run(requested, cost), {"COST_INCONSISTENT"})

    def test_nonfinite_floor_is_named_not_read_as_no_cost_row(self):
        event = copy.deepcopy(self.events[1])
        event["cost"].update(floor_bp=float("inf"))
        found = payload.check_event(event, prior=self.events[:1])
        self.assertEqual([(p.code, p.pointer) for p in found], [("NONFINITE_VALUE", "/cost/floor_bp")])

    def test_planned_null_only_when_cost_cannot_be_resolved(self):
        start = dict(self.events[0], planned=None, cost_bps_requested=4.0)
        self.assertEqual([(p.code, p.pointer) for p in payload.check_event(start)],
                         [("KEYS_INCONSISTENT", "/planned")])
        start = dict(self.events[0], planned=None)
        self.assertEqual(payload.check_event(start), [])
        event = dict(self.events[1], keys_changed_by_symbol_resolution=True)
        found = [(p.code, p.pointer) for p in payload.check_event(event, prior=[start])]
        self.assertEqual(found, [("KEYS_INCONSISTENT", "/registered")])

    def test_keys_must_follow_grid_positions_and_rebuild(self):
        start = dict(self.events[0], planned=list(reversed(PLANNED)))
        self.assertEqual(codes(payload.check_event(start)), {"KEYS_INCONSISTENT"})
        start = dict(self.events[0], planned=PLANNED[:1])
        self.assertEqual(codes(payload.check_event(start)), {"KEYS_INCONSISTENT"})
        # Resolution changes the symbols: keys_changed must then be true.
        resolved = lab_config_ids(RULE[0], RULE[1], ["TST.X", "DMO"], GRID, FLOOR)
        event = copy.deepcopy(self.events[1])
        event.update(registered=resolved, symbols_resolved=["TST.X", "DMO"])
        event["per_symbol"][0]["symbol"] = "TST.X"
        found = codes(payload.check_event(event, prior=self.events[:1],
                                          evidence=payload.Evidence(key_rule=RULE)))
        self.assertEqual(found, {"KEYS_INCONSISTENT"})
        event["keys_changed_by_symbol_resolution"] = True
        self.assertEqual(payload.check_event(event, prior=self.events[:1],
                                             evidence=payload.Evidence(key_rule=RULE)), [])
        found = payload.check_event(event, prior=self.events[:1],
                                    evidence=payload.Evidence(key_rule=("other_rule", False)))
        self.assertEqual([(p.code, p.pointer) for p in found],
                         [("KEYS_REBUILD_MISMATCH", "/registered")])

    def test_span_sessions_and_alignment(self):
        cases = [
            (lambda e: e.update(span=[DATES[-1], DATES[0]]), "/span"),
            (lambda e: e.update(sessions=71), "/sessions"),
            (lambda e: e["per_symbol"][0].update(first="2020-02-01"), "/per_symbol/0"),
            (lambda e: e["per_symbol"][1].update(sessions=69), "/per_symbol/1/sessions"),
            (lambda e: e["per_symbol"][0].update(first="2020-05-01"), "/per_symbol/0"),
        ]
        for change, pointer in cases:
            with self.subTest(pointer=pointer):
                event = copy.deepcopy(self.events[1])
                change(event)
                found = [(p.code, p.pointer) for p in payload.check_event(event, prior=self.events[:1])]
                self.assertIn(("SPAN_INCONSISTENT", pointer), found)
        event = dict(copy.deepcopy(self.events[1]), span=[DATES[0], DATES[0]], sessions=2)
        found = [(p.code, p.pointer) for p in payload.check_event(event, prior=self.events[:1])]
        self.assertIn(("SPAN_INCONSISTENT", "/sessions"), found)

    def test_synthetic_flag_and_ledger_skip(self):
        event = copy.deepcopy(self.events[1])
        event["per_symbol"][1]["source"] = "SYNTHETIC"
        self.assertEqual([(p.code, p.pointer) for p in payload.check_event(event, prior=self.events[:1])],
                         [("FLAG_INCONSISTENT", "/synthetic")])
        event["synthetic"] = True
        self.assertEqual(payload.check_event(event, prior=self.events[:1]), [])
        prior = [self.events[0], event]
        close = dict(self.events[2], skipped="synthetic", rows=[], rows_after=1, bytes_after=120,
                     hash_after="c" * 32)
        self.assertEqual(payload.check_event(close, prior=prior), [])
        close = dict(self.events[2])
        self.assertEqual({(p.code, p.pointer) for p in payload.check_event(close, prior=prior)},
                         {("FLAG_INCONSISTENT", "/rows")})
        close = dict(self.events[2], skipped="synthetic", rows=[], rows_after=1, bytes_after=120,
                     hash_after="c" * 32)
        found = {(p.code, p.pointer) for p in payload.check_event(close, prior=self.events[:2])}
        self.assertEqual(found, {("FLAG_INCONSISTENT", "/skipped")})

    def test_holdout_boundary_is_supplied_not_built_in(self):
        later = tuple((date(2026, 12, 1) + timedelta(days=i)).isoformat() for i in range(70))
        event = copy.deepcopy(self.events[1])
        event.update(span=[later[0], later[-1]])
        for item in event["per_symbol"]:
            item.update(first=later[0], last=later[-1])
        self.assertEqual(payload.check_event(event, prior=self.events[:1]), [])
        found = payload.check_event(event, prior=self.events[:1], holdout_start=HOLDOUT)
        self.assertEqual([(p.code, p.pointer) for p in found], [("FLAG_INCONSISTENT", "/holdout_touched")])
        event["holdout_touched"] = True
        self.assertEqual(payload.check_event(event, prior=self.events[:1], holdout_start=HOLDOUT), [])
        self.assertEqual(payload.check_event(event, prior=self.events[:1], holdout_start="2027-02-08"), [])
        self.assertNotIn("2027", inspect.getsource(payload))

    def test_panel_evidence_labels_and_order(self):
        reordered = payload.Evidence(panel=(DATES[::-1], list(RESOLVED), CLOSES[::-1].copy()))
        found = {(p.code, p.pointer) for p in payload.check_event(self.events[1], prior=self.events[:1],
                                                                   evidence=reordered)}
        self.assertEqual(found, {("DATA_MISMATCH", "/data_md5"), ("DATA_MISMATCH", "/span")})
        repeated = payload.Evidence(panel=((DATES[0],) + DATES[:-2] + (DATES[-1],), list(RESOLVED), CLOSES))
        found = [(p.code, p.pointer, p.message) for p in payload.check_event(
            self.events[1], prior=self.events[:1], evidence=repeated)]
        self.assertEqual([f[:2] for f in found], [("DATA_MISMATCH", "/data_md5"), ("DATA_MISMATCH", "/span")])
        self.assertIn("increase strictly", found[1][2])
        short = payload.Evidence(panel=(DATES[:-1], ["DMO", "TST"], CLOSES[:-1].copy()))
        found = {p.pointer for p in payload.check_event(self.events[1], prior=self.events[:1],
                                                        evidence=short)}
        self.assertEqual(found, {"/data_md5", "/span", "/sessions", "/symbols_resolved"})

    def test_series_day_column_and_shape(self):
        def series_case(array):
            event = copy.deepcopy(self.events[2])
            event["series_ref"].update(sha256=series_sha256(array), shape=list(array.shape))
            return {(p.code, p.pointer) for p in payload.check_event(
                event, prior=self.events[:2], evidence=payload.Evidence(series=array))}

        self.assertEqual(series_case(SERIES), set())
        late = SERIES.copy()
        late[-1, 0] = day_number(DATES[-1]) + 1
        self.assertEqual(series_case(late), {("SERIES_MISMATCH", "/series_ref")})
        unordered = SERIES.copy()
        unordered[[0, 1], 0] = unordered[[1, 0], 0]
        self.assertEqual(series_case(unordered), {("SERIES_MISMATCH", "/series_ref")})
        repeated = SERIES.copy()
        repeated[1, 0] = repeated[0, 0]
        self.assertEqual(series_case(repeated), {("SERIES_MISMATCH", "/series_ref")})
        fractional = SERIES.copy()
        fractional[3, 0] += 0.5
        self.assertEqual(series_case(fractional), {("SERIES_MISMATCH", "/series_ref")})
        wide = np.column_stack([SERIES, SERIES[:, 1]])
        self.assertEqual(series_case(wide), {("SERIES_INCONSISTENT", "/series_ref/shape")})
        event = copy.deepcopy(self.events[2])
        event["series_ref"]["shape"] = [71, 3]
        self.assertEqual({(p.code, p.pointer) for p in payload.check_event(event, prior=self.events[:2])},
                         {("SERIES_INCONSISTENT", "/series_ref/shape")})
        event = dict(copy.deepcopy(self.events[2]), series_error={"type": "OSError", "message": "x"})
        self.assertEqual({p.code for p in payload.check_event(event, prior=self.events[:2])},
                         {"SERIES_INCONSISTENT"})
        event = dict(copy.deepcopy(self.events[2]), series_ref=None,
                     series_error={"type": "OSError", "message": "x"})
        self.assertEqual(payload.check_event(event, prior=self.events[:2]), [])

    def test_stage_rules_of_the_closing_progress(self):
        failed = {"stage": "WALK_FORWARD_DONE", "displayed": False, "stats": {"sharpe": 1.0}}
        event = dict({k: v for k, v in self.events[2].items() if k in ("schema", "event", "run_id",
                      "recorded_utc", "writer")}, **failed)
        found = {(p.code, p.pointer) for p in payload.check_event(event, prior=self.events[:2])}
        self.assertEqual(found, {("STAGE_INCONSISTENT", "/stats")})
        event = dict(event, stage="DATA_LOADED", stats=None, per_config=[], series_ref={
            "sha256": "0" * 64, "shape": [0, 1], "columns": []})
        found = {(p.code, p.pointer) for p in payload.check_event(event, prior=self.events[:1])}
        self.assertEqual(found, {("STAGE_INCONSISTENT", "/per_config"),
                                 ("STAGE_INCONSISTENT", "/series_ref")})
        event = copy.deepcopy(self.events[2])
        event["oos_moments"]["T_full"] = 71
        self.assertEqual({(p.code, p.pointer) for p in payload.check_event(event, prior=self.events[:2])},
                         {("COUNTS_INCONSISTENT", "/oos_moments/T_full")})
        event = copy.deepcopy(self.events[2])
        event["per_config"].reverse()
        self.assertEqual({(p.code, p.pointer) for p in payload.check_event(event, prior=self.events[:2])},
                         {("KEYS_INCONSISTENT", "/per_config")})
        event = dict(self.events[2], stage="SCORED")
        found = {(p.code, p.pointer) for p in payload.check_event(event, prior=self.events[:2])}
        self.assertEqual(found, {("STAGE_INCONSISTENT", "/stage")})
        event = {k: v for k, v in self.events[2].items() if k != "existing"}
        found = {(p.code, p.pointer) for p in payload.check_event(event, prior=self.events[:2])}
        self.assertEqual(found, {("FIELD_MISSING", "/existing")})
        event = dict(self.events[2])
        found = {(p.code, p.pointer) for p in payload.check_event(event, prior=self.events[:1])}
        self.assertIn(("ORDER_INVALID", "/displayed"), found)

    def test_existing_verdict_record_is_checked_not_changed(self):
        cases = [
            ({"withheld": True}, {"/existing/displayed_as", "/existing/withheld"}),
            ({"displayed_as": "PASS"}, {"/existing/displayed_as"}),
            ({"withheld": True, "displayed_as": "WITHHELD"}, {"/existing/withheld"}),
        ]
        for change, pointers in cases:
            with self.subTest(change=change):
                event = copy.deepcopy(self.events[2])
                event["existing"].update(change)
                before = copy.deepcopy(event)
                found = {(p.code, p.pointer) for p in payload.check_event(event, prior=self.events[:2])}
                self.assertEqual(found, {("EXISTING_INCONSISTENT", p) for p in pointers})
                self.assertEqual(event, before)

    def test_existing_withheld_may_be_run_family_text(self):
        # run_family's withheld is "" or a sentence; its truthiness is the flag.
        sentence = "No PASS / REJECT: 4 bp per side is below QUANTGEN's table rate"
        cases = [
            ({"withheld": ""}, set()),
            ({"withheld": sentence, "displayed_as": "WITHHELD"}, {("EXISTING_INCONSISTENT", "/existing/withheld")}),
            ({"withheld": sentence}, {("EXISTING_INCONSISTENT", "/existing/withheld"),
                                      ("EXISTING_INCONSISTENT", "/existing/displayed_as")}),
            ({"withheld": None}, {("FIELD_INVALID", "/existing/withheld")}),
            ({"withheld": 1}, {("FIELD_INVALID", "/existing/withheld")}),
        ]
        for change, expected in cases:
            with self.subTest(change=change):
                event = copy.deepcopy(self.events[2])
                event["existing"].update(change)
                found = {(p.code, p.pointer) for p in payload.check_event(event, prior=self.events[:2])}
                self.assertEqual(found, expected)
        # A withheld run: the cost block says withheld, the Lab's sentence agrees.
        start = dict(self.events[0], cost_bps_requested=4.0)
        progress = copy.deepcopy(self.events[1])
        progress["cost"].update(basis="sensitivity_below_table", cost_bps=4.0, withheld=True)
        event = copy.deepcopy(self.events[2])
        event["existing"].update(withheld=sentence, displayed_as="WITHHELD")
        self.assertEqual(payload.check_event(event, prior=[start, progress]), [])
        event["existing"].update(withheld="")
        found = {(p.code, p.pointer) for p in payload.check_event(event, prior=[start, progress])}
        self.assertEqual(found, {("EXISTING_INCONSISTENT", "/existing/withheld"),
                                 ("EXISTING_INCONSISTENT", "/existing/displayed_as")})

    def test_ledger_link_rules(self):
        cases = [
            ({"bytes_after": 100}, "/bytes_after"),
            ({"rows_after": 0}, "/rows_after"),
            ({"bytes_after": 120, "rows_after": 3}, "/rows_after"),
            ({"bytes_after": 120, "rows_after": 1, "rows": []}, "/hash_after"),
            ({"skipped": "not reached"}, "/skipped"),
        ]
        for change, pointer in cases:
            with self.subTest(change=change):
                event = dict(copy.deepcopy(self.events[2]), **change)
                found = {(p.code, p.pointer) for p in payload.check_event(event, prior=self.events[:2])}
                self.assertIn(("LEDGER_LINK_INCONSISTENT", pointer), found)
        event = dict(copy.deepcopy(self.events[2]), interleaved=True, rows_after=9)
        self.assertEqual(payload.check_event(event, prior=self.events[:2]), [])
        # Two grid points with one config_id append one ledger row, not two.
        event = copy.deepcopy(self.events[2])
        event["rows"][1]["config_id"] = event["rows"][0]["config_id"]
        event["rows_after"] = 2
        self.assertEqual({p.code for p in payload.check_event(event, prior=self.events[:2])},
                         {"KEYS_INCONSISTENT"})

    def test_post_run_events_name_registered_keys_only(self):
        event = copy.deepcopy(self.events[3])
        event["fingerprints"][0]["theta_index"] = 1
        found = {(p.code, p.pointer) for p in payload.check_event(event, prior=self.events[:3])}
        self.assertEqual(found, {("KEYS_INCONSISTENT", "/fingerprints/0")})
        event = copy.deepcopy(self.events[4])
        event["classes"][0]["theta_index"] = 7
        found = {(p.code, p.pointer) for p in payload.check_event(event, prior=self.events[:4])}
        self.assertEqual(found, {("KEYS_INCONSISTENT", "/classes/0")})
        found = {p.code for p in payload.check_event(self.events[3], prior=self.events[:2])}
        self.assertEqual(found, {"ORDER_INVALID"})

    def test_finished_status_rules(self):
        cases = [
            ({"status": "COMPLETED", "displayed": False}, {"/status", "/displayed"}),
            ({"status": "FAILED_BEFORE_STATS"}, {"/status"}),
            ({"stage_reached": "SCORED"}, {"/stage_reached", "/status"}),
            ({"duration_s": 3.0}, {"/duration_s"}),
        ]
        for change, pointers in cases:
            with self.subTest(change=change):
                event = dict(self.events[5], **change)
                found = payload.check_event(event, prior=self.events[:5])
                self.assertEqual({p.code for p in found}, {"FINISHED_INCONSISTENT"})
                self.assertEqual({p.pointer for p in found}, pointers)
        event = dict(self.events[5], status="FAILED_AFTER_STATS",
                     error={"type": "ValueError", "message": "x"})
        self.assertEqual(payload.check_event(event, prior=self.events[:5]), [])
        # A run closed at PNL_COMPUTED failed after statistics, never before.
        base = {k: self.events[2][k] for k in ("schema", "event", "run_id", "recorded_utc", "writer")}
        prior = list(self.events[:2]) + [dict(base, stage="PNL_COMPUTED", displayed=False)]
        event = dict(self.events[5], stage_reached="PNL_COMPUTED", displayed=False,
                     status="FAILED_AFTER_STATS")
        self.assertEqual(payload.check_event(event, prior=prior), [])
        found = payload.check_event(dict(event, status="FAILED_BEFORE_STATS"), prior=prior)
        self.assertEqual([(p.code, p.pointer) for p in found], [("FINISHED_INCONSISTENT", "/status")])

    def test_run_id_time_and_family_segment(self):
        start = dict(self.events[0], run_id="LAB-20261201T030406Z-E1-0123abcd")
        self.assertEqual([(p.code, p.pointer) for p in payload.check_event(start)],
                         [("RUN_ID_MISMATCH", "/run_id")])
        start = dict(self.events[0], run_id="LAB-20261201T030405Z-E2-0123abcd")
        self.assertEqual([(p.code, p.pointer) for p in payload.check_event(start)],
                         [("RUN_ID_MISMATCH", "/family_id")])


class RuleTests(_Recorded):
    """One rule at a time: each change to the valid run must give exactly that finding."""

    def found(self, event, prior, **kwargs):
        return [(p.code, p.pointer, p.message)
                for p in payload.check_event(event, prior=prior, **kwargs)]

    def envelope(self, index):
        return {k: self.events[index][k] for k in ("schema", "event", "run_id", "recorded_utc", "writer")}

    def test_event_order_rules(self):
        e = self.events
        late_pnl = dict(e[1], recorded_utc=e[2]["recorded_utc"])
        finished_at_pnl = dict(e[5], stage_reached="PNL_COMPUTED", displayed=False,
                               status="FAILED_AFTER_STATS")
        cases = [
            (e[0], e[:1], "STARTED must be the first event of its run"),
            (e[1], (), "PROGRESS before STARTED"),
            (e[2], e[:3], "second closing PROGRESS of the run"),
            (late_pnl, [e[0], e[2]], "PNL_COMPUTED PROGRESS after the closing PROGRESS"),
            (e[4], e[:2], "SHADOW needs the closing PROGRESS"),
            (finished_at_pnl, e[:2], "FINISHED needs the closing PROGRESS"),
        ]
        for event, prior, message in cases:
            with self.subTest(message=message):
                self.assertEqual(self.found(event, prior), [("ORDER_INVALID", "", message)])

    def test_closing_stage_cannot_decrease(self):
        event = dict(self.envelope(2), stage="DATA_LOADED", displayed=False)
        self.assertEqual(self.found(event, self.events[:2]),
                         [("ORDER_INVALID", "/stage", "PROGRESS stage decreases")])
        self.assertEqual(self.found(dict(event, stage="PNL_COMPUTED"), self.events[:2]), [])

    def test_failed_statuses(self):
        event = dict(self.events[5], status="FAILED_AFTER_STATS")
        self.assertEqual(self.found(event, self.events[:5]),
                         [("FINISHED_INCONSISTENT", "/status",
                           "a displayed run without error and abort is COMPLETED")])
        # A run closed below PNL_COMPUTED failed before statistics, never after.
        prior = [self.events[0], dict(self.envelope(2), stage="DATA_LOADED", displayed=False)]
        event = dict(self.events[5], stage_reached="DATA_LOADED", displayed=False,
                     status="FAILED_BEFORE_STATS", error={"type": "ValueError", "message": "x"})
        self.assertEqual(self.found(event, prior), [])
        self.assertEqual(self.found(dict(event, status="FAILED_AFTER_STATS"), prior),
                         [("FINISHED_INCONSISTENT", "/status",
                           "FAILED_AFTER_STATS needs PNL_COMPUTED or later")])

    def test_ledger_rows_cannot_shrink(self):
        event = dict(copy.deepcopy(self.events[2]), interleaved=True, rows_before=3, rows_after=2)
        self.assertEqual(self.found(event, self.events[:2]),
                         [("LEDGER_LINK_INCONSISTENT", "/rows_after",
                           "the ledger is append-only: rows cannot shrink")])

    def test_planned_keys_are_rebuilt_with_a_typed_cost(self):
        rule = payload.Evidence(key_rule=RULE)
        start = dict(self.events[0], cost_bps_requested=6.0,
                     planned=lab_config_ids(RULE[0], RULE[1], TYPED, GRID, 6.0))
        self.assertEqual(self.found(start, (), evidence=rule), [])
        # Built at the table rate instead of the typed cost.
        self.assertEqual(self.found(dict(start, planned=copy.deepcopy(PLANNED)), (), evidence=rule),
                         [("KEYS_REBUILD_MISMATCH", "/planned",
                           "differs from run_registry_keys.lab_config_ids on the recorded inputs")])
        # Without a typed cost the table rate is not in STARTED: planned is not rebuilt.
        other = lab_config_ids(RULE[0], RULE[1], TYPED, GRID, 9.0)
        self.assertEqual(self.found(dict(self.events[0], planned=other), (), evidence=rule), [])

    def test_both_source_digests_match_the_supplied_source(self):
        source = payload.Evidence(fn_source=SOURCE)
        self.assertNotEqual(self.events[0]["fn_source_sha256"], self.events[0]["fn_source_sha256_raw"])
        for name in ("fn_source_sha256", "fn_source_sha256_raw"):
            with self.subTest(name=name):
                start = dict(self.events[0], **{name: "0" * 64})
                self.assertEqual(self.found(start, (), evidence=source),
                                 [("SOURCE_HASH_MISMATCH", "/" + name, "differs from the supplied source")])

    def test_files_name_exactly_the_seven_q12_paths(self):
        files = self.events[0]["files"]
        missing = {p: d for p, d in files.items() if p != "core/quant/risk.py"}
        extra = {**files, "core/quant/other.py": files["core/quant/risk.py"]}
        for value in (missing, extra):
            with self.subTest(paths=len(value)):
                self.assertEqual(self.found(dict(self.events[0], files=value), ()),
                                 [("FIELD_INVALID", "/files", "must name exactly the seven Q12 paths")])

    def test_series_shape_matches_the_supplied_array(self):
        event = copy.deepcopy(self.events[2])
        event["series_ref"]["shape"] = [68, 3]
        self.assertEqual(self.found(event, self.events[:2], evidence=payload.Evidence(series=SERIES)),
                         [("SERIES_MISMATCH", "/series_ref/shape", "differs from the supplied array's shape")])

    def test_series_error_shape(self):
        for value in ({"type": "OSError"}, "disk full", {"type": "OSError", "message": 1}):
            with self.subTest(value=value):
                event = dict(copy.deepcopy(self.events[2]), series_ref=None, series_error=value)
                self.assertEqual(self.found(event, self.events[:2]),
                                 [("FIELD_INVALID", "/series_error",
                                   "series_error must be {type, message} strings")])


class OutageTests(_Recorded):
    def record(self, **changes):
        base = {"recorded_utc": stamp(AT + timedelta(seconds=3)), "run_id": self.run_id,
                "family_id": "E1", "symbols_typed": list(TYPED), "stage": "DISPLAYED",
                "error": {"hook": "fixture", "type": "OSError", "message": "fixture"}}
        base.update(changes)
        return base

    def found(self, *outages):
        return [(p.code, p.outage_index, p.pointer) for p in self.check(self.events, outages=list(outages))]

    def test_window_is_inclusive_from_started_to_finished(self):
        finished = self.events[5]["recorded_utc"]
        self.assertEqual(self.found(self.record(recorded_utc=self.events[0]["recorded_utc"])), [])
        self.assertEqual(self.found(self.record(recorded_utc=finished)), [])
        self.assertEqual(self.found(self.record(recorded_utc=stamp(AT - timedelta(microseconds=1)))),
                         [("OUTAGE_OUTSIDE_RUN", 0, "/recorded_utc")])
        after = stamp(AT + timedelta(seconds=5, microseconds=1))
        self.assertEqual(self.found(self.record(recorded_utc=after)),
                         [("OUTAGE_OUTSIDE_RUN", 0, "/recorded_utc")])

    def test_unplaceable_and_foreign_records_are_skipped(self):
        early = stamp(AT - timedelta(days=1))
        self.assertEqual(self.found(self.record(recorded_utc=None)), [])
        # A null time skips only the window check; the record's other checks apply.
        self.assertEqual(self.found(self.record(recorded_utc=None, family_id="E2", stage="REQUESTED")),
                         [("OUTAGE_INCONSISTENT", 0, "/family_id"), ("OUTAGE_INCONSISTENT", 0, "/stage")])
        self.assertEqual(self.found(self.record(run_id=None, recorded_utc=early)), [])
        self.assertEqual(self.found(self.record(run_id=None, recorded_utc=early, family_id="E2")), [])
        other = "LAB-20261201T030405Z-E1-ffffffff"
        self.assertEqual(self.found(self.record(run_id=other, recorded_utc=early)), [])

    def test_time_must_be_aware_utc(self):
        for text in ("2026-12-01T12:04:05+09:00", "2026-12-01T03:04:06", "2026-12-01T03:04:06+09:00Z"):
            with self.subTest(text=text):
                self.assertEqual(self.found(self.record(recorded_utc=text)),
                                 [("OUTAGE_INCONSISTENT", 0, "/recorded_utc")])

    def test_identity_stage_and_count_agree_with_the_run(self):
        self.assertEqual(self.found(self.record(family_id="E2")),
                         [("OUTAGE_INCONSISTENT", 0, "/family_id")])
        self.assertEqual(self.found(self.record(symbols_typed=["OTHER"])),
                         [("OUTAGE_INCONSISTENT", 0, "/symbols_typed")])
        self.assertEqual(self.found(self.record(stage="SCORED")),
                         [("OUTAGE_INCONSISTENT", 0, "/stage")])
        self.assertEqual(self.found(self.record(), self.record()),
                         [("OUTAGE_INCONSISTENT", 1, "")])


class ArgumentTests(_Recorded):
    def test_unusable_arguments_raise_payload_check_error(self):
        calls = [
            lambda: payload.check_event(self.events[0], evidence={"panel": None}),
            lambda: payload.check_event(self.events[0], evidence=payload.Evidence(panel=(DATES,))),
            lambda: payload.check_event(self.events[0], evidence=payload.Evidence(
                panel=(DATES, RESOLVED, CLOSES.astype(np.float32)))),
            lambda: payload.check_event(self.events[0], evidence=payload.Evidence(
                series=SERIES.astype(np.float32))),
            lambda: payload.check_event(self.events[0], evidence=payload.Evidence(fn_source=b"x")),
            lambda: payload.check_event(self.events[0], evidence=payload.Evidence(files={"x.py": b""})),
            lambda: payload.check_event(self.events[0], evidence=payload.Evidence(
                files={"core/quant/risk.py": "text"})),
            lambda: payload.check_event(self.events[0], evidence=payload.Evidence(files=[1])),
            lambda: payload.check_event(self.events[0], evidence=payload.Evidence(key_rule=("x", 0))),
            lambda: payload.check_event(self.events[0], holdout_start="2027-13-01"),
            lambda: payload.check_event(self.events[1], prior=self.events[0]),
            lambda: payload.check_event(self.events[1], prior=[{"event": "STARTED"}]),
            lambda: payload.check_run(self.events[0]),
            lambda: payload.check_run(self.events, outages=["record"]),
        ]
        for index, call in enumerate(calls):
            with self.subTest(index=index):
                with self.assertRaises(payload.PayloadCheckError):
                    call()

    def test_unreadable_payloads_are_problems_not_errors(self):
        for event in ("text", {"event": "STARTED"}, dict(self.events[0], extra=1),
                      dict(self.events[0], grid={1, 2})):
            with self.subTest(event=type(event).__name__):
                self.assertEqual(codes(payload.check_event(event)), {"ENVELOPE_INVALID"})
        for value in ([], {}, 1.5, ["x"]):
            with self.subTest(value=value):
                found = payload.check_event(dict(self.events[0], intent=value))
                self.assertEqual([(p.code, p.pointer) for p in found], [("FIELD_INVALID", "/intent")])

    def test_constants_agree_with_recorder_codec_and_fold(self):
        self.assertEqual(payload.SOURCE_PATHS, recorder.SOURCE_PATHS)
        self.assertEqual(payload.STARTED_FIELDS, recorder.START_FIELDS)
        self.assertEqual(payload.PNL_FIELDS, recorder._PNL_FIELDS)
        self.assertEqual(payload.CLOSING_FIELDS, recorder._CLOSING_FIELDS)
        self.assertEqual(payload.FINISHED_FIELDS, codec._FIELDS["FINISHED"])
        self.assertEqual(payload.STARTED_FIELDS, codec._FIELDS["STARTED"])
        self.assertLessEqual(payload.PNL_FIELDS | payload.CLOSING_FIELDS, codec._FIELDS["PROGRESS"])


class RecorderWiringTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def harness(self, name, check=None):
        (self.root / name).mkdir()
        return Harness(self.root / name, check=check)

    def test_default_has_no_check_and_constructor_calls_nothing(self):
        plain = self.harness("plain")
        self.assertEqual(plain.rec.payload_problems, ())
        calls = []
        self.harness("spy", check=lambda *a, **k: calls.append(a) or [])
        self.assertEqual(calls, [])
        self.assertEqual(list((self.root / "spy").iterdir()), [])
        with self.assertRaises(recorder.RecorderError):
            self.harness("bad", check="check")

    def test_valid_payloads_record_identical_bytes_and_fold(self):
        inputs = {"request": request(), "pnl": pnl(), "closing": closing(),
                  "fingerprint": fingerprint(), "shadow": shadow()}
        originals = copy.deepcopy(inputs)
        plain, checked = self.harness("plain"), self.harness("checked", check=CHECK)
        self.assertEqual(plain.full_run(copy.deepcopy(inputs)), [True] * 6)
        self.assertEqual(checked.full_run(inputs), [True] * 6)
        self.assertEqual(checked.path.read_bytes(), plain.path.read_bytes())
        self.assertEqual(inputs, originals)
        self.assertEqual((checked.outages, checked.rec.payload_problems, checked.rec.errors),
                         ([], (), ()))
        as_of = AT + timedelta(hours=7)
        self.assertEqual(fold_runs(checked.rows(), as_of=as_of), fold_runs(plain.rows(), as_of=as_of))
        self.assertEqual(fold_runs(checked.rows(), as_of=as_of).runs[0].effective_status, "COMPLETED")

    def test_named_problem_refuses_the_append_and_fails_closed(self):
        checked = self.harness("checked", check=CHECK)
        bad = pnl()
        bad["sessions"] = 71
        before = copy.deepcopy(bad)
        self.assertTrue(checked.rec.started(request()))
        self.assertFalse(checked.rec.pnl_computed(bad))
        self.assertEqual(bad, before)
        self.assertEqual(checked.rec.state, "DISABLED")
        self.assertEqual([e["event"] for e in checked.rows()], ["STARTED"])
        self.assertEqual({p.code for p in checked.rec.payload_problems},
                         {"SPAN_INCONSISTENT", "DATA_MISMATCH"})
        [outage] = checked.outages
        self.assertEqual(outage["stage"], "PNL_COMPUTED")
        self.assertEqual(outage["run_id"], checked.rec.run_id)
        self.assertEqual(outage["error"], {"hook": "pnl_computed", "type": "RecorderError",
                                           "message": "Payload check: DATA_MISMATCH, SPAN_INCONSISTENT"})
        self.assertFalse(checked.rec.finish())
        self.assertEqual(len(checked.rows()), 1)
        # The recorder's own outage record sits inside the run window.
        self.assertEqual(payload.check_run(checked.rows(), outages=checked.outages), [])
        # Folded after six hours with that outage record: counted, never dropped.
        record = fold_runs(checked.rows(), as_of=AT + timedelta(hours=7),
                           outage_run_ids=frozenset({checked.rec.run_id})).runs[0]
        self.assertEqual((record.effective_status, record.flags, record.keys_source),
                         ("FAILED_AFTER_STATS", ("REGISTERED_KEYS_MISSING", "STAGE_UNKNOWN"), "planned"))

    def test_refused_started_is_not_counted(self):
        # A refused STARTED writes no registry event and an outage record with a
        # null run ID. Counts never read the outage file, so the run is missing
        # from TOTAL and N_raw: fail open for counting (owner question 1).
        unsourced = request()
        unsourced["fn_source_sha256"] = "0" * 64
        unplanned = dict(request(), planned=None, cost_bps_requested=6.0)
        cases = [("source", unsourced, "SOURCE_HASH_MISMATCH"), ("planned", unplanned, "KEYS_INCONSISTENT")]
        for name, metadata, code in cases:
            with self.subTest(case=name):
                checked = self.harness(name, check=CHECK)
                self.assertFalse(checked.rec.started(metadata))
                self.assertEqual(({p.code for p in checked.rec.payload_problems}, checked.rec.state),
                                 ({code}, "DISABLED"))
                self.assertFalse(checked.path.exists())
                [outage] = checked.outages
                self.assertEqual((outage["run_id"], outage["stage"], outage["error"]["message"]),
                                 (None, "REQUESTED", "Payload check: " + code))
                fold = fold_runs([], as_of=AT + timedelta(hours=7))
                self.assertEqual((fold.runs, dict(fold.total_by_family)), ((), {}))
                # check_run cannot tie a null run ID to any run either.
                self.assertEqual(payload.check_run([], outages=checked.outages), [])
                self.assertFalse(checked.rec.finish())
                self.assertFalse(checked.path.exists())

    def test_lab_withheld_text_is_recorded_with_the_check_on(self):
        inputs = {"request": request(), "pnl": pnl(), "closing": closing(),
                  "fingerprint": fingerprint(), "shadow": shadow()}
        inputs["closing"]["existing"]["withheld"] = ""
        plain, checked = self.harness("plain"), self.harness("checked", check=CHECK)
        self.assertEqual(plain.full_run(copy.deepcopy(inputs)), [True] * 6)
        self.assertEqual(checked.full_run(inputs), [True] * 6)
        self.assertEqual(checked.path.read_bytes(), plain.path.read_bytes())
        self.assertEqual((checked.outages, checked.rec.payload_problems), ([], ()))

    def test_check_gets_copies_of_caller_payloads_only(self):
        seen = []

        def spy(event, *, prior):
            seen.append((event["event"], event.get("stage"), [p.get("event") for p in prior]))
            event["run_id"] = "LAB-20000101T000000Z-X-00000000"
            event.clear()
            for item in prior:
                item.clear()
            return []

        plain, checked = self.harness("plain"), self.harness("spy", check=spy)
        plain.full_run()
        checked.full_run()
        self.assertEqual(checked.path.read_bytes(), plain.path.read_bytes())
        kinds = ["STARTED", "PROGRESS", "PROGRESS", "FINGERPRINT"]
        self.assertEqual(seen, [("STARTED", None, []), ("PROGRESS", "PNL_COMPUTED", kinds[:1]),
                                ("PROGRESS", "DISPLAYED", kinds[:2]), ("FINGERPRINT", None, kinds[:3]),
                                ("SHADOW", None, kinds)])

    def test_finish_built_events_are_not_checked_and_pass_check_run(self):
        seen = []
        checked = self.harness("spy", check=lambda event, *, prior: seen.append(event["event"]) or [])
        self.assertTrue(checked.rec.started(request()))
        self.assertTrue(checked.rec.pnl_computed(pnl()))
        checked.tick()
        self.assertTrue(checked.rec.finish())
        self.assertEqual(seen, ["STARTED", "PROGRESS"])
        rows = checked.rows()
        self.assertEqual([e["event"] for e in rows], ["STARTED", "PROGRESS", "PROGRESS", "FINISHED"])
        self.assertEqual(rows[-1]["status"], "FAILED_AFTER_STATS")
        self.assertEqual(payload.check_run(rows, evidence=EVIDENCE, holdout_start=HOLDOUT), [])

    def test_check_failure_is_contained_like_other_hook_errors(self):
        def broken(event, *, prior):
            raise ValueError("synthetic check failure")

        checked = self.harness("broken", check=broken)
        self.assertFalse(checked.rec.started(request()))
        self.assertFalse(checked.path.exists() and checked.path.read_bytes())
        [outage] = checked.outages
        self.assertEqual(outage["error"]["type"], "ValueError")
        self.assertIsNone(outage["run_id"])
        self.assertEqual(checked.rec.payload_problems, ())

    def test_started_check_sees_each_collision_candidate(self):
        first = self.harness("collide")
        self.assertTrue(first.rec.started(request()))
        seen = []
        tokens = iter(("0123abcd", "89abcdef"))
        second = recorder.DetachedRecorder(
            in_run_store=SingleSegmentStore(first.path, lock_timeout=2),
            after_run_store=SingleSegmentStore(first.path, lock_timeout=10),
            clock=lambda: AT, monotonic=lambda: 0.0, token_source=lambda: next(tokens),
            outage_sink=[].append, writer="synthetic test caller",
            payload_check=lambda event, *, prior: seen.append((event["run_id"], len(prior))) or [])
        self.assertTrue(second.started(request()))
        self.assertEqual([(r[-8:], n) for r, n in seen], [("0123abcd", 0), ("89abcdef", 0)])
        self.assertEqual(second.run_id[-8:], "89abcdef")


class PurityTests(_Recorded):
    def test_static_imports_and_calls(self):
        tree = ast.parse(inspect.getsource(payload))
        allowed = {"__future__", "collections.abc", "dataclasses", "datetime", "math", "re",
                   "numpy", "run_registry_codec", "run_registry_data_hash", "run_registry_fold",
                   "run_registry_keys", "run_registry_series_hash", "run_registry_source_hash"}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                self.assertTrue({a.name for a in node.names} <= allowed)
            if isinstance(node, ast.ImportFrom):
                names = {node.module} if node.module else {a.name for a in node.names}
                self.assertTrue(names <= allowed, names)
            if isinstance(node, ast.Call):
                func = node.func
                name = func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else ""
                self.assertNotIn(name, {"open", "read_text", "read_bytes", "write_text", "write_bytes",
                                        "getenv", "now", "utcnow", "today", "time", "monotonic",
                                        "system", "urlopen", "getsource"})

    def test_every_reported_code_is_a_declared_name(self):
        tree = ast.parse(inspect.getsource(payload))
        used = set()
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "add" and isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "rep"):
                self.assertIsInstance(node.args[0], ast.Constant)
                used.add(node.args[0].value)
        self.assertEqual(used, payload.PROBLEM_CODES)

    def test_runtime_check_does_no_io_or_environment_lookup(self):
        payload.check_run(self.events, evidence=EVIDENCE, holdout_start=HOLDOUT)  # warm caches

        def refuse(*args, **kwargs):
            raise AssertionError("I/O or environment access during a payload check")

        with patch.object(builtins, "open", refuse), patch.object(os, "open", refuse), \
                patch.object(os, "getenv", refuse), patch.object(socket.socket, "connect", refuse):
            self.assertEqual(payload.check_run(self.events, evidence=EVIDENCE, holdout_start=HOLDOUT), [])


if __name__ == "__main__":
    unittest.main()
