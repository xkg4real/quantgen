"""DS-16: the unsigned holiday candidates (docs/calendar_signoff/candidates/2026-12-01) read through core.calendars.

The candidates are refused by the loader as they stand (no signature: the expected result). A copy signed in a
temporary directory with a test-only signer shows that the format loads and the holiday sets come out as listed.
Nothing under core/calendars/data is written; the signed set is checked unchanged. Offline.
"""
from __future__ import annotations

import shutil
import tempfile
import unittest
from datetime import date
from pathlib import Path

import yaml

from core.calendars import store

ROOT = Path(__file__).resolve().parents[1]
CAND = ROOT / "docs" / "calendar_signoff" / "candidates" / "2026-12-01"
DATA = ROOT / "core" / "calendars" / "data"
FILES = {"holidays_NYSE": ("1990-01-01", "2025-01-01"), "holidays_KRX": ("2015-01-01", "2026-01-01")}
TEST_SIGNER = "DS16-TEST-ONLY"


def candidate(fid: str) -> dict:
    return store.read_yaml(CAND / f"{fid}.yaml")


def signed(fid: str) -> dict:
    return store.read_yaml(DATA / f"{fid}.yaml")


def sign_copy(tmp: Path, fid: str) -> store.CalendarSet:
    """A signed copy in tmp: the candidate with a test-only signer, its md5 and a MANIFEST row (never in data/)."""
    doc = candidate(fid)
    for row in doc["rows"]:
        row["signed_off_by"] = TEST_SIGNER
    doc["signed_off_by"], doc["signed_utc"] = TEST_SIGNER, "2026-12-01T00:00:00Z"
    doc["md5"] = store.content_md5(doc)
    (tmp / f"{fid}.yaml").write_text(yaml.safe_dump(doc, sort_keys=False, allow_unicode=True), encoding="utf-8")
    manifest = {"version": "test", "signed_off_by": TEST_SIGNER,
                "rows": [{"file": f"{fid}.yaml", "version": doc["version"], "md5": doc["md5"],
                          "signed_off_by": TEST_SIGNER, "test_ids": ["DS-16"]}]}
    (tmp / store.MANIFEST).write_text(yaml.safe_dump(manifest, sort_keys=False), encoding="utf-8")
    return store.CalendarSet(tmp, config={}, buffer_s=60)


class Candidates(unittest.TestCase):
    def test_unsigned_candidate_is_refused(self):
        for fid in FILES:
            doc = candidate(fid)
            with self.subTest(fid=fid):
                self.assertEqual((doc["signed_off_by"], doc["signed_utc"], doc["md5"]), ("", "", ""))
                with self.assertRaisesRegex(store.CalendarUnsigned, "signed_off_by is empty"):
                    store.parse_file(doc, manifest_row=None, path=CAND / f"{fid}.yaml")
                with tempfile.TemporaryDirectory() as tmp:
                    shutil.copy(CAND / f"{fid}.yaml", Path(tmp) / f"{fid}.yaml")
                    shutil.copy(DATA / store.MANIFEST, Path(tmp) / store.MANIFEST)
                    self.assertIn("signed_off_by is empty", store.CalendarSet(Path(tmp)).refusal(fid))

    def test_signed_copy_loads_and_holiday_set_matches_rows(self):
        for fid, (lo, first_signed) in FILES.items():
            with self.subTest(fid=fid), tempfile.TemporaryDirectory() as tmp:
                cal = sign_copy(Path(tmp), fid)
                self.assertIsNone(cal.refusal(fid))
                f = cal.file(fid)
                self.assertEqual((f.covers_from, f.covers_to), (date.fromisoformat(lo), date(2027, 12, 31)))
                closed, early, extra = cal.holiday_set(fid.split("_", 1)[1])
                rows = candidate(fid)["rows"]
                self.assertEqual(closed, {date.fromisoformat(r["date"]) for r in rows if r["kind"] == "closed"})
                self.assertEqual(early, {date.fromisoformat(r["date"]): r["close_local"] for r in rows
                                         if r["kind"] == "early_close"})
                self.assertEqual(extra, frozenset())
                cal.require_covered(fid, date.fromisoformat(lo))

    def test_signed_rows_copied_verbatim_and_new_rows_unsigned(self):
        for fid, (lo, first_signed) in FILES.items():
            rows = candidate(fid)["rows"]
            new = [r for r in rows if r["date"] < first_signed]
            old = [r for r in rows if r["date"] >= first_signed]
            with self.subTest(fid=fid):
                # the signed v1.0.0 rows (from first_signed on); still equal once the owner signs a merged version
                self.assertEqual(old, [r for r in signed(fid)["rows"] if r["date"] >= first_signed])
                self.assertTrue(new)
                for r in new:
                    self.assertEqual(r["signed_off_by"], "")
                    self.assertEqual((r["effective_from"], r["effective_to"]), (r["date"], r["date"]))
                    self.assertTrue(r["source_url"].startswith("UNVERIFIED (not opened)"))
                    self.assertTrue(r["evidence"].startswith("PKG: "))
                    self.assertGreaterEqual(r["date"], lo)
                    self.assertLess(date.fromisoformat(r["date"]).weekday(), 5)
                dates = [r["date"] for r in new]
                self.assertEqual(dates, sorted(set(dates)))
                self.assertEqual(len({r["date"] for r in rows}), len(rows))

    def test_known_rows(self):
        nyse = {r["date"]: r for r in candidate("holidays_NYSE")["rows"]}
        for d in ("2001-09-11", "2001-09-14", "2012-10-29", "2018-12-05", "2024-07-04", "2015-01-01"):
            self.assertEqual(nyse[d]["kind"], "closed", d)
        self.assertEqual(nyse["2024-11-29"]["close_local"], "13:00")
        self.assertNotIn("1999-12-31", nyse)            # the packages disagree: left out (SOURCES.md)
        krx = {r["date"]: r for r in candidate("holidays_KRX")["rows"]}
        for d in ("2016-12-30", "2017-12-29", "2020-04-15", "2024-04-10", "2025-06-03", "2015-05-01"):
            self.assertEqual(krx[d]["kind"], "closed", d)
        self.assertNotIn("2016-12-31", krx)             # a Saturday: the year-end closure falls on 12-30
        self.assertEqual(sum(1 for d in krx if d < "2026-01-01"), 170)

    def test_signed_set_untouched(self):
        manifest = {r["file"]: r for r in store.read_yaml(DATA / store.MANIFEST)["rows"]}
        for fid in FILES:
            self.assertEqual(store.content_md5(signed(fid)), manifest[f"{fid}.yaml"]["md5"])
            self.assertIsNone(store.CalendarSet(DATA, config={}, buffer_s=60).refusal(fid))


if __name__ == "__main__":
    unittest.main()
