"""DIDM-S2/c: filings from the data side's event table into the pipeline, on one stated time basis.

The data side (core/didm/ingest/stage2_events.py, DATA_SOURCE DS-14) gives one ``FilingArticle`` per
filing: identifiers and times, no text. Its ``received_at`` is the time the pipeline may treat as
receipt under ``time_basis``:

    live     the later of when we received the row and when the filing was public
    replay   when the filing could first have been seen at the time (acceptance time, or the day after a
             date-only filing), whenever we collected it

This module adds what DIDM supplies (title and, where allowed, the attached text, handed over in memory;
tier 1, supporting, official) and refuses to mix the two bases: a past decision re-created from filings
collected later must be given replay articles, and a run names its basis. It reads no store and no file,
fetches nothing and keeps no text. The fields it reads from a FilingArticle are FILING_ARTICLE_FIELDS; a
test compares that list with the data side's class once both are on one branch.

Survivorship (stated by the data side): a filing withdrawn or deleted before we collected it is not in a
replay. Nothing here can put it back.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Sequence

from core.didm.credibility import filing_rules
from core.didm.llm import scorer as sc
from core.didm.sim import pipeline

BASES = ("live", "replay")
# the data side's FilingArticle, by field name (core/didm/ingest/stage2_events.py at 6ffc9b7 / 95caecb)
FILING_ARTICLE_FIELDS = ("article_id", "origin_id", "source_id", "entity_id", "event_types", "published_at",
                         "received_at", "time_basis", "amendment")
LANGUAGE_OF_SOURCE = {"sec-edgar": "en", "opendart": "ko"}


class ReplayError(ValueError):
    pass


@dataclass(frozen=True)
class PipelineFiling:
    """One filing as pipeline.run reads it. The text is in memory only and is not printed."""
    article_id: str
    received_at: datetime
    published_at: datetime
    title: str = field(repr=False)
    body: str | None = field(repr=False)
    entity_id: str
    origin_id: str
    amendment: bool
    language: str
    item_rows: tuple[tuple[str, str], ...] = field(default=(), repr=False)   # (event type, title for that type)
    source_tier: int = 1
    stance: int = 1
    official: bool = True
    target_kind: str = "firm"
    time_basis: str = "replay"
    source_id: str = ""


# text_for(filing_article, event_type or None) -> (title, body or None). With an event type it gives the
# title for that item alone (used only when a filing with several types is split, FilingRules.multi_item).
TextFor = Callable[[Any, Any], tuple[str, "str | None"]]


def to_pipeline(filing_articles: Sequence[Any], *, text_for: TextFor, basis: str) -> list[PipelineFiling]:
    """FilingArticle objects of ONE time basis -> pipeline articles. ``basis`` is what the caller means to
    run; an article built on the other basis is refused."""
    if basis not in BASES:
        raise ReplayError("basis is live or replay")
    out: list[PipelineFiling] = []
    seen: set[str] = set()
    for fa in filing_articles:
        missing = [name for name in FILING_ARTICLE_FIELDS if not hasattr(fa, name)]
        if missing:
            raise ReplayError(f"a filing article lacks: {', '.join(missing)}")
        if fa.time_basis != basis:
            raise ReplayError(f"a {fa.time_basis} filing article was given to a {basis} run")
        if fa.source_id not in LANGUAGE_OF_SOURCE:
            raise ReplayError("filing articles come from sec-edgar or opendart")
        for name in ("published_at", "received_at"):
            value = getattr(fa, name)
            if not isinstance(value, datetime) or value.tzinfo is None:
                raise ReplayError(f"{name} must be a timezone-aware datetime")
        if fa.received_at < fa.published_at:
            raise ReplayError("a filing cannot be seen before it was public")
        if fa.article_id in seen:
            raise ReplayError("the same filing was given twice")
        seen.add(fa.article_id)
        types = tuple(getattr(t, "value", t) for t in fa.event_types)
        if not types or len(set(types)) != len(types):
            raise ReplayError("event_types must be one or more distinct types")
        title, body = text_for(fa, None)
        rows = ((types[0], title),) if len(types) == 1 else tuple((t, text_for(fa, t)[0]) for t in types)
        out.append(PipelineFiling(
            article_id=fa.article_id, received_at=fa.received_at, published_at=fa.published_at, title=title, body=body,
            entity_id=fa.entity_id, origin_id=fa.origin_id, amendment=bool(fa.amendment),
            language=LANGUAGE_OF_SOURCE[fa.source_id], item_rows=rows, time_basis=basis, source_id=fa.source_id))
    return out


@dataclass(frozen=True)
class FilingRun:
    stages: pipeline.Stages
    time_basis: str
    rules_version: str
    n_filings: int
    last_decision: datetime


def run(filing_articles: Sequence[Any], *, text_for: TextFor, scorer: sc.Scorer, decisions: Sequence[datetime],
        basis: str, rules: filing_rules.FilingRules = filing_rules.DEFAULT, source_id: str = "filings",
        calibration=None) -> FilingRun:
    """Run the pipeline on filings of one time basis. Only filings whose ``received_at`` (the basis's
    visible time) is at or before the last decision are handed over at all, so a later filing's text is
    never asked for; the pipeline's own rule (received_at <= decision time) then places each in its day."""
    articles = [fa for fa in filing_articles]
    if not decisions:
        raise ReplayError("decisions are needed")
    last = decisions[-1]
    for fa in articles:                                   # the basis check comes before any text is asked for
        if getattr(fa, "time_basis", None) != basis:
            raise ReplayError(f"a {getattr(fa, 'time_basis', None)} filing article was given to a {basis} run")
    visible = [fa for fa in articles if fa.received_at <= last]
    prepared = to_pipeline(visible, text_for=text_for, basis=basis)
    stages = pipeline.run(prepared, linker=None, scorer=scorer, decisions=decisions, rules=rules, source_id=source_id,
                          calibration=calibration)
    return FilingRun(stages, basis, rules.version, len(prepared), last)


__all__ = ["BASES", "FILING_ARTICLE_FIELDS", "FilingRun", "LANGUAGE_OF_SOURCE", "PipelineFiling", "ReplayError",
           "TextFor", "run", "to_pipeline"]
