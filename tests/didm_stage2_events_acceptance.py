"""DS-11: Stage 2 event table. Synthetic rows and files only (fake CIK / corp codes). Offline."""
from __future__ import annotations

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path

from core.didm.ingest import gdelt, gdelt_files
from core.didm.ingest import stage2_events as s2
from core.didm.llm.schema import EventType as E
from core.didm.store import PointInTimeStore
from tools.didm import stage2_events as tool

T0 = datetime(2024, 3, 1, 21, 5, tzinfo=timezone.utc)
RECV = datetime(2026, 12, 1, tzinfo=timezone.utc)


def edgar(acc="0000000999-24-000001", items="2.02", t=T0, received=RECV, cik="999", form="8-K", precision="second"):
    return {"source_id": "sec-edgar", "item_id": acc, "published_at": t, "received_at": received,
            "payload": {"cik": cik, "form": form, "items": items, "time_precision": precision}}


def dart(rcept="20240301000001", name="영업잠정실적(공정공시)", t=T0, received=RECV, corp="00000001"):
    return {"source_id": "opendart", "item_id": rcept, "published_at": t, "received_at": received,
            "payload": {"corp_code": corp, "report_nm": name, "time_precision": "date"}}


def mention(entity="cik:999", t=T0, typ=None, ref="g1", received=RECV):
    return s2.Mention(entity, typ, t, received, max(t, received), gdelt.SOURCE_GKG, ref)


class Events(unittest.TestCase):
    def test_types_primary_and_untyped(self):
        events, untyped = s2.edgar_events([edgar(items="5.02,2.02,9.01"), edgar(acc="x2", items="7.01")])
        self.assertEqual([(e.event_type, e.primary) for e in events], [(E.EARNINGS, True), (E.MANAGEMENT, False)])
        self.assertEqual(untyped, 1)
        self.assertEqual(events[0].entity_id, "cik:999")
        d, _ = s2.opendart_events([dart()])
        self.assertEqual((d[0].entity_id, d[0].event_type, d[0].time_precision), ("dart:00000001", E.EARNINGS, "date"))

    def test_excluded_sources_refused(self):
        bad = dict(edgar(), source_id="massive-news")
        with self.assertRaises(s2.Stage2Error):
            s2.edgar_events([bad])
        with self.assertRaises(s2.Stage2Error):
            s2.edgar_events([{k: v for k, v in edgar().items() if k != "source_id"}])
        with self.assertRaises(s2.Stage2Error):
            s2.opendart_events([edgar()])                         # wrong source for the adapter

    def test_bad_rows(self):
        for row in (edgar(t=datetime(2024, 3, 1)), edgar(cik=""), dict(edgar(), received_at="yesterday")):
            with self.subTest(row=row), self.assertRaises(s2.Stage2Error):
                s2.edgar_events([row])


class PointInTime(unittest.TestCase):
    def test_not_visible_before_public_or_received(self):
        received = T0 + timedelta(hours=2)
        events, _ = s2.edgar_events([edgar(received=received)])
        self.assertEqual(s2.as_of(events, T0 - timedelta(seconds=1)), [])
        self.assertEqual(s2.as_of(events, T0 + timedelta(hours=1)), [])           # public, not yet received
        self.assertEqual(len(s2.as_of(events, received)), 1)

    def test_date_precision_waits_a_day(self):
        day = datetime(2024, 3, 1, tzinfo=timezone.utc)
        d, _ = s2.opendart_events([dart(t=day, received=day)])
        self.assertEqual(s2.as_of(d, day + timedelta(hours=23)), [])
        self.assertEqual(len(s2.as_of(d, day + timedelta(days=1))), 1)

    def test_group_as_of_uses_only_visible(self):
        late = edgar(acc="late", t=T0 + timedelta(days=2), received=T0 + timedelta(days=2))
        early = edgar(acc="early", received=T0)
        events, _ = s2.edgar_events([early, late])
        g = s2.group(events, when=T0 + timedelta(days=1))
        self.assertEqual([len(x.events) for x in g], [1])
        self.assertEqual([len(x.events) for x in s2.group(events, when=T0 + timedelta(days=3))], [2])


