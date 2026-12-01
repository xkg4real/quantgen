"""DIDM-S2/d: the decision calendar. From a filing's public and visible times to the session open that may
first use it, on the project's own signed market calendars (core/calendars, read only): NYSE and KRX
holidays, the early close after Thanksgiving, the delayed open on the Korean exam day and on the first
trading day, daylight saving. Dates outside the signed coverage are refused, never guessed. The replay
checks R2 and R3 of DIDM-S2/c are repeated on the real 2026 holiday table with made-up filings."""
from __future__ import annotations

import ast
import json
import unittest
from bisect import bisect_left
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

from core.calendars import clocks, store
from core.didm.credibility import filing_rules as fr
from core.didm.models import decision_calendar as dc
from core.didm.sim import filing_replay as rp
from core.didm.sim import filings as fl
from core.didm.sim import pipeline as pl
from tests.didm_filing_body_acceptance import ReleaseReader
from tests.didm_filing_replay_acceptance import Calendar, FilingArticle

ROOT = Path(__file__).resolve().parents[1]
UTC = timezone.utc
NY, SEOUL = ZoneInfo("America/New_York"), ZoneInfo("Asia/Seoul")
# The shipped calendar files with the shipped `calendars` block of the rules store, read as plain JSON so
# that the test does not load the whole rules package. Nothing is written.
CAL = store.CalendarSet(config=json.loads((ROOT / "data/macro/rules_v2.0.0.json").read_text(encoding="utf-8"))["calendars"],
                        buffer_s=60)
NEXT, FIRST = dc.DecisionRule("next_session_open"), dc.DecisionRule("first_open_after_visible")


def ny(*args) -> datetime:
    return datetime(*args, tzinfo=NY)


def kst(*args) -> datetime:
    return datetime(*args, tzinfo=SEOUL)


def decide(market, published, visible=None, rule=NEXT) -> dc.Decision:
    return dc.decision_for(market=market, published_at=published, visible_at=visible or published, rule=rule, cal=CAL)


