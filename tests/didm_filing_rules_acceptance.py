"""DIDM-9/d: the two filing choices (amended filings, filings with several items) as one setting, and what
each value does on the synthetic filings world. The defaults are the earlier behaviour. Which values to
register is an owner question (proposal questions 19 and 20); nothing here is a verdict."""
from __future__ import annotations

import ast
import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from core.didm.credibility import filing_rules as fr
from core.didm.credibility import shock
from core.didm.entities.linker import Linker
from core.didm.llm import schema as s
from core.didm.models import lp
from core.didm.sim import filings as fl
from core.didm.sim import pipeline as pl
from tests.didm_filing_body_acceptance import ReleaseReader

ROOT = Path(__file__).resolve().parents[1]


def decisions(world):
    return [fl.START + timedelta(days=d) for d in range(world.n_days + 1)]


def run(world, rules=None, filings=None, upto=None):
    kw = {} if rules is None else {"rules": rules}
    when = decisions(world) if upto is None else decisions(world)[: upto + 1]
    return pl.run(world.filings if filings is None else filings, linker=Linker(world.aliases), scorer=ReleaseReader(),
                  decisions=when, **kw)


def shocks(world, stages):
    return pl.panel(stages, world.entity_ids, world.n_days + 1)["shock"][1:]


class Defaults(unittest.TestCase):
    def test_the_default_is_the_earlier_behaviour(self):
        self.assertEqual((fr.DEFAULT.amendment, fr.DEFAULT.multi_item), ("count", "primary"))
        self.assertEqual(fr.DEFAULT.version, "filing-rules-count-primary")
        world = fl.build()                                        # the world of DIDM-S2/b, unchanged
        plain, stated = run(world), run(world, fr.FilingRules())
        self.assertEqual((plain.records, plain.cells, plain.event_of), (stated.records, stated.cells, stated.event_of))
        np.testing.assert_allclose(shocks(world, plain), fl.oracle_shocks(world), rtol=0, atol=1e-9)
        self.assertEqual(plain.dropped["amendment"], 0)

    def test_unknown_values_are_refused(self):
        for bad in (dict(amendment="ignore"), dict(multi_item="all"), dict(amendment=None)):
            with self.assertRaises(fr.FilingRuleError):
                fr.FilingRules(**bad)
        world = fl.build(n_firms=5, n_days=40, seed=2, event_rate=0.2)
        with self.assertRaises(pl.PipelineError):
            pl.run(world.filings, linker=Linker(world.aliases), scorer=ReleaseReader(), decisions=decisions(world),
                   rules="drop")


