"""DIDM-S2/d: from the time a filing could be seen to the decision that may first use it.

The data side gives each filing two times (core/didm/ingest/stage2_events.py): when it was public
(``published_at``) and the earliest time a decision may see it (``visible_at``; the FilingArticle's
``received_at``). A daily model does not decide at arbitrary instants: it decides at a market's session
open. This module turns the pair into that open, using the project's signed market calendars
(core/calendars: holidays, early closes, delayed opens) and nothing else.

Two readings of "the next open", as one setting:

    next_session_open         (default) the open of the first session whose local date is AFTER the local
                              date of ``published_at`` and whose open is at or after ``visible_at``. This
                              is PREREG_V0 5.1 "+1 trading day conservative lag" and the sample plan's
                              "next trading day's open": a filing accepted before today's open still waits
                              for tomorrow's.
    first_open_after_visible  the first session open at or after ``visible_at``: a filing accepted before
                              today's open is used at today's open.

The two differ only for filings that become visible before the open of a session day.

The calendars are read, never guessed: a date outside a calendar file's signed coverage, or an unsigned
file, raises DecisionCalendarError (the shipped files cover 2025-2027 for NYSE and 2026-2027 for KRX; see
docs/didm/DECISION_CALENDAR_V0.md). No network, no clock reads, no file access of its own.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta, timezone
from typing import Any, Sequence
from zoneinfo import ZoneInfo

MODES = ("next_session_open", "first_open_after_visible")
MARKET_OF_SOURCE = {"sec-edgar": "US", "opendart": "KR"}
MARKET_TZ = {"US": "America/New_York", "KR": "Asia/Seoul"}
MAX_GAP_DAYS = 40                    # no market here is closed this long; past it the search stops and refuses
PHASES = ("pre_open", "intraday", "after_close", "non_session")


class DecisionCalendarError(ValueError):
    pass


@dataclass(frozen=True)
class DecisionRule:
    mode: str = "next_session_open"

    def __post_init__(self) -> None:
        if self.mode not in MODES:
            raise DecisionCalendarError(f"mode is one of {list(MODES)}")

    @property
    def version(self) -> str:
        return f"decision-rule-{self.mode}"


DEFAULT = DecisionRule()


@dataclass(frozen=True)
class Decision:
    market: str
    session_date: date            # the session whose open is the decision
    decision_at: datetime         # that open, UTC
    phase: str                    # where published_at fell: pre_open / intraday / after_close / non_session
    session_flags: tuple[str, ...]   # of the decision session (early_close, csat, first_trading_day ...)
    calendar_version: str
    rule_version: str


def _clocks():
    from core.calendars import clocks, store          # imported late: a module that only names the rule needs neither
    return clocks, store


def _aware(value: Any, name: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None:
        raise DecisionCalendarError(f"{name} must be a timezone-aware datetime")
    return value.astimezone(timezone.utc)


def _session(market: str, d: date, cal):
    """SessionInfo of a session date, None for a non-session; coverage and sign-off problems are refused."""
    clocks, store = _clocks()
    try:
        if not clocks.is_session(market, d, cal=cal):
            return None
        info = clocks.session(market, d, cal=cal)
    except store.CalendarCoverageError:
        raise DecisionCalendarError(f"the {market} calendar does not cover {d.isoformat()}") from None
    except store.CalendarUnsigned:
        raise DecisionCalendarError(f"the {market} calendar for {d.isoformat()} is not signed") from None
    if info.open_utc is None:
        raise DecisionCalendarError(f"the {market} calendar has no open time for {d.isoformat()}")
    return info


def _phase(market: str, published: datetime, cal) -> str:
    local = published.astimezone(ZoneInfo(MARKET_TZ[market]))
    info = _session(market, local.date(), cal)
    if info is None:
        return "non_session"
    if published < info.open_utc:
        return "pre_open"
    return "intraday" if published <= info.close_utc else "after_close"


def decision_for(*, market: str, published_at: datetime, visible_at: datetime, rule: DecisionRule = DEFAULT,
                 cal=None) -> Decision:
    """The session open at which a filing public at ``published_at`` and visible at ``visible_at`` may first
    be used. ``cal`` is a core.calendars CalendarSet (None: the shipped, signed set)."""
    if market not in MARKET_TZ:
        raise DecisionCalendarError("market is US or KR")
    if not isinstance(rule, DecisionRule):
        raise DecisionCalendarError("rule must be a DecisionRule")
    published, visible = _aware(published_at, "published_at"), _aware(visible_at, "visible_at")
    if visible < published:
        raise DecisionCalendarError("a filing cannot be visible before it was public")
    tz = ZoneInfo(MARKET_TZ[market])
    phase = _phase(market, published, cal)
    if rule.mode == "next_session_open":
        probe = published.astimezone(tz).date() + timedelta(days=1)       # strictly after the public date
    else:
        probe = visible.astimezone(tz).date()
    limit = probe + timedelta(days=(visible - published).days + MAX_GAP_DAYS)
    while probe <= limit:
        info = _session(market, probe, cal)
        if info is not None and info.open_utc >= visible:
            return Decision(market, probe, info.open_utc, phase, tuple(sorted(info.flags)), info.calendar_version,
                            rule.version)
        probe += timedelta(days=1)
    raise DecisionCalendarError("no session open found for the filing")


def session_opens(market: str, first: date, last: date, *, cal=None) -> list[datetime]:
    """The opens of every session from ``first`` to ``last`` (inclusive), in order: the decision times."""
    if market not in MARKET_TZ:
        raise DecisionCalendarError("market is US or KR")
    if first > last:
        raise DecisionCalendarError("first is after last")
    out, probe = [], first
    while probe <= last:
        info = _session(market, probe, cal)
        if info is not None:
            out.append(info.open_utc)
        probe += timedelta(days=1)
    return out


def at_decisions(filing_articles: Sequence[Any], *, market: str, rule: DecisionRule = DEFAULT,
                 cal=None) -> tuple[list[Any], dict[str, Decision]]:
    """FilingArticle records of ONE market -> the same records with ``received_at`` moved to their decision
    open (never earlier than it was), and the decision of each by article_id. The time basis is kept: a
    replay article stays a replay article. A record of another market's source is refused, not skipped."""
    moved: list[Any] = []
    decisions: dict[str, Decision] = {}
    for fa in filing_articles:
        source = getattr(fa, "source_id", None)
        if MARKET_OF_SOURCE.get(source) != market:
            raise DecisionCalendarError(f"a {source} filing was given to the {market} decision calendar")
        decision = decision_for(market=market, published_at=fa.published_at, visible_at=fa.received_at, rule=rule, cal=cal)
        if fa.article_id in decisions:
            raise DecisionCalendarError("the same filing was given twice")
        decisions[fa.article_id] = decision
        moved.append(replace(fa, received_at=decision.decision_at))
    return sorted(moved, key=lambda a: (a.received_at, a.article_id)), decisions


__all__ = ["DEFAULT", "Decision", "DecisionCalendarError", "DecisionRule", "MARKET_OF_SOURCE", "MARKET_TZ", "MODES",
           "PHASES", "at_decisions", "decision_for", "session_opens"]
