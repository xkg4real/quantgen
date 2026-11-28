"""Experimental Q-SCORE observations, computed solely from supplied stock records."""
from collections.abc import Mapping
from datetime import date, datetime, time, timedelta, timezone
import math
from statistics import fmean
from zoneinfo import ZoneInfo

from core.market.detail_insights import normalize_orderbook, number, peer_comparison, stock_peer_comparisons
from core.market.models import Instrument


_KST = timezone(timedelta(hours=9))
_BOOK_MAX_AGE = timedelta(seconds=120)
_REPORT_MAX_AGE = timedelta(days=7)


def _ready(score, mode, ko, en, **raw):
    return dict(status="ready", score=round(score, 2), reason="", mode=mode,
                explanation=ko, explanation_en=en, raw=raw)


def _missing(reason, ko, en):
    return dict(status="unavailable", score=None, reason=reason, mode="unavailable",
                explanation=ko, explanation_en=en, raw={})


def _map(value):
    return value if isinstance(value, Mapping) else {}


def _instant(value):
    try:
        stamp = value if isinstance(value, datetime) else datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return stamp.astimezone(timezone.utc) if stamp.utcoffset() is not None else None
    except (ValueError, TypeError, OverflowError):
        return None


def _day(value):
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        return None


def _fraction(a, b):
    """a / (a + b), including when a + b exceeds float range."""
    scale = max(a, b)
    return (a / scale) / (a / scale + b / scale) if scale > 0 else 0.5


def _valuation(context, clock):
    instrument = context["instrument"]
    snapshots = context.get("valuation_snapshots")
    zone = ZoneInfo("America/New_York") if instrument.asset == "overseas_stock" else _KST
    today = clock.astimezone(zone).date()
    bundle = stock_peer_comparisons(instrument, today.isoformat(), snapshots)
    if bundle and (today - _day(bundle.as_of)).days <= _REPORT_MAX_AGE.days:
        scores, details = [], {}
        for entry in snapshots:
            metric = entry["metric"]
            if metric not in ("per", "pbr") or entry["membership"]["kind"] != "sector":
                continue
            if not any(result["metric"] == metric for result in bundle.averages):
                continue
            known = _instant(entry.get("observed_at"))
            if entry.get("observed_at") is not None or bundle.as_of == today.isoformat():
                if known is None or known > clock or known.astimezone(zone).date().isoformat() < bundle.as_of:
                    continue
            rows = entry["observations"]
            own = next((_map(r) for r in rows if r.get("member") == instrument.symbol), {})
            value = number(own.get("value"), positive=True)
            if value is None or not isinstance(own.get("source"), str) or not own["source"].strip():
                continue
            membership = entry["membership"]
            peers = [member for member in membership["members"] if member != instrument.symbol]
            others = peer_comparison(dict(entry, membership=dict(membership, members=peers),
                                          observations=[r for r in rows if r["member"] != instrument.symbol]))
            if others["status"] != "available":
                continue
            scores.append(100 * _fraction(others["mean"], value))
            details[metric] = dict(value=value, peer_mean=others["mean"], peers=others["included"],
                                   period=entry["period"], basis=entry["basis"])
        if len(scores) == 2:
            return _ready(fmean(scores), "verified_peer",
                          "같은 업종·기간 기업의 평균 배수와 비교했어요. 평균보다 낮아도 저평가를 확정할 수 없어요.",
                          "Compares multiples against other companies in the same sector and period. A lower multiple alone does not establish fair value.",
                          metrics=details, as_of=bundle.as_of)

    figures = _map(context.get("key_figures"))
    per, pbr = (number(figures.get(k), positive=True) for k in ("per", "pbr"))
    observed = _instant(context.get("valuation_observed_at"))
    if (per is None or pbr is None or str(context.get("valuation_source", "")).upper() != "KIS"
            or instrument.asset != "domestic_stock" or observed is None or not timedelta(0) <= clock - observed <= _REPORT_MAX_AGE
            or any(n is not None and n <= 0 for n in (number(figures.get("eps")), number(figures.get("bps"))))):
        return _missing("valuation_basis_missing", "같이 확인된 양수 PER·PBR 또는 같은 기간의 업종 비교 자료가 필요해요.",
                        "Needs positive PER and PBR with a dated source, or a verified same-period sector comparison.")
    # The stock guide's illustrative ranges: <10/10–20/>20 and <1/1–3/>3.
    def band(value, low, high):
        return 65 if value < low else 35 if value > high else 50
    return _ready((band(per, 10, 20) + band(pbr, 1, 3)) / 2, "absolute_bands",
                  "관측된 PER·PBR을 설명용 구간에서 읽었어요. 업종 평균과 회계 기준이 확인되지 않아 싼 기업이라고 단정할 수 없어요.",
                  "Places observed PER and PBR in illustrative bands. Sector averages and accounting basis are unconfirmed.",
                  per=per, pbr=pbr, source="KIS", observed_at=observed.isoformat())


