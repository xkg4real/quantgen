"""Baseline strategy P&L for S-4: SMA-200 and 60/40 (roadmap ⑨-4/2/d; criteria 2.3, rulings M-4, M-21, B-Q7).

Source of every rule: `docs/nautilus_bridge/MODEL_ADOPTION_CRITERIA_DRAFT_2026-11-04.md` ("the criteria") section
2.3, approved as written by M-4 ("초안 2.3 표 그대로"), and the owner's answer B-Q7 of 2026-11-11 ("전부승인",
`docs/nautilus_bridge/OWNER_RULINGS_LOG.md`, section "결정 요청 P·A·B·C·D 묶음"): the 60/40 is put back to its
weights every 21 trading days and pays costs only on what is actually bought and sold. M-21 puts the new baseline
code in this package, outside the Nautilus fingerprint and outside the gate package's harness sources.

What it computes. The daily net P&L of the two baselines criteria 2.3 defines and the repository did not have, on
the challenger's comparison sessions, so that S-4 (`strategy_rules.strategy_lines`, ⑨-4/2/a) can compare the
challenger with each of them:

- SMA-200, the trend_switch (E1) family's baseline: `strategies.trend_switch(prices, rule="sma", lookback=200,
  step=21)` on the sleeves the caller supplies (the challenger's), then `strategies.simulate` with the table rate
  of the cost class the caller names (`validate.cost_bp`) and the caller's cash rate on the unallocated fraction
  (criteria 2.3: the same cash convention on both sides). The function default lookback 210 is in the E1 grid and
  is not used. The rule's first decision is at price session 200 (0-based) and its first P&L is dated price session
  201: comparison sessions up to and including price session 200 (the first 201 sessions of the panel) are warm-up
  and cannot be compared; the first comparable session is price session 201.
- 60/40, the baseline of trend_switch (E1) and risk_parity (E3) on the US bundle: SPY 0.60 and TLT 0.40, put back
  to those weights every 21 sessions from the first price session supplied (`strategies._rebalance_days`, the
  calendar rule trend_switch uses), the weights drifting with prices in between, fully invested, the table cost
  `us` on the traded amount only (B-Q7). The criteria note that fixed weights in `strategies.simulate` are a daily
  rebalance without cost, so the drifting weight path and the traded amounts are new code here; the gross P&L of
  that path is `strategies.simulate` at zero cost and the cost is charged on the rebalance sessions. The KRX 60/40
  is not part of criteria 2.3 and is refused.

`core/quant/strategies.py` is a frozen harness source (`core.quant.gate_package.HARNESS_SOURCES`): its functions are
called, never edited. The only new constants are the criteria 2.3 definitions above (lookback 200, step 21, SPY
0.60, TLT 0.40, the cost class `us`); the cost rates are read from `validate.COST_BP_PER_SIDE`.

What it does not do. It runs no comparison and names no outcome (S-4 is `strategy_lines`, the outcome
`strategy_outcome`); it does not decide which baselines a registration needs (criteria 3.2 item 2, the
registration unit), derive a cost class from symbols, fetch prices, or read a file, ledger, clock, environment or
network itself. Equal weight, buy-and-hold, cash and the other 2.3 rows are existing comparisons, not this unit.

Imports. At module level only `core.quant.validate` and `core.adoption.strategy_rules` (which imports `validate` and
`gate_stats`), so importing this module loads no strategies, history, config or dotenv. `core.quant.strategies` is
imported inside `sma200_pnl` and `sixty_forty_pnl`, when a baseline is computed; it imports `core.quant.history`
and `config`, and a development build then loads `.env` as the Lab does.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from types import MappingProxyType

import numpy as np

from core.adoption.strategy_rules import (AdoptionInputError, SampleEnd, _fmt, _label, _numeric, _real,
                                          _sessions, check_sample_end)
from core.quant import validate as V

UNIT = "⑨-4/2/d"
CRITERIA_DOC = "docs/nautilus_bridge/MODEL_ADOPTION_CRITERIA_DRAFT_2026-11-04.md"

SMA200 = "SMA-200"
SIXTY_FORTY = "60/40"
SMA200_RULE = MappingProxyType({"rule": "sma", "lookback": 200, "step": 21})   # criteria 2.3, M-4
SIXTY_FORTY_WEIGHTS = MappingProxyType({"SPY": 0.6, "TLT": 0.4})   # criteria 2.3, M-4; the columns in this order
SIXTY_FORTY_STEP = 21                          # criteria 2.3, B-Q7: back to the weights every 21 trading days
SIXTY_FORTY_COST_CLASS = "us"                  # criteria 2.3: the table cost `us`

_RULE = "S-4 baseline (criteria 2.3, M-4)"
_SMA200_DEFINITION = ("strategies.trend_switch(rule='sma', lookback=200, step=21), then strategies.simulate; "
                      "the trend_switch (E1) family's baseline (criteria 2.3)")
_SIXTY_FORTY_DEFINITION = ("SPY 0.60, TLT 0.40, put back to these weights every 21 sessions from the first price "
                           "session, weights drifting with prices in between; costs on the traded amount only "
                           "(B-Q7); the baseline of trend_switch (E1) and risk_parity (E3) on the US bundle "
                           "(criteria 2.3)")
_FULLY_INVESTED = "fully invested: no unallocated fraction, so the cash convention of criteria 2.3 applies to none"
_S4_NOTE = ("no comparison and no outcome on these lines: S-4 compares the challenger with this P&L through "
            "strategy_lines(baselines={name: pair()}) (⑨-4/2/a)")


def _strategies():
    """The frozen harness `core.quant.strategies`, imported when a baseline is computed (see the module docstring)."""
    from core.quant import strategies
    return strategies


# --------------------------------------------------------------------------- #
# Input checks
# --------------------------------------------------------------------------- #
def _numeric_of(values, name: str, what: str) -> np.ndarray:
    """`strategy_rules._numeric` (the same dtype rule), refused with a message that names what the input is: that
    function's text, which the earlier units keep, names daily P&L, and closes and cash rates are not P&L."""
    try:
        return _numeric(values, name)
    except AdoptionInputError:
        pass
    try:
        got = f", got dtype {np.asarray(values).dtype}"
    except (TypeError, ValueError):
        got = ""
    raise AdoptionInputError(f"{name} must be {what} (integer or float){got}")


