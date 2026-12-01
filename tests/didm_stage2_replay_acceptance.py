"""DS-14: replay time basis for filings collected after the fact, and the origin_id hand-off to DIDM.

Synthetic filings only (made-up CIK, corp codes and receipt numbers), built through core.didm.ingest.filings so
the times are the ones the real collector stores. Offline; DIDM files are only imported, never changed.
"""
from __future__ import annotations

import csv
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from core.didm.ingest import filings, gdelt, gdelt_files
from core.didm.ingest import stage2_events as s2
from core.didm.llm import judgement
from core.didm.llm.schema import EventType as E
from tools.didm import stage2_events as tool

KST, NY = ZoneInfo("Asia/Seoul"), ZoneInfo("America/New_York")
COLLECTED = datetime(2026, 12, 1, 3, 0, tzinfo=timezone.utc)          # years after every filing below
ACCEPTED = datetime(2024, 3, 1, 21, 5, 7, tzinfo=timezone.utc)
REPO = Path(__file__).resolve().parents[1]


def submissions(rows):
    """rows: (accession, form, items, filingDate, acceptanceDateTime)."""
    cols = {k: [] for k in ("accessionNumber", "form", "items", "filingDate", "acceptanceDateTime")}
    for acc, form, items, day, accepted in rows:
        for k, v in zip(cols, (acc, form, items, day, accepted)):
            cols[k].append(v)
    return {"cik": "0000000999", "name": "Synthetic Co", "filings": {"recent": cols}}


def edgar_rows(rows, received=COLLECTED):
    return filings.edgar_rows(submissions(rows), received, forms=None)


def dart_rows(rows, received=COLLECTED):
    """rows: (rcept_no, rcept_dt, report_nm)."""
    return filings.opendart_rows({"list": [{"rcept_no": r, "rcept_dt": d, "corp_code": "00000001",
                                            "report_nm": n} for r, d, n in rows]}, received)


ONE_EDGAR = [("0000000999-24-000001", "8-K", "2.02", "2024-03-01", "2024-03-01T21:05:07.000Z")]