class EveryChoice(unittest.TestCase):
    """40 firms, 300 days; 40% of filings are amended, half of the amendments change the figures, 30% of
    filings report two items. The returns react once to a filing and, on a changed amendment, to the change."""

    @classmethod
    def setUpClass(cls):
        cls.world = fl.build(n_firms=40, n_days=300, seed=5, amendment_share=0.4, revision_share=0.5, multi_item_share=0.3)
        cls.truth = fl.expected_impact(cls.world)
        cls.runs = {(a, m): run(cls.world, fr.FilingRules(a, m)) for a in fr.AMENDMENT for m in fr.MULTI_ITEM}

    def error(self, key):
        got = shocks(self.world, self.runs[key])
        cells = (self.truth != 0) | (got != 0)
        g, w = got[cells], self.truth[cells]
        return float(np.abs(g - w).mean()), float((g @ w) / (g @ g))

    def test_the_world_has_what_the_choices_are_about(self):
        filings = self.world.filings
        first = {f.claim: f for f in filings if not f.amendment}
        amended = [f for f in filings if f.amendment]
        changed = [f for f in amended if f.probs != first[f.claim].probs]
        self.assertGreater(len(amended), 100)
        self.assertTrue(0.3 < len(changed) / len(amended) < 0.7)
        self.assertGreater(sum(len(f.item_rows) == 2 for f in filings), 100)
        self.assertTrue(all(len(f.item_rows) in (1, 2) for f in filings))

    def test_every_combination_gives_the_shocks_that_reading_defines(self):
        for (a, m), stages in self.runs.items():
            np.testing.assert_allclose(shocks(self.world, stages), fl.oracle_shocks(self.world, a, m), rtol=0, atol=1e-9,
                                       err_msg=f"{a} {m}")
            self.assertEqual((stages.rejected_requests, stages.rejected_judgements, stages.rejected_assembly), ({}, {}, {}))

    def test_amendments_count_overstates_drop_misses_changes_only_matches(self):
        mae_count, slope_count = self.error(("count", "primary"))
        mae_drop, slope_drop = self.error(("drop", "primary"))
        mae_changes, slope_changes = self.error(("changes_only", "primary"))
        self.assertLess(mae_changes, 1e-9)                          # exactly what the returns were built from
        self.assertAlmostEqual(slope_changes, 1.0, places=9)
        self.assertGreater(mae_count, 0.05)                         # a repeated amendment adds the news again
        self.assertLess(slope_count, 0.95)                          # so shocks are too large for the same response
        self.assertGreater(mae_drop, 0.05)                          # the changed amendments are missing ...
        self.assertAlmostEqual(slope_drop, 1.0, delta=0.03)         # ... but what remains is the right size
        amendments = sum(f.amendment for f in self.world.filings)
        self.assertEqual(self.runs[("drop", "primary")].dropped["amendment"], amendments)
        self.assertEqual(self.runs[("count", "primary")].dropped["amendment"], 0)
        self.assertEqual(self.runs[("changes_only", "primary")].dropped["amendment"], 0)

    def test_an_unchanged_amendment_adds_nothing_under_changes_only(self):
        first = {f.claim: f for f in self.world.filings if not f.amendment}
        by_event = {e.index: e for e in self.world.events}
        stages = self.runs[("changes_only", "primary")]
        same = changed = 0
        for f in self.world.filings:
            if not f.amendment or len(f.item_rows) != 1:
                continue
            e = by_event[f.claim]
            day = (f.received_at - fl.START).days
            cell = stages.cells[(day + 1, self.world.entity_ids[e.firm], e.event_type)]
            if len(cell.record_ids) != 1:
                continue
            delta = (f.probs[0] - f.probs[1]) - (first[f.claim].probs[0] - first[f.claim].probs[1])
            self.assertAlmostEqual(cell.shock, delta, places=9)
            same += delta == 0
            changed += delta != 0
        self.assertGreater(same, 20)
        self.assertGreater(changed, 20)

    def test_split_gives_one_row_per_item_and_counts_the_release_once_per_item(self):
        primary, split = self.runs[("changes_only", "primary")], self.runs[("changes_only", "split")]
        items = sum(len(f.item_rows) for f in self.world.filings)
        self.assertEqual((len(primary.records), len(split.records)), (len(self.world.filings), items))
        self.assertEqual(len(set(split.origin_of.values())), items)                 # each item its own origin
        self.assertEqual(split.dropped["repeated_origin"], 0)
        mae, slope = self.error(("changes_only", "split"))
        self.assertGreater(mae, 0.05)
        self.assertLess(slope, 0.85)                                # the same release signed twice: shocks too large
        two = next(f for f in self.world.filings if len(f.item_rows) == 2 and not f.amendment)
        event = next(e for e in self.world.events if e.index == two.claim)
        entity = self.world.entity_ids[event.firm]
        whole = [r for r in primary.records if r.record_id == pl.record_id(two.article_id, entity)]
        parts = sorted((r for r in split.records if r.record_id.startswith(two.article_id + ".")), key=lambda r: r.record_id)
        self.assertEqual([r.event_type.value for r in whole], [event.event_type])                   # the priority item
        self.assertEqual({r.event_type.value for r in parts}, {event.event_type, event.secondary_type})
        self.assertEqual({r.direction_probs for r in parts}, {whole[0].direction_probs})            # one text, one direction
        self.assertEqual(len({split.event_of[r.record_id] for r in parts}), 2)                      # two events, by type
        types_seen = lambda stages: {k[2] for k in stages.cells}
        self.assertEqual(types_seen(primary), types_seen(split))    # every type appears either way in this world ...
        per_type = lambda stages, kind: sum(k[2] == kind for k in stages.cells)
        self.assertGreater(per_type(split, "regulation_litigation"), per_type(primary, "regulation_litigation") + 20)
        self.assertEqual(per_type(split, "earnings"), per_type(primary, "earnings"))    # ... the first in priority loses none

    def test_estimated_response_by_choice(self):
        ratio = {}
        for key, stages in self.runs.items():
            fit = lp.fit_lp(self.world.returns, shocks(self.world, stages)[:, :, None], ("shock",), horizons=(0,))
            ratio[key] = fit.coef("shock", 0) / self.world.theta0
        self.assertAlmostEqual(ratio[("changes_only", "primary")], 1.0, delta=0.2)
        self.assertLess(ratio[("count", "primary")], ratio[("changes_only", "primary")])            # diluted
        for a in fr.AMENDMENT:
            self.assertLess(ratio[(a, "split")], ratio[(a, "primary")] - 0.1, a)                     # diluted more

    def test_point_in_time_under_changes_only(self):
        cut = 150
        when = decisions(self.world)[cut]
        early = [f for f in self.world.filings if f.received_at <= when]
        rules = fr.FilingRules("changes_only", "split")
        part = run(self.world, rules, filings=early, upto=cut)
        full = self.runs[("changes_only", "split")]
        self.assertEqual({k: v for k, v in full.cells.items() if k[0] <= cut}, part.cells)

    def test_an_amendment_whose_first_filing_we_never_received_adds_nothing(self):
        firm_of = {e.index: e.firm for e in self.world.events}
        busy = {(firm_of[f.claim], (f.received_at - fl.START).days) for f in self.world.filings}
        count = {}
        for f in self.world.filings:
            key = (firm_of[f.claim], (f.received_at - fl.START).days)
            count[key] = count.get(key, 0) + 1
        amended = next(f for f in self.world.filings if f.amendment and f.probs[0] != f.probs[1]
                       and count[(firm_of[f.claim], (f.received_at - fl.START).days)] == 1)   # alone on its day
        self.assertTrue(busy)
        without_first = [f for f in self.world.filings if not (f.claim == amended.claim and not f.amendment)]
        stages = run(self.world, fr.FilingRules("changes_only", "primary"), filings=without_first)
        event = next(e for e in self.world.events if e.index == amended.claim)
        day = (amended.received_at - fl.START).days
        cell = stages.cells[(day + 1, self.world.entity_ids[event.firm], event.event_type)]
        self.assertEqual((cell.shock, cell.n_records), (0.0, 1))    # nothing to compare with: no change is claimed
        counted = run(self.world, fr.FilingRules("count", "primary"), filings=without_first)
        self.assertNotEqual(counted.cells[(day + 1, self.world.entity_ids[event.firm], event.event_type)].shock, 0.0)


