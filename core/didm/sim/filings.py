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
from dataclasses import dataclass, field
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
    amendment: bool = False


@dataclass(frozen=True)
class Event:
    index: int
    firm: int
    day: int
    event_type: str
    probs: tuple[float, float, float]       # P(+1), P(-1), P(0) a calibrated reader of the release reports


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
        return tuple(Filing(f.article_id, f.received_at, f.published_at, f.title, None, f.source_tier, f.stance,
                            f.official, f.origin_id, f.claim, f.amendment) for f in self.filings)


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
          amendment_share: float = 0.10) -> World:
    rng = np.random.default_rng(seed)
    entity_ids = tuple(f"SYN:F{i:03d}" for i in range(n_firms))
    names = [_name(i) for i in range(n_firms)]
    aliases = tuple(Alias(names[i], entity_ids[i], TargetKind.FIRM, date(2000, 1, 1)) for i in range(n_firms))
    events: list[Event] = []
    filings: list[Filing] = []
    last: dict[tuple[int, str], int] = {}
    counter = 0

    def add(day: int, minute: int, firm: int, item: tuple[str, str, str], event: int, probs, amendment: bool) -> None:
        nonlocal counter
        counter += 1
        when = START + timedelta(days=day, minutes=minute)
        form = "8-K/A" if amendment else "8-K"
        title = f"Synthetic form {form} Item {item[0]} {item[2]}: {names[firm]}"
        accession = f"0000{firm:03d}-26-{counter:06d}"
        filings.append(Filing(f"fil-{counter:06d}", when, when - timedelta(minutes=2), title,
                              release_text(probs, accession), origin_id=accession, claim=event, amendment=amendment))

    for day in range(n_days):
        for firm in range(n_firms):
            if rng.random() >= event_rate:
                continue
            item = ITEMS[int(rng.integers(len(ITEMS)))]
            if day - last.get((firm, item[1]), -100) < 9:          # one event per firm and type per window
                continue
            last[(firm, item[1])] = day
            p = rng.dirichlet((0.7, 0.7, 0.3))
            probs = (round(float(p[0]), 4), round(float(p[1]), 4))
            probs = (probs[0], probs[1], max(0.0, 1.0 - probs[0] - probs[1]))
            index = len(events)
            events.append(Event(index, firm, day, item[1], probs))
            minute = 600 + int(rng.integers(0, 600))
            add(day, minute, firm, item, index, probs, False)
            if rng.random() < amendment_share and day + 4 < n_days:
                add(day + int(rng.integers(2, 5)), 30 + int(rng.integers(0, 300)), firm, item, index, probs, True)

    impact = np.zeros((n_days, n_firms))
    for e in events:
        d = rng.random()
        impact[e.day, e.firm] += 1.0 if d < e.probs[0] else (-1.0 if d < e.probs[0] + e.probs[1] else 0.0)
    market = 0.008 * rng.standard_normal(n_days)
    returns = theta0 * impact + 0.01 * rng.standard_normal((n_days, n_firms))
    return World(n_firms, n_days, entity_ids, aliases, tuple(events), tuple(filings), returns, market, theta0)


def oracle_shocks(world: World) -> np.ndarray:
    """The shock each decision day should see, from the world's own truth: every filing is official, so
    credibility is 1, and each filing received that day adds P(+1) - P(-1) of its event (an amendment is
    another official filing of the same event and adds again on its own day)."""
    by_event = {e.index: e for e in world.events}
    shock = np.zeros((world.n_days, world.n_firms))
    for f in world.filings:
        e = by_event[f.claim]
        shock[(f.received_at - START).days, e.firm] += e.probs[0] - e.probs[1]
    return shock


__all__ = ["Event", "Filing", "ITEMS", "START", "World", "build", "oracle_shocks", "read_release", "release_text"]
