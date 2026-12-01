"""Forecast adoption line F-2 (Diebold-Mariano), with Clark-West printed for reference only (roadmap ⑨-4/2/e;
criteria 4.1.2 F-2, F-3, F-7; rulings M-2, M-5, M-11, B-Q4).

Source of every rule: `docs/nautilus_bridge/MODEL_ADOPTION_CRITERIA_DRAFT_2026-11-04.md` ("the criteria"), section
4.1.2, as decided by the owner: M-5 of 2026-11-04 ("(가) MCS 포함 + DM 우위, 최소 500 원점, h>1은 α 0.05"), M-2
("모든 비교 단측 0.10"), M-11 (the borderline zone of 6.2, never adopted) and B-Q4 of 2026-11-11 ("기존 DM 검정으로
판정하고 Clark–West는 참고로만 인쇄", `docs/nautilus_bridge/OWNER_RULINGS_LOG.md`, section "결정 요청 P·A·B·C·D
묶음"). M-21 puts the code in this package.

What it computes, on the caller's realised targets and the two forecasts on the same origins:

- F-2: the loss differential d = L_challenger - L_incumbent under the registered loss (criteria 3.2 item 3; QLIKE or
  MSE, the functions of `core.quant.forecast_eval.LOSSES`), tested with `forecast_eval.dm_test` exactly as the
  criteria name it: Bartlett HAC with lags max(10, 2h), the Harvey-Leybourne-Newbold factor, p from t(n - 1). A win
  is t < 0 and one-sided p (half the two-sided p) <= alpha.
- F-7: alpha is 0.10 at h = 1 and 0.05 at h > 1 (M-5); fewer than 500 common origins and the DM line is printed
  only, with the status `insufficient_data` (criteria: "DM은 인쇄만 하고 채택하지 않습니다(INSUFFICIENT_DATA)").
- 6.2 (M-11): one-sided p in (0.10, 0.20] with t < 0 is `borderline`, never adopted.
- F-3 under B-Q4: when the caller declares the challenger nests the incumbent, `forecast_eval.cw_test` is printed
  as a reference line; it never changes the DM status or anything else. Without that declaration no Clark-West line
  is printed.
- 4.0 rule 6 (M-14): the holdout line of the last session on which a loss is realised (`check_sample_end`).

What it does not do. No outcome is assembled: `strategy_outcome` (⑨-4/2/c) is for strategies, and whether and how
a forecast outcome is assembled from F-1 to F-9 is not in the criteria text this unit applies (owner question). F-1
(calibration first), F-4 (MCS set), F-5 (Holm), F-6 (economic non-inferiority), F-8 (GW) and F-9 (registered
variants) are not computed. It does not decide which loss a registration uses, builds no forecast or target, and
reads no file, ledger, clock, environment or network itself.

Imports. At module level only `core.adoption.strategy_rules` (which imports `validate` and `gate_stats`).
`core.quant.forecast_eval` is imported inside `forecast_lines` when the lines are computed; importing it reads the
shipped FICC schema files (read only) and loads no config or dotenv. Its functions are called, never edited.
"""
from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from types import MappingProxyType
from typing import Optional

import numpy as np

from core.adoption.strategy_rules import (ALPHA_ONE_SIDED, BORDERLINE_P_MAX, AdoptionInputError, SampleEnd, _label,
                                          _series, _sessions, check_sample_end)

UNIT = "⑨-4/2/e"
CRITERIA_DOC = "docs/nautilus_bridge/MODEL_ADOPTION_CRITERIA_DRAFT_2026-11-04.md"

MIN_ORIGINS = 500                       # F-7, M-5: common origins, every h
ALPHA_H1 = ALPHA_ONE_SIDED              # F-7, M-2: h = 1 at one-sided 0.10
ALPHA_LONG_H = 0.05                     # F-7, M-5 (가): h > 1 at one-sided 0.05
ALPHAS = MappingProxyType({"h=1": ALPHA_H1, "h>1": ALPHA_LONG_H})
LOSS_NAMES = ("qlike", "mse")           # point-forecast losses of forecast_eval.LOSSES (tick loss is R-2, risk rules)
DM_STATUSES = ("win", "borderline", "not_won", "insufficient_data", "not_run")

_RULE = "F-2 (criteria 4.1.2, M-5)"
_CW_NOTE = ("reference only (B-Q4): Clark-West can show a win when the squared error does not fall, so it is not "
            "used in the decision")
