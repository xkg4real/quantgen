"""DIDM question 21 (exploration): should a filing's record take its event type from the scorer or from the rule hint?

EXPLORATION ONLY: not a registered run, not a gate, no verdict. Synthetic filings (core/didm/sim/filings.py);
no real filing, price, model, network or clock.

Today the record's event type is the scorer's answer. A filing also comes with a rule hint (its item code or
report name, docs/didm/EVENT_RULES_V0.md). The script lets a stand-in reader get the type wrong for a share
of filings (half of the mistakes say "none", half name another item's type) and reports what that does:

  lost         share of filings that add no shock because the reader said "none"
  wrong_cell   share of filings counted under a type that is not theirs
  unmatched    share of amended filings that did not join the event of their first filing
  theta0       estimated same-day response / true value, all types pooled

Taking the type from the hint is, in this world, the 0% row: the form title names the item, so the hint is
always right here. How often a real hint is right is not measured (see the document).

    python -B tools/didm/type_source_explore.py [--seeds 5]
"""
from __future__ import annotations

import argparse
import hashlib
import sys
from datetime import timedelta
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.didm.credibility import filing_rules  # noqa: E402
from core.didm.entities.linker import Linker  # noqa: E402
from core.didm.llm import schema as s  # noqa: E402
from core.didm.llm import scorer as sc  # noqa: E402
from core.didm.models import lp  # noqa: E402
from core.didm.sim import filings as fl  # noqa: E402
from core.didm.sim import pipeline as pl  # noqa: E402

RATES = (0.0, 0.05, 0.10, 0.20, 0.30)
TYPES = [e.value for e in s.EventType]
ITEM_TYPES = [kind for _item, kind, _name in fl.ITEMS]


def _unit(*parts: object) -> float:
    digest = hashlib.sha256("|".join(str(p) for p in parts).encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big") / 2.0 ** 64


class MistypingReader:
    """Reads the direction from the release as the stand-in reader does; gets the type wrong at ``rate``."""

    def __init__(self, rate: float, seed: int):
        self.info = sc.ScorerInfo("toy-mistyping-reader-1", "0a" * 32)
        self.rate, self.seed = rate, seed

    def reported_type(self, article_id: str, true_type: str) -> str:
        if _unit(self.seed, "flip", article_id) >= self.rate:
            return true_type
        if _unit(self.seed, "none", article_id) < 0.5:
            return "none"
        others = [t for t in ITEM_TYPES if t != true_type]
        return others[int(_unit(self.seed, "pick", article_id) * len(others))]

    def judge(self, request):
        true_type = next((kind for item, kind, _name in fl.ITEMS if f"Item {item} " in request.title), "none")
        etype = self.reported_type(request.article_id, true_type)
        read = fl.read_release(request.body) or (0.0, 0.0, 1.0)
        return {"judgement_version": "didm-judgement-v0", "article_id": request.article_id,
                "target_kind": request.target_kind.value, "entity_id": request.entity_id, "p_subject": 0.99,
                "event_type": etype, "event_type_probs": {t: (1.0 if t == etype else 0.0) for t in TYPES},
                "direction_probs": list(read), "claim_status": "confirmed"}


def measure(world: fl.World, rate: float, seed: int, amendment: str = "drop") -> dict[str, float]:
    decisions = [fl.START + timedelta(days=d) for d in range(world.n_days + 1)]
    stages = pl.run(world.filings, linker=Linker(world.aliases), scorer=MistypingReader(rate, seed), decisions=decisions,
                    rules=filing_rules.FilingRules(amendment))
    true_type = {e.index: e.event_type for e in world.events}
    by_id = {f.article_id: f for f in world.filings}
    records = {stages.record_article[r.record_id]: r for r in stages.records}
    lost = sum(r.event_type is s.EventType.NONE for r in records.values())
    wrong = sum(r.event_type is not s.EventType.NONE and r.event_type.value != true_type[by_id[a].claim]
                for a, r in records.items())
    first_event = {}
    for a, r in records.items():
        if not by_id[a].amendment:
            first_event[by_id[a].claim] = stages.event_of[r.record_id]
    amended = [(a, r) for a, r in records.items() if by_id[a].amendment]
    unmatched = sum(stages.event_of[r.record_id] != first_event[by_id[a].claim] for a, r in amended)
    shock = pl.panel(stages, world.entity_ids, world.n_days + 1)["shock"][1:]
    fit = lp.fit_lp(world.returns, shock[:, :, None], ("shock",), horizons=(0,))
    n = len(records)
    return {"lost": lost / n, "wrong_cell": wrong / n, "unmatched": unmatched / max(len(amended), 1),
            "theta0": fit.coef("shock", 0) / world.theta0}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--seeds", type=int, default=5)
    args = parser.parse_args(argv)
    worlds = [fl.build(n_firms=60, n_days=400, seed=5 + k, amendment_share=0.4, revision_share=0.5) for k in range(args.seeds)]
    print("EXPLORATION ONLY (not a verdict). type source for filings; synthetic worlds:", args.seeds)
    print("| amendment rule | mistyped | lost | wrong_cell | unmatched | theta0 |")
    print("|---|---|---|---|---|---|")
    for amendment in ("drop", "changes_only"):
        for rate in RATES:
            runs = [measure(w, rate, 100 + k, amendment) for k, w in enumerate(worlds)]
            mean = {name: float(np.mean([r[name] for r in runs])) for name in runs[0]}
            sd = float(np.std([r["theta0"] for r in runs], ddof=1)) if len(runs) > 1 else 0.0
            print(f"| {amendment} | {int(rate * 100)}% | {mean['lost'] * 100:.1f}% | {mean['wrong_cell'] * 100:.1f}% | "
                  f"{mean['unmatched'] * 100:.1f}% | {mean['theta0']:.3f} ± {sd:.3f} |", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
