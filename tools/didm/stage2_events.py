"""DS-11: build the Stage 2 event table from collected filings, owner-downloaded filing lists and GDELT rows.

    python -m tools.didm.stage2_events --data-dir <folder> --out <folder>\\stage2_events.csv
    python -m tools.didm.stage2_events --data-dir <folder> --opendart-file list_2024Q1.json --edgar-file CIK0000000001.json \\
        --aliases aliases.json --from 2015-01-01 --to 2024-12-31 --as-of 2026-12-01T00:00:00Z --out <folder>\\events.json

No network. Reads the collected store read-only (sec-edgar, opendart, gdelt-gkg2 rows), plus files the owner
downloaded: EDGAR submissions JSON (``--edgar-file``) and OpenDART list.json pages (``--opendart-file``).
A file's rows count as received at the file's modification time. ``--time-basis replay`` (DS-14) re-creates
past decisions from filings collected after the fact: visibility is the public time alone (acceptance time, or
the next day for a date-only filing), never the collection time; withdrawn filings may be missing (survivorship).
The output holds identifiers, event types, times and counts only (no titles, no article text) and must be written
outside the repository.
Rules: docs/didm/STAGE2_EVENTS_V0.md; code: core/didm/ingest/stage2_events.py.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from core.didm.ingest import filings, gdelt, gdelt_files
from core.didm.ingest import stage2_events as s2
from tools.didm import collection_status as cs

REPO = Path(__file__).resolve().parents[2]
SOURCES = ("sec-edgar", "opendart", gdelt.SOURCE_GKG)


def _dt(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(timezone.utc)


def store_rows(data_dir: Path) -> dict[str, list[dict]]:
    """Latest version of each item of the three sources, as dicts with aware datetimes. Read only."""
    out = {s: [] for s in SOURCES}
    path = data_dir / cs.STORE_FILE
    if not path.is_file():
        return out
    db = cs.open_read_only(path)
    try:
        marks = ",".join("?" for _ in SOURCES)
        for source_id, item_id, kind, pub, valid, rec, body in db.execute(
                f"SELECT i.source_id, i.item_id, i.kind, i.published_at, i.valid_at, i.received_at, i.payload"
                f" FROM items i WHERE i.source_id IN ({marks}) AND i.seq = (SELECT MAX(j.seq) FROM items j"
                f" WHERE j.source_id = i.source_id AND j.item_id = i.item_id)", SOURCES):
            out[source_id].append({"source_id": source_id, "item_id": item_id, "kind": kind,
                                   "published_at": _dt(pub), "valid_at": _dt(valid), "received_at": _dt(rec),
                                   "payload": json.loads(body)})
    finally:
        db.close()
    return out


def _received(path: Path) -> datetime:
    return datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)


def file_rows(edgar_files: list[str], opendart_files: list[str]) -> dict[str, list[dict]]:
    out = {"sec-edgar": [], "opendart": []}
    for name in edgar_files:
        p = Path(name)
        out["sec-edgar"] += filings.edgar_rows(json.loads(p.read_text(encoding="utf-8")), _received(p), forms=None)
    for name in opendart_files:
        p = Path(name)
        out["opendart"] += filings.opendart_rows(json.loads(p.read_text(encoding="utf-8")), _received(p))
    return out


def build(data_dir: Path | None, edgar_files: list[str], opendart_files: list[str], aliases: list | None,
          start: datetime, end: datetime, as_of: datetime | None,
          basis: str = s2.LIVE) -> tuple[list[dict], dict, list[dict]]:
    rows = store_rows(data_dir) if data_dir else {s: [] for s in SOURCES}
    extra = file_rows(edgar_files, opendart_files)
    edgar = [r for r in rows["sec-edgar"] + extra["sec-edgar"] if start <= r["published_at"] <= end]
    dart = [r for r in rows["opendart"] + extra["opendart"] if start <= r["published_at"] <= end]
    ev_edgar, none_edgar = s2.edgar_events(edgar, basis=basis)
    ev_dart, none_dart = s2.opendart_events(dart, basis=basis)
    answers = s2.inquiry_answers(dart, basis=basis)
    if as_of is not None:
        answers = (s2.replay_as_of if basis == s2.REPLAY else s2.live_as_of)(answers, as_of)
    mentions = []
    if aliases:
        from core.didm.entities.linker import Linker
        window = [sel.row for sel in gdelt_files.select(rows[gdelt.SOURCE_GKG], start, end)]
        mentions = s2.link_gdelt(window, Linker(s2.aliases_from_records(aliases)), basis=basis)
    groups = s2.group(ev_edgar + ev_dart, mentions, when=as_of)
    counts = {"edgar_filings": len(edgar), "edgar_untyped": none_edgar, "opendart_filings": len(dart),
              "opendart_untyped": none_dart, "opendart_inquiry_answers": len(answers),
              "events": len(ev_edgar) + len(ev_dart), "gdelt_mentions": len(mentions),
              "groups": len(groups)}
    return s2.table_rows(groups), counts, s2.answer_rows(answers)


def _out_path(path: str) -> Path:
    p = Path(path).expanduser().resolve()
    if p == REPO or REPO in p.parents:
        raise SystemExit("--out must be outside the repository (the event table is research data)")
    if p.suffix.lower() not in (".csv", ".json"):
        raise SystemExit("--out must end in .csv or .json")
    return p


def write(table: list[dict], path: Path, cols: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.suffix.lower() == ".json":
        path.write_text(json.dumps(table, ensure_ascii=False, indent=1), encoding="utf-8")
        return
    cols = cols or ["group_id", "entity_id", "event_type", "first_public_at", "first_known_at", "first_visible_at",
            "time_basis", "filings", "gdelt_mentions", "sources", "origin_ids", "codes", "amendment_only"]
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for row in table:
            w.writerow({k: ";".join(v) if isinstance(v, list) else v for k, v in row.items()})


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="DS-11 Stage 2 event table (no network, identifiers and times only)")
    ap.add_argument("--data-dir", help="the folder given to tools.didm.collect_daily (read only)")
    ap.add_argument("--edgar-file", nargs="+", default=[], metavar="PATH", help="EDGAR submissions JSON you downloaded")
    ap.add_argument("--opendart-file", nargs="+", default=[], metavar="PATH", help="OpenDART list.json pages you downloaded")
    ap.add_argument("--aliases", metavar="PATH",
                    help="alias dictionary JSON: a list of DIDM_DEV Alias records {alias, entity_id, target_kind, "
                         "valid_from, valid_to} (firm ids cik:/dart:); kept outside the repository")
    ap.add_argument("--from", dest="start", default="2015-01-01", metavar="YYYY-MM-DD")
    ap.add_argument("--to", dest="end", default="2024-12-31", metavar="YYYY-MM-DD")
    ap.add_argument("--as-of", metavar="ISO-TIME", help="build the table as a decision at this time could see it")
    ap.add_argument("--time-basis", choices=s2.BASES, default=s2.LIVE,
                    help="live: visible when public and received (default); replay: visible when public, for past "
                         "decisions rebuilt from filings collected later (survivorship: withdrawn filings missing)")
    ap.add_argument("--out", required=True, metavar="PATH.csv|.json")
    ap.add_argument("--answers-out", metavar="PATH.csv|.json",
                    help="OpenDART inquiry answers / rumour clarifications (stance only, no report name or gist), "
                         "kept out of the event table")
    args = ap.parse_args(argv)
    if not (args.data_dir or args.edgar_file or args.opendart_file):
        ap.error("give --data-dir and/or --edgar-file / --opendart-file")
    out = _out_path(args.out)
    answers_out = _out_path(args.answers_out) if args.answers_out else None
    start = datetime.fromisoformat(args.start).replace(tzinfo=timezone.utc)
    end = datetime.fromisoformat(args.end).replace(hour=23, minute=59, second=59, tzinfo=timezone.utc)
    if end < start:
        ap.error("--from must not be after --to")
    aliases = json.loads(Path(args.aliases).read_text(encoding="utf-8")) if args.aliases else None
    as_of = _dt(args.as_of) if args.as_of else None
    try:
        table, counts, answers = build(Path(args.data_dir).expanduser() if args.data_dir else None, args.edgar_file,
                              args.opendart_file, aliases, start, end, as_of, args.time_basis)
    except (s2.Stage2Error, filings.FilingError, gdelt.GdeltError, ValueError) as exc:
        print(f"stage2 events failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    write(table, out)
    if answers_out:
        write(answers, answers_out, list(s2.ANSWER_COLUMNS))
    print(f"stage2 events ({args.time_basis}): " + ", ".join(f"{k} {v}" for k, v in counts.items()) + f" -> {out.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
