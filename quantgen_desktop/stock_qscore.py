"""The open stock's Q-SCORE on the stock screen (owner UI-D13, 2026-11-12).

Owner, verbatim: "아 그리고 상세차트 들어가면 Q-SCORE 도 같이 볼수있게 하자. !!" — binding reading R-D13-1: the screen shows the
stock's own Q-SCORE, not only a small chip that mostly read "산정 불가": a card high in the right column's 종목 tab (score,
stars, one short 해요체 reading, the engine's observed components with their weights, the as-of time and
"실험적 지표 · 투자 권유 아님", the methodology behind "자세히 ›") and a compact badge in the toolbar that never covers the chart
(R-D9-1). When there is no score the card says why in plain words and what would give one, never a bare "산정 불가".

`StockScore` runs core.research.qscore.compute_q_score on verified KIS adjusted prices and observations from
the same stock profile. Stored v0.2 results retain their three-part presentation. The price history comes from
the profile's adjusted 260-session request (StockProfile.daily_snapshot). The chart's own request is unadjusted, so
the engine would refuse it; no provider is called here. It runs on the screen's job runner (quantgen_desktop.jobs.Jobs,
off the UI thread), once per loaded history and at most every LIVE_SECONDS for KIS live trades, and drops a result
whose stock or history changed while it ran. The screen also takes a score the app's controllers already have (the
watchlist feed or chart history, MarketChartPane.q_score_result); `pick` keeps the richer reading within its session.

The pure helpers (`reading`, `reason`, `as_of_text`, `badge_text`, `pick`) take a compute_q_score result and a language
('ko' or 'en'); display text lives in owner_ui_language/stock.py (keys 'qs_*').
"""
from __future__ import annotations

from copy import deepcopy
from datetime import date, datetime, time as clock_time, timedelta, timezone
import math
import time
from zoneinfo import ZoneInfo

from PyQt6.QtCore import QEvent, QObject, QRectF, QSize, QTimer, Qt, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import QWIDGETSIZE_MAX, QFormLayout, QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from core.market.models import MarketTick
from core.research.qscore import MIN_SESSIONS, compute_q_score, q_score_help
from core.research.qscore_display import display_score, ready_component_keys
from .jobs import Jobs
from .owner_ui_language.stock import TEXT
from .stock_detail_style import label, numbers, polite

_KST = timezone(timedelta(hours=9))
PARTS = ("technical", "drawdown", "tail_loss")
ADDITIONAL_PARTS = ("valuation", "short", "orderbook", "rebound")
LIVE_STATES = ("streaming", "subscribed", "connecting")
# Engine reasons that share one plain sentence.
_REASON_GROUPS = {
    "invalid_history": "bad_dates", "invalid_history_dates": "bad_dates", "future_history": "bad_dates",
    "invalid_engine_output": "engine", "engine_unavailable": "engine",
    "invalid_quote": "quote", "future_quote": "quote", "stale_quote": "quote", "out_of_order_quote": "quote",
    "adjustment_mismatch": "quote",
}
_REASONS = ("unsupported_instrument", "unverified_source", "connection_not_configured", "adjusted_history_required",
            "daily_history_required", "insufficient_history", "flat_history", "stale_history", "history_unavailable",
            "invalid_clock", "not_in_candidates", "ranking_waiting")


def _t(lang, key, **fields):
    en, ko = TEXT[key]
    value = ko if lang == "ko" else en
    return value.format(**fields) if fields else value


def _finite(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) and not isinstance(value, bool) else None


def ready(result):
    """True when the stored methodology, coverage, components, score and stars agree."""
    return display_score(result) is not None


def shown_score(result):
    """The score as this screen prints it: whole points, cut (not rounded) so it agrees with the stars
    (the engine gives 5 stars from 80, so 79.96 reads 79 next to 4 stars)."""
    return int(math.floor(float(result["score"]) + 1e-9))


def part_score(result, key):
    part = (result.get("components") or {}).get(key) or {}
    return _finite(part.get("score"))


def part_raw(result, key):
    part = (result.get("components") or {}).get(key) or {}
    return _finite(part.get("raw"))


def part_weight(result, key):
    part = (result.get("components") or {}).get(key) or {}
    return _finite(part.get("weight"))


def tech_level(result):
    """'strong', 'middle' or 'weak', on the signal engine's own stance edges (composite ±15)."""
    raw = part_raw(result, "technical")
    if raw is None:
        score = part_score(result, "technical")
        raw = None if score is None else score * 2 - 100
    if raw is None:
        return "middle"
    return "strong" if raw >= 15 else "weak" if raw <= -15 else "middle"