class RealCalendarUS(unittest.TestCase):
    """Thanksgiving week 2026: Wed 25 regular, Thu 26 closed, Fri 27 closes at 13:00, Mon 30 regular."""

    def test_the_calendar_says_what_the_cases_assume(self):
        self.assertEqual([d.isoformat() for d in clocks.sessions_between("US", date(2026, 11, 23), date(2026, 11, 30), cal=CAL)],
                         ["2026-11-23", "2026-11-24", "2026-11-25", "2026-11-27", "2026-11-30"])
        friday = clocks.session("US", date(2026, 11, 27), cal=CAL)
        self.assertIn("early_close", friday.flags)
        self.assertEqual(friday.close_utc.astimezone(NY).hour, 13)

    def test_intraday_filing_waits_for_the_next_open_under_both_rules(self):
        for rule in (NEXT, FIRST):
            d = decide("US", ny(2026, 11, 24, 10, 0), rule=rule)
            self.assertEqual((d.session_date, d.decision_at, d.phase), (date(2026, 11, 25), ny(2026, 11, 25, 9, 30), "intraday"))
            self.assertEqual(d.rule_version, rule.version)

    def test_pre_open_filing_is_where_the_two_rules_differ(self):
        published = ny(2026, 11, 24, 7, 0)
        self.assertEqual(decide("US", published).session_date, date(2026, 11, 25))          # registered: +1 trading day
        same_day = decide("US", published, rule=FIRST)
        self.assertEqual((same_day.session_date, same_day.decision_at, same_day.phase),
                         (date(2026, 11, 24), ny(2026, 11, 24, 9, 30), "pre_open"))
        at_the_open = ny(2026, 11, 24, 9, 30)                                                # exactly at the open
        self.assertEqual(decide("US", at_the_open, rule=FIRST).session_date, date(2026, 11, 24))
        self.assertEqual(decide("US", at_the_open + timedelta(seconds=1), rule=FIRST).session_date, date(2026, 11, 25))
        self.assertEqual(decide("US", at_the_open).phase, "intraday")

    def test_after_the_close_before_a_holiday(self):
        for rule in (NEXT, FIRST):
            d = decide("US", ny(2026, 11, 25, 17, 0), rule=rule)
            self.assertEqual((d.session_date, d.phase, d.session_flags), (date(2026, 11, 27), "after_close", ("early_close",)))
        evening = decide("US", ny(2026, 11, 24, 20, 0))             # already the 25th in UTC: still Tuesday's evening
        self.assertEqual((evening.phase, evening.session_date), ("after_close", date(2026, 11, 25)))
        morning = decide("KR", kst(2026, 11, 20, 8, 0))             # still the 19th in UTC: Friday before the open
        self.assertEqual((morning.phase, morning.session_date), ("pre_open", date(2026, 11, 23)))
        at_close = ny(2026, 11, 25, 16, 0)
        self.assertEqual(decide("US", at_close).phase, "intraday")                           # the close itself is in the session
        self.assertEqual(decide("US", at_close + timedelta(seconds=1)).phase, "after_close")

    def test_holiday_and_weekend_filings_go_to_the_next_session(self):
        for rule in (NEXT, FIRST):
            self.assertEqual(decide("US", ny(2026, 11, 26, 10, 0), rule=rule).session_date, date(2026, 11, 27))
            self.assertEqual(decide("US", ny(2026, 11, 26, 10, 0), rule=rule).phase, "non_session")
            self.assertEqual(decide("US", ny(2026, 11, 28, 12, 0), rule=rule).session_date, date(2026, 11, 30))
            self.assertEqual(decide("US", ny(2026, 11, 29, 23, 59), rule=rule).session_date, date(2026, 11, 30))

    def test_the_half_day_closes_at_one(self):
        self.assertEqual(decide("US", ny(2026, 11, 27, 12, 30)).phase, "intraday")
        late = decide("US", ny(2026, 11, 27, 13, 30))                                        # 13:30 is after that day's close
        self.assertEqual((late.phase, late.session_date), ("after_close", date(2026, 11, 30)))
        self.assertEqual(decide("US", ny(2026, 11, 24, 13, 30)).phase, "intraday")           # on a full day it is not
        self.assertEqual(decide("US", ny(2026, 11, 27, 8, 0), rule=FIRST).decision_at, ny(2026, 11, 27, 9, 30))

    def test_daylight_saving_moves_the_open_in_utc(self):
        summer, winter = decide("US", ny(2026, 7, 1, 12, 0)), decide("US", ny(2026, 11, 24, 12, 0))
        self.assertEqual((summer.decision_at.astimezone(UTC).hour, winter.decision_at.astimezone(UTC).hour), (13, 14))
        self.assertEqual(decide("US", ny(2026, 7, 2, 17, 0)).session_date, date(2026, 7, 6))  # Fri 3 July observed holiday

    def test_date_only_filing(self):
        """Filed on Wed 25 with no time: public 00:00 that day, visible from 00:00 the next day (data side)."""
        published = ny(2026, 11, 25, 0, 0)
        for rule in (NEXT, FIRST):
            d = decide("US", published, published + timedelta(days=1), rule=rule)
            self.assertEqual(d.session_date, date(2026, 11, 27))                             # Thursday is closed
        plain = ny(2026, 11, 23, 0, 0)
        self.assertEqual(decide("US", plain, plain + timedelta(days=1)).session_date, date(2026, 11, 24))   # not two days on

    def test_a_filing_received_late_is_never_used_before_we_had_it(self):
        published = ny(2026, 11, 20, 10, 0)
        received = datetime(2026, 11, 24, 15, 0, tzinfo=UTC)                                 # live basis: days later
        for rule in (NEXT, FIRST):
            d = decide("US", published, received, rule=rule)
            self.assertEqual(d.session_date, date(2026, 11, 25))
            self.assertGreaterEqual(d.decision_at, received)


