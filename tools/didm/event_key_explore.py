"""DIDM-9/c: how much does a wrong event type cost, and would another event key cost less?

EXPLORATION ONLY. Nothing here is a registered run, a gate or a verdict, and nothing here changes the
decided event key (target + event type + 7-day first-report window; owner question 14). Synthetic
newsroom only: no real article, price, model, network or clock.

For each share of mis-typed reports (0, 5, 10, 20, 30%) and each event key (the decided one, type as a
coarse group, no type) the script runs the end-to-end pipeline on a few synthetic worlds and reports

  split     share of claims with two or more independent reports whose reports landed in more than one event
  merged    share of events that hold reports of more than one true claim
  pi_gap    mean absolute gap between the credibility the pipeline used and the world's, over the
            non-zero cells of the truth (credibility points)
  theta0    estimated same-day response / true value (1 = unbiased)
  gamma     estimated volatility coefficient / true value

A report is mis-typed per independent origin (its re-publications share the text and so the answer).
Two error patterns: "any" (any of the other 13 types) and "near" (80% inside the same coarse group).

    python -B tools/didm/event_key_explore.py --out <dir> [--seeds 3] [--event-rate 0.08]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import timedelta
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.didm.credibility import events  # noqa: E402
from core.didm.credibility import state as cred  # noqa: E402
from core.didm.entities.linker import Linker  # noqa: E402
from core.didm.llm import scorer as sc  # noqa: E402
from core.didm.models import har_x, lp  # noqa: E402
from core.didm.sim import newsroom as nr  # noqa: E402
from core.didm.sim import pipeline as pl  # noqa: E402

RATES = (0.0, 0.05, 0.10, 0.20, 0.30)
KEYS = (("type", "유형 그대로 (결정된 키)"), ("group", "큰 묶음 3개"), ("none", "유형 없음"))
PATTERNS = (("any", "아무 유형으로"), ("near", "가까운 유형으로 80%"))
TYPES = list(nr.TYPES)


def _unit(*parts: object) -> float:
    """A reproducible number in [0, 1) from the parts (no random state shared with the world)."""
    digest = hashlib.sha256("|".join(str(p) for p in parts).encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big") / 2.0 ** 64


class ConfusedScorer:
    """The world's answer, except that a share ``rate`` of independent reports gets another event type."""

    def __init__(self, world: nr.World, rate: float, pattern: str, seed: int):
        self.info = sc.ScorerInfo("toy-confused-1", "cd" * 32)
        self.world, self.rate, self.pattern, self.seed = world, rate, pattern, seed
        self.article = {a.article_id: a for a in world.articles}
        self.claims = {c.index: c for c in world.claims}

    def reported_type(self, article_id: str) -> str:
        article = self.article[article_id]
        true = self.claims[article.claim].event_type
        if _unit(self.seed, "flip", article.origin) >= self.rate:
            return true
        others = [t for t in TYPES if t != true]
        if self.pattern == "near" and _unit(self.seed, "near", article.origin) < 0.8:
            same = [t for t in others if events.TYPE_GROUPS[t] == events.TYPE_GROUPS[true]]
            others = same or others
        return others[int(_unit(self.seed, "pick", article.origin) * len(others))]

    def judge(self, request):
        article = self.article[request.article_id]
        etype, probs, p_subject = "none", [0.0, 0.0, 1.0], 0.1
        if article.claim is not None:
            etype, probs, p_subject = self.reported_type(request.article_id), list(self.claims[article.claim].probs), 0.9
        return {"judgement_version": "didm-judgement-v0", "article_id": request.article_id,
                "target_kind": request.target_kind.value, "entity_id": request.entity_id, "p_subject": p_subject,
                "event_type": etype, "event_type_probs": {t: (1.0 if t == etype else 0.0) for t in TYPES + ["none"]},
                "direction_probs": probs, "claim_status": "reported"}


def measure(world: nr.World, rate: float, pattern: str, type_key: str, seed: int) -> dict[str, float]:
    decisions = [nr.START + timedelta(days=d) for d in range(world.n_days + 1)]
    stages = pl.run(world.articles, linker=Linker(world.aliases), scorer=ConfusedScorer(world, rate, pattern, seed),
                    decisions=decisions, event_key=events.EventKeyConfig(type_key=type_key), cluster_candidates="lsh")
    claim_of = {a.article_id: a.claim for a in world.articles}
    origin_of = {a.article_id: a.origin for a in world.articles}
    events_of_claim: dict[int, set[str]] = {}
    claims_of_event: dict[str, set[int]] = {}
    origins_of_claim: dict[int, set[str]] = {}
    for rid, event in stages.event_of.items():
        article = stages.record_article[rid]
        claim = claim_of[article]
        if claim is None:
            continue
        events_of_claim.setdefault(claim, set()).add(event)
        claims_of_event.setdefault(event, set()).add(claim)
        origins_of_claim.setdefault(claim, set()).add(origin_of[article])
    multi = [c for c, o in origins_of_claim.items() if len(o) >= 2]
    split = sum(len(events_of_claim[c]) > 1 for c in multi) / len(multi)
    merged = sum(len(v) > 1 for v in claims_of_event.values()) / len(claims_of_event)

    panel = pl.panel(stages, world.entity_ids, world.n_days + 1)
    shock, abs_shock = panel["shock"][1:], panel["abs_shock"][1:]
    oracle = nr.oracle_shocks(world)
    # credibility gap per true (day, firm, type, claim) part: what the pipeline used for that claim's
    # records on that day against the world's value
    used: dict[tuple[int, int], list[float]] = {}
    by_event: dict[str, list] = {}
    for r in stages.reports:
        by_event.setdefault(r.event_id, []).append(r)
    for (index, entity, _etype), cell in stages.cells.items():
        for rid in cell.record_ids:
            claim = claim_of[stages.record_article[rid]]
            if claim is None:
                continue
            pi = cred.pi_at(by_event[stages.event_of[rid]], stages.event_of[rid], decisions[index])
            used.setdefault((index - 1, claim), []).append(pi)
    gaps = []
    for (day, _firm, _etype, claim), (_count, pi, _sign) in oracle["parts"].items():
        mine = used.get((day, claim))
        if mine:
            gaps.append(abs(float(np.mean(mine)) - pi))
    fit = lp.fit_lp(world.returns, shock[:, :, None], ("shock",), horizons=(0,))
    vol = har_x.fit_har_x(world.log_rv, abs_shock[:, :, None], ("gamma",))
    return {"split": split, "merged": merged, "pi_gap": float(np.mean(gaps)),
            "theta0": fit.coef("shock", 0) / world.theta0, "gamma": vol.value("gamma") / world.gamma}


