"""DIDM-9/d: two choices about filings that the registered text does not make, as one setting.

1. An amended filing (8-K/A, a corrected disclosure). It is a separate official filing of the same
   event, received days later.

     count         it adds a shock like any filing (the behaviour before this module; the default)
     drop          it adds no shock
     changes_only  it adds only what changed: its expected sign minus the expected sign of the latest
                   earlier filing of the same event that we had received; 0 if there is none

2. A filing with several items (an 8-K reporting results and an officer change at once).

     primary       one row, typed by the first item in the priority order of
                   docs/didm/EVENT_RULES_V0.md (the behaviour before this module; the default)
     split         one row per item, each its own origin, all with the same attached text

The defaults reproduce the earlier behaviour exactly. Which values to register is an owner question
(docs/didm/PREREG_V0_1_PROPOSAL_2026-11-24.md, questions 19 and 20). No model, no network, no clock.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any, Mapping, Sequence

AMENDMENT = ("count", "drop", "changes_only")
MULTI_ITEM = ("primary", "split")


class FilingRuleError(ValueError):
    pass


@dataclass(frozen=True)
class FilingRules:
    amendment: str = "count"
    multi_item: str = "primary"

    def __post_init__(self) -> None:
        if self.amendment not in AMENDMENT:
            raise FilingRuleError(f"amendment is one of {list(AMENDMENT)}")
        if self.multi_item not in MULTI_ITEM:
            raise FilingRuleError(f"multi_item is one of {list(MULTI_ITEM)}")

    @property
    def version(self) -> str:
        return f"filing-rules-{self.amendment}-{self.multi_item}"


DEFAULT = FilingRules()


def expand_items(articles: Sequence[Any], rules: FilingRules) -> list[Any]:
    """Under ``split``, an article with ``item_rows`` ((item code, title for that item), ...) of two or more
    items becomes one article per item: article_id "<id>.<code>", origin_id "<origin>#<code>", that item's
    title, the same body. Under ``primary`` (and for articles without several items) nothing changes."""
    if rules.multi_item == "primary":
        return list(articles)
    out: list[Any] = []
    for a in articles:
        rows = getattr(a, "item_rows", ()) or ()
        if len(rows) < 2:
            out.append(a)
            continue
        origin = getattr(a, "origin_id", None)
        if not isinstance(origin, str) or not origin.strip():
            raise FilingRuleError("a filing with several items needs an origin_id to be split")
        codes = [code for code, _ in rows]
        if len(set(codes)) != len(codes):
            raise FilingRuleError("a filing lists an item twice")
        for code, title in rows:
            out.append(replace(a, article_id=f"{a.article_id}.{code}", origin_id=f"{origin}#{code}", title=title,
                               item_rows=((code, title),)))
    return out


def amendment_adjustments(group: Sequence[Any], *, is_amendment: Mapping[str, bool], event_of: Mapping[str, str],
                          earlier_sign: Mapping[str, float | None], rules: FilingRules) -> tuple[list[Any], dict[str, float], int]:
    """For the records of one decision: (records to keep, sign overrides by record_id, number dropped).

    ``earlier_sign[record_id]`` is the expected sign of the latest earlier record of the same event, or
    None when there is none. ``event_of`` is not read here beyond being the caller's key; it is taken so
    that the three inputs visibly describe the same records.
    """
    if rules.amendment == "count":
        return list(group), {}, 0
    kept, override, dropped = [], {}, 0
    for record in group:
        rid = record.record_id
        if rid not in event_of:
            raise FilingRuleError("a record has no event")
        if not is_amendment.get(rid, False):
            kept.append(record)
        elif rules.amendment == "drop":
            dropped += 1
        else:
            before = earlier_sign.get(rid)
            own = record.direction_probs[0] - record.direction_probs[1]
            override[rid] = 0.0 if before is None else own - before
            kept.append(record)
    return kept, override, dropped


__all__ = ["AMENDMENT", "DEFAULT", "FilingRuleError", "FilingRules", "MULTI_ITEM", "amendment_adjustments", "expand_items"]
