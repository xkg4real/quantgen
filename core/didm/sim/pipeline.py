"""DIDM-9/e2e: the Version 0 pieces joined end to end on synthetic articles (a wiring check, not a
registered run and not a result about any market).

    articles -> entity links -> scorer -> validated judgements -> origin clusters -> events
             -> credibility state -> records (assembled, validated) -> shocks per decision day -> panel

Point in time by construction: links read the alias dictionary as of the article's day; clusters and
events only look back; a record's p_credibility is the credibility when the article was received
("assembly time"); a shock uses the credibility as known at that decision time, never the record's own
value and never a later report.

The scorer, the alias dictionary, the stance and "official" marks of each article and the decision
times are supplied by the caller. No model, no network, no clock, no market data.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Mapping, Sequence

import numpy as np

from core.didm.credibility import events, filing_rules, shock
from core.didm.credibility import state as cred
from core.didm.entities import cluster
from core.didm.entities.linker import Linker
from core.didm.llm import cutoffs
from core.didm.llm import scorer as sc
from core.didm.llm.judgement import JudgementError, ScoreRequest, validate_request
from core.didm.llm.schema import MarketConfirmation, ScoreRecord, TargetKind
from core.didm.models import confirmation, confirmation_log


class PipelineError(ValueError):
    pass


@dataclass(frozen=True)
class Stages:
    """Everything the run produced, kept so that a test can compare stage by stage."""
    records: tuple[ScoreRecord, ...]
    record_article: dict[str, str]                       # record_id -> article_id
    origin_of: dict[str, str]                            # article_id -> origin article id
    event_of: dict[str, str]                             # record_id -> event id
    reports: tuple[cred.Report, ...]
    rejected_judgements: dict[str, int]                  # fixed reason -> count
    rejected_assembly: dict[str, int]
    unlinked_articles: int
    cells: dict[tuple[int, str, str], shock.Cell]        # (decision index, entity, event type value) -> cell
    dropped: dict[str, int]
    weights_version: str
    judgement_seal: dict[str, str]                       # record_id -> hash of the validated judgement
    calibration_version: str = sc.UNCALIBRATED           # the direction map every record was assembled with
    raw_direction: dict[str, tuple[float, float, float]] | None = None   # record_id -> the scorer's own vector
    rejected_requests: dict[str, int] | None = None      # fixed reason -> count (text too long, not valid text ...)


@dataclass(frozen=True)
class _KnownTarget:
    """The target of an article that states it (a filing's filer): the same shape as a linker's link."""
    entity_id: str
    target_kind: TargetKind
    mention_score: int = 100         # the filer is the subject (PREREG_V0 4 rule value for a title mention)


def record_id(article_id: str, entity_id: str) -> str:
    return f"{article_id}/{entity_id}"


def run(articles: Sequence, *, linker: Linker | None, scorer: sc.Scorer, decisions: Sequence[datetime],
        weights: cred.Weights = cred.PLACEHOLDER, source_id: str = "synthetic-newsroom",
        event_key: events.EventKeyConfig | None = None, calibration=None,
        cluster_candidates: str = "all", rules: filing_rules.FilingRules = filing_rules.DEFAULT) -> Stages:
    """``articles`` need: article_id, received_at, published_at, title, body, source_tier, stance, official;
    optional: ``entity_id`` (the article states its target, as a filing does: no linking; ``linker`` may then
    be None), ``origin_id`` (its own origin, no text clustering), ``language`` ("en" by default),
    ``amendment`` (an amended filing) and ``item_rows`` (several items in one filing); the last two are read
    according to ``rules`` (core/didm/credibility/filing_rules.py; the default changes nothing).
    ``body`` is handed to the scorer in memory and is not kept in anything this function returns.

    ``calibration`` (DIDM-9/b) is a fitted direction map: an object with ``apply_direction(probs)`` and a
    ``version`` (core/didm/calibration/isotonic.py CalibrationMap). With it, raw vectors are held to the
    judgement rule only, every record carries the calibrated vector, and the version and the raw vectors
    are kept next to the records. The caller must have fitted it on data earlier than these articles; the
    pipeline cannot check that. ``cluster_candidates`` is passed to cluster.assign ("all" or "lsh").
    """
    if calibration is not None and not (callable(getattr(calibration, "apply_direction", None))
                                        and isinstance(getattr(calibration, "version", None), str)):
        raise PipelineError("calibration needs apply_direction() and a version")
    if list(decisions) != sorted(set(decisions)) or len(decisions) < 2:
        raise PipelineError("decisions must be at least two increasing times")
    if not isinstance(rules, filing_rules.FilingRules):
        raise PipelineError("rules must be a FilingRules")
    articles = filing_rules.expand_items(articles, rules)          # several items in one filing (DIDM-9/d)
    ordered = sorted(articles, key=lambda a: (a.received_at, a.article_id))
    by_id = {a.article_id: a for a in ordered}
    if len(by_id) != len(ordered):
        raise PipelineError("duplicate article_id")

    # 1. origin clusters (text only; earlier articles only)
    # An article that carries its own ``origin_id`` (a filing's accession number) is its own origin: filings
    # of one form share a title, so text similarity would call two different filings one story.
    by_text = [x for x in ordered if getattr(x, "origin_id", None) is None]
    assignment = {a.article_id: a for a in cluster.assign(
        [cluster.Item(x.article_id, x.received_at, x.title) for x in by_text], candidates=cluster_candidates)}
    for x in ordered:
        own = getattr(x, "origin_id", None)
        if own is not None:
            if not isinstance(own, str) or not own.strip():
                raise PipelineError("origin_id must be a non-empty string")
            assignment[x.article_id] = cluster.Assignment(x.article_id, cluster.cluster_id("filing|" + own), 1,
                                                          x.article_id, 1.0)
    origin_of = {k: v.origin_article_id for k, v in assignment.items()}

    # 2. entity links, as of the article's day
    requests: list[ScoreRequest] = []
    mention_score: dict[tuple[str, str], int] = {}
    rejected_requests: dict[str, int] = {}
    unlinked = 0
    for a in ordered:
        known = getattr(a, "entity_id", None)
        if known is not None:
            # a filing names its filer: the target is the filer, whatever names the title or the text contains
            links = (_KnownTarget(known, TargetKind(getattr(a, "target_kind", "firm"))),)
        else:
            if linker is None:
                raise PipelineError("an article without entity_id needs a linker")
            links = linker.link(article_id=a.article_id, as_of=a.received_at.date(), title=a.title, body=a.body)
        unlinked += not links
        for link in links:
            try:                                   # the request rules apply here too (text limits, valid text)
                request = validate_request({
                    "article_id": a.article_id, "language": getattr(a, "language", "en"), "title": a.title,
                    "body": a.body, "target_kind": link.target_kind.value, "entity_id": link.entity_id,
                    "entity_name": link.entity_id})
            except JudgementError as exc:          # value-free rule text; the article is counted and left out
                rejected_requests[str(exc)] = rejected_requests.get(str(exc), 0) + 1
                continue
            mention_score[(a.article_id, link.entity_id)] = link.mention_score
            requests.append(request)

    # 3. judgements (without a map the raw probabilities go into records, so they must be record-ready)
    batch = sc.run_scorer(scorer, requests, calibrated=calibration is not None)

    # 4. events and credibility reports, in order of receipt
    mentions = [events.Mention(req.article_id, req.entity_id, jud.event_type.value, by_id[req.article_id].received_at,
                               assignment[req.article_id].origin_cluster_id) for req, jud in batch.judgements]
    event_of_pair = events.assign(mentions, config=event_key)
    reports = tuple(cred.Report(
        article_id=f"{req.article_id}/{req.entity_id}", event_id=event_of_pair[(req.article_id, req.entity_id)],
        received_at=by_id[req.article_id].received_at, source_tier=by_id[req.article_id].source_tier,
        origin_cluster_id=assignment[req.article_id].origin_cluster_id, stance=by_id[req.article_id].stance,
        official=by_id[req.article_id].official) for req, jud in batch.judgements)
    by_event: dict[str, list[cred.Report]] = {}
    for r in reports:
        by_event.setdefault(r.event_id, []).append(r)

    # 5. records: DIDM-side values as known when the article was received
    pairs = []
    for req, jud in batch.judgements:
        a = by_id[req.article_id]
        rid = record_id(req.article_id, req.entity_id)
        event = event_of_pair[(req.article_id, req.entity_id)]
        pi = cred.pi_at(by_event[event], event, a.received_at, weights)
        pairs.append((jud, sc.Assembly(
            article_id=req.article_id, target_kind=req.target_kind.value, entity_id=req.entity_id, record_id=rid,
            source_id=source_id, published_at=a.published_at.isoformat(), received_at=a.received_at.isoformat(),
            relevance_0_100=float(mention_score[(req.article_id, req.entity_id)]),   # pre-calibration rule value
            novelty_0_100=100.0 if assignment[req.article_id].rank_in_cluster == 1 else 0.0,   # stand-in, see E2E_V0
            origin_cluster_id=assignment[req.article_id].origin_cluster_id, p_credibility=pi,
            market_confirmation=MarketConfirmation.PENDING.value)))       # the event window cannot be over yet
    if calibration is None:
        assembled = sc.assemble_batch(pairs, scorer.info)
    else:
        assembled = sc.assemble_batch(pairs, scorer.info, calibrate_direction=calibration.apply_direction,
                                      calibration_version=calibration.version)
    versions = {x.calibration_version for x in assembled.assembled}
    if len(versions) > 1:
        raise PipelineError("records of one run must share one calibration version")
    records = tuple(x.record for x in assembled.assembled)
    record_article = {r.record_id: r.record_id.split("/", 1)[0] for r in records}
    event_of = {record_id(req.article_id, req.entity_id): event_of_pair[(req.article_id, req.entity_id)]
                for req, _ in batch.judgements}

    # 6. shocks per decision, with the credibility as known at that decision
    cells: dict[tuple[int, str, str], shock.Cell] = {}
    dropped = {"late_or_early": 0, "not_subject": 0, "no_type_or_target": 0, "repeated_origin": 0, "amendment": 0}
    # amended filings: which records they are, and the expected sign of the latest earlier record of the event
    amended = {r.record_id: bool(getattr(by_id[record_article[r.record_id]], "amendment", False)) for r in records}
    earlier_sign: dict[str, float | None] = {}
    last_sign: dict[str, float] = {}
    for r in sorted(records, key=lambda r: (r.received_at, r.record_id)):
        earlier_sign[r.record_id] = last_sign.get(event_of[r.record_id])
        last_sign[event_of[r.record_id]] = r.direction_probs[0] - r.direction_probs[1]
    by_day: dict[int, list[ScoreRecord]] = {}
    position = 0
    for r in sorted(records, key=lambda r: r.received_at):
        while position + 1 < len(decisions) and r.received_at > decisions[position + 1]:
            position += 1
        if decisions[position] < r.received_at <= decisions[position + 1]:
            by_day.setdefault(position + 1, []).append(r)
    for index, group in by_day.items():
        when = decisions[index]
        known = {r.record_id: cred.pi_at(by_event[event_of[r.record_id]], event_of[r.record_id], when, weights)
                 for r in group}
        group, override, skipped = filing_rules.amendment_adjustments(
            group, is_amendment=amended, event_of=event_of, earlier_sign=earlier_sign, rules=rules)
        dropped["amendment"] += skipped
        built, drop = shock.build(group, previous_decision=decisions[index - 1], decision=when, credibility=known,
                                  sign_override=override)
        for (entity, etype), cell in built.items():
            cells[(index, entity, etype.value)] = cell
        for name in ("late_or_early", "not_subject", "no_type_or_target", "repeated_origin"):
            dropped[name] += getattr(drop, name)
    seals = {record_id(req.article_id, req.entity_id): jud.seal for req, jud in batch.judgements}
    return Stages(records, record_article, origin_of, event_of, reports, batch.reject_counts,
                  assembled.reject_counts, unlinked, cells, dropped, weights.version, seals,
                  calibration.version if calibration is not None else sc.UNCALIBRATED,
                  {x.record.record_id: x.raw_direction_probs for x in assembled.assembled}, rejected_requests)


def panel(stages: Stages, entity_ids: Sequence[str], n_decisions: int) -> dict[str, np.ndarray]:
    """(decision, entity) arrays, summed over event types: shock, |shock| and credibility-weighted entropy."""
    column = {e: i for i, e in enumerate(entity_ids)}
    out = {name: np.zeros((n_decisions, len(entity_ids))) for name in ("shock", "abs_shock", "uncertainty")}
    weight = np.zeros((n_decisions, len(entity_ids)))
    for (index, entity, _etype), cell in stages.cells.items():
        out["shock"][index, column[entity]] += cell.shock
        out["uncertainty"][index, column[entity]] += cell.uncertainty * cell.n_records
        weight[index, column[entity]] += cell.n_records
    out["abs_shock"] = np.abs(out["shock"])
    out["uncertainty"] = np.divide(out["uncertainty"], weight, out=np.zeros_like(weight), where=weight > 0)
    return out


def confirmation_entries(stages: Stages, *, returns: np.ndarray, market: np.ndarray, entity_ids: Sequence[str],
                         decisions: Sequence[datetime],
                         config: confirmation.ConfirmationConfig = confirmation.DEFAULT_CONFIG) -> tuple:
    """The didm-confirmation-v0 side record for every record: PENDING when the article is received, then
    whatever the registered rule says at each later decision, appended only when the verdict changes.

    ``returns[d]`` and ``market[d]`` are the returns of day d, which is closed by ``decisions[d + 1]``.
    At decision k the returns of days up to k - 1 are known, and nothing later is read.
    """
    column = {e: i for i, e in enumerate(entity_ids)}
    log: tuple = ()
    for record in sorted(stages.records, key=lambda r: (r.received_at, r.record_id)):
        seal = stages.judgement_seal[record.record_id]
        log = confirmation_log.append(log, confirmation_log.make_entry(
            record_id=record.record_id, judgement_sha256=seal, status=MarketConfirmation.PENDING,
            known_at=record.received_at, config=config))
        closing = next((k for k in range(1, len(decisions)) if decisions[k - 1] < record.received_at <= decisions[k]), None)
        if closing is None or record.entity_id not in column:
            continue
        day = closing - 1
        sign = record.direction_probs[0] - record.direction_probs[1]
        direction = 1 if sign > 0 else (-1 if sign < 0 else 0)
        last = MarketConfirmation.PENDING
        for k in (closing, closing + 1):
            if k >= len(decisions) or k - 1 >= len(market):
                break
            verdict = confirmation.confirm_daily(returns[:, column[record.entity_id]], market, event_index=day,
                                                 last_known_index=k - 1, predicted_direction=direction, config=config)
            if verdict.status is not last:
                log = confirmation_log.append(log, confirmation_log.make_entry(
                    record_id=record.record_id, judgement_sha256=seal, status=verdict.status,
                    known_at=decisions[k], config=config))
                last = verdict.status
    return log


def eligibility_summary(records: Sequence[ScoreRecord], registry: cutoffs.Registry) -> dict[str, int]:
    """How many records the training-cutoff rule allows for historical validation (model_version per record)."""
    ok = sum(registry.eligibility(r.model_version, published_at=r.published_at, received_at=r.received_at).eligible
             for r in records)
    return {"eligible": ok, "not_eligible": len(records) - ok}