def _short(context, prices, days, clock):
    missing = _missing("short_window_unverified", "최근 20거래일 중 10일 이상의 공매도 비중과 같은 날 종가가 필요해요. 당일 잠정치는 다음 날 이후 수신 자료로 확인해요.",
                       "Needs at least 10 reported shares in 20 sessions and a matching close. A same-day report needs a subsequent dated receipt.")
    if context["instrument"].asset != "domestic_stock" or context.get("short_source") != "KIS":
        return missing
    received = _instant(context.get("short_received_at"))
    if received is None or not timedelta(0) <= clock - received <= _REPORT_MAX_AGE:
        return missing
    short = _map(context.get("short_selling"))
    latest, average = _map(short.get("latest")), _map(short.get("average"))
    day = _day(latest.get("date"))
    # A report received on its own market date can still be partial, even after a
    # nominal closing time on a special-session day. Require a later-date receipt.
    if not day or day >= clock.astimezone(_KST).date() or day not in days[-2:]:
        return missing
    if day != days[-1] and days[-1] != clock.astimezone(_KST).date():
        return missing
    window_end = days.index(day) + 1
    window = days[max(0, window_end - 20):window_end]
    receipt_day = received.astimezone(_KST)
    if (len(window) < 20 or day >= receipt_day.date()
            or (clock.astimezone(_KST).date() - day).days > _REPORT_MAX_AGE.days):
        return missing
    daily = short.get("daily")
    if not isinstance(daily, (tuple, list)) or len(daily) < 20:
        return missing
    ratios = []
    for expected, item in zip(window, daily[-20:]):
        if not isinstance(item, (tuple, list)) or len(item) < 2 or _day(item[0]) != expected:
            return missing
        if item[1] is not None:
            r = number(item[1], nonnegative=True)
            if r is None or r > 100:
                return missing
            ratios.append(r)
    share = number(latest.get("short_ratio_pct"), nonnegative=True)
    declared = number(average.get("short_ratio_pct"), nonnegative=True)
    if (len(ratios) < 10 or share is None or declared is None or share != number(daily[-1][1])
            or type(average.get("sessions")) is not int or average["sessions"] != 20
            or type(average.get("reported_ratio")) is not int or average["reported_ratio"] != len(ratios)
            or _day(average.get("first_date")) != window[0] or _day(average.get("last_date")) != day
            or not math.isclose(declared, fmean(ratios), rel_tol=1e-9, abs_tol=1e-9)):
        return missing
    delta = share - declared
    last, prior = prices[window_end - 1], prices[window_end - 2]
    # A decrease in reported short selling alone earns no directional credit.
    score = 50
    if delta > 0 and last < prior:
        score -= min(delta, 5) * 5
    elif delta < 0 and last > prior:
        score += min(-delta, 5) * 5
    return _ready(score, "short_volume_price", "당일 공매도 거래량 비중과 최근 평균의 차이를 주가 방향과 함께 읽었어요. 잔고나 하락 확률을 뜻하지 않아요.",
                  "Reads the latest short volume share against its recent average alongside the price move. It does not measure outstanding positions or a probability.",
                  as_of=day.isoformat(), reported=len(ratios), sessions=20, share_pct=share, mean_pct=declared,
                  delta_pp=round(delta, 6), close=last, previous_close=prior, received_at=received.isoformat())


