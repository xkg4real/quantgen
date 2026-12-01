"""DS-13: raw alias material for DIDM_DEV's alias dictionary (SAMPLE_EXPANSION_FEASIBILITY section 8.4). No network.

Three inputs, one row shape (``kind`` = "entity_alias_source"):
* SEC submissions JSON (``edgar_name_rows``): current name, former names with their dates, current tickers.
* SEC ``company_tickers.json`` the owner downloaded (``sec_ticker_rows``): a dated snapshot of ticker -> CIK, so
  ticker reuse can be traced from snapshots kept over time (no history exists in the file itself).
* OpenDART ``corpCode.xml`` (zip or xml, ``opendart_corpcode_rows``): corp_code, Korean and English names,
  stock code, modify_date.

Each payload carries the fields of core/didm/entities/linker.Alias -- ``alias``, ``entity_id`` (cik:/dart:),
``target_kind`` "firm", ``valid_from``, ``valid_to`` -- plus ``alias_kind`` and, when a date is not known,
``valid_from`` / ``valid_to`` = None with ``date_note`` saying why. Building the dictionary (validity intervals,
conflicts) is DIDM_DEV's; these rows are its input.

Times: ``published_at`` = the day the name or code became valid when known, else the receipt time (the
earliest moment we can show it was valid); ``received_at`` = when the file was read or fetched (caller).
"""
from __future__ import annotations

import io
import json
import re
import zipfile
from datetime import date, datetime, time, timezone
from typing import Any, Mapping
from xml.etree import ElementTree

KIND = "entity_alias_source"
SOURCE_EDGAR_NAMES = "sec-edgar-names"
SOURCE_SEC_TICKERS = "sec-company-tickers"
SOURCE_OPENDART_CORPCODES = "opendart-corpcodes"
_CIK = re.compile(r"^\d{1,10}$")
_CORP = re.compile(r"^\d{8}$")
_TICKER = re.compile(r"^[A-Z0-9][A-Z0-9.\-]{0,9}$")
_STOCK = re.compile(r"^[0-9A-Z]{6}$")


class AliasSourceError(ValueError):
    pass


def _aware(t: datetime) -> datetime:
    if not isinstance(t, datetime) or t.tzinfo is None:
        raise AliasSourceError("received_at must be timezone-aware")
    return t


def _day(value: Any) -> date | None:
    """ISO date or timestamp ("2007-01-09", "2007-01-09T00:00:00.000Z") or YYYYMMDD -> date; blank -> None."""
    if value in (None, ""):
        return None
    text = str(value).strip()
    try:
        if re.fullmatch(r"\d{8}", text):
            return datetime.strptime(text, "%Y%m%d").date()
        return date.fromisoformat(text[:10])
    except ValueError:
        raise AliasSourceError(f"bad date {text[:20]!r}") from None


def _row(source_id: str, entity_id: str, alias_kind: str, alias: str, received_at: datetime,
         valid_from: date | None, valid_to: date | None, note: str | None, extra: Mapping | None = None) -> dict:
    alias = re.sub(r"\s+", " ", alias).strip()
    if len(alias) < 2:
        raise AliasSourceError("alias shorter than two characters")
    published = datetime.combine(valid_from, time(0), tzinfo=timezone.utc) if valid_from else received_at
    payload = {"alias": alias, "entity_id": entity_id, "target_kind": "firm",
               "valid_from": valid_from.isoformat() if valid_from else None,
               "valid_to": valid_to.isoformat() if valid_to else None,
               "alias_kind": alias_kind, "date_note": note, **(extra or {})}
    return {"source_id": source_id, "item_id": f"{entity_id}|{alias_kind}|{alias.casefold()}", "kind": KIND,
            "published_at": min(published, received_at), "received_at": received_at,
            "valid_at": published if valid_from else received_at, "payload": payload}


def _former(entry: Mapping) -> tuple[str, date | None, date | None]:
    """SEC formerNames entry. Two shapes are accepted because the field names are unverified here:
    {name, from, to} and {name, date} (a single change date = the end of that name)."""
    if not isinstance(entry, Mapping) or not isinstance(entry.get("name"), str):
        raise AliasSourceError("formerNames entry without a name")
    if "from" in entry or "to" in entry:
        return entry["name"], _day(entry.get("from")), _day(entry.get("to"))
    return entry["name"], None, _day(entry.get("date"))