class ReplayReader(unittest.TestCase):
    def test_replay_sees_the_past_that_live_cannot(self):
        live, _ = s2.edgar_events(edgar_rows(ONE_EDGAR))
        replay, _ = s2.edgar_events(edgar_rows(ONE_EDGAR), basis=s2.REPLAY)
        when = ACCEPTED + timedelta(hours=1)
        self.assertEqual(s2.live_as_of(live, when), [])                   # collected in 2026
        self.assertEqual([e.origin_id for e in s2.replay_as_of(replay, when)], ["0000000999-24-000001"])
        self.assertEqual(replay[0].known_at, COLLECTED)                     # the collection time is kept, not used

    def test_replay_never_sees_a_later_filing(self):
        rows = ONE_EDGAR + [("0000000999-24-000002", "8-K", "2.02", "2024-03-05", "2024-03-05T13:00:00.000Z")]
        replay, _ = s2.edgar_events(edgar_rows(rows), basis=s2.REPLAY)
        seen = s2.replay_as_of(replay, datetime(2024, 3, 5, 12, 59, 59, tzinfo=timezone.utc))
        self.assertEqual([e.ref for e in seen], ["0000000999-24-000001"])
        groups = s2.group(replay, when=datetime(2024, 3, 5, 12, 59, 59, tzinfo=timezone.utc))
        self.assertEqual([[e.ref for e in g.events] for g in groups], [["0000000999-24-000001"]])

    def test_second_precision_boundary(self):
        replay, _ = s2.edgar_events(edgar_rows(ONE_EDGAR), basis=s2.REPLAY)
        self.assertEqual(s2.replay_as_of(replay, ACCEPTED - timedelta(seconds=1)), [])
        self.assertEqual(len(s2.replay_as_of(replay, ACCEPTED)), 1)

    def test_opendart_date_waits_for_next_day_kst(self):
        rows = dart_rows([("20240304000123", "20240304", "영업(잠정)실적(공정공시)")])
        replay, _ = s2.opendart_events(rows, basis=s2.REPLAY)
        last = datetime(2024, 3, 4, 23, 59, 59, tzinfo=KST)
        self.assertEqual(s2.replay_as_of(replay, last), [])
        self.assertEqual(len(s2.replay_as_of(replay, datetime(2024, 3, 5, 0, 0, tzinfo=KST))), 1)
        self.assertEqual(replay[0].visible_at, datetime(2024, 3, 5, tzinfo=KST))

    def test_edgar_date_only_waits_for_next_day_new_york(self):
        replay, _ = s2.edgar_events(edgar_rows([("0000000999-24-000003", "8-K", "5.02", "2024-03-01", "")]),
                                    basis=s2.REPLAY)
        self.assertEqual(replay[0].time_precision, "date")
        self.assertEqual(s2.replay_as_of(replay, datetime(2024, 3, 1, 23, 59, 59, tzinfo=NY)), [])
        self.assertEqual(len(s2.replay_as_of(replay, datetime(2024, 3, 2, tzinfo=NY))), 1)

    def test_available_at_matches_replay_visibility(self):
        rows = edgar_rows(ONE_EDGAR) + dart_rows([("20240304000123", "20240304", "대표이사변경")])
        self.assertEqual(s2.available_at(rows[0]), ACCEPTED)
        self.assertEqual(s2.available_at(rows[1]), datetime(2024, 3, 5, tzinfo=KST))
        replay = s2.edgar_events(rows[:1], basis=s2.REPLAY)[0] + s2.opendart_events(rows[1:], basis=s2.REPLAY)[0]
        self.assertEqual([e.visible_at for e in replay], [s2.available_at(r) for r in rows])
        with self.assertRaises(s2.Stage2Error):
            s2.available_at({"source_id": gdelt.SOURCE_GKG, "published_at": ACCEPTED, "payload": {}})

    def test_live_unchanged(self):
        live, _ = s2.edgar_events(edgar_rows(ONE_EDGAR))
        self.assertEqual((live[0].basis, live[0].visible_at), (s2.LIVE, COLLECTED))

    def test_replay_gdelt_from_rows_uses_file_time(self):
        stamp = "20240301210000"
        line = "\t".join(["r1", stamp, "1", "example.org", "https://example.org/x", "", "", "", "", "", "", "",
                          "", "Synthetic Co;", "", "-1.0,1,2,3,4,5,100"] + [""] * 10 + [
                             "<PAGE_TITLE>Synthetic Co reports</PAGE_TITLE>"])
        rows = gdelt_files.read_file(f"{stamp}.gkg.csv", (line + "\n").encode(), COLLECTED)
        sel = gdelt_files.select(rows, ACCEPTED - timedelta(days=1), ACCEPTED + timedelta(days=1),
                                 aliases={"Synthetic Co": "cik:999"}, require_entity=True)
        live = s2.gdelt_mentions(sel)
        replay = s2.gdelt_mentions(sel, basis=s2.REPLAY)
        self.assertEqual((live[0].visible_at, replay[0].visible_at), (COLLECTED, replay[0].first_public_at))
        self.assertLess(replay[0].visible_at, COLLECTED)
        self.assertEqual(len(s2.replay_as_of(replay, replay[0].first_public_at)), 1)

    def test_replay_linked_gdelt_uses_file_time(self):
        from core.didm.entities.linker import Linker
        linker = Linker(s2.aliases_from_records([{"alias": "Synthetic Co", "entity_id": "cik:999",
                                                  "target_kind": "firm", "valid_from": "2000-01-01"}]))
        row = {"source_id": gdelt.SOURCE_GKG, "item_id": "g9", "published_at": ACCEPTED, "received_at": COLLECTED,
               "payload": {"page_title": "Synthetic Co results", "organizations": [], "themes": []}}
        live, replay = s2.link_gdelt([row], linker), s2.link_gdelt([row], linker, basis=s2.REPLAY)
        self.assertEqual((live[0].visible_at, replay[0].visible_at), (COLLECTED, replay[0].first_public_at))
        self.assertEqual((live[0].basis, replay[0].basis), (s2.LIVE, s2.REPLAY))
        with self.assertRaises(s2.Stage2Error):
            s2.link_gdelt([row], linker, basis="later")

    def test_replay_gdelt_mention_uses_file_time(self):
        m = s2.Mention("cik:999", E.EARNINGS, ACCEPTED, COLLECTED, ACCEPTED, gdelt.SOURCE_GKG, "g1", s2.REPLAY)
        replay, _ = s2.edgar_events(edgar_rows(ONE_EDGAR), basis=s2.REPLAY)
        g = s2.group(replay, [m], when=ACCEPTED)
        self.assertEqual([(len(x.events), len(x.mentions)) for x in g], [(1, 1)])


class NoMixing(unittest.TestCase):
    def setUp(self):
        self.live, _ = s2.edgar_events(edgar_rows(ONE_EDGAR))
        self.replay, _ = s2.edgar_events(edgar_rows(ONE_EDGAR), basis=s2.REPLAY)

    def test_readers_refuse_the_other_basis(self):
        with self.assertRaises(s2.Stage2Error):
            s2.live_as_of(self.replay, COLLECTED)
        with self.assertRaises(s2.Stage2Error):
            s2.replay_as_of(self.live, COLLECTED)

    def test_group_and_articles_refuse_a_mix(self):
        for call in (lambda: s2.group(self.live + self.replay),
                     lambda: s2.group(self.live + self.replay, when=COLLECTED),
                     lambda: s2.group(self.live, [s2.Mention("cik:999", None, ACCEPTED, COLLECTED, ACCEPTED,
                                                             gdelt.SOURCE_GKG, "g", s2.REPLAY)]),
                     lambda: s2.filing_articles(self.live + self.replay)):
            with self.subTest(), self.assertRaises(s2.Stage2Error):
                call()

    def test_unknown_basis_refused(self):
        with self.assertRaises(s2.Stage2Error):
            s2.edgar_events(edgar_rows(ONE_EDGAR), basis="as_of")
        with self.assertRaises(s2.Stage2Error):
            s2.live_as_of([object()], COLLECTED)

    def test_no_generic_reader_left(self):
        self.assertFalse(hasattr(s2, "as_of"))                            # a reader must say which basis


