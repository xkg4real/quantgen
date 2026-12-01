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
* ``available_at`` -- the public cutoff alone (DS-14): first_public_at for second precision, first_public_at +
  1 day for date precision. For filings collected years later this is "when it could have been seen then".

Two readers, two time bases (DS-14), named apart and never mixed:
* ``live_as_of`` -- items built with ``basis="live"`` (the default): visible_at = max(known_at, cutoff). Use it
  for decisions made as data arrives.
* ``replay_as_of`` -- items built with ``basis="replay"``: visible_at = available_at, known_at ignored. Use it
  to re-create past decisions from filings collected after the fact. The collection is after the fact, so a
  filing withdrawn or deleted before collection is missing (survivorship bias): replay can only see what
  still existed when we collected.
A reader given items of the other basis, or ``group`` given both, raises Stage2Error.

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
LIVE = "live"
REPLAY = "replay"
BASES = (LIVE, REPLAY)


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
    basis: str = LIVE              # which reader may use visible_at (DS-14)

    @property
    def origin_id(self) -> str:    # the filing's own origin for DIDM (accession number / rcept_no)
        return self.ref


@dataclass(frozen=True)
class Mention:
    entity_id: str
    event_type: EventType | None   # None: untyped (joins an open group, never starts one)
    first_public_at: datetime
    known_at: datetime
    visible_at: datetime
    source_id: str
    ref: str                       # GDELT record id
    basis: str = LIVE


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


def _basis(basis: str) -> str:
    if basis not in BASES:
        raise Stage2Error("basis must be live or replay")
    return basis


def _cutoff(public: datetime, precision: str) -> datetime:
    if precision not in ("second", "date"):
        raise Stage2Error("time_precision must be second or date")
    return public if precision == "second" else public + DATE_PRECISION_LAG


def _visible(public: datetime, known: datetime, precision: str, basis: str = LIVE) -> datetime:
    cutoff = _cutoff(public, precision)
    return cutoff if basis == REPLAY else max(known, cutoff)


def available_at(row: Any) -> datetime:
    """A sec-edgar / opendart filing row -> the earliest time it could have been seen when it came out:
    EDGAR acceptanceDateTime (second precision) as is; a filing date (EDGAR without acceptance time,
    every OpenDART rcept_dt) -> the next day at 00:00 of the filing's own zone (New York / Seoul), because
    the hour on that date is unknown. Same rule as visible_at's public cutoff."""
    if _get(row, "source_id") not in ("sec-edgar", "opendart"):
        raise Stage2Error("available_at is for sec-edgar and opendart filing rows")
    payload = _get(row, "payload") or {}
    return _cutoff(_time(_get(row, "published_at"), "published_at"), payload.get("time_precision") or "date")


def _filing_events(rows: Iterable[Any], source_id: str, prefix: str, id_field: str, ref_of,
                   basis: str = LIVE) -> tuple[list, int]:
    _basis(basis)
    out, untyped = [], 0
    for row in _allowed(rows):
        if _get(row, "source_id") != source_id:
            raise Stage2Error(f"expected {source_id} rows")
        payload = _get(row, "payload") or {}
        if source_id == "opendart" and event_rules.inquiry_answer(str(payload.get("report_nm", ""))) is not None:
            continue                     # DS-15: an inquiry answer is not an event and not untyped (inquiry_answers)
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
        visible = _visible(public, known, precision, basis)
        for i, t in enumerate(hint.types):
            out.append(Event(f"{prefix}:{entity}", t, i == 0, public, known, visible,
                             source_id, ref_of(row), hint.matched, hint.amendment, precision, basis))
    return out, untyped


def edgar_events(rows: Iterable[Any], *, basis: str = LIVE) -> tuple[list[Event], int]:
    """sec-edgar filing rows -> (events, number of filings with no mapped type)."""
    return _filing_events(rows, "sec-edgar", "cik", "cik", lambda r: str(_get(r, "item_id")), basis)


def opendart_events(rows: Iterable[Any], *, basis: str = LIVE) -> tuple[list[Event], int]:
    """opendart filing rows -> (events, number of filings with no mapped type)."""
    return _filing_events(rows, "opendart", "dart", "corp_code", lambda r: str(_get(r, "item_id")), basis)


def _mention_visible(public: datetime, known: datetime, basis: str) -> datetime:
    return public if basis == REPLAY else max(public, known)     # GDELT files are public at their stamp