class RealCalendarKR(unittest.TestCase):
    def test_delayed_opens_and_the_holiday_week(self):
        exam = decide("KR", kst(2026, 11, 18, 16, 0))                                        # after the close, eve of the exam
        self.assertEqual((exam.session_date, exam.decision_at, exam.session_flags),
                         (date(2026, 11, 19), kst(2026, 11, 19, 10, 0), ("csat",)))
        ordinary = decide("KR", kst(2026, 11, 19, 16, 40))
        self.assertEqual(ordinary.decision_at, kst(2026, 11, 20, 9, 0))
        self.assertEqual(decide("KR", kst(2026, 11, 19, 16, 0)).phase, "intraday")           # that day closes at 16:30
        first = decide("KR", kst(2026, 1, 1, 12, 0))
        self.assertEqual((first.decision_at, first.session_flags), (kst(2026, 1, 2, 10, 0), ("first_trading_day",)))
        self.assertEqual([d.isoformat() for d in clocks.sessions_between("KR", date(2026, 9, 23), date(2026, 9, 28), cal=CAL)],
                         ["2026-09-23", "2026-09-28"])
        dated = kst(2026, 9, 23, 0, 0)                                                       # OpenDART: a date only
        for rule in (NEXT, FIRST):
            self.assertEqual(decide("KR", dated, dated + timedelta(days=1), rule=rule).session_date, date(2026, 9, 28))

    def test_the_market_follows_the_source_and_is_never_mixed(self):
        us = FilingArticle("sec-edgar:0001-26-000001", "0001-26-000001", "sec-edgar", "cik:0000001", ("earnings",),
                           ny(2026, 11, 24, 10, 0), ny(2026, 11, 24, 10, 0), "replay", False)
        kr = replace(us, article_id="opendart:20261124000001", origin_id="20261124000001", source_id="opendart",
                     entity_id="dart:00000001", published_at=kst(2026, 11, 24, 0, 0), received_at=kst(2026, 11, 25, 0, 0))
        moved, decisions = dc.at_decisions([kr], market="KR", cal=CAL)
        self.assertEqual(moved[0].received_at, kst(2026, 11, 25, 9, 0))
        self.assertEqual((moved[0].time_basis, moved[0].published_at), ("replay", kr.published_at))
        self.assertEqual(decisions[kr.article_id].market, "KR")
        for articles, market in (([us], "KR"), ([kr], "US"), ([us, kr], "US")):
            with self.assertRaises(dc.DecisionCalendarError):
                dc.at_decisions(articles, market=market, cal=CAL)
        with self.assertRaises(dc.DecisionCalendarError):
            dc.at_decisions([us, us], market="US", cal=CAL)


class Coverage(unittest.TestCase):
    """The signed files cover 2025-2027 (NYSE) and 2026-2027 (KRX). Anything else is refused, not guessed."""

    def test_dates_outside_the_signed_calendars_are_refused(self):
        self.assertEqual((CAL.file("holidays_NYSE").covers_from.isoformat(), CAL.file("holidays_NYSE").covers_to.isoformat()),
                         ("2025-01-01", "2027-12-31"))
        self.assertEqual(CAL.file("holidays_KRX").covers_from.isoformat(), "2026-01-01")
        for market, when in (("US", ny(2024, 7, 3, 10, 0)), ("US", ny(2016, 3, 1, 10, 0)), ("US", ny(2028, 1, 3, 10, 0)),
                             ("KR", kst(2025, 6, 3, 10, 0)), ("KR", kst(2019, 6, 3, 10, 0))):
            for rule in (NEXT, FIRST):
                with self.assertRaisesRegex(dc.DecisionCalendarError, "does not cover"):
                    decide(market, when, rule=rule)
        with self.assertRaisesRegex(dc.DecisionCalendarError, "does not cover 2028-01-01"):
            decide("US", ny(2027, 12, 31, 17, 0))                    # the next open would be in a year not signed
        self.assertEqual(decide("US", ny(2027, 12, 30, 17, 0)).session_date, date(2027, 12, 31))
        with self.assertRaisesRegex(dc.DecisionCalendarError, "does not cover"):
            dc.session_opens("US", date(2024, 12, 30), date(2025, 1, 3), cal=CAL)

    def test_bad_input(self):
        now = ny(2026, 11, 24, 10, 0)
        for kw in (dict(market="JP"), dict(published_at=now.replace(tzinfo=None)), dict(visible_at="2026-11-24"),
                   dict(visible_at=now - timedelta(seconds=1)), dict(rule="next_session_open")):
            args = dict(market="US", published_at=now, visible_at=now, rule=NEXT, cal=CAL)
            args.update(kw)
            with self.assertRaises(dc.DecisionCalendarError):
                dc.decision_for(**args)
        with self.assertRaises(dc.DecisionCalendarError):
            dc.DecisionRule("same_day_close")
        self.assertEqual((dc.DEFAULT.mode, dc.DEFAULT.version), ("next_session_open", "decision-rule-next_session_open"))
        with self.assertRaises(dc.DecisionCalendarError):
            dc.session_opens("US", date(2026, 3, 2), date(2026, 3, 1), cal=CAL)


