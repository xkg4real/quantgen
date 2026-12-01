"""DS-13: alias material from SEC submissions JSON, company_tickers.json and OpenDART corpCode.xml.
Synthetic inputs only (invented names and ids). Offline."""
from __future__ import annotations

import io
import json
import os
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from datetime import date, datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core.didm.entities.linker import Linker
from core.didm.ingest import aliases_source as al
from core.didm.ingest import stage2_events as s2
from core.didm.store import PointInTimeStore
from tools.didm import collect_daily as cd

RECV = datetime(2026, 12, 1, 9, tzinfo=timezone.utc)
SUBS = {"cik": "0000000999", "name": "Newname Holdings Inc", "tickers": ["NWH"],
        "formerNames": [{"name": "Oldname Works Inc", "from": "2001-03-01T00:00:00.000Z", "to": "2015-06-30T00:00:00.000Z"},
                        {"name": "First Name Corp", "from": "1995-01-01", "to": "2001-02-28"}]}
TICKERS = {"0": {"cik_str": 999, "ticker": "NWH", "title": "Newname Holdings Inc"},
           "1": {"cik_str": 888, "ticker": "brk.b", "title": "Synthetic B"}}
XML = ("<?xml version='1.0' encoding='UTF-8'?><result>"
       "<list><corp_code>00000001</corp_code><corp_name>가상전자</corp_name><corp_eng_name>Gasang Electronics</corp_eng_name>"
       "<stock_code>000001</stock_code><modify_date>20240115</modify_date></list>"
       "<list><corp_code>00000002</corp_code><corp_name>비상장가상</corp_name><corp_eng_name></corp_eng_name>"
       "<stock_code> </stock_code><modify_date>20230101</modify_date></list></result>").encode("utf-8")


def zipped(data: bytes) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("CORPCODE.xml", data)
    return buf.getvalue()


def by_kind(rows):
    return {(r["payload"]["alias_kind"], r["payload"]["alias"]): r for r in rows}


class Edgar(unittest.TestCase):
    def test_names_dates_tickers(self):
        rows = by_kind(al.edgar_name_rows(SUBS, RECV))
        old = rows[("former_name", "Oldname Works Inc")]["payload"]
        self.assertEqual((old["entity_id"], old["valid_from"], old["valid_to"], old["date_note"]),
                         ("cik:999", "2001-03-01", "2015-06-30", None))
        cur = rows[("name", "Newname Holdings Inc")]
        self.assertEqual(cur["payload"]["valid_from"], "2015-07-01")               # day after the latest former name
        self.assertEqual(cur["published_at"], datetime(2015, 7, 1, tzinfo=timezone.utc))
        self.assertEqual(cur["received_at"], RECV)
        tick = rows[("ticker", "NWH")]["payload"]
        self.assertIsNone(tick["valid_from"])
        self.assertIn("current tickers only", tick["date_note"])
        self.assertEqual(rows[("ticker", "NWH")]["published_at"], RECV)             # unknown start: receipt time

    def test_single_date_shape_and_no_dates(self):
        alt = dict(SUBS, formerNames=[{"name": "Oldname Works Inc", "date": "2015-06-30"}])
        rows = by_kind(al.edgar_name_rows(alt, RECV))
        old = rows[("former_name", "Oldname Works Inc")]["payload"]
        self.assertEqual((old["valid_from"], old["valid_to"]), (None, "2015-06-30"))
        self.assertIn("no start date", old["date_note"])
        bare = by_kind(al.edgar_name_rows({"cik": "999", "name": "Newname Holdings Inc"}, RECV))
        self.assertIsNone(bare[("name", "Newname Holdings Inc")]["payload"]["valid_from"])

    def test_bad_inputs(self):
        for bad in ({"cik": "x"}, dict(SUBS, formerNames=[{"from": "2001-01-01"}]),
                    dict(SUBS, formerNames=[{"name": "A B", "from": "yesterday"}]), []):
            with self.subTest(bad=bad), self.assertRaises(al.AliasSourceError):
                al.edgar_name_rows(bad, RECV)
        with self.assertRaises(al.AliasSourceError):
            al.edgar_name_rows(SUBS, datetime(2026, 12, 1))

    def test_assembles_into_linker(self):
        records = al.alias_records(al.edgar_name_rows(SUBS, RECV))
        self.assertEqual({r["alias"] for r in records}, {"Oldname Works Inc", "First Name Corp", "Newname Holdings Inc"})
        linker = Linker(s2.aliases_from_records(records))
        self.assertEqual([l.entity_id for l in linker.link(article_id="a", as_of=date(2010, 1, 1),
                                                           title="Oldname Works Inc expands")], ["cik:999"])
        self.assertEqual(linker.link(article_id="b", as_of=date(2020, 1, 1), title="Oldname Works Inc expands"), [])