def part_points(score):
    """A part's score as the card prints it (whole points, cut like the total), or None."""
    return None if score is None else int(math.floor(score + 1e-9))


def risk_level(score):
    """'low', 'usual' or 'high' risk for a drawdown or tail-loss part score (a higher score is a smaller loss), on
    the points the card prints: 70 and up low (a fall of at most 12% from a high, a worst-days loss of at most
    2.4%), under 40 high (more than 24%, more than 4.8%)."""
    points = part_points(score)
    if points is None:
        return "usual"
    return "low" if points >= 70 else "high" if points < 40 else "usual"


def reading(result, lang):
    """One short sentence of what the parts say ('기술 신호가 강한 편이고 하락 위험은 낮은 편이에요'); '' without a score.
    The risk clause names the worse of the two risk parts, or '하락' when they are at the same level."""
    result = display_score(result)
    if result is None:
        return ""
    if not all(part_score(result, key) is not None for key in PARTS):
        return _t(lang, "qs_legacy")
    tech = tech_level(result)
    levels = {key: risk_level(part_score(result, key)) for key in ("drawdown", "tail_loss")}
    order = {"low": 0, "usual": 1, "high": 2}
    worst = max(levels.values(), key=order.get)
    if levels["drawdown"] == levels["tail_loss"]:
        what = "qs_risk_both"
    else:
        what = "qs_risk_drawdown" if levels["drawdown"] == worst else "qs_risk_tail"
    contrast = (tech == "strong" and worst == "high") or (tech == "weak" and worst == "low")
    first = _t(lang, f"qs_tech_{tech}_but" if contrast else f"qs_tech_{tech}")
    second = _t(lang, f"qs_risk_{worst}", what=_t(lang, what))
    joined = first + _t(lang, "qs_but" if contrast else "qs_and") + second
    return joined


def reason(result, lang, *, state=""):
    """(why, what would give a score) in plain words for a result that is not a score, or for the screen's own
    state ('waiting' for the daily history, 'loading' it, 'computing')."""
    if state in ("waiting", "loading", "computing") and not isinstance(result, dict):
        fix = _t(lang, "qs_fix_waiting") if state == "waiting" else ""
        return _t(lang, f"qs_why_{state}"), fix
    result = result if isinstance(result, dict) else {}
    code = str(result.get("reason") or "")
    if result.get("status") == "insufficient_data" and not code:
        code = "insufficient_history"
    group = _REASON_GROUPS.get(code, code)
    if code == "insufficient_history":
        sessions = result.get("sessions") or 0
        return (_t(lang, "qs_why_insufficient_history", sessions=sessions),
                _t(lang, "qs_fix_insufficient_history", needed=MIN_SESSIONS))
    if group in _REASONS or group in ("bad_dates", "engine", "quote"):
        return _t(lang, f"qs_why_{group}"), _t(lang, f"qs_fix_{group}")
    return _t(lang, "qs_why_other"), _t(lang, "qs_needs")


def _month_day(day, lang):
    months = TEXT["months"][1 if lang == "ko" else 0]
    return _t(lang, "qs_date", month=months[day.month - 1], day=day.day)


def as_of_text(result, lang):
    """When the score's prices are from: '11월 10일 기준' for daily prices, '14:32 체결 반영 · 실시간' with a live trade."""
    value = str((result or {}).get("as_of") or "")
    if not value:
        return ""
    try:
        if len(value) == 10:
            return _t(lang, "qs_as_of_day", date=_month_day(date.fromisoformat(value), lang))
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            return ""
        local = stamp.astimezone(_KST)
    except ValueError:
        return ""
    clock = local.strftime("%H:%M")
    if result.get("live"):
        return _t(lang, "qs_as_of_trade", time=clock)
    return _t(lang, "qs_as_of_time", date=_month_day(local.date(), lang), time=clock)


def badge_text(result, lang, *, state="", short=False):
    """The toolbar badge: 'Q 72 ★★★★' (short: 'Q 72'), 'Q –' without a score, 'Q …' while it is on its way."""
    if ready(result):
        score = shown_score(result)
        if short:
            return _t(lang, "qs_badge_short", score=score)
        return _t(lang, "qs_badge", score=score, stars="★" * int(result["stars"]))
    if not isinstance(result, dict) and state in ("loading", "computing"):
        return _t(lang, "qs_badge_wait")
    return _t(lang, "qs_badge_none")