def chart(rows: list[dict], path: Path) -> None:
    """Three small panels (split share, credibility gap, theta0 ratio) against the mis-typed share."""
    panels = (("split", "갈라진 주장 비율", 0.0, 0.6), ("pi_gap", "신뢰 값 차이 (평균 절대)", 0.0, 0.12),
              ("theta0", "θ₀ 추정 / 참값", 0.8, 1.1))
    colors = {"type": "#1f4e79", "group": "#c55a11", "none": "#548235"}
    w, h, left, top = 300, 220, 52, 34
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {3 * w + 20} {h + 70}" font-family="sans-serif" font-size="11">',
             f'<rect width="{3 * w + 20}" height="{h + 70}" fill="white"/>',
             '<text x="10" y="16" font-size="13" font-weight="bold">DIDM-9/c 탐색 (판정 아님): 유형 오판 비율과 사건 키, 오판 양상 "아무 유형으로"</text>']
    for k, (name, title, lo, hi) in enumerate(panels):
        x0, y0 = 10 + k * w + left, top + 14
        pw, ph = w - left - 14, h - 60
        parts.append(f'<text x="{x0}" y="{y0 - 6}">{title}</text>')
        parts.append(f'<rect x="{x0}" y="{y0}" width="{pw}" height="{ph}" fill="none" stroke="#999"/>')
        for g in range(5):
            v = lo + (hi - lo) * g / 4
            y = y0 + ph - ph * g / 4
            parts.append(f'<line x1="{x0}" x2="{x0 + pw}" y1="{y:.1f}" y2="{y:.1f}" stroke="#e5e5e5"/>')
            parts.append(f'<text x="{x0 - 5}" y="{y + 4:.1f}" text-anchor="end">{v:.2f}</text>')
        for rate in RATES:
            x = x0 + pw * rate / RATES[-1]
            parts.append(f'<text x="{x:.1f}" y="{y0 + ph + 14}" text-anchor="middle">{int(rate * 100)}%</text>')
        for key, _label in KEYS:
            pts = []
            for rate in RATES:
                row = next(r for r in rows if r["pattern"] == "any" and r["key"] == key and r["rate"] == rate)
                x = x0 + pw * rate / RATES[-1]
                y = y0 + ph - ph * (min(max(row[name], lo), hi) - lo) / (hi - lo)
                pts.append(f"{x:.1f},{y:.1f}")
            parts.append(f'<polyline points="{" ".join(pts)}" fill="none" stroke="{colors[key]}" stroke-width="2"/>')
            parts += [f'<circle cx="{p.split(",")[0]}" cy="{p.split(",")[1]}" r="3" fill="{colors[key]}"/>' for p in pts]
    for k, (key, label) in enumerate(KEYS):
        x = 60 + k * 220
        parts.append(f'<rect x="{x}" y="{h + 40}" width="14" height="4" fill="{colors[key]}"/>')
        parts.append(f'<text x="{x + 20}" y="{h + 46}">{label}</text>')
    parts.append(f'<text x="{3 * w + 10}" y="{h + 62}" text-anchor="end" fill="#666">가로축: 유형이 틀린 독립 보도의 비율. 합성 세계 평균.</text>')
    parts.append("</svg>")
    path.write_text("\n".join(parts) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", required=True)
    parser.add_argument("--seeds", type=int, default=3)
    parser.add_argument("--event-rate", type=float, default=0.08,
                        help="claims per firm and day in the synthetic world (0.08 is the e2e world)")
    args = parser.parse_args(argv)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    worlds = [nr.build(seed=7 + s, event_rate=args.event_rate) for s in range(args.seeds)]
    rows = []
    for pattern, _ in PATTERNS:
        for key, _label in KEYS:
            for rate in RATES:
                if pattern == "near" and rate == 0.0:
                    continue                      # no mis-typed report: the pattern does not matter
                runs = [measure(w, rate, pattern, key, seed=100 + s) for s, w in enumerate(worlds)]
                row = {"pattern": pattern, "key": key, "rate": rate, "seeds": args.seeds, "event_rate": args.event_rate}
                for name in runs[0]:
                    values = [r[name] for r in runs]
                    row[name] = float(np.mean(values))
                    row[name + "_sd"] = float(np.std(values, ddof=1)) if len(values) > 1 else 0.0
                rows.append(row)
                print(f"{pattern:5s} {key:5s} {rate:4.2f}  split {row['split']:.3f}  merged {row['merged']:.3f}  "
                      f"pi_gap {row['pi_gap']:.3f}  theta0 {row['theta0']:.3f}  gamma {row['gamma']:.3f}", flush=True)
    (out / "event_key_explore.json").write_text(json.dumps({"exploration_only": True, "rows": rows}, indent=1) + "\n",
                                                encoding="utf-8")
    chart(rows, out / "event_key_explore.svg")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