def edgar_name_rows(submissions: Mapping[str, Any], received_at: datetime) -> list[dict]:
    _aware(received_at)
    if not isinstance(submissions, Mapping):
        raise AliasSourceError("submissions JSON must be an object")
    cik = str(submissions.get("cik", "")).lstrip("0") or "0"
    if not _CIK.fullmatch(cik):
        raise AliasSourceError("bad CIK")
    entity = f"cik:{cik}"
    rows, latest_end = [], None
    for entry in submissions.get("formerNames") or []:
        name, start, end = _former(entry)
        note = None if start else "formerNames gives no start date"
        rows.append(_row(SOURCE_EDGAR_NAMES, entity, "former_name", name, received_at, start, end, note))
        if end and (latest_end is None or end > latest_end):
            latest_end = end
    name = submissions.get("name")
    if isinstance(name, str) and name.strip():
        start = date.fromordinal(latest_end.toordinal() + 1) if latest_end else None
        note = None if start else "no former name dates: start of the current name unknown"
        rows.append(_row(SOURCE_EDGAR_NAMES, entity, "name", name, received_at, start, None, note))
    for ticker in submissions.get("tickers") or []:
        if isinstance(ticker, str) and _TICKER.fullmatch(ticker.strip().upper()):
            rows.append(_row(SOURCE_EDGAR_NAMES, entity, "ticker", ticker.strip().upper(), received_at, None, None,
                             "submissions JSON lists current tickers only"))
    return rows


def sec_ticker_rows(payload: Any, received_at: datetime, observed_on: date) -> list[dict]:
    """company_tickers.json ({"0": {"cik_str", "ticker", "title"}, ...}) -> one ticker row per entry, observed on
    ``observed_on``. The title is not stored here (names come from submissions JSON)."""
    _aware(received_at)
    if not isinstance(payload, Mapping):
        raise AliasSourceError("company_tickers.json must be an object")
    rows = []
    for entry in payload.values():
        if not isinstance(entry, Mapping):
            raise AliasSourceError("company_tickers.json entry is not an object")
        cik, ticker = str(entry.get("cik_str", "")), str(entry.get("ticker", "")).strip().upper()
        if not _CIK.fullmatch(cik) or not _TICKER.fullmatch(ticker):
            raise AliasSourceError("company_tickers.json entry needs cik_str and ticker")
        rows.append(_row(SOURCE_SEC_TICKERS, f"cik:{int(cik)}", "ticker", ticker, received_at, None, None,
                         "snapshot: valid on observed_on, start unknown", {"observed_on": observed_on.isoformat()}))
    return rows


def corpcode_xml(data: bytes) -> bytes:
    """corpCode.xml bytes from the zip OpenDART serves (one member) or from the xml itself."""
    if data[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            names = zf.namelist()
            if len(names) != 1:
                raise AliasSourceError("corpCode zip must hold one file")
            data = zf.read(names[0])
    head = data[:2000].lower()
    if b"<!doctype" in head or b"<!entity" in head:
        raise AliasSourceError("corpCode.xml must not declare a DTD or entities")
    return data


def opendart_corpcode_rows(data: bytes, received_at: datetime) -> list[dict]:
    _aware(received_at)
    try:
        root = ElementTree.fromstring(corpcode_xml(data))
    except ElementTree.ParseError:
        raise AliasSourceError("corpCode.xml is not well-formed") from None
    rows = []
    for node in root.iter("list"):
        corp = (node.findtext("corp_code") or "").strip()
        if not _CORP.fullmatch(corp):
            raise AliasSourceError("corpCode entry without an 8-digit corp_code")
        entity = f"dart:{corp}"
        modify = _day((node.findtext("modify_date") or "").strip())
        extra = {"modify_date": modify.isoformat() if modify else None}
        note = "corpCode.xml gives the current name and the last profile change, not the name's start"
        for kind, field in (("name", "corp_name"), ("name_en", "corp_eng_name")):
            value = (node.findtext(field) or "").strip()
            if len(value) >= 2:
                rows.append(_row(SOURCE_OPENDART_CORPCODES, entity, kind, value, received_at, None, None, note, extra))
        stock = (node.findtext("stock_code") or "").strip()
        if stock:
            if not _STOCK.fullmatch(stock):
                raise AliasSourceError("corpCode stock_code must be six characters")
            rows.append(_row(SOURCE_OPENDART_CORPCODES, entity, "stock_code", stock, received_at, None, None,
                             "current listing code", extra))
    return rows


def alias_records(rows) -> list[dict]:
    """The Linker Alias fields of rows whose valid_from is known (DS-12 aliases_from_records input); rows with an
    unknown start are left to DIDM_DEV's assembly rule."""
    out = []
    for r in rows:
        p = r["payload"] if isinstance(r, Mapping) else r.payload
        if p.get("valid_from"):
            out.append({k: p[k] for k in ("alias", "entity_id", "target_kind", "valid_from", "valid_to")})
    return out


def load_json_bytes(data: bytes) -> Any:
    try:
        return json.loads(data.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError):
        raise AliasSourceError("not a JSON file") from None