def gdelt_mentions(selected: Iterable[gdelt_files.Selected],
                   type_of: Callable[[Mapping], EventType | None] = lambda row: None, *,
                   basis: str = LIVE) -> list[Mention]:
    """GKG rows already tagged by gdelt_files.select (entity ids from the alias table) -> one mention per entity."""
    _basis(basis)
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
            out.append(Mention(entity, t, public, known, _mention_visible(public, known, basis), gdelt.SOURCE_GKG,
                               str(_get(row, "item_id")), basis))
    return out


def _one_basis(items: list) -> str | None:
    found = {getattr(i, "basis", None) for i in items}
    if not found <= set(BASES):
        raise Stage2Error("items must be events or mentions built by this module")
    if len(found) > 1:
        raise Stage2Error("live and replay items must not be mixed")
    return next(iter(found), None)


def _read(items: Iterable, when: datetime, basis: str) -> list:
    items = list(items)
    found = _one_basis(items)
    if found not in (None, basis):
        raise Stage2Error(f"{basis}_as_of was given {found} items")
    t = _time(when, "when")
    return [i for i in items if i.visible_at <= t]


def live_as_of(items: Iterable, when: datetime) -> list:
    """Live items a decision at ``when`` may see: visible_at = max(known_at, public cutoff) <= when."""
    return _read(items, when, LIVE)


def replay_as_of(items: Iterable, when: datetime) -> list:
    """Replay items a past decision at ``when`` could have seen: available_at <= when, whenever we collected
    them. Survivorship: filings withdrawn or deleted before our collection are not there to be seen."""
    return _read(items, when, REPLAY)


