"""DRAFT of the Stage 0 grid for attempt 2 (DIDM-4/c). NOT REGISTERED, NOT RUN.

Nothing here is used by the registered run (tools/didm/stage0_report.py reads core/didm/sim/power.py
GRID_V0 only) and nothing here is written into power.ATTEMPTS. The draft exists so that, once the owner
has answered the questions of docs/didm/PREREG_V0_1_PROPOSAL_2026-11-24.md, the grid can be reviewed,
changed where the answers require, committed as the registered grid and only then run.

Why another grid: the sample path "filings + GDELT metadata" (docs/didm/SAMPLE_PATH_IMPACT_2026-11-24.md)
changes two things the first grid assumed.

* Event rate. GRID_V0 pools 14 types at 0.07 per unit-day. Filings whose type is known are assumed to
  come 5 to 10 times a year per firm: 0.02 to 0.04 per unit-day (an estimate quoted from the sample plan;
  not measured).
* Direction information. GRID_V0 lets the scorer see decisive direction probabilities
  (Dirichlet(0.6, 0.6, 0.3): root-mean-square of P(+1) - P(-1) about 0.57). A reader of a company's own
  release, or a proxy such as a year-on-year change, knows less. The draft keeps the scorer calibrated and
  makes it less decisive: Dirichlet(2, 2, 1) gives about 0.64 of the base root-mean-square, Dirichlet(6, 6, 3)
  about 0.39. These stand for the "purity 0.6 / 0.4" rows of the impact memo in information terms; they
  are not the same thing as a share of wrong signs.

Which cells gate, and which estimand is gated (the pooled 5-day difference of proposal (가), the network
term of (나)), depend on the owner's answers and are deliberately left unset here.
"""
from __future__ import annotations

from core.didm.sim.dgp import BP, Params
from core.didm.sim.power import PLANNED_DATES, RATE_POOLED

DRAFT_STATUS = "draft - not registered, not run"
CANDIDATE_UNITS = 820                 # the candidate universe of the sample plan (not decided)
RATE_FILINGS_HIGH, RATE_FILINGS_LOW = 0.04, 0.02
RATE_EARNINGS_ONLY = 0.016            # four results filings a year
INFORMATION = {                        # label -> Dirichlet concentration of the reported direction probabilities
    "full": (0.6, 0.6, 0.3),           # as GRID_V0
    "medium": (2.0, 2.0, 1.0),         # about 0.64 of the base RMS of P(+1) - P(-1)
    "low": (6.0, 6.0, 3.0),            # about 0.39
}


def _cell(**kw) -> Params:
    base = dict(n_units=CANDIDATE_UNITS, n_dates=PLANNED_DATES, event_rate=RATE_FILINGS_HIGH,
                theta0=50 * BP, delta=0.15, half_life=1.0, phi_total=10 * BP, psi=10 * BP, gamma=0.10, eta=0.05)
    base.update(kw)
    return Params(**base)


GRID_V0_1_DRAFT: tuple[tuple[str, Params], ...] = (
    # reference: the first grid's pooled design at the candidate universe (news text, direction known)
    ("K news pooled N820 full information", _cell(event_rate=RATE_POOLED)),
    # filings: event rate x direction information
    ("L filings rate 0.04 N820 full information", _cell()),
    ("M filings rate 0.04 N820 medium information", _cell(direction_concentration=INFORMATION["medium"])),
    ("N filings rate 0.04 N820 low information", _cell(direction_concentration=INFORMATION["low"])),
    ("O filings rate 0.02 N820 full information", _cell(event_rate=RATE_FILINGS_LOW)),
    ("P filings rate 0.02 N820 medium information", _cell(event_rate=RATE_FILINGS_LOW,
                                                         direction_concentration=INFORMATION["medium"])),
    ("Q filings rate 0.02 N820 low information", _cell(event_rate=RATE_FILINGS_LOW,
                                                      direction_concentration=INFORMATION["low"])),
    # the planned sample of the first grid, for comparison with attempt 1
    ("R filings rate 0.04 N200 full information", _cell(n_units=200)),
    ("S filings rate 0.02 N200 full information", _cell(n_units=200, event_rate=RATE_FILINGS_LOW)),
    # large events only (results filings): a 200 bp day-0 response, same delayed share
    ("T earnings only rate 0.016 N820 theta 200bp full information", _cell(event_rate=RATE_EARNINGS_ONLY, theta0=200 * BP)),
    ("U earnings only rate 0.016 N820 theta 200bp medium information",
     _cell(event_rate=RATE_EARNINGS_ONLY, theta0=200 * BP, direction_concentration=INFORMATION["medium"])),
    # sensitivity (never gated): a release reader that is over-confident, as a company's own text may make it
    ("V filings rate 0.04 N820 overconfident reader", _cell(overconfidence=2.0)),
)
SENSITIVITY_ONLY_DRAFT = ("V",)

# The line that would be appended to power.ATTEMPTS when (and only when) the grid is registered and run.
# The placeholders are filled then; this text is not an attempt record.
ATTEMPT_2_LINE_TEMPLATE = (
    "attempt 2 (<date>): grid <registered grid name>, 500 replications, seed <seed chosen before the run>. "
    "Changed after attempt 1: <owner-approved items of PREREG_V0_1>. Seen before this commit: the attempt 1 "
    "report, the exploratory power tables (stage0_explore) and the impact memo's standard-error conversions; "
    "no real return."
)

__all__ = ["ATTEMPT_2_LINE_TEMPLATE", "CANDIDATE_UNITS", "DRAFT_STATUS", "GRID_V0_1_DRAFT", "INFORMATION",
           "RATE_EARNINGS_ONLY", "RATE_FILINGS_HIGH", "RATE_FILINGS_LOW", "SENSITIVITY_ONLY_DRAFT"]