_NO_OUTCOME_NOTE = ("no outcome on these lines: strategy_outcome (⑨-4/2/c) does not read them, and the assembly of a "
                    "forecast outcome from F-1 to F-9 is an owner question (⑨-4/2/e)")
_NOT_COVERED_NOTE = ("not computed here: F-1 calibration, F-4 MCS set, F-5 Holm, F-6 economic non-inferiority, F-8 GW, "
                     "F-9 registered variants")


def alpha_for(h: int) -> float:
    """F-7 under M-5: one-sided alpha 0.10 at h = 1, 0.05 at h > 1."""
    return ALPHA_H1 if h == 1 else ALPHA_LONG_H


def _horizon(h) -> int:
    if isinstance(h, bool) or not isinstance(h, (int, np.integer)) or int(h) < 1:
        raise AdoptionInputError(f"h must be an integer horizon >= 1, got {h!r}")
    return int(h)


def classify_dm(t: float, p_one: float, *, h: int, n: int) -> str:
    """F-2 / F-7 / 6.2 line status. Fewer than MIN_ORIGINS origins: "insufficient_data" (printed only). Otherwise a
    win is t < 0 and one-sided p <= alpha_for(h); "borderline" is t < 0 and one-sided p in (0.10, 0.20] (6.2, the
    same zone as S-3 and S-4); anything else is "not_won". At h > 1 a one-sided p in (0.05, 0.10] is neither a win
    nor in the 6.2 zone and is "not_won" (owner question 2)."""
    h = _horizon(h)
    tv, pv = float(t), float(p_one)
    if not math.isfinite(tv) or not math.isfinite(pv) or not 0.0 <= pv <= 1.0:
        raise AdoptionInputError(f"classify_dm needs a finite t and 0 <= p <= 1, got {tv}, {pv}")
    if int(n) < MIN_ORIGINS:
        return "insufficient_data"
    if tv >= 0.0:
        return "not_won"
    if pv <= alpha_for(h):
        return "win"
    if ALPHA_ONE_SIDED < pv <= BORDERLINE_P_MAX:
        return "borderline"
    return "not_won"


@dataclass(frozen=True)
class DmLine:
    other: str
    status: str
    loss: str
    h: int
    alpha: float
    t: float
    p_two: float               # forecast_eval.dm_test's p (two-sided, t(n - 1))
    p_one: float               # in the registered direction: p_two / 2 when t < 0, else 1 - p_two / 2
    mean_diff: float           # mean of L_challenger - L_incumbent (negative favours the challenger)
    n: int
    lag: int
    hln: float
    first_session: date
    last_session: date
    reason: str = ""
    rule: str = _RULE
    min_origins: int = MIN_ORIGINS
    borderline_max: float = BORDERLINE_P_MAX

    def line(self) -> str:
        head = f"F-2 vs {self.other} [{self.loss}, h {self.h}]"
        if self.status == "not_run":
            return f"{head}: NOT_RUN ({self.reason})"
        out = (f"{head}: DM t {self.t:+.4f}, one-sided p {self.p_one:.4g} (two-sided {self.p_two:.4g}; HAC lag "
               f"{self.lag}, HLN {self.hln:.4f}, t({self.n - 1})), mean loss difference {self.mean_diff:+.6g} on "
               f"{self.n} origins {self.first_session}..{self.last_session} -> {self.status} (win: t < 0 and p <= "
               f"{self.alpha:.2f}; borderline: p in ({ALPHA_ONE_SIDED:.2f}, {self.borderline_max:.2f}])")
        if self.status == "insufficient_data":
            out += f" [printed only: {self.n} origins, F-7 needs {self.min_origins}]"
        return out


@dataclass(frozen=True)
class ClarkWestReference:
    other: str
    status: str                # "printed" or "not_run"
    t: float
    p_one: float               # forecast_eval.cw_test's p (one-sided, normal)
    n: int
    lag: int
    reason: str = ""
    note: str = _CW_NOTE
    printed_only: bool = True

    def line(self) -> str:
        head = f"Clark-West vs {self.other} [reference only, B-Q4]"
        if self.status == "not_run":
            return f"{head}: NOT_RUN ({self.reason})"
        return (f"{head}: t {self.t:+.4f}, one-sided p {self.p_one:.4g} (HAC lag {self.lag}, {self.n} origins, "
                f"squared error, challenger nests the incumbent); {self.note}")