def _moment(result):
    value = str(result.get("as_of") or "")
    try:
        if len(value) == 10:
            day = date.fromisoformat(value)
            if result.get("asset") == "overseas_stock":
                return datetime(day.year, day.month, day.day, 16, 0, tzinfo=ZoneInfo("America/New_York"))
            return datetime(day.year, day.month, day.day, 15, 30, tzinfo=_KST)
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if stamp.tzinfo is not None:
            return stamp
    except ValueError:
        pass
    return datetime.min.replace(tzinfo=timezone.utc)


def pick(own, feed):
    """The score to show: a ready score beats a refusal; of two ready scores the one with the later prices (a live
    trade after a daily close), then the later calculation; without a ready score, the screen's own answer first."""
    scores = [s for s in (own, feed) if isinstance(s, dict)]
    good = [s for s in scores if ready(s)]
    if good:
        if (len(good) == 2 and own.get("methodology") == "Q-SCORE v0.3"
                and own.get("as_of") and feed.get("as_of")):
            # The detailed calculation records when each observation was available. A quote-only
            # refresh for the same stock and trading date cannot update that assessment.
            zone = ZoneInfo("America/New_York") if own.get("asset") == "overseas_stock" else _KST
            # A new assessment may combine yesterday's close with today's price ratios or depth.
            own_time = _moment(dict(own, as_of=own.get("computed_at") or own["as_of"]))
            feed_time = _moment(feed)
            feed_coverage = feed.get("coverage_pct") if feed.get("methodology") == "Q-SCORE v0.3" else None
            if (own_time.year > 1 and feed_time.year > 1
                    and own_time.astimezone(zone).date() == feed_time.astimezone(zone).date()
                    and (_finite(own.get("coverage_pct")) or 0) > (_finite(feed_coverage) or 0)):
                return own
        return max(good, key=lambda s: (_moment(s), str(s.get("computed_at") or "")))
    return scores[0] if scores else None


def _signed(value, digits=1):
    return f"{value:+.{digits}f}".replace("-", "−")


def _percent(value, digits=1):
    return f"{value * 100:.{digits}f}%".replace("-", "−")


def figures_line(result, lang):
    """The raw numbers behind the three parts, for the '자세히' fold."""
    if not ready(result):
        return ""
    technical, drawdown, tail = (part_raw(result, key) for key in PARTS)
    if None in (technical, drawdown, tail):
        return ""
    return _t(lang, "qs_figures", technical=_signed(technical), drawdown=_percent(drawdown),
              tail=_percent(-abs(tail)))


def _depth_session(book):
    """The exchange session containing this dated depth observation, if the calendar covers it."""
    if not book:
        return None
    try:
        if book.get("provider_as_of"):
            stamp = datetime.fromisoformat(book["provider_as_of"].replace("Z", "+00:00"))
            if stamp.tzinfo is None:
                return None
            stamp = stamp.astimezone(_KST)
            day, observed = stamp.date(), stamp.time()
        else:
            day = date.fromisoformat(book["market_date"])
            clock = book["provider_time"]
            if not isinstance(clock, str) or len(clock) != 6 or not clock.isdigit():
                return None
            observed = clock_time(int(clock[:2]), int(clock[2:4]), int(clock[4:]))
    except (KeyError, TypeError, ValueError, OverflowError):
        return None
    from core.calendars import is_trading_day, special_session
    if is_trading_day("KRX", day) is not True:
        return None
    special = special_session("KRX", day)
    windows = special.windows() if special else ((clock_time(9), clock_time(15, 30)),)
    for start, end in windows:
        if start <= observed < end:
            return day.isoformat(), start.strftime("%H:%M"), end.strftime("%H:%M")
    return None


def profile_score_context(profile, instrument):
    """Freeze observations from this profile load. Do not infer dated depth or peer membership."""
    if instrument is None or getattr(profile, "instrument", None) != instrument:
        return None
    values = getattr(profile, "values", None) or {}
    sources = getattr(profile, "sources", None) or {}
    fetched = getattr(profile, "fetched", None) or {}
    book = values.get("orderbook") if instrument.asset == "domestic_stock" and sources.get("orderbook") == "KIS" else None
    return deepcopy({
        "instrument": instrument,
        "key_figures": values.get("key_figures", {}),
        "valuation_source": sources.get("quote"),
        "valuation_observed_at": fetched.get("quote"),
        "valuation_snapshots": getattr(profile, "valuation_snapshots", ()),
        "short_selling": values.get("short_selling", {}),
        "short_source": sources.get("short_selling"),
        "short_received_at": fetched.get("short_selling"),
        "orderbook": book,
        "orderbook_session": _depth_session(book),
    })