def _continuous_session(session, observed, now):
    # The caller obtains this date's opening and closing times from the KRX calendar.
    # A weekday alone cannot identify a holiday or a special session.
    if not isinstance(session, (list, tuple)) or len(session) != 3:
        return False
    day, opening, closing = session
    try:
        start = datetime.combine(_day(day), time.fromisoformat(opening), tzinfo=_KST)
        end = datetime.combine(_day(day), time.fromisoformat(closing), tzinfo=_KST) - timedelta(minutes=10)
        return start.weekday() < 5 and start <= observed <= now < end and observed.date() == now.date()
    except (TypeError, ValueError):
        return False


def _book(context, clock):
    raw = _map(context.get("orderbook"))
    if not raw:
        return _missing("orderbook_missing", "이 종목의 호가 자료를 기다리고 있어요.", "Waiting for a depth snapshot for this stock.")
    # The normalizer handles raw KIS as well as the already-normalized stock profile.
    book = normalize_orderbook(raw)
    if not book or context["instrument"].asset != "domestic_stock" or raw.get("source") != "KIS":
        return _missing("orderbook_invalid", "양방향 호가를 확인할 수 없어요.", "A two-sided KIS book is required.")
    date_value = raw.get("market_date")
    market_date = _day(date_value)
    provider_clock = book["provider_time"]
    contextual_stamp = context.get("orderbook_as_of")
    record_stamp = raw.get("provider_as_of")
    if contextual_stamp and record_stamp and _instant(contextual_stamp) != _instant(record_stamp):
        return _missing("orderbook_time_conflict", "호가 거래 시각이 서로 달라 반영을 기다려요.",
                        "Conflicting timestamps on this book prevent scoring.")
    explicit = contextual_stamp or record_stamp
    observed = _instant(explicit)
    if not explicit and market_date and provider_clock:
        t = time(int(provider_clock[:2]), int(provider_clock[2:4]), int(provider_clock[4:]))
        observed = datetime.combine(market_date, t, tzinfo=_KST)
    if observed is None:
        return _missing("orderbook_date_unverified", "호가의 거래일과 시각을 함께 확인할 수 없어 점수 반영을 기다려요.",
                        "Waiting for an order book with a verified market date and time.")
    local = observed.astimezone(_KST)
    received = _instant(book["received_at"])
    if (received is None or (date_value and market_date != local.date())
            or (provider_clock and provider_clock != local.strftime("%H%M%S")) or received < observed
            or not timedelta(0) <= clock - received <= _BOOK_MAX_AGE
            or not timedelta(0) <= clock - observed <= _BOOK_MAX_AGE
            or clock.astimezone(_KST).date() != local.date()
            or not _continuous_session(context.get("orderbook_session"), local, clock.astimezone(_KST))):
        return _missing("orderbook_session_unverified", "정규장 중 2분 이내의 양방향 호가가 필요해요.",
                        "Needs a two-sided snapshot from the continuous trading session within two minutes.")
    best = book["levels"][0]
    ask, bid, sell, buy = (best[k] for k in ("ask_price", "bid_price", "ask_qty", "bid_qty"))
    if any(x is None or x <= 0 for x in (ask, bid, sell, buy)) or ask < bid:
        return _missing("orderbook_invalid", "양쪽 최우선 가격과 대기 수량이 유효해야 해요.",
                        "Both best prices and queue sizes must be valid.")
    share = _fraction(buy, sell)
    return _ready(25 + 50 * share, "dated_depth", "최우선 매수·매도 대기 수량을 비교했어요. 한 시점의 주문은 체결 전에 취소될 수 있어요.",
                  "Compares quantities waiting at the best bid and ask. These orders can be cancelled before execution.",
                  as_of=observed.isoformat(), received_at=received.isoformat(), bid_qty=buy, ask_qty=sell,
                  bid_price=bid, ask_price=ask, spread_krw=ask - bid, bid_fraction=share)


