"""The stock detail Q-SCORE accepts only this stock's profile and labels the evidence it uses."""
from datetime import datetime, timezone
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from core.market.detail_insights import normalize_orderbook
from core.market.models import ChartRequest, Instrument, MarketSnapshot, MarketTick


class DepthTimestampTests(unittest.TestCase):
    def test_only_the_same_depth_record_can_supply_its_date(self):
        row = {"askp1": "110", "askp_rsqn1": "3", "aspr_acpt_hour": "110304"}
        received = "2026-11-23T02:03:05Z"
        raw = {"output1": row, "output2": {"stck_bsop_date": "20261123"}}
        self.assertEqual(normalize_orderbook(raw, received_at=received)["market_date"], "")
        row["stck_bsop_date"] = "20261120"
        book = normalize_orderbook(raw, received_at=received)
        self.assertEqual(book["market_date"], "2026-11-20")
        self.assertEqual(normalize_orderbook(book), book)
        row["stck_bsop_date"] = "20260230"
        row["provider_as_of"] = "2026-11-20T11:03:04+09:00"
        book = normalize_orderbook(raw, received_at=received)
        self.assertEqual(book["market_date"], "")
        self.assertEqual(book["provider_as_of"], row["provider_as_of"])


try:
    from PyQt6.QtCore import QPoint, QRect
    from PyQt6.QtGui import QFontInfo
    from PyQt6.QtWidgets import QApplication, QLabel
    from quantgen_desktop import stock_qscore as ui
except ModuleNotFoundError as error:
    if not (error.name or "").startswith("PyQt6"):
        raise
    QApplication = None


def profile(stock, ratio):
    return SimpleNamespace(instrument=stock, values={"key_figures": {"per": ratio, "pbr": 1.2},
                           "orderbook": {"provider_time": "110304"}},
                           sources={"quote": "KIS", "orderbook": "KIS"}, fetched={"quote": "2026-11-23T02:03:05Z"})


def result(version="Q-SCORE v0.3", coverage=70, stamp="2026-11-23"):
    targets = {"technical": 35, "drawdown": 10, "tail_loss": 10, "valuation": 15, "short": 10,
               "orderbook": 5, "rebound": 15}
    used = {"technical", "drawdown", "tail_loss", "rebound"}
    if coverage == 85:
        used.add("valuation")
    raw = {"technical": 20.0, "drawdown": -.16, "tail_loss": .032}
    if version == "Q-SCORE v0.2":
        parts = {key: {"score": 60.0, "raw": raw[key], "weight": weight}
                 for key, weight in (("technical", .7), ("drawdown", .15), ("tail_loss", .15))}
        coverage_fields = {}
    else:
        parts = {key: {"score": 60 if key in used else None, "raw": raw.get(key), "target_weight": target/100,
                       "weight": target/coverage if key in used else 0,
                       "status": "ready" if key in used else "unavailable",
                       "explanation": "시험 설명", "explanation_en": "Test explanation"}
                 for key, target in targets.items()}
        coverage_fields = {"coverage_pct": coverage, "coverage_status": "partial",
                           "coverage_basis": "|".join(key + ":default" for key in targets if key in used)}
    return {"methodology": version, "score": 60, "stars": 4, "status": "ready", "components": parts,
            "as_of": stamp, "computed_at": "2026-11-24T02:03:05Z", "asset": "domestic_stock", "sessions": 240, "symbol": "005930",
            "source": "KIS", **coverage_fields}