def _panel(prices, symbols, price_dates):
    P = _numeric_of(prices, "prices", "a numeric T x N matrix of closes")
    if P.ndim != 2 or P.shape[0] < 2 or P.shape[1] < 1:
        raise AdoptionInputError(f"prices must be a T x N matrix of closes with T >= 2, got shape {P.shape}")
    if not np.all(np.isfinite(P)) or not np.all(P > 0):
        raise AdoptionInputError("prices must be finite and > 0")
    if not isinstance(symbols, (tuple, list)):
        raise AdoptionInputError("symbols must be a tuple or list of labels, one per price column")
    names = tuple(_label(s, "symbol") for s in symbols)
    if len(names) != P.shape[1]:
        raise AdoptionInputError(f"{len(names)} symbols for {P.shape[1]} price columns")
    if len(set(names)) != len(names):
        raise AdoptionInputError(f"duplicate symbols: {names}")
    dates = _sessions(price_dates, "price sessions")
    if len(dates) != P.shape[0]:
        raise AdoptionInputError(f"prices: {P.shape[0]} rows but {len(dates)} price sessions")
    return P.copy(), names, dates


def _window(dates: tuple, challenger_dates: Sequence, first: int):
    """The P&L index of each comparison session. P&L index k is held over price sessions k -> k + 1 and dated
    `dates[k + 1]` (`strategies.simulate`); indices below `first` are warm-up and refused, never compared."""
    sess = _sessions(challenger_dates, "challenger sessions")
    if not sess:
        raise AdoptionInputError("challenger has no sessions")
    where = {d: i for i, d in enumerate(dates)}
    ks = []
    for s in sess:
        i = where.get(s)
        if i is None or i == 0:
            raise AdoptionInputError(f"challenger session {s} has no baseline P&L: it is not a price session after "
                                     f"the first ({dates[0]}..{dates[-1]})")
        if i - 1 < first:
            raise AdoptionInputError(f"challenger session {s} is in the baseline's warm-up: its first P&L under the "
                                     f"rule is {dates[first + 1]}")
        ks.append(i - 1)
    return sess, np.asarray(ks, dtype=int)


def _cash(cash_daily, T: int):
    if np.ndim(cash_daily) == 0:
        return _real(cash_daily, "cash_daily")
    arr = _numeric_of(cash_daily, "cash_daily", "a number or numeric rates, one per price session")
    if arr.ndim != 1 or arr.size != T:
        raise AdoptionInputError(f"cash_daily must be a number or one rate per price session ({T}), got shape "
                                 f"{arr.shape}")
    if not np.all(np.isfinite(arr)):
        raise AdoptionInputError("cash_daily has non-finite values")
    return arr.copy()


def _cost_bps(cost_class) -> float:
    if not isinstance(cost_class, str) or cost_class not in V.COST_BP_PER_SIDE:
        raise AdoptionInputError(f"cost_class must be a row of validate.COST_BP_PER_SIDE "
                                 f"{sorted(V.COST_BP_PER_SIDE)}, got {cost_class!r}")
    return float(V.cost_bp(cost_class))