class Parts(unittest.TestCase):
    T0 = datetime(2026, 11, 2, 15, 0, tzinfo=timezone.utc)

    def record(self, rid, probs, minutes=0, origin=None):
        d = list(probs)
        return s.validate_record({
            "record_id": rid, "source_id": "synthetic-filings", "target_kind": "firm", "entity_id": "SYN:F001",
            "published_at": (self.T0 + timedelta(minutes=minutes)).isoformat(),
            "received_at": (self.T0 + timedelta(minutes=minutes)).isoformat(), "relevance_0_100": 100.0,
            "ess_like_0_100": s.ess_like(d[0], d[1]), "novelty_0_100": 100.0, "origin_cluster_id": origin or f"cl-{rid}",
            "event_type": "earnings", "direction_probs": d, "uncertainty_entropy": s.entropy(d), "p_credibility": 1.0,
            "market_confirmation": "PENDING", "model_version": "toy", "prompt_sha256": "ab" * 32})

    def test_amendment_adjustments_by_hand(self):
        first, amended = self.record("r1", (0.7, 0.1, 0.2)), self.record("r2", (0.2, 0.6, 0.2), 5)
        common = dict(is_amendment={"r1": False, "r2": True}, event_of={"r1": "e", "r2": "e"},
                      earlier_sign={"r1": None, "r2": 0.6})
        self.assertEqual(fr.amendment_adjustments([first, amended], rules=fr.FilingRules("count"), **common),
                         ([first, amended], {}, 0))
        self.assertEqual(fr.amendment_adjustments([first, amended], rules=fr.FilingRules("drop"), **common),
                         ([first], {}, 1))
        kept, override, dropped = fr.amendment_adjustments([first, amended], rules=fr.FilingRules("changes_only"), **common)
        self.assertEqual((kept, dropped), ([first, amended], 0))
        self.assertAlmostEqual(override["r2"], (0.2 - 0.6) - 0.6)                   # -0.4 now, +0.6 before: a change of -1.0
        self.assertEqual(list(override), ["r2"])
        alone = dict(common, earlier_sign={"r1": None, "r2": None})
        self.assertEqual(fr.amendment_adjustments([amended], rules=fr.FilingRules("changes_only"), **alone)[1], {"r2": 0.0})
        with self.assertRaises(fr.FilingRuleError):
            fr.amendment_adjustments([first], is_amendment={}, event_of={}, earlier_sign={}, rules=fr.FilingRules("drop"))

    def test_sign_override_in_the_shock(self):
        first, amended = self.record("r1", (0.7, 0.1, 0.2)), self.record("r2", (0.2, 0.6, 0.2), 5)
        window = dict(previous_decision=self.T0 - timedelta(hours=1), decision=self.T0 + timedelta(hours=1))
        plain, _ = shock.build([first, amended], **window)
        cell = plain[("SYN:F001", s.EventType.EARNINGS)]
        self.assertAlmostEqual(cell.shock, 0.6 - 0.4)
        changed, _ = shock.build([first, amended], sign_override={"r2": -1.0}, **window)
        self.assertAlmostEqual(changed[("SYN:F001", s.EventType.EARNINGS)].shock, 0.6 - 1.0)
        self.assertEqual(changed[("SYN:F001", s.EventType.EARNINGS)].n_records, 2)
        self.assertEqual(shock.build([first, amended], sign_override={}, **window)[0], plain)
        for bad in (2.5, -3, True, "1", float("nan")):
            with self.assertRaises(shock.ShockError):
                shock.build([first], sign_override={"r1": bad}, **window)

    def test_expand_items(self):
        world = fl.build(n_firms=5, n_days=60, seed=4, event_rate=0.3, multi_item_share=0.6)
        double = next(f for f in world.filings if len(f.item_rows) == 2)
        single = next(f for f in world.filings if len(f.item_rows) == 1)
        self.assertEqual(fr.expand_items([double, single], fr.FilingRules()), [double, single])
        out = fr.expand_items([double, single], fr.FilingRules(multi_item="split"))
        self.assertEqual(len(out), 3)
        codes = [code for code, _ in double.item_rows]
        self.assertEqual([o.article_id for o in out[:2]], [f"{double.article_id}.{c}" for c in codes])
        self.assertEqual([o.origin_id for o in out[:2]], [f"{double.origin_id}#{c}" for c in codes])
        self.assertEqual([o.title for o in out[:2]], [title for _, title in double.item_rows])
        self.assertTrue(all(o.body == double.body and o.received_at == double.received_at for o in out[:2]))
        self.assertIs(out[2], single)
        self.assertIn("; Item", double.title)                       # the unsplit title names both items
        with self.assertRaises(fr.FilingRuleError):
            fr.expand_items([replace(double, origin_id="")], fr.FilingRules(multi_item="split"))
        with self.assertRaises(fr.FilingRuleError):
            fr.expand_items([replace(double, item_rows=(double.item_rows[0], double.item_rows[0]))],
                            fr.FilingRules(multi_item="split"))


class Boundaries(unittest.TestCase):
    def test_rules_module_is_pure(self):
        tree = ast.parse((ROOT / "core/didm/credibility/filing_rules.py").read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                self.assertTrue(all(a.name in ("dataclasses", "typing") for a in node.names))
            elif isinstance(node, ast.ImportFrom):
                self.assertIn(node.module, ("__future__", "dataclasses", "typing"))
            elif isinstance(node, ast.Name):
                self.assertNotIn(node.id, ("open", "print", "exec", "eval", "__import__"))


if __name__ == "__main__":
    unittest.main()