def group(events: Iterable[Event], mentions: Iterable[Mention] = (), *, when: datetime | None = None,
          window: timedelta = WINDOW) -> list[Group]:
    """Events and mentions -> groups by (entity, type) and first-report window. With ``when``, only what was
    visible then is used, so the grouping is the one a decision at that time could have made."""
    events, mentions = list(events), list(mentions)
    basis = _one_basis(events + mentions)
    if when is not None:
        read = replay_as_of if basis == REPLAY else live_as_of
        events, mentions = read(events, when), read(mentions, when)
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
        items = g.events + g.mentions
        known = [i.known_at for i in items]
        out.append({
            "group_id": g.group_id, "entity_id": g.entity_id, "event_type": g.event_type.value,
            "first_public_at": g.first_public_at.isoformat(),
            "first_known_at": min(known).isoformat() if known else None,
            "first_visible_at": min(i.visible_at for i in items).isoformat() if items else None,
            "time_basis": _one_basis(items),
            "filings": len(g.events), "gdelt_mentions": len(g.mentions),
            "sources": sorted({i.source_id for i in items}),
            "origin_ids": sorted({i.origin_id for i in g.events}),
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


def link_gdelt(rows: Iterable[Mapping], linker, *, type_of=None, basis: str = LIVE) -> list[Mention]:
    """GKG rows -> mentions of the linked entities (title and organization tags only, as the linker sees them on
    the row's own day). Type per mention: ``type_of(row, target_kind)``, default event_rules.gkg_type on the row's
    themes; None = untyped."""
    _basis(basis)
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
            out.append(Mention(link.entity_id, None if t is EventType.NONE else t, public, known,
                               _mention_visible(public, known, basis), gdelt.SOURCE_GKG, str(_get(row, "item_id")),
                               basis))
    return out


# ---------------------------------------------------------------------------------------------------------------
# DS-14: one record per filing for DIDM's pipeline (core/didm/sim/pipeline.run ``articles``). DIDM_DEV found that
# form titles repeat (DIDM-S2/b, docs/didm/E2E_V0.md 2.2 B4), so a filing must carry its own ``origin_id`` (the
# accession number / rcept_no) instead of being clustered by title. This module gives the data side of the
# article: identifiers and times. Title, body, source tier, stance and the official flag are DIDM's (the title and
# any body are fetched into memory by the caller and never stored here).

@dataclass(frozen=True)
class FilingArticle:
    article_id: str                # "<source_id>:<accession / rcept_no>" (a DIDM identifier string)
    origin_id: str                 # accession number / rcept_no: the filing is its own origin
    source_id: str
    entity_id: str                 # cik:... / dart:...
    event_types: tuple[EventType, ...]
    published_at: datetime         # first_public_at
    received_at: datetime          # visible_at under ``time_basis``: the time DIDM's pipeline may treat as receipt
    time_basis: str
    amendment: bool


def filing_articles(events: Iterable[Event]) -> list[FilingArticle]:
    """Events -> one FilingArticle per filing (a filing with several types gives one article, types in the
    filing's priority order), sorted by (received_at, article_id). One time basis per call."""
    events = list(events)
    basis = _one_basis(events)
    by_ref: dict[tuple[str, str], list[Event]] = {}
    for e in events:
        if not isinstance(e, Event):
            raise Stage2Error("filing_articles takes filing events")
        by_ref.setdefault((e.source_id, e.ref), []).append(e)
    out = []
    for (source_id, ref), group_ in by_ref.items():
        first = group_[0]
        if any((e.entity_id, e.visible_at, e.first_public_at) != (first.entity_id, first.visible_at,
                                                                first.first_public_at) for e in group_):
            raise Stage2Error("one filing number with different entity or times (two collections disagree)")
        types = tuple(dict.fromkeys(e.event_type for e in sorted(group_, key=lambda e: not e.primary)))
        out.append(FilingArticle(f"{source_id}:{ref}", ref, source_id, first.entity_id, types, first.first_public_at,
                                 first.visible_at, basis, first.amendment))
    return sorted(out, key=lambda a: (a.received_at, a.article_id))


# ---------------------------------------------------------------------------------------------------------------
# DS-15: OpenDART answers to an exchange inquiry about a rumour or report, and rumour clarifications. They are kept
# out of the event table (and out of the untyped count) and given here on their own: stance from the report name,
# whether the name carries the rumour's gist (the gist's words are neither stored nor output), the re-filing
# deadline when the name states it, and the same three times and two bases as the filing events. DIDM_DEV decides
# whether and how a stance feeds credibility (judgement v1 stance, not wired here).

@dataclass(frozen=True)
class InquiryAnswer:
    entity_id: str                 # dart:<corp_code>
    origin_id: str                 # rcept_no
    stance: str                    # confirmed / denied / undetermined / unknown
    has_gist: bool
    refile_by: str | None          # YYYY-MM-DD
    amendment: bool
    first_public_at: datetime
    known_at: datetime
    visible_at: datetime
    source_id: str = "opendart"
    basis: str = LIVE

    @property
    def available_at(self) -> datetime:
        return _cutoff(self.first_public_at, "date")


def inquiry_answers(rows: Iterable[Any], *, basis: str = LIVE) -> list[InquiryAnswer]:
    """opendart rows -> the inquiry answers among them (other filings are skipped; edgar rows are refused)."""
    _basis(basis)
    out = []
    for row in _allowed(rows):
        if _get(row, "source_id") != "opendart":
            raise Stage2Error("inquiry answers come from opendart rows")
        payload = _get(row, "payload") or {}
        answer = event_rules.inquiry_answer(str(payload.get("report_nm", "")))
        if answer is None:
            continue
        entity = str(payload.get("corp_code") or "").strip()
        if not entity:
            raise Stage2Error("opendart row without corp_code")
        public = _time(_get(row, "published_at"), "published_at")
        known = _time(_get(row, "received_at"), "received_at")
        precision = payload.get("time_precision") or "date"
        out.append(InquiryAnswer(f"dart:{entity}", str(_get(row, "item_id")), answer.stance, answer.has_gist,
                                 answer.refile_by.isoformat() if answer.refile_by else None, answer.amendment,
                                 public, known, _visible(public, known, precision, basis), basis=basis))
    return sorted(out, key=lambda a: (a.visible_at, a.origin_id))


ANSWER_COLUMNS = ("origin_id", "entity_id", "stance", "has_gist", "refile_by", "amendment", "first_public_at",
                  "available_at", "first_known_at", "visible_at", "time_basis")


def answer_rows(answers: Iterable[InquiryAnswer]) -> list[dict]:
    """Flat rows for CSV/JSON. No report name, no gist text."""
    answers = list(answers)
    _one_basis(answers)
    return [{"origin_id": a.origin_id, "entity_id": a.entity_id, "stance": a.stance, "has_gist": a.has_gist,
             "refile_by": a.refile_by, "amendment": a.amendment, "first_public_at": a.first_public_at.isoformat(),
             "available_at": a.available_at.isoformat(), "first_known_at": a.known_at.isoformat(),
             "visible_at": a.visible_at.isoformat(), "time_basis": a.basis} for a in answers]
