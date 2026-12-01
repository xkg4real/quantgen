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
        self.assertEqual(s2.live_as_of(events, T0 - timedelta(seconds=1)), [])
        self.assertEqual(s2.live_as_of(events, T0 + timedelta(hours=1)), [])           # public, not yet received
        self.assertEqual(len(s2.live_as_of(events, received)), 1)

    def test_date_precision_waits_a_day(self):
        day = datetime(2024, 3, 1, tzinfo=timezone.utc)
        d, _ = s2.opendart_events([dart(t=day, received=day)])
        self.assertEqual(s2.live_as_of(d, day + timedelta(hours=23)), [])
        self.assertEqual(len(s2.live_as_of(d, day + timedelta(days=1))), 1)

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


def gkg_row(ref, title="", orgs=(), themes=(), t=T0, received=RECV):
    return {"source_id": gdelt.SOURCE_GKG, "item_id": ref, "published_at": t, "received_at": received,
            "payload": {"page_title": title, "organizations": list(orgs), "themes": list(themes)}}


ALIASES = [
    {"alias": "Example Holdings", "entity_id": "cik:999", "target_kind": "firm", "valid_from": "2000-01-01",
     "valid_to": None},
    {"alias": "EXH", "entity_id": "cik:999", "target_kind": "firm", "valid_from": "2000-01-01"},
    {"alias": "Twin Corp", "entity_id": "cik:111", "target_kind": "firm", "valid_from": "2000-01-01"},
    {"alias": "Twin Corp", "entity_id": "cik:222", "target_kind": "firm", "valid_from": "2000-01-01"},
    {"alias": "Oldname Works", "entity_id": "dart:00000001", "target_kind": "firm", "valid_from": "2000-01-01",
     "valid_to": "2023-12-31"},
    {"alias": "Federal Reserve", "entity_id": "macro:us-policy-rate", "target_kind": "macro",
     "valid_from": "2000-01-01"},
]


class Linking(unittest.TestCase):
    """DS-12: GDELT mentions through DIDM_DEV's Linker (synthetic dictionary)."""

    def setUp(self):
        from core.didm.entities.linker import Linker
        self.linker = Linker(s2.aliases_from_records(ALIASES))

    def link(self, *rows):
        return s2.link_gdelt(list(rows), self.linker)

    def test_title_and_tags(self):
        ms = self.link(gkg_row("a", title="Example Holdings beats estimates", themes=["ECON_EARNINGSREPORT"]),
                       gkg_row("b", orgs=["example holdings"], themes=["ECON_MERGERSACQUISITIONS"]))
        self.assertEqual([(m.ref, m.entity_id, m.event_type) for m in ms],
                         [("a", "cik:999", E.EARNINGS), ("b", "cik:999", E.MERGERS_ACQUISITIONS)])

    def test_case_abbreviation_homonym_and_validity(self):
        self.assertEqual(self.link(gkg_row("c", title="exh shares rise")), [])           # ticker needs exact case
        self.assertEqual(len(self.link(gkg_row("c2", title="EXH shares rise"))), 1)
        self.assertEqual(self.link(gkg_row("d", title="Example reports")), [])           # abbreviation: no link
        self.assertEqual(self.link(gkg_row("e", title="Twin Corp wins order")), [])      # two owners: no link
        self.assertEqual(len(self.link(gkg_row("f", title="Oldname Works", t=datetime(2023, 12, 31, 12,
                                                                                         tzinfo=timezone.utc)))), 1)
        self.assertEqual(self.link(gkg_row("g", title="Oldname Works")), [])            # 2024: alias expired

    def test_type_by_target_kind(self):
        ms = self.link(gkg_row("h", title="Federal Reserve and Example Holdings",
                               themes=["ECON_INTEREST_RATES", "ECON_INFLATION"]))
        got = {m.entity_id: m.event_type for m in ms}
        self.assertEqual(got, {"cik:999": None, "macro:us-policy-rate": E.MONETARY_POLICY})

    def test_point_in_time_kept(self):
        late = T0 + timedelta(days=3)
        ms = self.link(gkg_row("i", title="Example Holdings", themes=["ECON_EARNINGSREPORT"], received=late))
        self.assertEqual(ms[0].visible_at, late)
        events, _ = s2.edgar_events([edgar(received=T0)])
        self.assertEqual([len(g.mentions) for g in s2.group(events, ms, when=T0 + timedelta(days=1))], [0])
        self.assertEqual([len(g.mentions) for g in s2.group(events, ms, when=late)], [1])

    def test_alias_records_refused(self):
        bad = [dict(ALIASES[0], entity_id="999"), dict(ALIASES[0], extra=1), {"alias": "X Y"},
               dict(ALIASES[0], target_kind="person"), dict(ALIASES[0], valid_from="01/01/2000")]
        for rec in bad:
            with self.subTest(rec=rec), self.assertRaises(s2.Stage2Error):
                s2.aliases_from_records([rec])

    def test_excluded_rows_refused(self):
        with self.assertRaises(s2.Stage2Error):
            self.link(dict(gkg_row("j", title="Example Holdings"), source_id="massive-news"))

    def test_command_with_alias_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            with PointInTimeStore(d / "didm_store.sqlite") as st:
                st.append(source_id="sec-edgar", item_id="acc1", kind="filing", published_at=T0, received_at=RECV,
                          payload={"cik": "999", "form": "8-K", "items": "2.02", "time_precision": "second"})
                st.append(source_id=gdelt.SOURCE_GKG, item_id="g-1", kind="gdelt_gkg",
                          published_at=T0 + timedelta(days=1), received_at=RECV,
                          payload={"page_title": "Example Holdings results", "organizations": [],
                                   "themes": ["ECON_EARNINGSREPORT"]})
            a = d / "aliases.json"
            a.write_text(json.dumps(ALIASES), encoding="utf-8")
            out = d / "e.json"
            buf = io.StringIO()
            with redirect_stdout(buf):
                self.assertEqual(tool.main(["--data-dir", str(d), "--aliases", str(a), "--out", str(out)]), 0)
            rows = json.loads(out.read_text(encoding="utf-8"))
        self.assertIn("gdelt_mentions 1", buf.getvalue())
        self.assertEqual([(r["entity_id"], r["event_type"], r["filings"], r["gdelt_mentions"]) for r in rows],
                         [("cik:999", "earnings", 1, 1)])
        self.assertNotIn("Example Holdings", json.dumps(rows))


if __name__ == "__main__":
    unittest.main()