def _evidence_time(value):
    if not isinstance(value, str):
        return ""
    try:
        if len(value) == 10:
            return date.fromisoformat(value).isoformat()
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return stamp.astimezone(_KST).strftime("%Y-%m-%d %H:%M:%S KST") if stamp.tzinfo is not None else ""
    except (ValueError, OverflowError):
        return ""


def part_tip(result, key, lang):
    if key in ADDITIONAL_PARTS:
        part = result.get("components", {}).get(key) or {}
        note = part.get("explanation" if lang == "ko" else "explanation_en") or _t(lang, "qs_factor_missing")
        raw = part.get("raw")
        if isinstance(raw, dict):
            received = key == "valuation" and part.get("mode") == "absolute_bands"
            stamp = _evidence_time(raw.get("observed_at" if received else "as_of"))
            if stamp:
                note += " · " + _t(lang, "qs_quote_receipt" if received else "qs_observation", stamp=stamp)
        return note
    raw = part_raw(result, key)
    if raw is None:
        return ""
    sessions = result.get("sessions") or 0
    if key == "technical":
        return _t(lang, "qs_part_technical_tip", raw=_signed(raw))
    if key == "drawdown":
        return _t(lang, "qs_part_drawdown_tip", raw=_percent(raw), sessions=sessions)
    return _t(lang, "qs_part_tail_loss_tip", raw=_percent(-abs(raw)))


def methodology(lang):
    """core.research.qscore.q_score_help in the screen's register (해요체), one paragraph per item."""
    return tuple(part.strip() for part in polite(q_score_help(lang), lang).split("\n\n") if part.strip())


