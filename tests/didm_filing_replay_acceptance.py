"""DIDM-S2/c: filings from the data side's event table (FilingArticle, DATA_SOURCE DS-14) into the pipeline on
one stated time basis. A synthetic calendar of made-up filings "collected years later": a past decision
re-created on the replay basis sees a filing from the time it could first have been seen and never a later
one; live and replay are not mixed; the amendment mark meets the filing rules of DIDM-9/d. The data side's
module is not on this branch, so its record is stood in for by a class with the same field names, and a
test compares the names with the real class once both are on one branch. No real filing, no verdict."""
from __future__ import annotations

import ast
import importlib
import unittest
from dataclasses import dataclass, fields, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from core.didm.credibility import filing_rules as fr
from core.didm.llm import schema as s
from core.didm.sim import filing_replay as rp
from core.didm.sim import filings as fl
from tests.didm_filing_body_acceptance import ReleaseReader

ROOT = Path(__file__).resolve().parents[1]
NEW_YORK = timezone(timedelta(hours=-5))                 # fixed offset: enough for a synthetic calendar
COLLECTED = datetime(2030, 3, 1, 12, 0, tzinfo=timezone.utc)   # "we collected all of it years later"
TYPE_OF_ITEM = {item: kind for item, kind, _name in fl.ITEMS}


@dataclass(frozen=True)
class FilingArticle:
    """Stand-in with the data side's field names (core/didm/ingest/stage2_events.py FilingArticle)."""
    article_id: str
    origin_id: str
    source_id: str
    entity_id: str
    event_types: tuple
    published_at: datetime
    received_at: datetime
    time_basis: str
    amendment: bool


class Calendar:
    """A synthetic filings world turned into FilingArticle records the way the data side builds them: every
    fourth filing has only a date (seen from the next day, 00:00 New York), the rest an acceptance time."""

    def __init__(self, **kw):
        self.world = fl.build(**kw)
        self.firm_of = {e.index: e.firm for e in self.world.events}
        self.entity_ids = tuple(f"cik:{i:07d}" for i in range(self.world.n_firms))
        self.text = {}
        self.date_only = set()
        self.source = {f.origin_id: f for f in self.world.filings}
        self.asked: list[tuple[str, object]] = []
        self.n_days = self.world.n_days + 3              # a date-only filing can move two days on
        self.decisions = [fl.START + timedelta(days=d) for d in range(self.n_days + 1)]

    def articles(self, basis: str) -> list[FilingArticle]:
        out = []
        for i, f in enumerate(self.world.filings):
            if i % 4 == 3:                               # date precision
                local = f.received_at.astimezone(NEW_YORK)
                published = datetime(local.year, local.month, local.day, tzinfo=NEW_YORK)
                available = published + timedelta(days=1)
                self.date_only.add(f.origin_id)
            else:
                published = available = f.received_at
            received = available if basis == "replay" else max(COLLECTED, available)
            types = tuple(s.EventType(TYPE_OF_ITEM[code]) for code, _ in f.item_rows)
            out.append(FilingArticle(f"sec-edgar:{f.origin_id}", f.origin_id, "sec-edgar",
                                     self.entity_ids[self.firm_of[f.claim]], types, published, received, basis, f.amendment))
        return sorted(out, key=lambda a: (a.received_at, a.article_id))

    def text_for(self, fa, event_type):
        """The caller's in-memory text. Recorded, so a test can see which filings were asked for."""
        self.asked.append((fa.origin_id, getattr(event_type, "value", event_type)))
        f = self.source[fa.origin_id]
        if event_type is None:
            return f.title, f.body
        kind = getattr(event_type, "value", event_type)
        return next(title for code, title in f.item_rows if TYPE_OF_ITEM[code] == kind), f.body

    def day_of(self, when: datetime) -> int:
        """World day d whose decision (START + d + 1 days) is the first at or after ``when``."""
        return int(np.ceil((when - fl.START) / timedelta(days=1))) - 1

    def oracle(self, articles, amendment="count", multi_item="primary", upto=None) -> np.ndarray:
        first = {f.claim: f for f in self.world.filings if not f.amendment}
        shock = np.zeros((self.n_days, self.world.n_firms))
        for a in articles:
            f = self.source[a.origin_id]
            day = self.day_of(a.received_at)
            if upto is not None and day > upto:
                continue
            own = f.probs[0] - f.probs[1]
            if f.amendment:
                if amendment == "drop":
                    continue
                if amendment == "changes_only":
                    own -= first[f.claim].probs[0] - first[f.claim].probs[1]
            shock[day, self.firm_of[f.claim]] += (len(f.item_rows) if multi_item == "split" else 1) * own
        return shock

    def panel(self, run: rp.FilingRun) -> np.ndarray:
        from core.didm.sim import pipeline as pl
        return pl.panel(run.stages, self.entity_ids, self.n_days + 1)["shock"][1:]