# --------------------------------------------------------------------------- #
# Result
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class BaselinePnl:
    name: str                 # SMA200 or SIXTY_FORTY, the S-4 label
    definition: str
    symbols: tuple
    cost_class: str           # a row of validate.COST_BP_PER_SIDE
    cost_bps: float           # its rate per side, read from the table
    cash: str                 # what the unallocated fraction earned (printed)
    daily: tuple              # net daily P&L on `sessions`
    sessions: tuple           # the challenger's comparison sessions
    first_rule_session: date  # the first session whose P&L the rule decides (after the warm-up)
    traded: float             # sum of |dw| traded on `sessions`
    cost: float               # sum of the daily cost on `sessions`
    rebalances: int           # scheduled rebalance (evaluation) sessions among `sessions`
    sharpe: float             # validate.sharpe of `daily`
    total_return: float       # strategies.summary of `daily`
    max_drawdown: float
    sample_end: SampleEnd
    rule: str = _RULE
    unit: str = UNIT

    def pair(self) -> tuple:
        """`(daily_pnl, sessions)` as `strategy_lines(baselines={name: pair})` takes it for S-4."""
        return np.asarray(self.daily, dtype=float), self.sessions

    def lines(self) -> tuple:
        return (f"{self.unit} baseline {self.name} [{self.rule}]: {self.definition}",
                f"baseline {self.name} on {', '.join(self.symbols)}: cost {self.cost_bps:g} bp per side "
                f"[{self.cost_class}]; {self.cash}; first P&L under the rule {self.first_rule_session}",
                f"baseline {self.name} net daily P&L on {len(self.sessions)} sessions {self.sessions[0]}.."
                f"{self.sessions[-1]}: Sharpe {_fmt(self.sharpe)}, total return {self.total_return:+.4%}, max "
                f"drawdown {self.max_drawdown:.4%}; traded {self.traded:.4f} (sum of |dw|) with {self.rebalances} "
                f"scheduled rebalance sessions, cost {self.cost:.4%}",
                self.sample_end.line(),
                _S4_NOTE)


def _result(S, *, name, definition, names, cost_class, cost_bps, cash, net, traded, cost, schedule, ks, sess,
            dates, first) -> BaselinePnl:
    daily = net[ks]
    summary = S.summary(daily)
    return BaselinePnl(name=name, definition=definition, symbols=names, cost_class=cost_class, cost_bps=cost_bps,
                       cash=cash, daily=tuple(float(x) for x in daily), sessions=sess,
                       first_rule_session=dates[first + 1], traded=float(np.sum(traded[ks])),
                       cost=float(np.sum(cost[ks])), rebalances=int(np.isin(ks, schedule).sum()),
                       sharpe=float(V.sharpe(daily)), total_return=float(summary["total_return"]),
                       max_drawdown=float(summary["max_drawdown"]), sample_end=check_sample_end(sess[-1]))


# --------------------------------------------------------------------------- #
# SMA-200 (criteria 2.3, M-4)
# --------------------------------------------------------------------------- #
def sma200_pnl(prices, price_dates: Sequence, *, symbols, cost_class: str, cash_daily,
               challenger_dates: Sequence) -> BaselinePnl:
    """SMA-200 baseline P&L (criteria 2.3 SMA-200, M-4; for S-4 of 4.2.2): `strategies.trend_switch(P,
    rule="sma", lookback=200, step=21)` on the caller's T x N closes (the challenger's sleeves, columns named by
    `symbols`, rows dated by `price_dates`), then `strategies.simulate(P, W, cost_bps=validate.cost_bp(cost_class),
    cash_daily=cash_daily)`, restricted to `challenger_dates`.

    `cost_class` is a row of `validate.COST_BP_PER_SIDE` (the registration's venue, for example "us" or
    "krx_etf"); criteria 2.3 states the table cost for 60/40 only, and this function charges the table rate of the
    class named, never another number. `cash_daily` is the challenger's cash rate per session (a number or one per
    price session), required because criteria 2.3 uses the same cash convention on both sides. The rule's first
    decision is at price session 200 (0-based), so its first P&L is dated price session 201; an earlier comparison
    session (any of the first 201 sessions of the panel) is warm-up and is refused (`AdoptionInputError`), as are
    sessions that are not price sessions, misaligned or malformed inputs, non-positive prices, an unknown cost class
    and a panel too short for one P&L under the rule. The calendar of `trend_switch` starts at price session 200 of
    the panel given, so the caller passes the panel the challenger was run on."""
    P, names, dates = _panel(prices, symbols, price_dates)
    lookback, step = SMA200_RULE["lookback"], SMA200_RULE["step"]
    T = P.shape[0]
    if T < lookback + 2:
        raise AdoptionInputError(f"SMA-200 needs at least {lookback + 2} price sessions for one P&L under the rule, "
                                 f"got {T}")
    cost_bps = _cost_bps(cost_class)
    cash = _cash(cash_daily, T)
    sess, ks = _window(dates, challenger_dates, lookback)
    S = _strategies()
    W = S.trend_switch(P, **SMA200_RULE)
    net, turnover = S.simulate(P, W, cost_bps=cost_bps, cash_daily=cash)
    cash_text = (f"cash {cash:.6g} per session on the unallocated fraction" if isinstance(cash, float) else
                 "cash: the caller's rate per price session on the unallocated fraction")
    return _result(S, name=SMA200, definition=_SMA200_DEFINITION, names=names, cost_class=cost_class,
                   cost_bps=cost_bps, cash=cash_text + " (criteria 2.3: the challenger's convention)", net=net,
                   traded=turnover, cost=turnover * cost_bps * S.BP, schedule=S._rebalance_days(T, step, lookback),
                   ks=ks, sess=sess, dates=dates, first=lookback)


