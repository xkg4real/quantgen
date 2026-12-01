"""DS-15: OpenDART inquiry answers and rumour clarifications kept out of the event table, stance only.

Synthetic report names and receipt numbers (the forms follow EVENT_RULES_V0 3.1; none is a real filing). Offline.
"""
from __future__ import annotations

import csv
import io
import json
import re
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from core.didm.ingest import event_rules as er
from core.didm.ingest import filings
from core.didm.ingest import stage2_events as s2
from core.didm.llm.schema import EventType as E
from tools.didm import stage2_events as tool

KST = ZoneInfo("Asia/Seoul")
COLLECTED = datetime(2026, 12, 1, 3, 0, tzinfo=timezone.utc)
REPO = Path(__file__).resolve().parents[1]
ANSWER = "조회공시요구(풍문또는보도)에대한답변"


def dart_rows(rows, received=COLLECTED):
    """rows: (rcept_no, rcept_dt, report_nm)."""
    return filings.opendart_rows({"list": [{"rcept_no": r, "rcept_dt": d, "corp_code": "00000001",
                                            "report_nm": n} for r, d, n in rows]}, received)


class Names(unittest.TestCase):
    def test_four_stances(self):
        for suffix, stance in (("(확정)", "confirmed"), ("(부인)", "denied"), ("(미확정)", "undetermined"),
                               ("(사실무근)", "unknown"), ("", "unknown")):
            with self.subTest(suffix=suffix):
                self.assertEqual(er.inquiry_answer(ANSWER + suffix).stance, stance)
        self.assertEqual(er.inquiry_answer("풍문또는보도에대한해명(미확정)").stance, "undetermined")

    def test_name_variants(self):
        for name in ("조회공시요구 (풍문 또는 보도) 에 대한 답변 (부인)", "조회공시요구（풍문또는보도）에대한답변（부인）",
                     "조회공시요구풍문또는보도에대한답변(부인)", "풍문 또는 보도에 대한 해명(부인)"):
            with self.subTest(name=name):
                self.assertEqual(er.inquiry_answer(name).stance, "denied")

    def test_amendment_prefix(self):
        a = er.inquiry_answer("[기재정정]" + ANSWER + "(미확정)")
        self.assertEqual((a.stance, a.amendment), ("undetermined", True))
        self.assertEqual(er.inquiry_answer("[첨부정정][기재정정] " + ANSWER + "(부인)").stance, "denied")
        self.assertFalse(er.inquiry_answer(ANSWER + "(부인)").amendment)

    def test_gist_flag_and_refile_date(self):
        a = er.inquiry_answer(ANSWER + "(미확정) (채권자에 의한 파산신청설)")
        self.assertEqual((a.has_gist, a.refile_by), (True, None))
        self.assertFalse(er.inquiry_answer(ANSWER + "(부인)").has_gist)
        b = er.inquiry_answer(ANSWER + "(미확정)(재공시기한:2026-10-17)")
        self.assertEqual((b.has_gist, b.refile_by), (False, date(2026, 10, 17)))
        with self.assertRaises(er.EventRuleError):
            er.inquiry_answer(ANSWER + "(미확정)(재공시기한:2026-13-40)")

    def test_not_answers(self):
        for name in ("조회공시요구(현저한시황변동)에대한답변(중요정보없음)", "주요사항보고서(회사합병결정)",
                     "답변" + ANSWER, "영업(잠정)실적(공정공시)"):
            with self.subTest(name=name):
                self.assertIsNone(er.inquiry_answer(name))

    def test_gist_naming_a_type_is_not_an_event(self):
        for name in (ANSWER + "(미확정) (합병설)", ANSWER + "(부인) (소송 제기설)", ANSWER + "(확정)(대표이사변경설)",
                     "[기재정정]" + ANSWER + "(부인)(횡령설)"):
            with self.subTest(name=name):
                self.assertEqual(er.opendart_hint(name).types, (E.NONE,))
                self.assertEqual(er.opendart_hint(name).matched, ())
        self.assertEqual(er.opendart_hint("주요사항보고서(회사합병결정)").types, (E.MERGERS_ACQUISITIONS,))


ROWS = [("20240304000001", "20240304", ANSWER + "(부인) (합병설)"),
        ("20240304000002", "20240304", "[기재정정]" + ANSWER + "(미확정)(재공시기한:2024-04-03)"),
        ("20240304000003", "20240304", "주요사항보고서(회사합병결정)"),
        ("20240304000004", "20240304", "임원ㆍ주요주주특정증권등소유상황보고서")]