@unittest.skipUnless(QApplication, "PyQt6 unavailable")
class StockScoreContextTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_context_is_frozen_and_updates_even_when_history_is_reused(self):
        clock = datetime(2026, 11, 23, 2, 3, 5, tzinfo=timezone.utc)
        runner = ui.StockScore(now=lambda: clock)
        stock, other = Instrument(), Instrument("domestic_stock", "000660")
        snapshot = MarketSnapshot(ChartRequest(stock, adjusted=True), (), None, clock.isoformat(), "KIS")
        pending = []
        class Queued:
            busy = False
            def start(self, fn):
                self.busy = True
                pending.append(fn)
                return True
        queue = Queued()
        runner.jobs = queue
        runner.open(stock)
        a = profile(stock, 20)
        b = profile(stock, 10)
        observations = []
        def score(history, **kwargs):
            observations.append(kwargs)
            return result()
        with patch.object(ui, "compute_q_score", side_effect=score):
            self.assertTrue(runner.set_history(snapshot, profile=a))
            a.values["key_figures"]["per"] = 1
            self.assertFalse(runner.set_history(snapshot, profile=profile(other, 20)))
            self.assertTrue(runner.set_history(snapshot, profile=b))
            runner._done(pending.pop(0)())
            self.assertIsNone(runner.result)
            queue.busy = False
            runner._busy(False)
            runner._done(pending.pop(0)())
            queue.busy = False
            self.assertEqual([q["market_context"]["key_figures"]["per"] for q in observations], [20, 10])
            self.assertFalse(runner.set_history(snapshot, profile=b))
            self.assertTrue(runner.accept_tick(MarketTick(stock, clock.isoformat(), 101)))
            runner._done(pending.pop(0)())
            self.assertEqual(observations[-1]["market_context"]["key_figures"]["per"], 10)
            self.assertEqual(observations[-1]["latest_price"], 101)
            runner.open(other)
            self.assertIsNone(runner.market_context)
            self.assertIsNone(runner.result)

    def test_supplied_matched_peer_rows_reach_scoring_with_the_subject(self):
        from core.research.stock_profile import build_profile
        from core.research.qscore_factors import compute_factors
        stock = Instrument()
        day = "2026-11-23"
        metrics = []
        members = [stock.symbol, "000660", "000020"]
        for metric, vals in (("per", (8, 16, 20)), ("pbr", (1, 2, 3))):
            basis = dict(metric=metric, unit="x", period="2026Q3", basis="TTM", as_of=day)
            metrics.append(dict(basis, subject=stock, membership=dict(kind="sector", id="sample",
                                source="synthetic", proof="synthetic-dated-list", verified=True,
                                as_of=day, members=members),
                                observations=[dict(basis, member=name, value=n, source="synthetic")
                                              for name, n in zip(members, vals)]))
        at = datetime.fromisoformat("2026-11-24T11:00:00+09:00")
        own = build_profile(stock, candles=(), today=at.date(), peer_comparisons=metrics)
        context = ui.profile_score_context(own, stock)
        metrics[0]["observations"][0]["value"] = 200
        reading = compute_factors([], [], adjusted=True, symbol=stock.symbol, now=at, context=context)["valuation"]
        self.assertEqual(reading["mode"], "verified_peer")
        self.assertEqual(reading["raw"]["metrics"]["per"]["value"], 8)
        other = build_profile(Instrument("domestic_stock", "011200"), candles=(), today=at.date(), peer_comparisons=metrics)
        self.assertEqual(other.valuation_snapshots, ())

    def test_unconfirmed_calendar_never_creates_a_book_session(self):
        book = {"market_date": "2026-11-23", "provider_time": "110304"}
        with patch("core.calendars.is_trading_day", return_value=None):
            self.assertIsNone(ui._depth_session(book))
        with patch("core.calendars.is_trading_day", return_value=True), patch("core.calendars.special_session", return_value=None):
            self.assertEqual(ui._depth_session(book), ("2026-11-23", "09:00", "15:30"))
            self.assertIsNone(ui._depth_session(dict(book, provider_time="083000")))
            self.assertIsNone(ui._depth_session(dict(book, market_date="")))
    def assert_card_fits(self, card, width, language):
        self.app.processEvents()
        card.resize(width, max(card.minimumSizeHint().height(), card.heightForWidth(width)))
        self.app.processEvents()
        visible = [item for item in card.findChildren(QLabel)
                   if item.isVisibleTo(card) and item.text()]
        hints = {item.property("sd") or item.objectName(): item.minimumSizeHint().width()
                 for item in visible}
        message = f"{language}, font={QFontInfo(card.font()).family()}, children={hints}"
        self.assertLessEqual(card.minimumSizeHint().width(), width, message)
        self.assertEqual(card.width(), width, message)
        for item in visible:
            context = f"{message}, label={item.text()!r}, geometry={item.geometry()}"
            box = QRect(item.mapTo(card, QPoint(0, 0)), item.size())
            self.assertTrue(card.rect().contains(box), context)
            self.assertGreaterEqual(item.width(), item.minimumSizeHint().width(), context)
            if item.wordWrap():
                self.assertTrue(item.hasHeightForWidth(), context)
                self.assertGreaterEqual(item.height(), item.heightForWidth(item.width()), context)
        for name, weight, bar, value in card.parts.values():
            if name.isVisibleTo(card):
                meter = QRect(bar.mapTo(card, QPoint(0, 0)), bar.size())
                self.assertTrue(card.rect().contains(meter), message)
                self.assertGreaterEqual(bar.width(), bar.minimumWidth(), message)
                for label in (name, weight, value):
                    if label.text():
                        box = QRect(label.mapTo(card, QPoint(0, 0)), label.size())
                        self.assertFalse(meter.intersects(box), message)

    def test_card_marks_weight_coverage_and_keeps_legacy_rows(self):
        card = ui.QScoreCard()
        # The stock panel configures QG Interface at 14px in the desktop app.
        font = card.font()
        font.setFamily("QG Interface")
        font.setPixelSize(14)
        card.setFont(font)
        card.resize(282, 640)
        card.show()
        for lang, text in (("ko", "시험 설명"), ("en", "Test explanation")):
            card.show_score(result(), language=lang)
            self.app.processEvents()
            self.assertIn("70%", card.bars_note.text())
            self.assertIn("2026-11-24 11:03:05 KST", card.calculation_time.text())
            self.assertTrue(card.calculation_time.isVisibleTo(card))
            self.assertGreaterEqual(card.calculation_time.height(), card.calculation_time.heightForWidth(card.calculation_time.width()))
            self.assertEqual(sum(int(row[1].text().rstrip("%")) for row in card.parts.values() if row[1].text()), 70)
            self.assertIn("가격" if lang == "ko" else "Price", card.as_of.text())
            timed = {"components": {"orderbook": {"raw": {"as_of": "2026-11-24T02:03:04Z"}}}}
            self.assertIn("2026-11-24 11:03:04 KST", ui.part_tip(timed, "orderbook", lang))
            name, weight, bar, value = card.parts["orderbook"]
            self.assertEqual(value.text(), "—")
            self.assertFalse(weight.text())
            self.assertEqual(value.toolTip(), text)
            self.assertTrue(name.isVisibleTo(card))
            self.assertTrue(any(text in label.text() for label in card.detail_labels))
            self.assert_card_fits(card, 282, lang)
            card.show_score(result("Q-SCORE v0.2"), language=lang)
            self.assertFalse(name.isVisibleTo(card))
            self.assertFalse(card.calculation_time.isVisibleTo(card))
            self.assertIn("v0.2", card.bars_note.text())
            self.assertNotIn("v0.3", " ".join(label.text() for label in card.detail_labels))
        card.close()

    def test_card_reflows_wide_fallback_font_in_both_languages(self):
        card = ui.QScoreCard()
        self.addCleanup(card.close)
        font = card.font()
        font.setPixelSize(14)
        font.setStretch(200)
        card.setFont(font)
        card.show()
        for lang in ("ko", "en"):
            card.show_score(result(), language=lang)
            for width in (600, 282):
                with self.subTest(language=lang, width=width):
                    self.assert_card_fits(card, width, lang)
            card.more.setChecked(True)
            self.assert_card_fits(card, 282, lang)
            card.more.setChecked(False)
            card.show_score(dict(status="unavailable", reason="insufficient_history", sessions=125),
                            language=lang)
            self.assertTrue(card.progress_box.isVisibleTo(card))
            self.assert_card_fits(card, 282, lang)

    def test_new_price_only_feed_cannot_relabel_richer_same_session_score(self):
        # The assessment was computed on the 24th using the latest finished close (the 23rd).
        own = result(coverage=85)
        feed = result(coverage=70, stamp="2026-11-24T12:00:00+09:00")
        self.assertIs(ui.pick(own, feed), own)
        next_day = dict(feed, as_of="2026-11-25T10:00:00+09:00")
        self.assertIs(ui.pick(own, next_day), next_day)
