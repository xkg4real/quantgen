"""Offline display/ranking contracts for basic versus enriched Q-SCORE inputs."""
from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timezone
import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QCoreApplication, QEvent
from PyQt6.QtGui import QFontMetrics
from PyQt6.QtWidgets import QApplication

from core.i18n import LocaleContext
from core.market import rankings as R
from core.market.screen import Screen
from quantgen_desktop.market_rankings import RankingBoard, _same_basic_basis
from quantgen_desktop.qscore_scope import basic_basis, common_basic_basis, scope_text, scope_tooltip
from quantgen_desktop.watchlist import SCORE_COLUMN, WatchlistPanel


def sample_score(score=72.4, *, included=("technical", "drawdown", "tail_loss", "rebound"),
                 mode="rules", **extra):
    """Explicit synthetic v0.3 denominator, independent of the display implementation."""
    weights = {"technical": 35, "drawdown": 10, "tail_loss": 10, "valuation": 15,
               "short": 10, "orderbook": 5, "rebound": 15}
    coverage = sum(value for key, value in weights.items() if key in included)
    parts = {key: {"status": "ready" if key in included else "unavailable",
                   "score": score if key in included else None,
                   "weight": value / coverage if key in included else 0,
                   "target_weight": value / 100}
             for key, value in weights.items()}
    parts["technical"]["mode"] = mode
    return dict(status="ready", methodology="Q-SCORE v0.3", score=score,
                stars=min(5, 1 + int(score // 20)), components=parts,
                coverage_pct=coverage, coverage_status="complete" if coverage == 100 else "partial",
                coverage_basis="|".join(key + ":" + parts[key].get("mode", "default")
                                        for key in weights if key in included), **extra)


def record(index, result):
    return R.QuoteRecord(R.DOMESTIC[index], 100.0, 1, 1, 1000, 100000 - index, None,
                         "SYNTHETIC", "daily", "2026-11-27", q_score=result.get("score"), q_result=result)


class BasicScopeTests(unittest.TestCase):
    def test_basic_coverage_is_not_accuracy_and_unknown_never_gets_number(self):
        basic = sample_score()
        self.assertEqual(basic_basis(basic), (basic["coverage_basis"], 70))
        for lang, label in (("ko", "기초"), ("en", "Basic")):
            self.assertIn(label, scope_text(basic, lang))
            self.assertIn("70%", scope_text(basic, lang))
            tip = scope_tooltip(basic, lang)
            self.assertIn("공매도" if lang == "ko" else "short-sale", tip)
            self.assertIn("확률이 아니" if lang == "ko" else "not accuracy", tip)
            unknown = {**basic, "methodology": "EXPERIMENT 999"}
            self.assertIsNone(basic_basis(unknown))
            self.assertNotIn("72.4", scope_tooltip(unknown, lang))
            self.assertNotIn("999", scope_tooltip(unknown, lang))

    def test_group_selection_depends_on_basis_and_frequency_not_score(self):
        ordinary = [sample_score(10), sample_score(20)]
        unlike = sample_score(99, mode="another_method")
        self.assertEqual(common_basic_basis([unlike, *ordinary]), basic_basis(ordinary[0]))
        # Unlike calculation modes remain separate even when coverage is identical.
        self.assertNotEqual(basic_basis(unlike), basic_basis(ordinary[0]))
        fewer = sample_score(99, included=("technical", "drawdown", "tail_loss"))
        self.assertEqual(common_basic_basis([fewer, ordinary[0]]), basic_basis(ordinary[0]))

    def test_sorting_preserves_raw_results_and_excludes_enriched_legacy_unknown(self):
        ordinary = [sample_score(30), sample_score(70)]
        enriched = sample_score(99, included=("technical", "drawdown", "tail_loss", "valuation", "short", "orderbook", "rebound"))
        legacy = dict(status="ready", methodology="Q-SCORE v0.2", score=98, stars=5)
        unknown = {**sample_score(97), "methodology": "Q-SCORE vFuture"}
        unlike = sample_score(96, mode="another_method")
        records = [record(i, item) for i, item in enumerate([*ordinary, enriched, legacy, unknown, unlike])]
        before = deepcopy(records)
        rows = Screen("kr", "qscore").apply(_same_basic_basis(records, Screen("kr", "qscore")), missing="last")
        self.assertEqual([row.value for row in rows], [70, 30, None, None, None, None])
        self.assertEqual([row.rank for row in rows], [1, 2, 0, 0, 0, 0])
        self.assertEqual(records, before)

    def test_current_filter_selects_basis_from_its_own_visible_members(self):
        records = [record(0, sample_score(10)), record(1, sample_score(20)),
                   record(2, sample_score(90, mode="another_method"))]
        screen = Screen("kr", "qscore", text=records[2].member.code)
        rows = screen.apply(_same_basic_basis(records, screen), missing="last")
        self.assertEqual([(row.rank, row.value) for row in rows], [(1, 90)])


class BasicScoreWidgets(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from core.research.watchlist import default_home_rows
        self.panel = WatchlistPanel(locale=LocaleContext("ko_KR"))
        self.panel.set_rows(default_home_rows())
        self.panel.resize(1200, 900)
        self.panel.show()
        self.addCleanup(self.dispose, self.panel)

    def dispose(self, widget):
        if hasattr(widget, "stop"):
            widget.stop()
        widget.close()
        widget.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()

    def test_watchlist_displays_basic_scope_and_paused_state_in_two_fitting_lines(self):
        for locale, label, paused in (("ko_KR", "기초", "중지됨"), ("en_US", "Basic", "Paused")):
            with self.subTest(locale=locale):
                self.panel.set_locale(LocaleContext(locale))
                self.panel.update_score("005930", sample_score(79.99, feed_state="stopped"))
                self.app.processEvents()
                item = self.panel.table.item(6, SCORE_COLUMN)
                lines = item.text().splitlines()
                self.assertEqual(len(lines), 2)
                self.assertIn("79.99", lines[0])
                self.assertIn(label, lines[1]); self.assertIn("70%", lines[1]); self.assertIn(paused, lines[1])
                metrics = QFontMetrics(item.font())
                self.assertLessEqual(metrics.lineSpacing() * 2, self.panel.table.rowHeight(6))
                self.assertLessEqual(max(map(metrics.horizontalAdvance, lines)), self.panel.table.columnWidth(SCORE_COLUMN) - 20)

    def test_watchlist_refuses_unknown_or_forged_coverage_but_identifies_saved_legacy(self):
        for bad in ({**sample_score(91.7), "methodology": "EXPERIMENTAL"},
                    {**sample_score(91.7), "coverage_pct": 100}):
            self.panel.update_score("005930", bad)
            item = self.panel.table.item(6, SCORE_COLUMN)
            self.assertNotIn("91.70", item.text()); self.assertNotIn("★", item.text())
        self.panel.update_score("005930", dict(status="ready", methodology="Q-SCORE v0.2", score=61, stars=4))
        self.assertIn("v0.2", self.panel.table.item(6, SCORE_COLUMN).text())
        self.assertNotIn("70%", self.panel.table.item(6, SCORE_COLUMN).text())

    def test_ranking_renders_basic_label_and_exclusion_without_requesting_data(self):
        now = datetime(2026, 11, 28, 2, tzinfo=timezone.utc)
        board = RankingBoard(auto_load=False, clock=lambda: now,
                             loader=lambda *a, **k: self.fail("No quote request expected"))
        self.addCleanup(self.dispose, board)
        results = [sample_score(30), sample_score(70), sample_score(99, mode="another_method")]
        records = [record(i, value) for i, value in enumerate(results)]
        lookup = {r.member.instrument.symbol: r.q_result for r in records}
        board.batches["kr"] = R.Batch("kr", tuple(records), "daily", now.isoformat())
        board.resize(1100, 800)
        with patch.object(board.scores, "result", side_effect=lambda inst, at: lookup.get(inst.symbol)), \
             patch.object(board.scores, "ensure", side_effect=AssertionError("No history request expected")):
            board.set_category("qscore")
            board.show(); self.app.processEvents()
            for locale, label in (("ko_KR", "기초 Q-SCORE"), ("en_US", "Basic Q-SCORE")):
                board.set_locale(LocaleContext(locale))
                board.render(); self.app.processEvents()
                self.assertEqual([row.value for row in board.ranked], [70, 30, None])
                self.assertEqual(board.column_header.cells["qscore"].text(), label)
                self.assertIn(label, board.footnote.text())
                self.assertEqual(board.rows[2].figures["qscore"].text(), "—")
                tip = board.rows[2].figures["qscore"].toolTip()
                self.assertIn("제외" if locale == "ko_KR" else "Excluded", tip)
                self.assertNotIn("99", tip)
                self.assertIn("70%", board.rows[0].figures["qscore"].toolTip())


if __name__ == "__main__":
    unittest.main()