# Widgets ------------------------------------------------------------------------------------------------
class ScoreBar(QWidget):
    """One part's score, 0-100, as a short filled track."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(14)
        self.setMinimumWidth(48)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.value, self.colors = None, ("#E2E3DB", "#194C40")

    def set_value(self, value, colors):
        self.value, self.colors = value, colors
        self.update()

    def sizeHint(self):
        return QSize(120, 14)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        track, fill = (QColor(c) for c in self.colors)
        y, h = (self.height() - 6) / 2, 6
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(track)
        p.drawRoundedRect(QRectF(0, y, self.width(), h), h / 2, h / 2)
        if self.value is not None:
            width = max(h, min(1.0, max(0.0, self.value / 100)) * self.width())
            p.setBrush(fill)
            p.drawRoundedRect(QRectF(0, y, width, h), h / 2, h / 2)
        p.end()


def _wrap_card_label(widget):
    # QLabel's word wrapping depends on the installed font and available width.
    # Retain that dependency when setting the widget's size policy.
    widget.setWordWrap(True)
    policy = widget.sizePolicy()
    policy.setVerticalPolicy(QSizePolicy.Policy.Minimum)
    policy.setHeightForWidth(True)
    widget.setSizePolicy(policy)
    return widget


def _card_form(parent=None):
    form = QFormLayout(parent)
    form.setContentsMargins(0, 0, 0, 0)
    form.setHorizontalSpacing(10)
    form.setVerticalSpacing(8)
    form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    form.setFormAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
    form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
    form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
    return form


class QScoreCard(QFrame):
    """The Q-SCORE card (guide-card style, UI-D9): title and as-of, the score and stars, one reading, the three
    parts with their weights, the disclaimer and the methodology behind '자세히 ›'. Without a score: why, and what
    would give one."""
    more_toggled = pyqtSignal(bool)

    def __init__(self):
        super().__init__()
        self.setObjectName("sdQScore")
        self.setProperty("sd", "guideCard")
        self.language = "ko"
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 16)
        layout.setSpacing(10)
        head = _card_form()
        self.title = label("qsTitle")
        self.title.setText("Q-SCORE")
        self.as_of = _wrap_card_label(numbers(label("qsAsOf")))
        self.as_of.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        head.addRow(self.title, self.as_of)
        layout.addLayout(head)
        self.score_row = QWidget()
        score_form = _card_form(self.score_row)
        score_form.setHorizontalSpacing(0)
        score_figures = QWidget()
        score_figures.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred)
        figures = QHBoxLayout(score_figures)
        figures.setContentsMargins(0, 0, 0, 0)
        figures.setSpacing(6)
        self.score = numbers(label("qsScore", selectable=True))
        figures.addWidget(self.score, 0, Qt.AlignmentFlag.AlignBottom)
        self.out_of = numbers(label("qsOutOf"))
        figures.addWidget(self.out_of, 0, Qt.AlignmentFlag.AlignBottom)
        figures.addSpacing(10)
        self.stars = QLabel()
        self.stars.setProperty("sd", "qsStars")
        self.stars.setProperty("qg_literal", True)
        self.stars.setTextFormat(Qt.TextFormat.RichText)
        self.stars.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred)
        self.stars.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        score_form.addRow(score_figures, self.stars)
        layout.addWidget(self.score_row)
        self.headline = _wrap_card_label(label("qsReading"))
        layout.addWidget(self.headline)
        self.fix = _wrap_card_label(label("guideOne"))
        layout.addWidget(self.fix)
        self.parts_box = QWidget()
        self.parts_box.installEventFilter(self)
        # The label and its meter share a line while their actual font metrics
        # fit. Qt moves the meter below the label in a narrow sidebar.
        self.parts_form = _card_form(self.parts_box)
        self.parts_form.setHorizontalSpacing(0)
        self.parts_form.setContentsMargins(0, 2, 0, 0)
        self.parts = {}
        for key in PARTS + ADDITIONAL_PARTS:
            name = _wrap_card_label(label("qsPart"))
            weight = numbers(label("qsWeight"))
            bar = ScoreBar()
            value = numbers(label("qsValue"))
            value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            value.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred)
            meter = QHBoxLayout()
            # Include the name-to-meter gap in the field width Qt uses to decide whether to wrap.
            meter.setContentsMargins(10, 0, 0, 0)
            meter.setSpacing(10)
            meter.addWidget(weight)
            meter.addWidget(bar, 1)
            meter.addWidget(value)
            self.parts_form.addRow(name, meter)
            self.parts[key] = (name, weight, bar, value)
        layout.addWidget(self.parts_box)
        self.bars_note = _wrap_card_label(label("guideCaution"))
        layout.addWidget(self.bars_note)
        self.calculation_time = _wrap_card_label(label("guideCaution"))
        layout.addWidget(self.calculation_time)
        # Too short a history: how far it is from the 200 sessions the engine needs.
        self.progress_box = QWidget()
        progress_form = _card_form(self.progress_box)
        progress = QHBoxLayout()
        progress.setContentsMargins(0, 0, 0, 0)
        progress.setSpacing(10)
        self.progress_name = _wrap_card_label(label("qsPart"))
        self.progress_bar = ScoreBar()
        self.progress_value = numbers(label("qsValue"))
        progress.addWidget(self.progress_bar, 1)
        progress.addWidget(self.progress_value)
        progress_form.addRow(self.progress_name, progress)
        self.progress_box.hide()
        layout.addWidget(self.progress_box)
        self.disclaimer = _wrap_card_label(label("guideCaution"))
        layout.addWidget(self.disclaimer)
        self.more = QPushButton()
        self.more.setProperty("sd", "link")
        self.more.setProperty("qg_literal", True)
        self.more.setCheckable(True)
        self.more.setCursor(Qt.CursorShape.PointingHandCursor)
        self.more.toggled.connect(self._more_toggled)
        layout.addWidget(self.more, 0, Qt.AlignmentFlag.AlignLeft)
        self.details = QWidget()
        details = QVBoxLayout(self.details)
        details.setContentsMargins(0, 2, 0, 0)
        details.setSpacing(10)
        self.detail_labels = []
        self.details_layout = details
        self.details.hide()
        layout.addWidget(self.details)
        self.result, self.state = None, ""

    def _fit_factor_names(self):
        # WrapLongRows moves the meter below a long label, but a label whose
        # single-line hint exceeds the whole form still needs a width to wrap at.
        width = self.parts_box.contentsRect().width()
        if width <= 0:
            return
        for name, _, _, _ in self.parts.values():
            long_name = name.fontMetrics().horizontalAdvance(name.text()) > width
            name.setMaximumWidth(width if long_name else QWIDGETSIZE_MAX)
            name.setMinimumHeight(name.heightForWidth(width) if long_name else 0)

    def eventFilter(self, watched, event):
        if watched is self.parts_box and event.type() == QEvent.Type.Resize:
            self._fit_factor_names()
        return super().eventFilter(watched, event)

    def _more_toggled(self, on):
        self.details.setVisible(on)
        self.more.setText(_t(self.language, "guide_less" if on else "guide_more"))
        self.more_toggled.emit(on)

    def _set_details(self, paragraphs):
        from .indicator_picker import paragraph
        while len(self.detail_labels) < len(paragraphs):
            part = QLabel()
            part.setTextFormat(Qt.TextFormat.RichText)
            _wrap_card_label(part)
            part.setProperty("sd", "guideLong")
            part.setProperty("qg_literal", True)
            self.details_layout.addWidget(part)
            self.detail_labels.append(part)
        for index, part in enumerate(self.detail_labels):
            value = paragraphs[index] if index < len(paragraphs) else ""
            part.setText(paragraph(value) if value else "")
            part.setVisible(bool(value))

    def show_score(self, result, *, language, state="", colors=None):
        """Fill the card from a compute_q_score result (or None while `state` is 'waiting', 'loading' or
        'computing'). colors: track, fill, empty star and filled star colours."""
        if isinstance(result, dict) and result.get("status") == "ready":
            result = display_score(result) or {"status": "unavailable", "reason": "invalid_engine_output"}
        self.language = lang = language
        self.result, self.state = result, state
        track, fill, star_off, star_on = colors or ("#E2E3DB", "#194C40", "#D5D8CF", "#194C40")
        self.title.setText(_t(lang, "qs_title"))
        good = ready(result)
        context_score = good and result.get("methodology") == "Q-SCORE v0.3"
        calculated = _evidence_time(result.get("computed_at")) if context_score else ""
        self.calculation_time.setVisible(bool(calculated))
        self.calculation_time.setText(_t(lang, "qs_calculated", stamp=calculated) if calculated else "")
        self.score_row.setVisible(good)
        self.parts_box.setVisible(good)
        self.bars_note.setVisible(good)
        if good:
            score, stars = shown_score(result), int(result["stars"])
            self.score.setText(str(score))
            self.score.setToolTip(_t(lang, "qs_exact", score=f"{float(result['score']):.2f}"))
            self.out_of.setText(_t(lang, "qs_out_of"))
            self.stars.setText(f'<span style="color:{star_on}">{"★" * stars}</span>'
                               f'<span style="color:{star_off}">{"★" * (5 - stars)}</span>')
            self.stars.setAccessibleName(_t(lang, "qs_stars_name", stars=stars))
            self.stars.setToolTip(self.stars.accessibleName())
            self.headline.setText(reading(result, lang))
            self.fix.setText(_t(lang, "qs_feed_paused") if result.get("feed_state") in ("stale", "stopped", "error")
                             and len(str(result.get("as_of") or "")) > 10 else "")
            for key, (name, weight, bar, value) in self.parts.items():
                show_part = context_score or key in PARTS
                self.parts_form.setRowVisible(name, show_part)
                if not show_part:
                    continue
                points = part_score(result, key)
                share = part_weight(result, key)
                if context_score:
                    share = result["components"][key]["target_weight"]
                name.setText(_t(lang, f"qs_part_{key}"))
                weight.setText(_t(lang, "qs_weight", pct=f"{share * 100:.0f}") if points is not None and share is not None else "")
                bar.set_value(points, (track, fill))
                value.setText("—" if points is None else str(part_points(points)))
                tip = part_tip(result, key, lang)
                for widget in (name, weight, bar, value):
                    widget.setToolTip(tip)
            self._fit_factor_names()
            if context_score:
                covered = _finite(result.get("coverage_pct"))
                used = len(ready_component_keys(result))
                summary = _t(lang, "qs_coverage", method=result["methodology"], used=used, total=len(self.parts),
                             pct=f"{covered:.0f}") if covered is not None else result["methodology"]
                self.bars_note.setText(summary)
            else:
                self.bars_note.setText(_t(lang, "qs_legacy") if result.get("methodology") == "Q-SCORE v0.2"
                                       else _t(lang, "qs_bars_note"))
            price_time = as_of_text(result, lang)
            if context_score and price_time:
                price_time = _t(lang, "qs_price_basis", stamp=price_time)
            self.as_of.setText(price_time + " · " + str(result.get("source") or "") +
                               (" · 수정 일별" if lang == "ko" else " · adjusted daily"))
            start, end = result.get("history_start"), result.get("history_end")
            self.as_of.setToolTip(_t(lang, "qs_as_of_tip", sessions=result.get("sessions") or 0, start=start or "—",
                                     end=end or "—", method=result.get("methodology") or "") if start else "")
        else:
            why, fix = reason(result, lang, state=state)
            self.headline.setText(why)
            self.fix.setText(fix)
            self.as_of.setText("")
            self.as_of.setToolTip("")
        sessions = (result or {}).get("sessions") if isinstance(result, dict) else None
        short = (not good and isinstance(result, dict) and result.get("reason") == "insufficient_history"
                 and isinstance(sessions, int) and 0 < sessions < MIN_SESSIONS)
        self.progress_box.setVisible(short)
        if short:
            self.progress_name.setText(_t(lang, "qs_sessions"))
            self.progress_bar.set_value(sessions / MIN_SESSIONS * 100, (track, fill))
            self.progress_value.setText(_t(lang, "qs_sessions_value", sessions=sessions, needed=MIN_SESSIONS))
        self.fix.setVisible(bool(self.fix.text()))
        # Let the form put the date on its own line when even a full date
        # would be squeezed beside the title in the current numeric font.
        self.as_of.setMinimumWidth(self.as_of.fontMetrics().horizontalAdvance("0000-00-00"))
        self.as_of.setVisible(bool(self.as_of.text()))
        self.disclaimer.setText(_t(lang, "qs_disclaimer"))
        figures = figures_line(result, lang)
        details = []
        if context_score:
            details.append(_t(lang, "qs_coverage_note", pct=f"{result['coverage_pct']:.0f}"))
            for key in ADDITIONAL_PARTS:
                details.append(f"{_t(lang, 'qs_part_' + key)} · {part_tip(result, key, lang)}")
        if figures:
            details.append(figures)
        if good and result.get("methodology") == "Q-SCORE v0.2":
            details.append(_t(lang, "qs_legacy"))
        else:
            details.extend(methodology(lang))
        self._set_details(details)
        self.more.setText(_t(lang, "guide_less" if self.more.isChecked() else "guide_more"))
        self.more.setAccessibleName(_t(lang, "guide_more_name", name="Q-SCORE"))
        self.setAccessibleName(" · ".join(t for t in (_t(lang, "qs_title"), self.score.text() if good else "",
                                                      self.headline.text()) if t))


# The score runner -----------------------------------------------------------------------------------------
class StockScore(QObject):
    """The open stock's own Q-SCORE: one engine run per loaded daily history, live trades at most every
    LIVE_SECONDS, results of another stock or history dropped. `state`: 'idle', 'waiting' (a domestic stock whose
    daily history has not arrived) or 'computing' (the first run for this history). `runs` counts engine runs."""
    changed = pyqtSignal()
    LIVE_SECONDS = 5.0

    def __init__(self, parent=None, *, now=None):
        super().__init__(parent)
        self.now = now or (lambda: datetime.now(timezone.utc))
        self.instrument = None
        self.history = None
        self.market_context = None
        self.result = None
        self.state = "idle"
        self.runs = 0
        self._epoch = 0
        self._scored_history = None   # the history the current daily result was computed from
        self._tick = None             # the latest trade not yet scored
        self._running = None          # (epoch, history, tick) of the run in the job runner
        self._last_live = None        # time.monotonic() of the last trade run
        self._last_scored = None      # as_of of the last scored trade: an older trade is refused by the engine
        self._feed_live = False
        self.jobs = Jobs(self)
        self.jobs.succeeded.connect(self._done)
        self.jobs.failed.connect(self._failed)
        self.jobs.busy_changed.connect(self._busy)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._run_tick)

    def _refusal(self, reason_code):
        result = compute_q_score(None, now=self.now(), symbol=getattr(self.instrument, "code", ""))
        result["reason"] = reason_code
        return result

    def _supported(self):
        return self.instrument is not None and (self.instrument.asset == "domestic_stock" or (
            self.instrument.asset == "overseas_stock" and self.instrument.exchange in ("NAS", "NYS", "AMS")))

    def open(self, instrument):
        """A stock was opened: forget the last one (its running result will be dropped)."""
        self._epoch += 1
        self.instrument = instrument
        self.history = self.result = self._scored_history = self._tick = None
        self.market_context = None
        self._last_live = self._last_scored = None
        self.timer.stop()
        self._feed_live = False
        if instrument is None:
            self.state = "idle"
        elif not self._supported():
            self.state = "idle"
            self.result = self._refusal("unsupported_instrument")
        else:
            self.state = "waiting"
        self.changed.emit()

    def set_history(self, snapshot, reason_code="history_unavailable", *, profile=None):
        """The daily history the screen loaded for the open stock (StockProfile.daily_snapshot), or None with the
        reason there is none."""
        if not self._supported():
            return False
        if snapshot is None:
            self._epoch += 1
            self.market_context = None
            self.history = self._scored_history = self._tick = None
            self.timer.stop()
            self.result = self._refusal(reason_code)
            self.state = "idle"
            self.changed.emit()
            return False
        if snapshot.request.instrument != self.instrument or (profile is not None and
                getattr(profile, "instrument", None) != self.instrument):
            return False
        context = profile_score_context(profile, self.instrument)
        if snapshot is self.history and context == self.market_context:
            return False
        self._epoch += 1
        self._scored_history = None
        if context != self.market_context:
            self.result = None
        self.market_context = context
        self.history = snapshot
        if self.result is None:
            self.state = "computing"
            self.changed.emit()
        self._pump()
        return True

    def accept_tick(self, tick):
        """A KIS live trade of the open stock: scored with the daily history at most every LIVE_SECONDS."""
        if (not self._supported() or not isinstance(tick, MarketTick) or tick.source != "KIS WebSocket"
                or tick.instrument != self.instrument):
            return False
        self._tick = tick
        self._schedule()
        return True

    def set_feed(self, mode):
        """The chart's feed mode: once it is not live, the last score stops saying it is live."""
        self._feed_live = str(mode) in LIVE_STATES
        if self._feed_live:
            return
        self._tick = None
        self.timer.stop()
        if isinstance(self.result, dict) and self.result.get("live"):
            self.result = dict(self.result, live=False, feed_state="stopped")
            self.changed.emit()

    def stop(self):
        self._epoch += 1
        self._tick = None
        self.timer.stop()
        self.set_feed("stopped")
        if self.state == "computing":
            self.state = "waiting" if self.result is None and self._supported() else "idle"
        self.history = self._scored_history = None
        self.market_context = None

    def _schedule(self):
        if self.history is None or self._tick is None or self.timer.isActive():
            return
        wait = 0.0 if self._last_live is None else self.LIVE_SECONDS - (time.monotonic() - self._last_live)
        if wait <= 0:
            self._run_tick()
        else:
            self.timer.start(int(wait * 1000) + 1)

    def _run_tick(self):
        if self.jobs.busy or self.history is None or self._tick is None or self._scored_history is not self.history:
            return  # _busy() comes back here when the runner is free
        tick, self._tick = self._tick, None
        self._last_live = time.monotonic()
        self._launch(tick)

    def _pump(self):
        if self.jobs.busy or self.history is None:
            return
        if self._scored_history is not self.history:
            self._launch(None)
        elif self._tick is not None:
            self._schedule()

    def _launch(self, tick):
        token = (self._epoch, self.history, tick)
        history, now, previous = self.history, self.now(), self._last_scored
        context = self.market_context

        def run():
            if tick is None:
                return token, compute_q_score(history, now=now, market_context=context)
            return token, compute_q_score(history, latest_price=tick.price, as_of=tick.timestamp,
                                          previous_as_of=previous, now=now, market_context=context)

        if self.jobs.start(run):
            self._running = token
            self.runs += 1

    @pyqtSlot(object)
    def _done(self, payload):
        (epoch, history, tick), result = payload
        if epoch != self._epoch or history is not self.history:
            return   # another stock or a newer history: this result is stale
        if tick is None:
            self._scored_history = history
            self.result = result
        elif result.get("status") == "ready":
            self._last_scored = result.get("as_of")
            self.result = result if self._feed_live else dict(result, live=False, feed_state="stopped")
        else:
            return   # a refused trade (late, out of order, another price basis) leaves the score as it was
        self.state = "idle"
        self.changed.emit()

    @pyqtSlot(str)
    def _failed(self, _code):
        if self._running is None:
            return
        epoch, history, tick = self._running
        if epoch != self._epoch or history is not self.history or tick is not None:
            return
        self._scored_history = history
        self.result = self._refusal("engine_unavailable")
        self.state = "idle"
        self.changed.emit()

    @pyqtSlot(bool)
    def _busy(self, busy):
        if not busy:
            self._running = None
            self._pump()


__all__ = ["StockScore", "QScoreCard", "ScoreBar", "reading", "reason", "as_of_text", "badge_text", "pick",
           "ready", "shown_score", "figures_line", "methodology", "MIN_SESSIONS"]