def _rebound(prices, days):
    if len(prices) < 23:
        return _missing("rebound_history_missing", "조정 종가가 23거래일 이상 필요해요.", "Needs at least 23 adjusted daily closes.")
    # The 20-session range was observable before the candidate low and the two confirmation bars.
    base = prices[-23:-3]
    low, high = min(base), max(base)
    trough, first, last = prices[-3:]
    if high == low:
        return _missing("rebound_flat_range", "앞선 20거래일의 가격 범위가 없어 반등을 비교하기 어려워요.",
                        "The prior 20-session range is flat, so the recovery cannot be compared.")
    width = high - low
    near_low = trough <= low + width * .25
    rising_closes = trough < first < last
    confirmed = near_low and rising_closes and last >= low
    recent_mean = fmean(value / high for value in base[-5:])
    earlier_mean = fmean(value / high for value in base[:5])
    trend = "falling" if recent_mean < earlier_mean * .98 else "rising" if recent_mean > earlier_mean * 1.02 else "range"
    score = 50
    if confirmed and trend != "rising":
        recovered = min(1.0, (last - trough) / width)
        score += (25 if trend == "falling" else 35) * recovered
    elif last < first < trough:
        score = 35
    return _ready(score, "adjusted_range", "전 거래일까지의 종가로 가격 범위 하단에서 이틀 연속 회복했는지 봐요. 하락이 이어지면 반등 가점이 없어요.",
                  "Uses closes through the prior session to check for two rising closes after testing the low end of the range. A continuing decline earns no rebound credit.",
                  as_of=days[-1].isoformat(), prior_low=low, prior_high=high, trend=trend, near_low=near_low, two_rising_closes=rising_closes, recovered_range=confirmed)


def compute_factors(closes, dates, *, adjusted, symbol, now, context=None, asset=None):
    """Read only supplied records. Pass confirmed adjusted daily prices before any provisional tick."""
    clock = _instant(now)
    if clock is None:
        return {k: _missing("clock_invalid", "기준 시각이 필요해요.", "A timezone-aware evaluation time is required.")
                for k in ("valuation", "short", "orderbook", "rebound")}
    context = _map(context)
    instrument = context.get("instrument")
    matched = isinstance(instrument, Instrument) and instrument.asset in ("domestic_stock", "overseas_stock") and instrument.symbol == symbol
    if matched and asset is not None:
        matched = asset == instrument.asset
    try:
        prices = [number(x, positive=True) for x in closes]
        days = [_day(x) for x in dates]
    except TypeError:
        prices, days = [], []
    # Symbol-local trading dates come from the score engine's already-validated history.
    # Use the instrument venue when present rather than shifting a US session into the next KST day.
    us = asset == "overseas_stock" or (matched and instrument.asset == "overseas_stock")
    if asset is None and not matched:
        us = str(symbol).partition(":")[0] in ("NAS", "NYS", "AMS")
    local = clock.astimezone(ZoneInfo("America/New_York") if us else _KST)
    local_day = local.date()
    history_ok = (adjusted is True and bool(prices) and len(prices) == len(days) and None not in prices
                  and None not in days and all(0 < (b - a).days <= 14 for a, b in zip(days, days[1:]))
                  and 0 <= (local_day - days[-1]).days <= _REPORT_MAX_AGE.days)
    missing = _missing("context_missing", "같은 종목의 확인된 자료가 필요해요.", "Needs verified data for the same stock.")
    history_missing = _missing("history_unverified", "날짜가 맞는 수정 종가가 필요해요.", "Needs matching dated adjusted daily closes.")
    # A same-date daily bar may be provisional even after the usual close on a
    # special trading day. Rate that bar from the next local date onward.
    stop = -1 if days and days[-1] == local_day else None
    return {"valuation": _valuation(context, clock) if matched else missing.copy(),
            "short": _short(context, prices, days, clock) if matched and history_ok else (history_missing if matched else missing).copy(),
            "orderbook": _book(context, clock) if matched else missing.copy(),
            "rebound": _rebound(prices[:stop], days[:stop]) if history_ok else history_missing.copy()}