# --------------------------------------------------------------------------- #
# 60/40 (criteria 2.3, M-4, B-Q7)
# --------------------------------------------------------------------------- #
def sixty_forty_pnl(prices, price_dates: Sequence, *, symbols, challenger_dates: Sequence) -> BaselinePnl:
    """60/40 baseline P&L (criteria 2.3 60/40, M-4, B-Q7; for S-4 of 4.2.2) on the caller's T x 2 closes of SPY and
    TLT (`symbols` must be ("SPY", "TLT"), in that order), restricted to `challenger_dates`.

    The book holds SPY 0.60 and TLT 0.40 at price session 0 and at every 21st session after it
    (`strategies._rebalance_days(T, 21, 0)`); in between the weights drift with prices (w_i P_i(t) / P_i(t-1),
    renormalised), so no trade happens. The amount traded on a rebalance session is the sum of |target - drifted
    weight|, and the first purchase (1.0) is a trade, charged on the first P&L session as `strategies.simulate`
    charges an entry. The gross P&L of the weight path is `strategies.simulate(P, W, cost_bps=0.0, cash_daily=0.0)`
    (fully invested, so no fraction earns cash) and the net P&L subtracts the traded amount at the table rate `us`
    (`validate.cost_bp`) on each rebalance session only (B-Q7: "실제 사고판 만큼만 비용을 뗌"). The calendar
    starts at the first price session given, so the caller passes the panel the challenger was run on.

    Refused (`AdoptionInputError`): other symbols or another order (the KRX 60/40 is not in criteria 2.3), sessions
    that are not price sessions after the first, misaligned or malformed inputs and non-positive prices."""
    P, names, dates = _panel(prices, symbols, price_dates)
    if names != tuple(SIXTY_FORTY_WEIGHTS):
        raise AdoptionInputError(f"60/40 takes the closes of {tuple(SIXTY_FORTY_WEIGHTS)} in that order (criteria "
                                 f"2.3; the KRX 60/40 is not included), got {names}")
    T = P.shape[0]
    cost_bps = _cost_bps(SIXTY_FORTY_COST_CLASS)
    sess, ks = _window(dates, challenger_dates, 0)
    S = _strategies()
    target = np.array([SIXTY_FORTY_WEIGHTS[s] for s in names], dtype=float)
    schedule = S._rebalance_days(T, SIXTY_FORTY_STEP, 0)
    due = np.zeros(T, dtype=bool)
    due[schedule] = True
    W = np.empty_like(P)
    traded = np.zeros(T)
    W[0], traded[0] = target, float(np.abs(target).sum())
    for t in range(1, T):
        grown = W[t - 1] * (P[t] / P[t - 1])
        drifted = grown / grown.sum()
        if due[t]:
            traded[t] = float(np.abs(target - drifted).sum())
            W[t] = target
        else:
            W[t] = drifted
    gross, _ = S.simulate(P, W, cost_bps=0.0, cash_daily=0.0)
    cost = traded[:-1] * cost_bps * S.BP
    return _result(S, name=SIXTY_FORTY, definition=_SIXTY_FORTY_DEFINITION, names=names,
                   cost_class=SIXTY_FORTY_COST_CLASS, cost_bps=cost_bps, cash=_FULLY_INVESTED, net=gross - cost,
                   traded=traded[:-1], cost=cost, schedule=schedule, ks=ks, sess=sess, dates=dates, first=0)