class Separation(unittest.TestCase):
    def test_answers_are_counted_apart(self):
        rows = dart_rows(ROWS)
        events, untyped = s2.opendart_events(rows)
        self.assertEqual([e.ref for e in events], ["20240304000003"])         # the real merger filing only
        self.assertEqual(untyped, 1)                                          # the insider report, not the answers
        answers = s2.inquiry_answers(rows)
        self.assertEqual([(a.origin_id, a.entity_id, a.stance, a.has_gist, a.refile_by, a.amendment) for a in answers],
                         [("20240304000001", "dart:00000001", "denied", True, None, False),
                          ("20240304000002", "dart:00000001", "undetermined", False, "2024-04-03", True)])
        self.assertEqual(len(s2.group(events)), 1)

    def test_no_name_or_gist_in_output(self):
        out = json.dumps(s2.answer_rows(s2.inquiry_answers(dart_rows(ROWS))), ensure_ascii=False)
        for word in ("합병", "조회공시", "풍문", "부인"):
            self.assertNotIn(word, out)
        self.assertEqual(list(s2.answer_rows(s2.inquiry_answers(dart_rows(ROWS)))[0]), list(s2.ANSWER_COLUMNS))

    def test_two_time_bases(self):
        live = s2.inquiry_answers(dart_rows(ROWS))
        replay = s2.inquiry_answers(dart_rows(ROWS), basis=s2.REPLAY)
        next_day = datetime(2024, 3, 5, tzinfo=KST)
        self.assertEqual(s2.live_as_of(live, next_day), [])                   # collected in 2026
        self.assertEqual(len(s2.replay_as_of(replay, next_day)), 2)
        self.assertEqual(s2.replay_as_of(replay, next_day - timedelta(seconds=1)), [])
        self.assertEqual(replay[0].available_at, next_day)
        self.assertEqual(live[0].visible_at, COLLECTED)
        with self.assertRaises(s2.Stage2Error):
            s2.live_as_of(replay, COLLECTED)
        with self.assertRaises(s2.Stage2Error):
            s2.answer_rows(live + replay)

    def test_refuses_other_sources(self):
        edgar = {"source_id": "sec-edgar", "item_id": "x", "published_at": COLLECTED, "received_at": COLLECTED,
                 "payload": {}}
        with self.assertRaises(s2.Stage2Error):
            s2.inquiry_answers([edgar])
        with self.assertRaises(s2.Stage2Error):
            s2.inquiry_answers([dict(dart_rows(ROWS[:1])[0], source_id="massive-news")])


class Command(unittest.TestCase):
    def test_answers_out(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "list.json"
            src.write_text(json.dumps({"list": [{"rcept_no": r, "rcept_dt": d, "corp_code": "00000001",
                                                 "report_nm": n} for r, d, n in ROWS]}), encoding="utf-8")
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = tool.main(["--opendart-file", str(src), "--from", "2024-01-01", "--to", "2024-12-31",
                                  "--time-basis", "replay", "--as-of", "2024-03-05T00:00:00+09:00",
                                  "--out", str(Path(tmp) / "events.csv"), "--answers-out", str(Path(tmp) / "a.csv")])
            self.assertEqual(code, 0)
            self.assertIn("opendart_untyped 1, opendart_inquiry_answers 2", buf.getvalue())
            with (Path(tmp) / "a.csv").open(encoding="utf-8") as f:
                answers = list(csv.DictReader(f))
            self.assertEqual([a["stance"] for a in answers], ["denied", "undetermined"])
            self.assertNotIn("합병", (Path(tmp) / "a.csv").read_text(encoding="utf-8"))
            with (Path(tmp) / "events.csv").open(encoding="utf-8") as f:
                self.assertEqual([r["origin_ids"] for r in csv.DictReader(f)], ["20240304000003"])
            buf = io.StringIO()
            with redirect_stdout(buf):                                       # one second before next-day 00:00 KST
                tool.main(["--opendart-file", str(src), "--from", "2024-01-01", "--to", "2024-12-31",
                           "--time-basis", "replay", "--as-of", "2024-03-04T23:59:59+09:00",
                           "--out", str(Path(tmp) / "events.csv"), "--answers-out", str(Path(tmp) / "a.json")])
            self.assertIn("opendart_inquiry_answers 0", buf.getvalue())
            self.assertEqual(json.loads((Path(tmp) / "a.json").read_text(encoding="utf-8")), [])


class Document(unittest.TestCase):
    def block(self, name):
        text = (REPO / "docs" / "didm" / "EVENT_RULES_V0.md").read_text(encoding="utf-8")
        m = re.search(rf"<!-- {name}:start -->(.*?)<!-- {name}:end -->", text, re.S)
        self.assertIsNotNone(m, name)
        return m.group(1)

    def test_tables_match_code(self):
        self.assertEqual(re.findall(r"`([^`]+)`", self.block("opendart-inquiry-prefixes")),
                         list(er.OPENDART_INQUIRY_PREFIXES))
        rows = re.findall(r"^\|\s*`\(([^`]+)\)`\s*\|\s*`([a-z]+)`", self.block("opendart-inquiry-stances"), re.M)
        self.assertEqual(dict(rows), er.OPENDART_INQUIRY_STANCES)

    def test_boundary_stated(self):
        text = (REPO / "docs" / "didm" / "STAGE2_EVENTS_V0.md").read_text(encoding="utf-8")
        self.assertIn("inquiry_answers", text)
        self.assertIn("DIDM_DEV", text)


if __name__ == "__main__":
    unittest.main()
