"""DS-11: the Stage 2 event table -- filings turned into typed events, then grouped with GDELT reports.

Inputs are store rows (dicts as built by core.didm.ingest.filings / gdelt_files, or StoredItem-like objects),
one adapter per source so a change of sample path (owner answer OA-62) drops a source without touching the
others: ``edgar_events``, ``opendart_events``, ``gdelt_mentions``. No network, no file access, no article text
(only identifiers, codes and times). Rules: docs/didm/STAGE2_EVENTS_V0.md.

Times on every event / mention:
* ``first_public_at`` -- the filing's acceptance time, or its filing date (00:00 New York / Seoul) when only a
  date is known (``time_precision`` "date"); GDELT: the 15-minute file time.
* ``known_at`` -- when we received the row (the store's received_at).
* ``visible_at`` -- the earliest decision time that may see it: max(known_at, public cutoff), where the
  cutoff is first_public_at for second precision and first_public_at + 1 day for date precision (a filing
  dated D may come out at any hour of D). ``as_of(t)`` keeps only items with visible_at <= t, so a query
  before an item was public or received never sees it.

Grouping (main decision 2026-11-24, proposal question 14): items with the same (entity, event type) whose
first_public_at lies within WINDOW of the group's first item form one event. A GDELT mention carries a type
only if the caller gives one (``type_of``); an untyped mention joins the earliest open group of its entity
and never starts one. Excluded sources (core.didm.ingest.terms) are refused before anything else.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Iterable, Mapping

from core.didm.ingest import event_rules, gdelt, gdelt_files, terms
from core.didm.llm.schema import EventType

WINDOW = timedelta(days=7)
DATE_PRECISION_LAG = timedelta(days=1)


class Stage2Error(ValueError):
    pass


@dataclass(frozen=True)
class Event:
    entity_id: str                 # "cik:320193" / "dart:00126380" (prefix keeps the two id spaces apart)
    event_type: EventType
    primary: bool                  # first type of a filing that carries several (EVENT_RULES_V0 priority)
    first_public_at: datetime
    known_at: datetime
    visible_at: datetime
    source_id: str
    ref: str                       # accession number / receipt number
    codes: tuple[str, ...]         # matched 8-K items or report-name parts
    amendment: bool
    time_precision: str            # "second" / "date"


@dataclass(frozen=True)
class Mention:
    entity_id: str
    event_type: EventType | None   # None: untyped (joins an open group, never starts one)
    first_public_at: datetime
    known_at: datetime
    visible_at: datetime
    source_id: str
    ref: str                       # GDELT record id


@dataclass
class Group:
    entity_id: str
    event_type: EventType
    first_public_at: datetime
    events: list = field(default_factory=list)
    mentions: list = field(default_factory=list)

    @property
    def group_id(self) -> str:
        return f"{self.entity_id}|{self.event_type.value}|{self.first_public_at.isoformat()}"


def _get(row: Any, name: str):
    return row.get(name) if isinstance(row, Mapping) else getattr(row, name, None)


def _time(value: Any, name: str) -> datetime:
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            raise Stage2Error(f"{name} is not ISO 8601") from None
    if not isinstance(value, datetime) or value.tzinfo is None:
        raise Stage2Error(f"{name} must be a timezone-aware time")
    return value.astimezone(timezone.utc)


def _allowed(rows: Iterable[Any]) -> list:
    rows = list(rows)
    kept = terms.research_rows(rows)
    if len(kept) != len(rows):
        raise Stage2Error("rows from excluded or unknown sources (core.didm.ingest.terms) were given")
    return kept


def _visible(public: datetime, known: datetime, precision: str) -> datetime:
    cutoff = public if precision == "second" else public + DATE_PRECISION_LAG
    return max(known, cutoff)


def _filing_events(rows: Iterable[Any], source_id: str, prefix: str, id_field: str, ref_of) -> tuple[list, int]:
    out, untyped = [], 0
    for row in _allowed(rows):
        if _get(row, "source_id") != source_id:
            raise Stage2Error(f"expected {source_id} rows")
        payload = _get(row, "payload") or {}
        hint = event_rules.hint_for_row({"source_id": source_id, "payload": payload})
        if hint.types == (EventType.NONE,):
            untyped += 1
            continue
        entity = str(payload.get(id_field) or "").strip()
        if not entity:
            raise Stage2Error(f"{source_id} row without {id_field}")
        public = _time(_get(row, "published_at"), "published_at")
        known = _time(_get(row, "received_at"), "received_at")
        precision = payload.get("time_precision") or "date"
        if precision not in ("second", "date"):
            raise Stage2Error("time_precision must be second or date")
        for i, t in enumerate(hint.types):
            out.append(Event(f"{prefix}:{entity}", t, i == 0, public, known, _visible(public, known, precision),
                             source_id, ref_of(row), hint.matched, hint.amendment, precision))
    return out, untyped


def edgar_events(rows: Iterable[Any]) -> tuple[list[Event], int]:
    """sec-edgar filing rows -> (events, number of filings with no mapped type)."""
    return _filing_events(rows, "sec-edgar", "cik", "cik", lambda r: str(_get(r, "item_id")))


def opendart_events(rows: Iterable[Any]) -> tuple[list[Event], int]:
    """opendart filing rows -> (events, number of filings with no mapped type)."""
    return _filing_events(rows, "opendart", "dart", "corp_code", lambda r: str(_get(r, "item_id")))


def gdelt_mentions(selected: Iterable[gdelt_files.Selected],
                   type_of: Callable[[Mapping], EventType | None] = lambda row: None) -> list[Mention]:
    """GKG rows already tagged by gdelt_files.select (entity ids from the alias table) -> one mention per entity."""
    out = []
    for s in selected:
        row = s.row
        if _get(row, "source_id") != gdelt.SOURCE_GKG:
            raise Stage2Error("only GDELT GKG rows carry entity tags")
        _allowed([row])
        public = gdelt_files.available_at(row)
        known = _time(_get(row, "received_at"), "received_at")
        t = type_of(row)
        if t is EventType.NONE:
            t = None
        for entity in s.entity_ids:
            out.append(Mention(entity, t, public, known, max(public, known), gdelt.SOURCE_GKG, str(_get(row, "item_id"))))
    return out


def as_of(items: Iterable, when: datetime) -> list:
    """Items a decision at ``when`` may see (visible_at <= when)."""
    t = _time(when, "when")
    return [i for i in items if i.visible_at <= t]


def group(events: Iterable[Event], mentions: Iterable[Mention] = (), *, when: datetime | None = None,
          window: timedelta = WINDOW) -> list[Group]:
    """Events and mentions -> groups by (entity, type) and first-report window. With ``when``, only what was
    visible then is used, so the grouping is the one a decision at that time could have made."""
    events, mentions = list(events), list(mentions)
    if when is not None:
        events, mentions = as_of(events, when), as_of(mentions, when)
    seen = set()
    unique = []
    for e in events:                     # the same filing and type given twice (e.g. two collector runs)
        key = (e.source_id, e.ref, e.event_type)
        if key not in seen:
            seen.add(key)
            unique.append(e)
    typed = [(e.first_public_at, 0, e) for e in unique]
    typed += [(m.first_public_at, 1, m) for m in mentions if m.event_type is not None]
    groups: list[Group] = []
    open_by_key: dict[tuple[str, EventType], Group] = {}
    for public, _, item in sorted(typed, key=lambda x: (x[0], x[1], x[2].source_id, x[2].ref)):
        key = (item.entity_id, item.event_type)
        g = open_by_key.get(key)
        if g is None or public - g.first_public_at > window:
            g = Group(item.entity_id, item.event_type, public)
            groups.append(g)
            open_by_key[key] = g
        (g.events if isinstance(item, Event) else g.mentions).append(item)
    for m in sorted((m for m in mentions if m.event_type is None), key=lambda m: (m.first_public_at, m.ref)):
        candidates = [g for g in groups if g.entity_id == m.entity_id
                      and timedelta(0) <= m.first_public_at - g.first_public_at <= window]
        if candidates:
            min(candidates, key=lambda g: g.first_public_at).mentions.append(m)
    return groups


def table_rows(groups: Iterable[Group]) -> list[dict]:
    """One flat row per group for CSV/JSON: identifiers, type, times, counts. No titles, no text."""
    out = []
    for g in groups:
        known = [i.known_at for i in g.events + g.mentions]
        out.append({
            "group_id": g.group_id, "entity_id": g.entity_id, "event_type": g.event_type.value,
            "first_public_at": g.first_public_at.isoformat(),
            "first_known_at": min(known).isoformat() if known else None,
            "filings": len(g.events), "gdelt_mentions": len(g.mentions),
            "sources": sorted({i.source_id for i in g.events + g.mentions}),
            "refs": sorted({i.ref for i in g.events}),
            "codes": sorted({c for e in g.events for c in e.codes}),
            "amendment_only": bool(g.events) and all(e.amendment for e in g.events),
        })
    return out


# ---------------------------------------------------------------------------------------------------------------
# DS-12: GDELT mentions through DIDM_DEV's linker (core/didm/entities/linker.py, used as is) and type_of v0
# (event_rules.gkg_type). The alias dictionary is DIDM_DEV's ``Alias`` structure; ``aliases_from_records`` only
# turns its JSON form (one object per Alias with the same field names) into Alias objects.

ALIAS_FIELDS = ("alias", "entity_id", "target_kind", "valid_from", "valid_to")
FIRM_PREFIXES = ("cik:", "dart:")


def aliases_from_records(records: Iterable[Mapping]) -> list:
    """[{alias, entity_id, target_kind: firm|macro, valid_from: YYYY-MM-DD, valid_to: YYYY-MM-DD|null}] -> Alias.
    Firm entity ids must be the event table's cik:/dart: ids, so a GDELT mention lands on the filing events."""
    from datetime import date
    from core.didm.entities.linker import Alias
    from core.didm.llm.schema import TargetKind
    out = []
    for r in records:
        if not isinstance(r, Mapping) or set(r) - set(ALIAS_FIELDS) or not {"alias", "entity_id", "target_kind",
                                                                           "valid_from"} <= set(r):
            raise Stage2Error(f"an alias record has exactly the fields {', '.join(ALIAS_FIELDS)} (valid_to optional)")
        try:
            kind = TargetKind(r["target_kind"])
            start = date.fromisoformat(r["valid_from"])
            end = date.fromisoformat(r["valid_to"]) if r.get("valid_to") else None
        except (ValueError, TypeError):
            raise Stage2Error("alias record: bad target_kind or date") from None
        entity = str(r["entity_id"])
        if kind is TargetKind.FIRM and not entity.startswith(FIRM_PREFIXES):
            raise Stage2Error("a firm alias must point at a cik: or dart: entity id")
        out.append(Alias(str(r["alias"]), entity, kind, start, end))
    return out


def link_gdelt(rows: Iterable[Mapping], linker, *, type_of=None) -> list[Mention]:
    """GKG rows -> mentions of the linked entities (title and organization tags only, as the linker sees them on
    the row's own day). Type per mention: ``type_of(row, target_kind)``, default event_rules.gkg_type on the row's
    themes; None = untyped."""
    type_of = type_of or (lambda row, kind: event_rules.gkg_type(row["payload"].get("themes"), kind))
    out = []
    for row in _allowed(rows):
        if _get(row, "source_id") != gdelt.SOURCE_GKG:
            raise Stage2Error("only GDELT GKG rows are linked")
        public = gdelt_files.available_at(row)
        known = _time(_get(row, "received_at"), "received_at")
        p = row["payload"]
        links = linker.link(article_id=str(_get(row, "item_id")), as_of=public.date(), title=p.get("page_title") or "",
                            tags=p.get("organizations") or ())
        for link in links:
            t = type_of(row, link.target_kind.value)
            out.append(Mention(link.entity_id, None if t is EventType.NONE else t, public, known, max(public, known),
                               gdelt.SOURCE_GKG, str(_get(row, "item_id"))))
    return out