class Replay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cal = Calendar(n_firms=25, n_days=200, seed=31, amendment_share=0.4, revision_share=0.5, multi_item_share=0.3)
        cls.replay = cls.cal.articles("replay")
        cls.base = rp.run(cls.replay, text_for=cls.cal.text_for, scorer=ReleaseReader(), decisions=cls.cal.decisions,
                         basis="replay")

    def go(self, articles=None, **kw):
        kw.setdefault("basis", "replay")
        kw.setdefault("decisions", self.cal.decisions)
        return rp.run(self.replay if articles is None else articles, text_for=self.cal.text_for, scorer=ReleaseReader(), **kw)

    def test_1_replayed_shocks_equal_plain_arithmetic_on_the_visible_times(self):
        self.assertEqual((self.base.time_basis, self.base.rules_version, self.base.n_filings),
                         ("replay", "filing-rules-count-primary", len(self.replay)))
        stages = self.base.stages
        self.assertEqual(len(stages.records), len(self.replay))
        self.assertEqual((stages.unlinked_articles, stages.rejected_requests, stages.rejected_judgements,
                          stages.rejected_assembly), (0, {}, {}, {}))
        np.testing.assert_allclose(self.cal.panel(self.base), self.cal.oracle(self.replay), rtol=0, atol=1e-9)
        record = stages.records[0]
        self.assertRegex(record.record_id, r"^sec-edgar:[0-9-]+/cik:\d{7}$")
        self.assertEqual(s.validate_record(record.as_dict()), record)             # the data side's ids fit the schema
        self.assertEqual({r.entity_id for r in stages.records} - set(self.cal.entity_ids), set())
        self.assertTrue(all(r.p_credibility == 1.0 for r in stages.records))      # official: resolved at once

    def test_2_a_past_decision_never_sees_a_later_filing(self):
        cut = 90
        when = self.cal.decisions[cut]
        self.cal.asked.clear()
        part = self.go(decisions=self.cal.decisions[: cut + 1])                    # given ALL filings, asked about day 90
        asked = {origin for origin, _ in self.cal.asked}
        later = {a.origin_id for a in self.replay if a.received_at > when}
        self.assertGreater(len(later), 50)
        self.assertEqual(asked & later, set())                                     # a later filing's text is never asked for
        self.assertEqual(asked, {a.origin_id for a in self.replay if a.received_at <= when})
        self.assertEqual(part.n_filings, len(self.replay) - len(later))
        self.assertEqual(part.stages.records, tuple(r for r in self.base.stages.records if r.received_at <= when))
        self.assertEqual(part.stages.cells, {k: v for k, v in self.base.stages.cells.items() if k[0] <= cut})
        np.testing.assert_allclose(self.cal.panel(part), self.cal.oracle(self.replay, upto=cut - 1), rtol=0, atol=1e-9)

    def test_3_a_date_only_filing_is_seen_from_the_next_day(self):
        seen = moved = 0
        for a in self.replay:
            if a.origin_id not in self.cal.date_only:
                continue
            self.assertEqual(a.received_at - a.published_at, timedelta(days=1))
            filed_day = self.cal.day_of(self.cal.source[a.origin_id].received_at)   # the day it really came out
            visible_day = self.cal.day_of(a.received_at)
            self.assertGreater(a.received_at, self.cal.source[a.origin_id].received_at)   # after it really came out
            self.assertGreaterEqual(visible_day, filed_day)
            moved += visible_day > filed_day
            record = next(r for r in self.base.stages.records if r.record_id.startswith(a.article_id + "/"))
            self.assertEqual(record.received_at, a.received_at)
            self.assertEqual(record.published_at, a.published_at)
            cells = [k for k, v in self.base.stages.cells.items() if record.record_id in v.record_ids]
            self.assertEqual([k[0] for k in cells], [visible_day + 1])
            seen += 1
        self.assertGreater(seen, 40)
        # decisions are at 00:00 UTC and the cut-off is 00:00 New York: most date-only filings move to a later
        # decision day, and one accepted late in the New York evening is seen the same UTC day, hours later
        self.assertGreater(moved, seen // 2)
        self.assertLess(moved, seen)

    def test_4_the_live_basis_cannot_recreate_the_past_and_the_two_are_not_mixed(self):
        live = self.cal.articles("live")
        self.assertTrue(all(a.received_at == COLLECTED for a in live))             # all "received" at collection
        self.cal.asked.clear()
        past = self.go(live, basis="live")
        self.assertEqual((past.n_filings, past.stages.records, past.stages.cells), (0, (), {}))
        self.assertEqual(self.cal.asked, [])
        self.cal.asked.clear()
        for articles, basis in ((live, "replay"), (self.replay, "live"), (self.replay[:5] + live[5:10], "replay"),
                                (self.replay[:5] + live[5:10], "live")):
            with self.assertRaises(rp.ReplayError):
                self.go(articles, basis=basis)
        self.assertEqual(self.cal.asked, [])                                       # refused before any text was asked for
        with self.assertRaises(rp.ReplayError):
            self.go(basis="historical")
        around = [COLLECTED - timedelta(days=1), COLLECTED, COLLECTED + timedelta(days=1)]
        now = self.go(live, basis="live", decisions=around)
        self.assertEqual((now.n_filings, now.time_basis), (len(live), "live"))
        self.assertEqual({k[0] for k in now.stages.cells}, {1})                    # everything lands on the collection day

    def test_5_the_amendment_mark_meets_the_filing_rules(self):
        amendments = sum(a.amendment for a in self.replay)
        self.assertGreater(amendments, 40)
        for amendment in fr.AMENDMENT:
            run = self.go(rules=fr.FilingRules(amendment))
            np.testing.assert_allclose(self.cal.panel(run), self.cal.oracle(self.replay, amendment), rtol=0, atol=1e-9,
                                       err_msg=amendment)
            self.assertEqual(run.stages.dropped["amendment"], amendments if amendment == "drop" else 0)
            self.assertEqual(run.rules_version, f"filing-rules-{amendment}-primary")
        unmarked = [replace(a, amendment=False) for a in self.replay]
        dropped = self.go(unmarked, rules=fr.FilingRules("drop"))
        self.assertEqual(dropped.stages.dropped["amendment"], 0)                   # the mark is what the rule reads

    def test_6_several_types_in_one_filing(self):
        multi = [a for a in self.replay if len(a.event_types) == 2]
        self.assertGreater(len(multi), 40)
        primary, split = self.go(rules=fr.FilingRules("drop", "primary")), self.go(rules=fr.FilingRules("drop", "split"))
        self.assertEqual(len(split.stages.records) - len(primary.stages.records), len(multi))
        np.testing.assert_allclose(self.cal.panel(split), self.cal.oracle(self.replay, "drop", "split"), rtol=0, atol=1e-9)
        one = multi[0]
        whole = [r for r in primary.stages.records if r.record_id.startswith(one.article_id + "/")]
        parts = [r for r in split.stages.records if r.record_id.startswith(one.article_id + ".")]
        self.assertEqual([r.event_type for r in whole], [one.event_types[0]])       # the data side's first type is primary
        self.assertEqual({r.event_type for r in parts}, set(one.event_types))
        self.assertEqual({r.received_at for r in parts}, {one.received_at})

    def test_7_text_stays_in_memory(self):
        printed = repr(self.base) + repr(rp.to_pipeline(self.replay[:20], text_for=self.cal.text_for, basis="replay"))
        for marker in ("Synthetic release", "up-share", "Synthetic form"):
            self.assertNotIn(marker, printed)
        self.assertIn("sec-edgar:", printed)

    def test_8_bad_input_is_refused(self):
        good = self.replay[0]
        bad = (replace(good, received_at=good.published_at - timedelta(minutes=1)),   # seen before it was public
               replace(good, received_at=good.received_at.replace(tzinfo=None)),
               replace(good, time_basis="live"),                                      # the adapter checks the basis too
               replace(good, source_id="alpaca-news"), replace(good, source_id="gdelt-gkg2"),
               replace(good, event_types=()), replace(good, event_types=(good.event_types[0],) * 2))
        for article in bad:
            with self.assertRaises(rp.ReplayError):
                rp.to_pipeline([article], text_for=self.cal.text_for, basis="replay")
        with self.assertRaises(rp.ReplayError):
            rp.to_pipeline([good, good], text_for=self.cal.text_for, basis="replay")
        with self.assertRaises(rp.ReplayError):
            rp.to_pipeline([object()], text_for=self.cal.text_for, basis="replay")
        with self.assertRaises(rp.ReplayError):
            self.go(decisions=[])
        korean = replace(good, source_id="opendart", article_id="opendart:20261101000001", entity_id="dart:00000001")
        self.assertEqual(rp.to_pipeline([korean], text_for=self.cal.text_for, basis="replay")[0].language, "ko")


class Interface(unittest.TestCase):
    FIXED = ("article_id", "origin_id", "source_id", "entity_id", "event_types", "published_at", "received_at",
             "time_basis", "amendment")

    def test_the_fields_read_are_the_fixed_list(self):
        self.assertEqual(rp.FILING_ARTICLE_FIELDS, self.FIXED)
        self.assertEqual(tuple(f.name for f in fields(FilingArticle)), self.FIXED)
        self.assertEqual(rp.BASES, ("live", "replay"))

    def test_the_data_sides_class_has_those_fields_once_it_is_on_this_branch(self):
        try:
            module = importlib.import_module("core.didm.ingest.stage2_events")
        except ModuleNotFoundError:
            self.skipTest("core/didm/ingest/stage2_events.py is not on this branch yet (integration 3)")
        self.assertEqual(tuple(f.name for f in fields(module.FilingArticle)), self.FIXED)
        self.assertEqual((module.LIVE, module.REPLAY), rp.BASES)

    def test_this_side_reads_no_store_and_fetches_nothing(self):
        tree = ast.parse((ROOT / "core/didm/sim/filing_replay.py").read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else (
                [node.module or ""] if isinstance(node, ast.ImportFrom) else [])
            for name in names:
                self.assertTrue(name in ("__future__", "dataclasses", "datetime", "typing")
                                or name.startswith(("core.didm.credibility", "core.didm.llm", "core.didm.sim")), name)
            if isinstance(node, ast.Name):
                self.assertNotIn(node.id, ("open", "print", "exec", "eval", "__import__"))
            if isinstance(node, ast.Attribute):
                self.assertNotIn(node.attr, ("now", "today", "utcnow"))


if __name__ == "__main__":
    unittest.main()