class ReplayOnTheRealHolidayTable(unittest.TestCase):
    """R2 and R3 of DIDM-S2/c again, with decisions at real NYSE session opens (October and November 2026,
    Thanksgiving included). The filings are made up; only the calendar is real."""

    @classmethod
    def setUpClass(cls):
        cls.cal = Calendar(n_firms=25, n_days=58, seed=33, event_rate=0.12, amendment_share=0.3, revision_share=0.5)
        cls.visible = cls.cal.articles("replay")                           # received_at = the data side's visible time
        cls.opens = dc.session_opens("US", date(2026, 9, 30), date(2026, 12, 4), cal=CAL)
        cls.sessions = clocks.sessions_between("US", date(2026, 9, 30), date(2026, 12, 4), cal=CAL)
        cls.runs = {}
        for rule in (NEXT, FIRST):
            moved, decisions = dc.at_decisions(cls.visible, market="US", rule=rule, cal=CAL)
            run = rp.run(moved, text_for=cls.cal.text_for, scorer=ReleaseReader(), decisions=cls.opens, basis="replay")
            cls.runs[rule.mode] = (moved, decisions, run)

    def expected_session(self, article, mode) -> int:
        """Index into the session list, by plain reasoning from the list of real session dates."""
        if mode == "next_session_open":
            start = article.published_at.astimezone(NY).date() + timedelta(days=1)
        else:
            start = article.received_at.astimezone(NY).date()
        i = bisect_left(self.sessions, start)
        while self.opens[i] < article.received_at:
            i += 1
        return i

    def test_shocks_land_on_the_session_the_rule_names(self):
        self.assertEqual(len(self.opens), len(self.sessions))
        self.assertNotIn(date(2026, 11, 26), self.sessions)                                  # Thanksgiving is in the range
        for mode, (moved, decisions, run) in self.runs.items():
            want = np.zeros((len(self.opens), self.cal.world.n_firms))
            for a in self.visible:
                f = self.cal.source[a.origin_id]
                want[self.expected_session(a, mode), self.cal.firm_of[f.claim]] += f.probs[0] - f.probs[1]
            got = pl.panel(run.stages, self.cal.entity_ids, len(self.opens))["shock"]
            np.testing.assert_allclose(got, want, rtol=0, atol=1e-9, err_msg=mode)
            self.assertEqual(len(run.stages.records), len(self.visible))
            for a in moved:
                d = decisions[a.article_id]
                self.assertEqual(a.received_at, d.decision_at)
                self.assertIn(d.decision_at, self.opens)
                self.assertEqual(d.calendar_version, CAL.version)

    def test_r2_a_past_decision_never_sees_a_later_filing(self):
        for mode, (moved, _decisions, run) in self.runs.items():
            cut = self.sessions.index(date(2026, 11, 2))
            when = self.opens[cut]
            self.cal.asked.clear()
            part = rp.run(moved, text_for=self.cal.text_for, scorer=ReleaseReader(), decisions=self.opens[: cut + 1],
                          basis="replay")
            asked = {origin for origin, _ in self.cal.asked}
            later = {a.origin_id for a in moved if a.received_at > when}
            self.assertGreater(len(later), 30, mode)
            self.assertEqual(asked & later, set(), mode)
            self.assertEqual(part.stages.cells, {k: v for k, v in run.stages.cells.items() if k[0] <= cut}, mode)
            visible_then = {a.origin_id for a in self.visible if a.received_at <= when}
            self.assertLessEqual(asked, visible_then, mode)        # nothing used at a decision was invisible at that time

    def test_r3_no_filing_is_used_before_it_could_be_seen(self):
        original = {a.article_id: a for a in self.visible}
        for mode, (moved, decisions, _run) in self.runs.items():
            same_day = 0
            for a in moved:
                before = original[a.article_id]
                self.assertGreaterEqual(a.received_at, before.received_at, mode)             # never earlier than visible
                real = self.cal.source[a.origin_id].received_at                               # when it really came out
                self.assertGreater(a.received_at, real, mode)
                session = decisions[a.article_id].session_date
                filed = before.published_at.astimezone(NY).date()
                if mode == "next_session_open":
                    self.assertGreater(session, filed)                                       # always a later trading day
                else:
                    self.assertGreaterEqual(session, filed)
                    same_day += session == filed
                if a.origin_id in self.cal.date_only:
                    self.assertGreater(session, filed, mode)                                 # a date-only filing never same day
            if mode == "first_open_after_visible":
                self.assertGreater(same_day, 10)                                             # pre-open filings exist in the world

    def test_thanksgiving_filings_wait_for_friday_or_monday(self):
        moved, decisions, _run = self.runs["next_session_open"]
        seen = 0
        for a in self.visible:
            local = a.published_at.astimezone(NY).date()
            if local in (date(2026, 11, 25), date(2026, 11, 26)):
                self.assertEqual(decisions[a.article_id].session_date, date(2026, 11, 27))
                self.assertEqual(decisions[a.article_id].session_flags, ("early_close",))
                seen += 1
            if local in (date(2026, 11, 27), date(2026, 11, 28)):
                self.assertEqual(decisions[a.article_id].session_date, date(2026, 11, 30))
        self.assertGreater(seen, 3)

    def test_the_two_rules_differ_only_for_filings_visible_before_an_open(self):
        first, nxt = self.runs["first_open_after_visible"][1], self.runs["next_session_open"][1]
        differ = [a for a in self.visible if first[a.article_id].session_date != nxt[a.article_id].session_date]
        self.assertGreater(len(differ), 10)
        for a in differ:
            self.assertEqual(nxt[a.article_id].phase, "pre_open")
            self.assertLess(first[a.article_id].decision_at, nxt[a.article_id].decision_at)
            self.assertNotIn(a.origin_id, self.cal.date_only)
        self.assertTrue(all(first[a.article_id].phase == nxt[a.article_id].phase for a in self.visible))

    def test_amendment_rules_still_engage_after_the_move(self):
        moved = self.runs["next_session_open"][0]
        run = rp.run(moved, text_for=self.cal.text_for, scorer=ReleaseReader(), decisions=self.opens, basis="replay",
                     rules=fr.FilingRules("drop"))
        self.assertEqual(run.stages.dropped["amendment"], sum(a.amendment for a in moved))
        self.assertGreater(run.stages.dropped["amendment"], 10)


class Boundaries(unittest.TestCase):
    def test_reads_the_calendars_only(self):
        tree = ast.parse((ROOT / "core/didm/models/decision_calendar.py").read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else (
                [node.module or ""] if isinstance(node, ast.ImportFrom) else [])
            for name in names:
                self.assertIn(name, ("__future__", "dataclasses", "datetime", "typing", "zoneinfo", "core.calendars"), name)
            if isinstance(node, ast.Name):
                self.assertNotIn(node.id, ("open", "print", "exec", "eval", "__import__"))
            if isinstance(node, ast.Attribute):
                self.assertNotIn(node.attr, ("now", "today", "utcnow", "write_text", "reload", "record_calendar_changes"))

    def test_the_calendar_package_is_untouched(self):
        import subprocess
        changed = subprocess.run(["git", "status", "--porcelain", "--", "core/calendars", "data/macro"], cwd=ROOT,
                                 capture_output=True, text=True).stdout.strip()
        self.assertEqual(changed, "")


if __name__ == "__main__":
    unittest.main()
