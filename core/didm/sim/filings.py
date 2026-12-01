"""DIDM-S2/b: a synthetic world of company filings, for the "path B" wiring check
(docs/didm/SAMPLE_PATH_IMPACT_2026-11-24.md): the event's time, target and type come from the filing's
metadata, and the direction can only be read from the attached release text, which is handed to the
scorer in memory and stored nowhere.

What is different from the newsroom world (core/didm/sim/newsroom.py):

* every item is an official statement by the firm itself (credibility resolves to 1 at once; no
  rumours, no denials, no independent outlets, no re-publications);
* the title is a form title that says the item and the firm and nothing about good or bad news, so
  two filings of one kind share a title; each filing carries its own ``origin_id`` (accession number);
* an amendment is a separate filing of the same type a few days later (one event with the first
  filing under the decided event key);
* the body is a made-up release. Its figures say how good the news is; without the body there is
  nothing to read a direction from.

Everything is invented: no real filing, company, price, model, network or clock.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta, timezone

import numpy as np

from core.didm.entities.linker import Alias
from core.didm.llm.schema import TargetKind

START = datetime(2026, 10, 1, tzinfo=timezone.utc)        # decision time of day d is START + (d + 1) days
# form items a filing's metadata gives a type for (docs/didm/EVENT_RULES_V0.md), and their made-up titles
ITEMS = (("2.02", "earnings", "Results of Operations and Financial Condition"),
         ("2.01", "mergers_acquisitions", "Completion of Acquisition or Disposition of Assets"),
         ("5.02", "management", "Departure or Appointment of Directors or Officers"),
         ("4.01", "regulation_litigation", "Changes in Registrant's Certifying Accountant"))
_SYLLABLES = ("ba", "ce", "di", "fo", "gu", "ha", "ke", "li", "mo", "nu", "pa", "re", "si", "to", "vu", "za")
_FIGURES = re.compile(r"up-share (\d\.\d{4}) down-share (\d\.\d{4})")


@dataclass(frozen=True)
class Filing:
    article_id: str
    received_at: datetime
    published_at: datetime
    title: str
    body: str | None = field(repr=False)    # the attached release; in memory only
    source_tier: int = 1
    stance: int = 1
    official: bool = True
    origin_id: str = ""                     # accession number: a filing is its own origin
    # truth
    claim: int = -1                         # index of the event this filing belongs to
    amendment: bool = False                 # read by the pipeline under FilingRules (it is filing metadata)
    item_rows: tuple[tuple[str, str], ...] = ()     # (item code, title for that item alone); metadata too
    probs: tuple[float, float, float] | None = None  # truth: the figures in this filing's own release


@dataclass(frozen=True)
class Event:
    index: int
    firm: int
    day: int
    event_type: str
    probs: tuple[float, float, float]       # P(+1), P(-1), P(0) a calibrated reader of the release reports
    secondary_type: str | None = None       # a second item reported in the same filing, if any


@dataclass(frozen=True)
class World:
    n_firms: int
    n_days: int
    entity_ids: tuple[str, ...]
    aliases: tuple[Alias, ...]
    events: tuple[Event, ...]
    filings: tuple[Filing, ...]
    returns: np.ndarray                     # (days, firms)
    market: np.ndarray
    theta0: float

    def decision(self, day: int) -> datetime:
        return START + timedelta(days=day + 1)

    def without_bodies(self) -> tuple[Filing, ...]:
        """The same filings as path A sees them: metadata and form title only."""
        return tuple(replace(f, body=None) for f in self.filings)


def _name(i: int) -> str:
    a, b, c = _SYLLABLES[i % 16], _SYLLABLES[(i // 16 + 5) % 16], _SYLLABLES[(i * 7 + 3) % 16]
    return f"{(a + b + c).capitalize()}{i:02d} Holdings"


def release_text(probs: tuple[float, float, float], token: str) -> str:
    """A made-up release. The two figures are the stand-in for everything a reader would weigh."""
    return (f"Synthetic release {token}. This text is invented for a wiring check and describes no company. "
            f"Summary figures: up-share {probs[0]:.4f} down-share {probs[1]:.4f}. End of synthetic release.")


def read_release(body: str | None) -> tuple[float, float, float] | None:
    """What the stand-in scorer can read: the two figures, or nothing when there is no body."""
    found = _FIGURES.search(body or "")
    if not found:
        return None
    up, down = float(found.group(1)), float(found.group(2))
    return (up, down, max(0.0, 1.0 - up - down))


def build(*, n_firms: int = 30, n_days: int = 300, seed: int = 21, event_rate: float = 0.03, theta0: float = 0.01,
          amendment_share: float = 0.10, revision_share: float = 0.0, multi_item_share: float = 0.0) -> World:
    """``revision_share``: the share of amendments that change the figures (the others repeat them).
    ``multi_item_share``: the share of filings that report a second item of another type. Both are 0 by
    default, which gives the world of the first version of this module."""
    rng = np.random.default_rng(seed)
    entity_ids = tuple(f"SYN:F{i:03d}" for i in range(n_firms))
    names = [_name(i) for i in range(n_firms)]
    aliases = tuple(Alias(names[i], entity_ids[i], TargetKind.FIRM, date(2000, 1, 1)) for i in range(n_firms))
    events: list[Event] = []
    filings: list[Filing] = []
    last: dict[tuple[int, str], int] = {}
    counter = 0
    impact = np.zeros((n_days, n_firms))

    def draw_probs() -> tuple[float, float, float]:
        p = rng.dirichlet((0.7, 0.7, 0.3))
        up, down = round(float(p[0]), 4), round(float(p[1]), 4)
        return (up, down, max(0.0, 1.0 - up - down))

    def realise(probs) -> float:
        d = rng.random()
        return 1.0 if d < probs[0] else (-1.0 if d < probs[0] + probs[1] else 0.0)

    def add(day: int, minute: int, firm: int, items, event: int, probs, amendment: bool) -> None:
        nonlocal counter
        counter += 1
        when = START + timedelta(days=day, minutes=minute)
        form = "8-K/A" if amendment else "8-K"
        one = [f"Synthetic form {form} Item {item[0]} {item[2]}: {names[firm]}" for item in items]
        title = one[0] if len(items) == 1 else (
            f"Synthetic form {form} " + "; ".join(f"Item {item[0]} {item[2]}" for item in items) + f": {names[firm]}")
        accession = f"0000{firm:03d}-26-{counter:06d}"
        filings.append(Filing(f"fil-{counter:06d}", when, when - timedelta(minutes=2), title,
                              release_text(probs, accession), origin_id=accession, claim=event, amendment=amendment,
                              item_rows=tuple((item[0], text) for item, text in zip(items, one)), probs=probs))

    pending: list[tuple[int, int, float]] = []          # (day, firm, realised direction) in event order
    for day in range(n_days):
        for firm in range(n_firms):
            if rng.random() >= event_rate:
                continue
            item = ITEMS[int(rng.integers(len(ITEMS)))]
            if day - last.get((firm, item[1]), -100) < 9:          # one event per firm and type per window
                continue
            last[(firm, item[1])] = day
            probs = draw_probs()
            index = len(events)
            items = [item]
            if multi_item_share and rng.random() < multi_item_share:
                other = ITEMS[(ITEMS.index(item) + 1 + int(rng.integers(len(ITEMS) - 1))) % len(ITEMS)]
                if day - last.get((firm, other[1]), -100) >= 9:
                    last[(firm, other[1])] = day
                    items = sorted([item, other], key=ITEMS.index)        # priority order: the first is primary
            events.append(Event(index, firm, day, items[0][1], probs, items[1][1] if len(items) > 1 else None))
            minute = 600 + int(rng.integers(0, 600))
            add(day, minute, firm, items, index, probs, False)
            amend_day = None
            if rng.random() < amendment_share and day + 4 < n_days:
                amend_day = day + int(rng.integers(2, 5))
                amend_minute = 30 + int(rng.integers(0, 300))
            revised = None
            if amend_day is not None:
                if revision_share and rng.random() < revision_share:
                    revised = draw_probs()
                add(amend_day, amend_minute, firm, items, index, revised or probs, True)
            pending.append((index, amend_day if revised else -1, revised))

    # realised impacts, drawn after the filings so that the default world keeps its earlier filings
    for (index, amend_day, revised), e in zip(pending, events):
        first = realise(e.probs)
        impact[e.day, e.firm] += first
        if revised is not None:                                   # the correction moves the news by the difference
            impact[amend_day, e.firm] += realise(revised) - first
    market = 0.008 * rng.standard_normal(n_days)
    returns = theta0 * impact + 0.01 * rng.standard_normal((n_days, n_firms))
    return World(n_firms, n_days, entity_ids, aliases, tuple(events), tuple(filings), returns, market, theta0)


def oracle_shocks(world: World, amendment: str = "count", multi_item: str = "primary") -> np.ndarray:
    """The shock each decision day should see under the given reading of the two filing rules
    (core/didm/credibility/filing_rules.py), from the world's own truth and plain arithmetic. Every filing
    is official, so credibility is 1 and a filing adds the P(+1) - P(-1) of its own release.

    amendment   count: an amendment adds like any filing; drop: it adds nothing; changes_only: it adds its
                own value minus the first filing's.
    multi_item  primary: a filing adds once; split: once per item it reports.
    """
    first = {f.claim: f for f in world.filings if not f.amendment}
    by_event = {e.index: e for e in world.events}
    shock = np.zeros((world.n_days, world.n_firms))
    for f in world.filings:
        own = f.probs[0] - f.probs[1]
        if f.amendment:
            if amendment == "drop":
                continue
            if amendment == "changes_only":
                own -= first[f.claim].probs[0] - first[f.claim].probs[1]
        times = len(f.item_rows) if multi_item == "split" else 1
        shock[(f.received_at - START).days, by_event[f.claim].firm] += times * own
    return shock


def expected_impact(world: World) -> np.ndarray:
    """What the returns were built from, in expectation: the first filing's P(+1) - P(-1) on its day and, for
    an amendment that changed the figures, the change on the amendment's day. No rule is involved."""
    return oracle_shocks(world, amendment="changes_only", multi_item="primary")


__all__ = ["Event", "Filing", "ITEMS", "START", "World", "build", "expected_impact", "oracle_shocks", "read_release",
           "release_text"]