class Tickers(unittest.TestCase):
    def test_snapshot(self):
        rows = al.sec_ticker_rows(TICKERS, RECV, date(2026, 11, 30))
        got = {(r["payload"]["entity_id"], r["payload"]["alias"]) for r in rows}
        self.assertEqual(got, {("cik:999", "NWH"), ("cik:888", "BRK.B")})
        self.assertTrue(all(r["payload"]["observed_on"] == "2026-11-30" for r in rows))
        self.assertNotIn("Synthetic B", json.dumps(rows, default=str))             # titles not stored

    def test_bad(self):
        for bad in ([], {"0": {"ticker": "X"}}, {"0": "x"}, {"0": {"cik_str": 1, "ticker": "bad ticker!"}}):
            with self.subTest(bad=bad), self.assertRaises(al.AliasSourceError):
                al.sec_ticker_rows(bad, RECV, date(2026, 11, 30))


class CorpCode(unittest.TestCase):
    def test_zip_and_xml(self):
        for data in (XML, zipped(XML)):
            rows = by_kind(al.opendart_corpcode_rows(data, RECV))
            self.assertEqual(set(rows), {("name", "가상전자"), ("name_en", "Gasang Electronics"),
                                         ("stock_code", "000001"), ("name", "비상장가상")})
            p = rows[("name", "가상전자")]["payload"]
            self.assertEqual((p["entity_id"], p["modify_date"], p["valid_from"]), ("dart:00000001", "2024-01-15", None))

    def test_refused(self):
        dtd = b"<?xml version='1.0'?><!DOCTYPE r [<!ENTITY a 'x'>]><result></result>"
        two = io.BytesIO()
        with zipfile.ZipFile(two, "w") as zf:
            zf.writestr("a.xml", XML)
            zf.writestr("b.xml", XML)
        for data in (b"<result><list>", dtd, two.getvalue(),
                     XML.replace(b"00000001", b"123"), XML.replace(b"000001</stock", b"12</stock")):
            with self.subTest(data=data[:30]), self.assertRaises(al.AliasSourceError):
                al.opendart_corpcode_rows(data, RECV)


class Collector(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def run_cli(self, *args):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(cd.main(["--data-dir", str(self.dir / "data"), "--no-gdelt", *args]), 0)
        return out.getvalue()

    def test_files_and_rerun_adds_nothing(self):
        t = self.dir / "company_tickers.json"
        t.write_text(json.dumps(TICKERS), encoding="utf-8")
        c = self.dir / "corpCode.zip"
        c.write_bytes(zipped(XML))
        for f in (t, c):
            os.utime(f, (RECV.timestamp(), RECV.timestamp()))
        first = self.run_cli("--sec-ticker-file", str(t), "--sec-ticker-date", "2026-11-30", "--opendart-corpcodes", str(c))
        again = self.run_cli("--sec-ticker-file", str(t), "--sec-ticker-date", "2026-11-30", "--opendart-corpcodes", str(c))
        self.assertIn("SEC tickers file company_tickers.json (2026-11-30): alias rows 2, new 2", first)
        self.assertIn("OpenDART corpCode (corpCode.zip): alias rows 4, new 4", first)
        self.assertIn("alias rows 2, new 0", again)
        self.assertIn("alias rows 4, new 0", again)

    def test_edgar_names_rerun_and_change(self):
        with PointInTimeStore(self.dir / "s.sqlite") as st, mock.patch("builtins.print"):
            first = cd.collect_edgar_names(st, ["999"], fetch=lambda cik: SUBS)
            again = cd.collect_edgar_names(st, ["999"], fetch=lambda cik: SUBS)
            changed = cd.collect_edgar_names(st, ["999"], fetch=lambda cik: dict(SUBS, tickers=["NWH", "NWHB"]))
        self.assertEqual((first["added"], again["added"], changed["added"]), (4, 0, 1))

    def test_broken_file_reported(self):
        bad = self.dir / "company_tickers.json"
        bad.write_text("{not json", encoding="utf-8")
        out = self.run_cli("--sec-ticker-file", str(bad))
        self.assertIn("SEC tickers file failed: AliasSourceError: not a JSON file", out)

    def test_corpcode_fetch_path(self):
        with PointInTimeStore(self.dir / "s.sqlite") as st, mock.patch("builtins.print"):
            res = cd.collect_opendart_corpcodes(st, None, fetch=lambda: zipped(XML))
        self.assertEqual(res["added"], 4)

    def test_fetch_corpcode_archive_errors_hide_key(self):
        from data.didm import opendart
        from data.krx.opendart_client import DARTError
        client = SimpleNamespace(_need=lambda: "SECRETKEY123", base_url="https://opendart.fss.or.kr/api", timeout_s=5)
        seen = {}

        def get(url, params, timeout):
            seen.update(params)
            return SimpleNamespace(status_code=200, content=b"<result><status>010</status></result>")
        with self.assertRaises(DARTError) as cm:
            opendart.fetch_corpcode_archive(client=client, get=get)
        self.assertNotIn("SECRETKEY123", str(cm.exception))
        self.assertEqual(seen["crtfc_key"], "SECRETKEY123")
        ok = opendart.fetch_corpcode_archive(client=client, get=lambda *a, **k: SimpleNamespace(status_code=200,
                                                                                              content=zipped(XML)))
        self.assertEqual(ok[:2], b"PK")


if __name__ == "__main__":
    unittest.main()