class Grouping(unittest.TestCase):
    def test_seven_day_window_boundary(self):
        rows = [edgar(acc="a", received=T0), edgar(acc="b", t=T0 + timedelta(days=7), received=T0 + timedelta(days=7)),
                edgar(acc="c", t=T0 + timedelta(days=7, seconds=1), received=T0 + timedelta(days=8))]
        events, _ = s2.edgar_events(rows)
        groups = s2.group(events)
        self.assertEqual([[e.ref for e in g.events] for g in groups], [["a", "b"], ["c"]])

    def test_type_and_entity_split(self):
        events, _ = s2.edgar_events([edgar(acc="a"), edgar(acc="b", items="5.02"), edgar(acc="c", cik="888")])
        self.assertEqual(len(s2.group(events)), 3)

    def test_duplicates_counted_once(self):
        events, _ = s2.edgar_events([edgar(), edgar()])
        self.assertEqual(len(s2.group(events)[0].events), 1)

    def test_gdelt_mentions(self):
        events, _ = s2.edgar_events([edgar(t=T0 + timedelta(days=1))])
        typed = mention(t=T0, typ=E.EARNINGS, ref="first-report")                 # report before the filing
        untyped_in = mention(t=T0 + timedelta(days=3), ref="u-in")
        untyped_out = mention(t=T0 + timedelta(days=9), ref="u-out")
        lonely = mention(entity="cik:777", t=T0, ref="u-none")
        groups = s2.group(events, [typed, untyped_in, untyped_out, lonely])
        self.assertEqual(len(groups), 1)
        g = groups[0]
        self.assertEqual(g.first_public_at, T0)                                     # first report opens the group
        self.assertEqual(sorted(m.ref for m in g.mentions), ["first-report", "u-in"])

    def test_gdelt_from_selected_rows(self):
        stamp = "20240301210000"
        line = "\t".join(["r1", stamp, "1", "example.org", "https://example.org/x", "", "", "", "", "", "", "",
                          "", "Example Holdings;", "", "-1.0,1,2,3,4,5,100"] + [""] * 10 + [
                             "<PAGE_TITLE>Example Holdings reports</PAGE_TITLE>"])
        rows = gdelt_files.read_file(f"{stamp}.gkg.csv", (line + "\n").encode(), RECV)
        sel = gdelt_files.select(rows, T0 - timedelta(days=1), T0 + timedelta(days=1),
                                 aliases={"Example Holdings": "cik:999"}, require_entity=True)
        ms = s2.gdelt_mentions(sel, type_of=lambda row: E.EARNINGS)
        self.assertEqual([(m.entity_id, m.event_type, m.ref) for m in ms], [("cik:999", E.EARNINGS, "r1")])
        self.assertEqual(ms[0].visible_at, RECV)

    def test_table_has_no_text(self):
        d, _ = s2.opendart_events([dart(name="[기재정정]영업잠정실적(공정공시)")])
        rows = s2.table_rows(s2.group(d))
        self.assertEqual(rows[0]["amendment_only"], True)
        self.assertNotIn("공정공시", json.dumps(rows, ensure_ascii=False))
        self.assertEqual(rows[0]["codes"], ["잠정실적"])


class Command(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = tool.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_store_and_files(self):
        with PointInTimeStore(self.dir / "didm_store.sqlite") as st:
            st.append(source_id="sec-edgar", item_id="acc1", kind="filing", published_at=T0, received_at=RECV,
                      payload={"cik": "999", "form": "8-K", "items": "2.02,9.01", "time_precision": "second",
                               "company": "SYNTHETIC CO"})
            st.append(source_id="massive-news", item_id="m1", kind="news", published_at=T0, received_at=RECV,
                      payload={"tickers": ["ZZZ"]})
        listing = {"status": "000", "list": [{"corp_code": "00000001", "corp_name": "합성회사", "stock_code": "000001",
                                               "corp_cls": "Y", "report_nm": "주요사항보고서(회사합병결정)",
                                               "rcept_no": "20240301000009", "flr_nm": "합성회사", "rcept_dt": "20240301",
                                               "rm": ""}]}
        f = self.dir / "list.json"
        f.write_text(json.dumps(listing, ensure_ascii=False), encoding="utf-8")
        os.utime(f, (RECV.timestamp(), RECV.timestamp()))
        out = self.dir / "out" / "events.csv"
        code, stdout, err = self.run_cli("--data-dir", str(self.dir), "--opendart-file", str(f), "--out", str(out))
        self.assertEqual(code, 0, err)
        self.assertIn("edgar_filings 1, edgar_untyped 0, opendart_filings 1", stdout)
        text = out.read_text(encoding="utf-8")
        self.assertIn("cik:999,earnings", text)
        self.assertIn("dart:00000001,mergers_acquisitions", text)
        for leaked in ("SYNTHETIC CO", "합성회사", "주요사항보고서", "ZZZ"):
            self.assertNotIn(leaked, text)                 # identifiers only; excluded sources never read

    def test_as_of_excludes_future(self):
        with PointInTimeStore(self.dir / "didm_store.sqlite") as st:
            st.append(source_id="sec-edgar", item_id="acc1", kind="filing", published_at=T0, received_at=RECV,
                      payload={"cik": "999", "form": "8-K", "items": "2.02", "time_precision": "second"})
        out = self.dir / "e.json"
        code, _, _ = self.run_cli("--data-dir", str(self.dir), "--as-of", "2026-11-30T00:00:00Z", "--out", str(out))
        self.assertEqual((code, json.loads(out.read_text())), (0, []))        # received 2026-12-01

    def test_refusals(self):
        repo_out = Path(tool.REPO) / "stage2_events_test.csv"
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            tool.main(["--data-dir", str(self.dir), "--out", str(repo_out)])
        self.assertFalse(repo_out.exists())
        bad = self.dir / "bad.json"
        bad.write_text("{not json", encoding="utf-8")
        code, _, err = self.run_cli("--opendart-file", str(bad), "--out", str(self.dir / "x.csv"))
        self.assertEqual(code, 1)
        self.assertIn("stage2 events failed", err)
        bad.write_text(json.dumps({"list": [{"rcept_no": "x", "rcept_dt": "2024"}]}), encoding="utf-8")
        self.assertEqual(self.run_cli("--opendart-file", str(bad), "--out", str(self.dir / "x.csv"))[0], 1)


if __name__ == "__main__":
    unittest.main()
