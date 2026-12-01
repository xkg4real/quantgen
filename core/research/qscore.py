"""Transparent, experimental Q-SCORE for Korean and US stocks.

This is a new display composite, not an approved trading strategy, a valuation,
or an estimate of future profit. It reuses QUANTGEN's existing technical-signal
and historical-risk engines without invoking providers, orders, AI, fitting or
research ledgers. All thresholds are explicit product-methodology choices;
they have not been calibrated or validated as return predictors.

Ticks replace the current provisional daily close (or add one new session),
never add a daily observation per tick. Callers retain the adjusted daily
baseline and throttle recomputation. Raw live-chart candles are not modified.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import math
from numbers import Real
from typing import Mapping
from zoneinfo import ZoneInfo

import numpy as np

from core.market.models import MarketSnapshot
from core.quant.history import History
from core.quant.risk import analyze_history
from core.quant.signals import compute_signals
from core.research.qscore_display import NOMINAL_WEIGHTS as WEIGHTS
from core.research.qscore_factors import compute_factors


METHODOLOGY = "Q-SCORE v0.3"
MIN_SESSIONS = 200
MAX_SESSIONS = 252
MAX_HISTORY_AGE_DAYS = 7
MAX_QUOTE_AGE_SECONDS = 120
MAX_FUTURE_QUOTE_SECONDS = 5
_KST = timezone(timedelta(hours=9))
_SOURCES = {"KIS", "KIS REST"}


def q_score_help(locale="ko") -> str:
    """User-facing engine overview; calculation details stay in the implementation."""
    language = str(getattr(locale, "language", getattr(locale, "locale", locale))).lower()
    if language.startswith("ko"):
        return (
            "Q-SCORE v0.3은 가격 흐름과 하락 위험, 하락·횡보 뒤 단기 회복을 살펴봐요. "
            "종목 자료가 있으면 PER·PBR, 공매도 거래 비중과 호가 잔량도 반영해요.\n\n"
            "자료 반영률은 계산에 사용한 항목의 원래 비중을 더한 값이에요. 자료가 빠지면 "
            "확인된 항목만으로 100점 만점의 부분 점수를 계산해요. 같은 항목과 기준으로 계산한 종목끼리 비교하세요.\n\n"
            "별은 확인된 조건을 얼마나 충족했는지 보여줘요. 반등 확률이나 기대수익률의 예측력은 검증되지 않았습니다."
        )
    return (
        "Q-SCORE v0.3 considers price trends, downside risk and a short-term recovery after a decline or range. "
        "When available, it also uses PER/PBR, short-sale share and order-book depth.\n\n"
        "Coverage is the sum of the original weights of the available factors. A partial score is rescaled to 100 "
        "using only those factors. Compare stocks scored on the same inputs and basis.\n\n"
        "Stars summarize observed conditions. This experimental indicator has unvalidated predictive power "
        "for rebounds or future returns."
    )


def _instant(value) -> datetime:
    parsed = value if isinstance(value, datetime) else datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("Timezone required")
    return parsed.astimezone(timezone.utc)


def _day(value, session_zone=_KST) -> date:
    if isinstance(value, datetime):
        return _instant(value).astimezone(session_zone).date()
    if isinstance(value, date):
        return value
    text = str(value)
    if len(text) == 10:
        return date.fromisoformat(text)
    return _instant(text).astimezone(session_zone).date()


def _positive(value) -> float:
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, Real):
        raise ValueError("Numeric price required")
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise ValueError("Positive finite price required")
    return number


def _field(row, name):
    return row.get(name) if isinstance(row, Mapping) else getattr(row, name)


def _result(status, reason, *, now, symbol="", source="", **fields):
    result = {
        "status": status, "reason": reason, "score": None, "stars": None,
        "as_of": None, "computed_at": now.isoformat(), "methodology": METHODOLOGY,
        "symbol": symbol, "source": source, "live": False, "components": {},
        "sessions": 0, "price_basis": "adjusted_daily", "experimental": True,
        "coverage_pct": 0, "coverage_status": "unavailable", "coverage_basis": "",
    }
    result.update(fields)
    return result


def compute_q_score(history, latest_price=None, as_of=None, *, source=None,
                    adjusted=None, interval="1d", symbol="", now=None,
                    previous_as_of=None, asset="domestic_stock", market_context=None) -> dict:
    """Compute a bounded, JSON-safe score or an explicit non-score state.

    ``history`` may be a History, a daily adjusted MarketSnapshot, or a sequence
    of Candle / mapping rows with ``timestamp`` and ``close``. Bare sequences
    require explicit ``source='KIS'`` and ``adjusted=True``. Metadata on History
    and MarketSnapshot is authoritative and cannot be overridden by keywords.

    ``as_of`` is the timestamp of an actual latest-price observation, not its
    download time. Supplying latest_price requires an aware timestamp. Without
    a latest price the result describes the last daily observation, live=False.
    Pass previous_as_of to reject out-of-order updates; this function is pure.
    The caller must stop labelling an old retained result live after disconnect.
    market_context may contain already-received observations for the same instrument.
    A partial score identifies its factors and coverage so unlike bases can be distinguished.
    """
    try:
        clock = _instant(now) if now is not None else datetime.now(timezone.utc)
    except (TypeError, ValueError, OverflowError):
        # A broken clock cannot be used to claim current market data.
        return _result("unavailable", "invalid_clock", now=datetime.now(timezone.utc))

    session_zone = _KST
    if isinstance(history, MarketSnapshot):
        asset = history.request.instrument.asset
    if asset == "overseas_stock":
        session_zone = ZoneInfo("America/New_York")

    def refuse(reason, *, status="unavailable", **fields):
        return _result(status, reason, now=clock, symbol=symbol, source=source or "", asset=asset, session_timezone=str(session_zone), **fields)

    try:
        if isinstance(history, MarketSnapshot):
            symbol = history.request.instrument.symbol
            source = history.source
            adjusted = history.request.adjusted
            interval = history.request.interval
            if asset not in ("domestic_stock", "overseas_stock") or (
                    asset == "overseas_stock" and history.request.instrument.exchange not in ("NAS", "NYS", "AMS")):
                return refuse("unsupported_instrument")
            rows = history.candles
            dates = [_day(row.timestamp, session_zone) for row in rows]
            values = [_positive(row.close) for row in rows]
        elif isinstance(history, History):
            symbol = history.symbol
            source = history.source
            adjusted = history.adjustment in ("split", "total")
            if len(history.dates) != len(history.closes):
                return refuse("invalid_history")
            dates = [_day(d, session_zone) for d in history.dates]
            values = [_positive(p) for p in history.closes]
        else:
            rows = tuple(history) if history is not None else ()
            dates = [_day(_field(row, "timestamp"), session_zone) for row in rows]
            values = [_positive(_field(row, "close")) for row in rows]
    except (AttributeError, KeyError, TypeError, ValueError, OverflowError):
        return refuse("invalid_history")

    if asset not in ("domestic_stock", "overseas_stock"):
        return refuse("unsupported_instrument")
    if interval != "1d":
        return refuse("daily_history_required")
    if str(source or "").upper() not in _SOURCES:
        return refuse("unverified_source")
    if adjusted is not True:
        return refuse("adjusted_history_required")
    if len(values) < MIN_SESSIONS:
        return refuse("insufficient_history", status="insufficient_data", sessions=len(values))
    if any(b <= a or (b - a).days > 14 for a, b in zip(dates, dates[1:])):
        return refuse("invalid_history_dates")
    today = clock.astimezone(session_zone).date()
    if dates[-1] > today:
        return refuse("future_history")
    if (today - dates[-1]).days > MAX_HISTORY_AGE_DAYS:
        return refuse("stale_history")

    dates, values = dates[-MAX_SESSIONS:], values[-MAX_SESSIONS:]
    # Preserve the daily observations for recovery evidence when a live trade reprices the current bar.
    daily_values, daily_dates = tuple(values), tuple(dates)
    tick_time = None
    if latest_price is not None:
        try:
            price = _positive(latest_price)
            tick_time = _instant(as_of)
            previous = _instant(previous_as_of) if previous_as_of is not None else None
        except (TypeError, ValueError, OverflowError):
            return refuse("invalid_quote")
        age = (clock - tick_time).total_seconds()
        if age < -MAX_FUTURE_QUOTE_SECONDS:
            return refuse("future_quote")
        if age > MAX_QUOTE_AGE_SECONDS:
            return refuse("stale_quote")
        tick_day = tick_time.astimezone(session_zone).date()
        if (previous is not None and tick_time < previous) or tick_day < dates[-1]:
            return refuse("out_of_order_quote")
        # Conservative guard against mixing a split-adjusted scale with a raw
        # quote across a corporate action. Multi-session jumps can also trigger
        # this guard: refresh/review the history instead of inventing continuity.
        if not 0.65 <= price / values[-1] <= 1.35:
            return refuse("adjustment_mismatch")
        if tick_day == dates[-1]:
            values[-1] = price
        else:
            dates.append(tick_day)
            values.append(price)
            dates, values = dates[-MAX_SESSIONS:], values[-MAX_SESSIONS:]

    if max(values) == min(values):
        return refuse("flat_history", status="insufficient_data", sessions=len(values))
    series = History(symbol, str(source), tuple(d.isoformat() for d in dates), tuple(values),
                     adjustment="split", status="provisional_intraday" if tick_time else "")
    try:
        signals = compute_signals(series)
        risk = analyze_history(series)
        if not all(math.isfinite(v) for v in (signals.composite, risk.max_drawdown, risk.cvar_1d)):
            return refuse("invalid_engine_output")
        signal_score = float(np.clip((signals.composite + 100) / 2, 0, 100))
        drawdown_score = float(np.clip((1 - abs(risk.max_drawdown) / 0.40) * 100, 0, 100))
        tail_score = float(np.clip((1 - max(0, risk.cvar_1d) / 0.08) * 100, 0, 100))
        components = {
            "technical": {"score": signal_score, "raw": signals.composite,
                          "engine": "core.quant.signals.compute_signals", "signals": {
                              c.key: {"score": c.score, "weight": c.weight}
                              for c in signals.components}},
            "drawdown": {"score": drawdown_score, "raw": risk.max_drawdown,
                         "engine": "core.quant.risk.analyze_history", "backend": risk.engine},
            "tail_loss": {"score": tail_score, "raw": risk.cvar_1d,
                          "engine": "core.quant.risk.analyze_history", "backend": "local",
                          "confidence": 0.95},
        }
        for part in components.values():
            part["status"] = "ready"
        # Bare histories may carry display codes instead of fully qualified symbols. The factor
        # module validates instrument identity before accepting product-side observations.
        factors = compute_factors(daily_values, daily_dates, adjusted=adjusted, symbol=symbol,
                                  now=clock, context=market_context, asset=asset)
        components.update(factors)
        available = [key for key in WEIGHTS if components[key]["status"] == "ready"]
        coverage = sum(WEIGHTS[key] for key in available)
        for key, part in components.items():
            part["target_weight"] = WEIGHTS[key] / 100
            part["weight"] = WEIGHTS[key] / coverage if key in available else 0.0
        score = round(math.fsum(components[key]["score"] * components[key]["weight"]
                                for key in available), 2)
        stars = min(5, 1 + int(score // 20))
        basis = "|".join(key + ":" + str(components[key].get("mode") or "default") for key in available)
    except (ArithmeticError, AttributeError, TypeError, ValueError):
        return refuse("engine_unavailable")
    return _result(
        "ready", "", now=clock, symbol=symbol, source=str(source), score=score,
        coverage_pct=coverage, coverage_status="complete" if coverage == 100 else "partial",
        coverage_basis=basis,
        stars=stars, as_of=tick_time.isoformat() if tick_time else dates[-1].isoformat(),
        live=tick_time is not None, sessions=len(series), components=components,
        price_basis="provisional_daily" if tick_time else "adjusted_daily",
        history_start=dates[0].isoformat(), history_end=dates[-1].isoformat(),
        last_price=values[-1], asset=asset, session_timezone=str(session_zone),
    )