class OriginIdContract(unittest.TestCase):
    """The filing record DIDM's pipeline takes as an article (core/didm/sim/pipeline.run): article_id,
    received_at, published_at and, since DIDM-S2/b (cf2c946), origin_id. Title, body, tier, stance and the
    official flag are DIDM's own."""
    PIPELINE_FIELDS = ("article_id", "received_at", "published_at", "origin_id")   # as named in DIDM-S2/b

    def articles(self, basis=s2.REPLAY):
        rows = [("0000000999-24-000001", "8-K", "2.02,5.02", "2024-03-01", "2024-03-01T21:05:07.000Z"),
                ("0000000999-24-000004", "8-K/A", "2.02", "2024-03-04", "2024-03-04T12:00:00.000Z")]
        events, _ = s2.edgar_events(edgar_rows(rows), basis=basis)
        return s2.filing_articles(events + events)                        # collected twice: one article each

    def test_one_article_per_filing_with_its_accession_as_origin(self):
        a = self.articles()
        self.assertEqual([(x.origin_id, x.event_types, x.amendment) for x in a],
                         [("0000000999-24-000001", (E.EARNINGS, E.MANAGEMENT), False),
                          ("0000000999-24-000004", (E.EARNINGS,), True)])
        self.assertEqual(len({x.origin_id for x in a}), 2)                 # same form title, two origins
        self.assertEqual(a[0].received_at, ACCEPTED)                       # replay: receipt = available_at
        self.assertEqual(self.articles(s2.LIVE)[0].received_at, COLLECTED)

    def test_field_names_match_the_pipeline(self):
        a = self.articles()[0]
        for name in self.PIPELINE_FIELDS:
            self.assertTrue(hasattr(a, name), name)
        from core.didm.sim import pipeline
        doc = pipeline.run.__doc__ or ""
        for name in self.PIPELINE_FIELDS[:3]:
            self.assertIn(name, doc)
        # origin_id: named in run()'s docstring from DIDM-S2/b (cf2c946) on; until that branch is merged the pinned
        # name above is the contract. The pipeline reads it with getattr, so the attribute name must match exactly.
        self.assertEqual(pipeline.record_id(a.article_id, a.entity_id), f"{a.article_id}/{a.entity_id}")

    def test_request_assembly_accepts_the_ids(self):
        for a in self.articles():
            req = judgement.validate_request({
                "article_id": a.article_id, "language": "en", "title": "Form 8-K", "body": None,
                "target_kind": "firm", "entity_id": a.entity_id, "entity_name": "Synthetic Co"})
            self.assertEqual((req.article_id, req.entity_id), (a.article_id, a.entity_id))
            self.assertTrue(a.origin_id and a.origin_id in a.article_id)

    def test_table_has_origin_ids_and_basis(self):
        events, _ = s2.edgar_events(edgar_rows(ONE_EDGAR), basis=s2.REPLAY)
        row = s2.table_rows(s2.group(events))[0]
        self.assertEqual(row["origin_ids"], ["0000000999-24-000001"])
        self.assertEqual((row["time_basis"], row["first_visible_at"]), (s2.REPLAY, ACCEPTED.isoformat()))
        self.assertNotIn("refs", row)


class Command(unittest.TestCase):
    def test_replay_option(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "CIK0000000999.json"
            src.write_text(json.dumps(submissions(ONE_EDGAR)), encoding="utf-8")
            out = Path(tmp) / "events.csv"
            for basis, expected in (("live", 0), ("replay", 1)):
                buf = io.StringIO()
                with redirect_stdout(buf):
                    code = tool.main(["--edgar-file", str(src), "--from", "2024-01-01", "--to", "2024-12-31",
                                      "--as-of", "2024-03-02T00:00:00Z", "--time-basis", basis, "--out", str(out)])
                self.assertEqual(code, 0)
                self.assertIn(f"stage2 events ({basis})", buf.getvalue())
                with out.open(encoding="utf-8") as f:
                    table = list(csv.DictReader(f))
                self.assertEqual(len(table), expected, basis)
            self.assertEqual(table[0]["origin_ids"], "0000000999-24-000001")
            self.assertEqual(table[0]["time_basis"], "replay")


class Document(unittest.TestCase):
    def test_survivorship_stated(self):
        text = (REPO / "docs" / "didm" / "STAGE2_EVENTS_V0.md").read_text(encoding="utf-8")
        self.assertIn("생존 편향", text)
        self.assertIn("replay_as_of", text)
        self.assertIn("origin_id", text)


if __name__ == "__main__":
    unittest.main()
