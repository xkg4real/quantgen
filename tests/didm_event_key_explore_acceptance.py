"""DIDM-9/c: the exploration tool runs, is reproducible and says it is an exploration. A tiny synthetic
world only; the numbers are not checked against any tolerance because nothing is decided from them."""
from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

from core.didm.credibility import events
from core.didm.sim import newsroom as nr

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("event_key_explore", ROOT / "tools/didm/event_key_explore.py")
tool = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(tool)


class Explore(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world = nr.build(n_firms=10, n_days=90, seed=3, event_rate=0.15)

    def test_no_wrong_types_gives_the_worlds_structure_under_the_decided_key(self):
        got = tool.measure(self.world, 0.0, "any", "type", seed=1)
        self.assertEqual((got["split"], got["merged"]), (0.0, 0.0))
        self.assertLess(got["pi_gap"], 1e-12)

    def test_wrong_types_split_claims_and_coarser_keys_merge_them(self):
        base = tool.measure(self.world, 0.3, "any", "type", seed=1)
        self.assertGreater(base["split"], 0.2)                       # the decided key splits mis-typed reports
        self.assertGreater(base["pi_gap"], 0.0)
        none = tool.measure(self.world, 0.3, "any", "none", seed=1)
        self.assertLess(none["split"], base["split"])                # no type in the key: nothing to split on ...
        self.assertGreater(none["merged"], base["merged"])           # ... but different claims of a firm run together
        self.assertEqual(none, tool.measure(self.world, 0.0, "any", "none", seed=1))   # and the type no longer matters
        self.assertEqual(base, tool.measure(self.world, 0.3, "any", "type", seed=1))   # reproducible

    def test_the_confused_scorer_changes_the_stated_share_and_keeps_republications_together(self):
        scorer = tool.ConfusedScorer(self.world, 0.3, "near", seed=1)
        claims = {c.index: c for c in self.world.claims}
        origins, wrong, near = {}, 0, 0
        for a in self.world.articles:
            if a.claim is None:
                continue
            reported = scorer.reported_type(a.article_id)
            self.assertEqual(origins.setdefault(a.origin, reported), reported)       # a re-publication gets the same answer
            self.assertIn(reported, tool.TYPES)
        for origin, reported in origins.items():
            true = claims[next(a.claim for a in self.world.articles if a.article_id == origin)].event_type
            wrong += reported != true
            near += reported != true and events.TYPE_GROUPS[reported] == events.TYPE_GROUPS[true]
        self.assertAlmostEqual(wrong / len(origins), 0.3, delta=0.08)
        self.assertGreater(near / wrong, 0.7)                        # 80% inside the group, plus chance
        clean = tool.ConfusedScorer(self.world, 0.0, "any", seed=1)
        self.assertTrue(all(clean.reported_type(a.article_id) == claims[a.claim].event_type
                            for a in self.world.articles if a.claim is not None))

    def test_output_files_say_exploration(self):
        rows = [{"pattern": "any", "key": k, "rate": r, "split": 0.1, "merged": 0.0, "pi_gap": 0.01, "theta0": 1.0, "gamma": 1.0}
                for k, _ in tool.KEYS for r in tool.RATES]
        with tempfile.TemporaryDirectory() as tmp:
            tool.chart(rows, Path(tmp) / "c.svg")
            text = (Path(tmp) / "c.svg").read_text(encoding="utf-8")
        self.assertIn("탐색 (판정 아님)", text)
        self.assertEqual(text.count("<polyline"), 9)
        self.assertIn("EXPLORATION ONLY", tool.__doc__)
        self.assertNotIn("PASS", text + tool.__doc__)
        json.dumps(rows)


if __name__ == "__main__":
    unittest.main()
