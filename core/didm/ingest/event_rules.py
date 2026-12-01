"""DS-9: filing -> DIDM event type hints (14 types + none), from EDGAR 8-K item codes and OpenDART report names.

Hints, not the scorer: a filing's subject is its filer, and the item code or report name says what kind of
event it is, but not whether the news is good or bad (STAGE2_EVENT_SAMPLE_PLAN_2026-11-24.md sections 4 and 7).
The tables below are the only copy in code; docs/didm/EVENT_RULES_V0.md carries the same tables and
tests/didm_event_rules_acceptance.py fails when they differ. No network, no data.didm import.

Rules (docs/didm/EVENT_RULES_V0.md section 1):
* One filing can carry several types (an 8-K with items 2.02 and 5.02 is earnings and management). They are
  returned without repeats in PRIORITY order; ``primary`` is the first. A filing with no mapped item or name
  is ``none``; ``none`` never sits next to a real type.
* 7.01 (Regulation FD), 8.01 (other events) and 9.01 (exhibits) are ``none``: the code alone does not say what
  happened (body text would be needed, which is not stored).
* An amendment (8-K/A, OpenDART report names with a correction marker) is a separate event with
  ``amendment`` True; linking it to the original filing is a DIDM_DEV rule.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Mapping

from core.didm.llm.schema import EventType as E


# Highest first. Types a filing cannot carry (macro, geopolitics, crypto) are absent on purpose.
PRIORITY = (E.EARNINGS, E.MERGERS_ACQUISITIONS, E.MANAGEMENT, E.REGULATION_LITIGATION, E.SUPPLY_CHAIN)

# SEC Form 8-K item number -> type. Items not listed are none. (Item numbers: SEC Form 8-K; sec.gov not opened
# from this environment -- see the document.)
EDGAR_ITEMS: Mapping[str, E] = {
    "1.03": E.REGULATION_LITIGATION,   # bankruptcy or receivership
    "2.01": E.MERGERS_ACQUISITIONS,    # completion of acquisition or disposition of assets
    "2.02": E.EARNINGS,                # results of operations and financial condition
    "3.01": E.REGULATION_LITIGATION,   # notice of delisting or failure to satisfy a listing rule
    "4.01": E.REGULATION_LITIGATION,   # changes in registrant's certifying accountant
    "4.02": E.EARNINGS,                # non-reliance on previously issued financial statements (restatement)
    "5.02": E.MANAGEMENT,              # departure/election of directors or certain officers
}
EDGAR_NONE_ITEMS = ("1.01", "1.02", "1.04", "1.05", "5.07", "7.01", "8.01", "9.01")   # documented as none

# OpenDART report_nm substring (spaces removed before matching) -> type. Checked against the real list: none
# yet (unverified, the document marks each row).
OPENDART_NAMES: Mapping[str, E] = {
    "잠정실적": E.EARNINGS,
    "(잠정)실적": E.EARNINGS,           # "영업(잠정)실적": the parenthesis breaks "잠정실적"
    "매출액또는손익구조": E.EARNINGS,
    "합병": E.MERGERS_ACQUISITIONS,
    "회사분할": E.MERGERS_ACQUISITIONS,
    "주식교환": E.MERGERS_ACQUISITIONS,
    "영업양수": E.MERGERS_ACQUISITIONS,
    "타법인주식및출자증권취득": E.MERGERS_ACQUISITIONS,
    "대표이사변경": E.MANAGEMENT,
    "소송": E.REGULATION_LITIGATION,
    "횡령": E.REGULATION_LITIGATION,
    "배임": E.REGULATION_LITIGATION,
    "상장폐지": E.REGULATION_LITIGATION,
    "거래정지": E.REGULATION_LITIGATION,
    "단일판매ㆍ공급계약체결": E.SUPPLY_CHAIN,
}
# Correction markers OpenDART puts in front of a report name (unverified list).
OPENDART_AMENDMENT = ("[기재정정]", "[첨부정정]", "[정정명령부과]", "[정정제출요구]")

_ITEM = re.compile(r"^\d\.\d{2}$")

# DS-15: answers to an exchange inquiry about a rumour or report, and the firm's own clarification. They are not
# events of the type their rumour names (a denied merger rumour is not a merger), so the type table above is not
# applied; ``inquiry_answer`` reads only the stance the name states. Name forms: secondary sources (EVENT_RULES_V0
# 3.1); spaces, full-width brackets and brackets around the middle part are tolerated.
OPENDART_INQUIRY_PREFIXES = ("조회공시요구(풍문또는보도)에대한답변", "풍문또는보도에대한해명")
OPENDART_INQUIRY_STANCES = {"확정": "confirmed", "부인": "denied", "미확정": "undetermined"}   # else "unknown"
_BRACKETS = str.maketrans({"（": "(", "）": ")", "［": "[", "］": "]"})
_LEADING_MARKS = re.compile(r"^(?:\[[^\]]*\])+")
_REFILE = re.compile(r"재공시(?:기한|예정일|일)?[:：]?(\d{4})[-./년](\d{1,2})[-./월](\d{1,2})일?")


class EventRuleError(ValueError):
    pass


@dataclass(frozen=True)
class EventHint:
    types: tuple[E, ...]          # PRIORITY order, no repeats; (NONE,) when nothing maps
    amendment: bool
    matched: tuple[str, ...]      # the item codes or name parts that matched (identifiers, no free text)

    @property
    def primary(self) -> E:
        return self.types[0]


def _ordered(found: set[E]) -> tuple[E, ...]:
    return tuple(t for t in PRIORITY if t in found) or (E.NONE,)


def edgar_hint(form: str, items: str) -> EventHint:
    """8-K / 8-K/A ``form`` and the submissions ``items`` field ("2.02,9.01") -> hint. Other forms are none."""
    if not isinstance(form, str) or not isinstance(items, str):
        raise EventRuleError("form and items must be strings")
    base = form.strip().upper()
    amendment = base.endswith("/A")
    if base.removesuffix("/A") != "8-K":
        return EventHint((E.NONE,), amendment, ())
    codes = [c.strip() for c in items.split(",") if c.strip()]
    bad = [c for c in codes if not _ITEM.fullmatch(c)]
    if bad:
        raise EventRuleError("8-K items must look like 2.02")
    matched = tuple(c for c in codes if c in EDGAR_ITEMS)
    return EventHint(_ordered({EDGAR_ITEMS[c] for c in matched}), amendment, matched)


@dataclass(frozen=True)
class InquiryAnswer:
    stance: str                   # confirmed / denied / undetermined / unknown
    has_gist: bool                # the name carries the rumour's gist after the stance (its words are not kept)
    refile_by: date | None        # re-filing deadline, only when the name states one
    amendment: bool


def _inquiry_prefix_len(name: str) -> int | None:
    """Length of the inquiry-answer prefix at the start of ``name`` (brackets optional around the middle)."""
    for prefix in OPENDART_INQUIRY_PREFIXES:
        pattern = "".join(re.escape(c) + ("?" if c in "()" else "") for c in prefix)
        m = re.match(pattern, name)
        if m:
            return m.end()
    return None


def inquiry_answer(report_nm: str) -> InquiryAnswer | None:
    """An OpenDART report name -> InquiryAnswer when it is an inquiry answer or a rumour clarification, else None.
    The stance is read only from (확정) / (부인) / (미확정) right after the prefix; any other form is "unknown"."""
    if not isinstance(report_nm, str):
        raise EventRuleError("report_nm must be a string")
    name = re.sub(r"\s+", "", report_nm).translate(_BRACKETS)
    amendment = any(name.startswith(m) for m in OPENDART_AMENDMENT)
    name = _LEADING_MARKS.sub("", name)
    end = _inquiry_prefix_len(name)
    if end is None:
        return None
    rest = name[end:]
    m = re.match(r"\((확정|부인|미확정)\)", rest)
    stance = OPENDART_INQUIRY_STANCES[m.group(1)] if m else "unknown"
    rest = rest[m.end():] if m else rest
    refile = None
    r = _REFILE.search(rest)
    if r:
        try:
            refile = date(int(r.group(1)), int(r.group(2)), int(r.group(3)))
        except ValueError:
            raise EventRuleError("bad re-filing date in report_nm") from None
        rest = rest[:r.start()] + rest[r.end():]
    has_gist = bool(re.sub(r"[()\[\]:：,.\-]", "", rest))
    return InquiryAnswer(stance, has_gist, refile, amendment)


def opendart_hint(report_nm: str) -> EventHint:
    """OpenDART ``report_nm`` -> hint (spaces ignored; correction marker -> amendment). Inquiry answers and rumour
    clarifications (``inquiry_answer``) are none whatever their gist says."""
    if not isinstance(report_nm, str):
        raise EventRuleError("report_nm must be a string")
    name = re.sub(r"\s+", "", report_nm)
    amendment = any(name.startswith(m) for m in OPENDART_AMENDMENT)
    if inquiry_answer(report_nm) is not None:
        return EventHint((E.NONE,), amendment, ())
    matched = tuple(part for part in OPENDART_NAMES if part in name)
    return EventHint(_ordered({OPENDART_NAMES[p] for p in matched}), amendment, matched)


def hint_for_row(row: Mapping) -> EventHint | None:
    """A store row from core.didm.ingest.filings -> hint, or None for other sources."""
    payload = row.get("payload") or {}
    if row.get("source_id") == "sec-edgar":
        return edgar_hint(str(payload.get("form", "")), str(payload.get("items", "")))
    if row.get("source_id") == "opendart":
        return opendart_hint(str(payload.get("report_nm", "")))
    return None


# ---------------------------------------------------------------------------------------------------------------
# DS-12: GDELT 2.0 rules (type_of v0). Precision first: a type only from a listed GKG theme or CAMEO code; anything
# else is none (an untyped mention). Same single-copy rule as above: docs/didm/EVENT_RULES_V0.md section 4 holds the
# same tables between markers and the test compares them.
#
# GKG themes are split by the kind of target the mention is linked to: a firm mention takes firm types only, a
# macro mention macro types only (an inflation article that names a company is not that company's event).
# Theme names are unverified (GDELT's master theme list is on data.gdeltproject.org, not reachable here); a
# name that does not exist simply never matches, which costs recall, not precision.
# CAMEO codes (events files) follow the CAMEO codebook; events carry countries, not companies, so they map to
# macro types only.

GDELT_FIRM_THEMES: Mapping[str, E] = {
    "ECON_EARNINGSREPORT": E.EARNINGS,
    "ECON_MERGERSACQUISITIONS": E.MERGERS_ACQUISITIONS,
    "ECON_BANKRUPTCY": E.REGULATION_LITIGATION,
    "CORRUPTION": E.REGULATION_LITIGATION,
    "ECON_SUPPLYCHAIN": E.SUPPLY_CHAIN,
    "ECON_CRYPTOCURRENCY": E.CRYPTO_REGULATION_HACK,
}
GDELT_MACRO_THEMES: Mapping[str, E] = {
    "ECON_INTEREST_RATES": E.MONETARY_POLICY,
    "ECON_CENTRALBANK": E.MONETARY_POLICY,
    "ECON_INFLATION": E.INFLATION,
    "UNEMPLOYMENT": E.EMPLOYMENT,
    "ECON_TAXATION": E.FISCAL,
    "ECON_TRADE_DISPUTE": E.TRADE_TARIFFS,
    "ELECTION": E.ELECTION_POLICY,
    "ARMEDCONFLICT": E.GEOPOLITICS,
}
GDELT_CAMEO: Mapping[str, E] = {     # event_root_code (two digits) or event_base_code (three digits)
    "163": E.TRADE_TARIFFS,          # impose embargo, boycott or sanctions
    "18": E.GEOPOLITICS,             # assault
    "19": E.GEOPOLITICS,             # fight
    "20": E.GEOPOLITICS,             # use unconventional mass violence
}
FIRM_PRIORITY = PRIORITY + (E.CRYPTO_REGULATION_HACK,)
MACRO_PRIORITY = (E.MONETARY_POLICY, E.INFLATION, E.EMPLOYMENT, E.GROWTH, E.FISCAL, E.TRADE_TARIFFS,
                  E.GEOPOLITICS, E.ELECTION_POLICY)


def _theme_name(theme: str) -> str:
    # GKG V2 themes may carry a character offset after a comma ("ECON_INFLATION,123")
    return theme.split(",", 1)[0].strip().upper()


def gkg_type(themes, target_kind: str) -> E | None:
    """GKG themes of one row -> one type for a mention of a ``target_kind`` ("firm" / "macro") target, or None.
    Several matching types: the first in FIRM_PRIORITY / MACRO_PRIORITY."""
    if target_kind == "firm":
        table, order = GDELT_FIRM_THEMES, FIRM_PRIORITY
    elif target_kind == "macro":
        table, order = GDELT_MACRO_THEMES, MACRO_PRIORITY
    else:
        raise EventRuleError("target_kind must be firm or macro")
    found = {table[n] for n in (_theme_name(t) for t in themes or () if isinstance(t, str)) if n in table}
    return next((t for t in order if t in found), None)


def cameo_type(base_code: str | None, root_code: str | None) -> E | None:
    """GDELT events: base code first (more specific), then root code. None when neither is listed."""
    for code in (base_code, root_code):
        if isinstance(code, str) and code.strip() in GDELT_CAMEO:
            return GDELT_CAMEO[code.strip()]
    return None