@dataclass(frozen=True)
class ForecastLines:
    dm: DmLine
    cw: Optional[ClarkWestReference]
    sample_end: SampleEnd
    notes: tuple
    unit: str = UNIT

    def lines(self) -> tuple:
        out = [f"{self.unit} forecast lines ({self.dm.loss}, h {self.dm.h}, alpha {self.dm.alpha:.2f})",
               self.sample_end.line(), self.dm.line()]
        if self.cw is not None:
            out.append(self.cw.line())
        return tuple(out) + tuple(self.notes)


def _target(values, name: str, n: int) -> np.ndarray:
    arr = _series(values, name)
    if arr.size != n:
        raise AdoptionInputError(f"{name}: {arr.size} values but {n} sessions")
    return arr


def forecast_lines(*, y, challenger, incumbent, sessions: Sequence, h, loss: str, nested: bool = False,
                   incumbent_label: str = "incumbent") -> ForecastLines:
    """F-2 against the incumbent, F-7, the 6.2 zone and the holdout line for one registration (criteria 4.1.2; M-2,
    M-5, M-11, M-14, B-Q4).

    `y` is the realised target and `challenger` / `incumbent` the two forecasts of it on the same origins (one value
    each per origin; nothing is trimmed or filled). `sessions` gives, per origin, the session on which its target is
    realised (origin + h), strictly increasing; the holdout line reads the last one. `h` is the forecast horizon in
    sessions and `loss` the registered loss, "qlike" or "mse" (`forecast_eval.qlike` / `mse`). QLIKE needs positive
    forecasts and a non-negative target. `nested=True` declares that the challenger nests the incumbent: Clark-West
    (`forecast_eval.cw_test(y, incumbent, challenger, h=h)`) is then printed as a reference line only (B-Q4)."""
    from core.quant import forecast_eval as FE

    h = _horizon(h)
    loss = _label(loss, "loss")
    if loss not in LOSS_NAMES:
        raise AdoptionInputError(f"loss must be one of {LOSS_NAMES} (the registered point-forecast loss), got {loss!r}")
    if not isinstance(nested, bool):
        raise AdoptionInputError(f"nested must be True or False, got {nested!r}")
    other = _label(incumbent_label, "incumbent_label")
    days = _sessions(sessions, "sessions")
    if not days:
        raise AdoptionInputError("no origins to compare")
    yv = _target(y, "y", len(days))
    fc = _target(challenger, "challenger", len(days))
    fi = _target(incumbent, "incumbent", len(days))
    if loss == "qlike":
        if np.any(fc <= 0) or np.any(fi <= 0):
            raise AdoptionInputError("QLIKE needs positive forecasts")
        if np.any(yv < 0):
            raise AdoptionInputError("QLIKE needs a non-negative target")
    lc, li = FE.LOSSES[loss](yv, fc), FE.LOSSES[loss](yv, fi)
    res = FE.dm_test(lc, li, h=h)
    n, lag, alpha = int(res["n"]), int(res["lag"]), alpha_for(h)
    common = dict(other=other, loss=loss, h=h, alpha=alpha, n=n, lag=lag, first_session=days[0], last_session=days[-1],
                  mean_diff=float(res["mean_diff"]), hln=float(res["hln"]))
    t, p_two = float(res["t"]), float(res["p"])
    if not (math.isfinite(t) and math.isfinite(p_two)):
        why = ("fewer than 2h + 1 origins for the HLN factor" if n <= 2 * h
               else "the HAC variance of the loss difference is zero or undefined")
        dm = DmLine(status="not_run", t=t, p_two=p_two, p_one=float("nan"), reason=why, **common)
    else:
        p_one = p_two / 2.0 if t < 0 else 1.0 - p_two / 2.0
        dm = DmLine(status=classify_dm(t, p_one, h=h, n=n), t=t, p_two=p_two, p_one=p_one, **common)
    cw = None
    if nested:
        r = FE.cw_test(yv, fi, fc, h=h)
        if math.isfinite(r["t"]) and math.isfinite(r["p"]):
            cw = ClarkWestReference(other=other, status="printed", t=float(r["t"]), p_one=float(r["p"]),
                                    n=int(r["n"]), lag=int(r["lag"]))
        else:
            cw = ClarkWestReference(other=other, status="not_run", t=float(r["t"]), p_one=float("nan"),
                                    n=int(r["n"]), lag=int(r["lag"]),
                                    reason="the HAC variance of the adjusted differential is zero or undefined")
    return ForecastLines(dm=dm, cw=cw, sample_end=check_sample_end(days[-1]),
                         notes=(_NO_OUTCOME_NOTE, _NOT_COVERED_NOTE))
