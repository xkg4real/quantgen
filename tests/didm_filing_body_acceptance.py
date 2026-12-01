"""DIDM-S2/b: "path B" wiring. A filing's attached release is handed to the scorer as the request body, in
memory, and must not appear in anything DIDM keeps or prints: judgements, records, reject reasons, error
text, log lines, the pipeline's results or the confirmation side record. Synthetic filings only: no real
filing is fetched, read or stored, and nothing here decides whether real release text may be used
(owner question 16). A wiring check; no verdict."""
from __future__ import annotations

import ast
import io
import json
import logging
import traceback
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import asdict, replace
from datetime import timedelta
from pathlib import Path

import numpy as np

from core.didm.entities.linker import Linker
from core.didm.llm import judgement as j
from core.didm.llm import schema as s
from core.didm.llm import scorer as sc
from core.didm.models import confirmation_log, lp
from core.didm.sim import filings as fl
from core.didm.sim import pipeline as pl

ROOT = Path(__file__).resolve().parents[1]
TYPES = [e.value for e in s.EventType]
SECRET = "ZQ-SENTINEL-7731 confidential-sounding synthetic sentence that must stay in memory"
TITLE_SECRET = "TITLE-SENTINEL-4409"


def answer(request, etype="earnings", probs=(0.6, 0.2, 0.2), **extra):
    out = {"judgement_version": "didm-judgement-v0", "article_id": request.article_id,
           "target_kind": request.target_kind.value, "entity_id": request.entity_id, "p_subject": 0.99,
           "event_type": etype, "event_type_probs": {t: (1.0 if t == etype else 0.0) for t in TYPES},
           "direction_probs": list(probs), "claim_status": "confirmed"}
    out.update(extra)
    return out


class ReleaseReader:
    """Stand-in for a model that reads the release: the direction comes from the body's two figures and the
    type from the form title. With no body it can only say "neutral"."""

    def __init__(self, model_version: str = "toy-release-reader-1"):
        self.info = sc.ScorerInfo(model_version, "ef" * 32)
        self.bodies_seen = 0

    def judge(self, request):
        etype = next((kind for item, kind, _name in fl.ITEMS if f"Item {item} " in request.title), "none")
        read = fl.read_release(request.body)
        self.bodies_seen += request.body is not None
        return answer(request, etype, read if read is not None else (0.0, 0.0, 1.0))


def everything_printable(value) -> str:
    """repr, str and (where possible) JSON of a value: every way it could reach a log or a file."""
    parts = [repr(value), str(value)]
    try:
        parts.append(json.dumps(value, default=lambda o: asdict(o) if hasattr(o, "__dataclass_fields__") else repr(o),
                                ensure_ascii=False))
    except (TypeError, ValueError):
        pass
    return "\n".join(parts)


def request(body=SECRET, **kw):
    raw = {"article_id": "fil-9001", "language": "en", "title": f"Synthetic form 8-K Item 2.02 {TITLE_SECRET}",
           "body": body, "target_kind": "firm", "entity_id": "US:SYNH", "entity_name": "Synthetic Holdings"}
    raw.update(kw)
    return j.validate_request(raw)


ASSEMBLY = dict(article_id="fil-9001", target_kind="firm", entity_id="US:SYNH", record_id="rec-9001",
                source_id="sec-edgar", published_at="2026-11-05T21:05:00+00:00", received_at="2026-11-06T14:30:00+00:00",
                relevance_0_100=100.0, novelty_0_100=100.0, origin_cluster_id="cl-filing-9001", p_credibility=1.0,
                market_confirmation="PENDING")


class BodyStaysInMemory(unittest.TestCase):
    def assertClean(self, text: str, where: str):
        self.assertNotIn("SENTINEL", text, where)
        self.assertNotIn("confidential-sounding", text, where)

    def test_the_request_does_not_print_its_text(self):
        req = request()
        self.assertEqual(req.body, SECRET)                                   # the scorer does get it
        self.assertClean(repr(req) + str(req) + f"{req}" + f"{req!r}" + repr([req]) + repr({"r": req}), "request")
        self.assertIn("fil-9001", repr(req))                                 # the identifiers are still printed
        self.assertEqual(req, request())                                     # text still takes part in equality

    def test_judgement_record_and_sidecar_carry_no_text(self):
        req = request()
        judgement = j.validate_judgement(answer(req), req)
        done = sc.assemble_record(judgement, sc.ScorerInfo("m-1", "ab" * 32), sc.Assembly(**ASSEMBLY))
        for name, value in (("judgement", judgement), ("judgement dict", judgement.as_dict()), ("assembled", done),
                            ("record", done.record), ("record dict", done.record.as_dict())):
            self.assertClean(everything_printable(value), name)
        self.assertEqual(set(done.record.as_dict()), set(s.REQUIRED) | {"schema_version"})   # no field for the text
        entry = confirmation_log.make_entry(record_id=done.record.record_id, judgement_sha256=judgement.seal,
                                            status=s.MarketConfirmation.PENDING, known_at=done.record.received_at)
        self.assertClean(everything_printable(entry) + confirmation_log.dumps(entry), "confirmation entry")
        other = j.validate_judgement(answer(request(body="another synthetic body")), request(body="another synthetic body"))
        self.assertEqual(other.seal, judgement.seal)                         # the seal does not depend on the text

    def test_a_model_that_quotes_the_body_is_rejected_without_the_quote(self):
        """Each wrong answer below carries the body somewhere; every reason stored is a fixed rule text."""
        req = request()
        quoting = (
            answer(req, evidence=SECRET),                                    # extra field
            answer(req, **{SECRET: 1}),                                      # the text as a field NAME
            dict(answer(req), event_type=SECRET),                            # where an enum belongs
            dict(answer(req), claim_status=SECRET),
            dict(answer(req), entity_id=SECRET),
            dict(answer(req), article_id=SECRET),
            dict(answer(req), judgement_version=SECRET),
            dict(answer(req), p_subject=SECRET),
            dict(answer(req), direction_probs=[SECRET, 0.5, 0.5]),
            dict(answer(req), direction_probs=SECRET),
            dict(answer(req), event_type_probs={SECRET: 1.0}),
            dict(answer(req), event_type_probs=dict(answer(req)["event_type_probs"], earnings=SECRET)),
            SECRET,                                                          # not an object at all
            [SECRET],
        )

        class Quoting:
            info = sc.ScorerInfo("m-1", "ab" * 32)

            def __init__(self, replies):
                self.replies = list(replies)

            def judge(self, request):
                return self.replies.pop(0)

        batch = sc.run_scorer(Quoting(quoting), [req] * len(quoting), calibrated=False)
        self.assertEqual((len(batch.judgements), len(batch.rejected)), (0, len(quoting)))
        self.assertClean(everything_printable(batch) + json.dumps(batch.reject_counts), "batch")
        self.assertGreaterEqual(len(batch.reject_counts), 8)                 # many different rules were hit
        for raw in quoting:                                                  # the same through the validator itself
            with self.assertRaises(j.JudgementError) as caught:
                j.validate_judgement(raw, req)
            printed = "".join(traceback.format_exception(caught.exception))
            self.assertClean(str(caught.exception) + repr(caught.exception) + printed, "validator error")

    def test_a_wrapper_error_is_counted_without_its_text(self):
        class Raising:
            info = sc.ScorerInfo("m-1", "ab" * 32)

            def judge(self, request):
                raise s.SchemaError(f"could not parse the model output about: {request.body}")

        batch = sc.run_scorer(Raising(), [request()], calibrated=True)
        self.assertEqual(batch.rejected, (("fil-9001", sc.SCORER_RAISED),))
        self.assertClean(everything_printable(batch), "batch")

    def test_request_rule_errors_do_not_quote_the_text(self):
        base = {"article_id": "fil-9001", "language": "en", "title": "Synthetic title", "body": SECRET,
                "target_kind": "firm", "entity_id": "US:SYNH", "entity_name": "Synthetic Holdings"}
        bad = (dict(base, body=SECRET + "\x00"), dict(base, body=SECRET + "\ud800"),
               dict(base, body=SECRET * (j.MAX_BODY_CHARS // len(SECRET) + 1)), dict(base, title=TITLE_SECRET * 40),
               dict(base, language=SECRET), dict(base, entity_id=SECRET + " "), dict(base, entity_name=""),
               dict(base, **{SECRET: 1}), dict(base, article_id=SECRET + "!"), dict(base, target_kind=SECRET))
        for raw in bad:
            with self.assertRaises(j.JudgementError) as caught:
                j.validate_request(raw)
            printed = "".join(traceback.format_exception(caught.exception))
            self.assertClean(str(caught.exception) + printed, str(caught.exception)[:40])

    def test_assembly_errors_do_not_quote_the_text(self):
        req = request()
        judgement = j.validate_judgement(answer(req), req)
        info = sc.ScorerInfo("m-1", "ab" * 32)
        bad = (dict(ASSEMBLY, source_id=SECRET), dict(ASSEMBLY, market_confirmation=SECRET),
               dict(ASSEMBLY, origin_cluster_id=SECRET), dict(ASSEMBLY, published_at=SECRET),
               dict(ASSEMBLY, relevance_0_100=SECRET))
        done = sc.assemble_batch([(judgement, sc.Assembly(**a)) for a in bad], info)
        self.assertEqual((len(done.assembled), len(done.rejected)), (0, len(bad)))
        self.assertClean(everything_printable(done), "assemble_batch")

    def test_nothing_is_logged_or_printed(self):
        records: list[logging.LogRecord] = []
        handler = logging.Handler()
        handler.emit = records.append
        root = logging.getLogger()
        root.addHandler(handler)
        old = root.level
        root.setLevel(logging.DEBUG)
        out, err = io.StringIO(), io.StringIO()
        try:
            with redirect_stdout(out), redirect_stderr(err):
                world = fl.build(n_firms=6, n_days=40, seed=3, event_rate=0.2)
                pl.run(world.filings, linker=Linker(world.aliases), scorer=ReleaseReader(),
                       decisions=[fl.START + timedelta(days=d) for d in range(world.n_days + 1)])
        finally:
            root.removeHandler(handler)
            root.setLevel(old)
        self.assertEqual((records, out.getvalue(), err.getvalue()), ([], "", ""))


class FilingWorld(unittest.TestCase):
    """30 firms, 300 days, about 270 events and 290 filings (some amended)."""

    @classmethod
    def setUpClass(cls):
        cls.world = fl.build()
        cls.decisions = [fl.START + timedelta(days=d) for d in range(cls.world.n_days + 1)]
        cls.reader = ReleaseReader()
        cls.stages = pl.run(cls.world.filings, linker=Linker(cls.world.aliases), scorer=cls.reader,
                            decisions=cls.decisions, source_id="synthetic-filings")
        cls.panel = pl.panel(cls.stages, cls.world.entity_ids, cls.world.n_days + 1)
        cls.oracle = fl.oracle_shocks(cls.world)

    def test_1_with_the_release_body_the_shocks_equal_the_worlds_answer(self):
        self.assertEqual(self.reader.bodies_seen, len(self.world.filings))
        self.assertGreater(int((self.oracle != 0).sum()), 200)
        np.testing.assert_allclose(self.panel["shock"][1:], self.oracle, rtol=0, atol=1e-9)
        self.assertEqual(len(self.stages.records), len(self.world.filings))
        self.assertEqual((self.stages.rejected_requests, self.stages.rejected_judgements, self.stages.rejected_assembly,
                          self.stages.unlinked_articles), ({}, {}, {}, 0))

    def test_2_without_the_body_there_is_no_direction_and_no_shock(self):
        """Path A (metadata and form title only): the same events, types and times, and nothing to sign."""
        bare = pl.run(self.world.without_bodies(), linker=Linker(self.world.aliases), scorer=ReleaseReader(),
                      decisions=self.decisions)
        self.assertEqual(len(bare.records), len(self.stages.records))
        self.assertEqual([r.event_type for r in bare.records], [r.event_type for r in self.stages.records])
        self.assertEqual(bare.event_of, self.stages.event_of)
        self.assertTrue(all(r.direction_probs == (0.0, 0.0, 1.0) and r.ess_like_0_100 == 50.0 for r in bare.records))
        self.assertEqual(float(np.abs(pl.panel(bare, self.world.entity_ids, self.world.n_days + 1)["shock"]).max()), 0.0)

    def test_3_the_release_text_is_in_nothing_the_run_returns(self):
        printed = everything_printable(self.stages)
        self.assertGreater(len(printed), 100_000)                            # the whole result was looked at
        for marker in ("Synthetic release", "up-share", "down-share", "invented for a wiring check"):
            self.assertNotIn(marker, printed)
        self.assertNotIn("up-share", repr(self.world.filings[:5]))           # nor in the filings' own printed form
        log = pl.confirmation_entries(self.stages, returns=self.world.returns, market=self.world.market,
                                      entity_ids=self.world.entity_ids, decisions=self.decisions)
        self.assertNotIn("up-share", "".join(confirmation_log.dumps(e) for e in log))
        self.assertGreater(len(log), len(self.stages.records))               # verdicts were appended after PENDING

    def test_4_a_filing_is_official_and_its_own_origin(self):
        self.assertTrue(all(r.p_credibility == 1.0 for r in self.stages.records))      # resolved at once (C2)
        self.assertTrue(all(r.novelty_0_100 == 100.0 for r in self.stages.records))
        self.assertEqual(len(set(self.stages.origin_of.values())), len(self.world.filings))
        self.assertEqual(self.stages.dropped["repeated_origin"], 0)
        titles = [f.title for f in self.world.filings]
        self.assertLess(len(set(titles)), len(titles))                       # the form titles do repeat ...
        # ... so clustering them by text would merge different filings, and a filing would lose its shock
        by_text = pl.run([_NoOrigin(f) for f in self.world.filings], linker=Linker(self.world.aliases),
                         scorer=ReleaseReader(), decisions=self.decisions)
        self.assertLess(len(set(by_text.origin_of.values())), len(self.world.filings))

    def test_5_an_amendment_joins_the_event_of_the_first_filing(self):
        amended = [f for f in self.world.filings if f.amendment]
        self.assertGreater(len(amended), 10)
        first_of = {f.claim: f for f in self.world.filings if not f.amendment}
        for f in amended:
            entity = self.world.entity_ids[next(e.firm for e in self.world.events if e.index == f.claim)]
            self.assertEqual(self.stages.event_of[pl.record_id(f.article_id, entity)],
                             self.stages.event_of[pl.record_id(first_of[f.claim].article_id, entity)])
        claims_per_event: dict[str, set] = {}
        claim_of = {f.article_id: f.claim for f in self.world.filings}
        for rid, event in self.stages.event_of.items():
            claims_per_event.setdefault(event, set()).add(claim_of[self.stages.record_article[rid]])
        self.assertTrue(all(len(v) == 1 for v in claims_per_event.values()))
        self.assertEqual(len(claims_per_event), len(self.world.events))

    def test_6_the_estimator_recovers_the_built_in_response(self):
        fit = lp.fit_lp(self.world.returns, self.panel["shock"][1:][:, :, None], ("shock",), horizons=(0,))
        self.assertAlmostEqual(fit.coef("shock", 0) / self.world.theta0, 1.0, delta=0.25)
        self.assertGreater(fit.interval("shock", 0, lp.Z95)[0], 0.0)

    def test_7_point_in_time_and_reproducible(self):
        cut = 120
        early = [f for f in self.world.filings if f.received_at <= self.decisions[cut]]
        part = pl.run(early, linker=Linker(self.world.aliases), scorer=ReleaseReader(), decisions=self.decisions[: cut + 1],
                      source_id="synthetic-filings")
        self.assertEqual(part.records, tuple(r for r in self.stages.records if r.received_at <= self.decisions[cut]))
        self.assertEqual({k: v for k, v in self.stages.cells.items() if k[0] <= cut}, part.cells)
        again = fl.build()
        self.assertEqual((again.filings, again.events), (self.world.filings, self.world.events))
        self.assertNotEqual(fl.build(seed=22).filings[:3], self.world.filings[:3])

    def test_8_a_release_over_the_limit_is_counted_and_left_out_not_cut(self):
        target = self.world.filings[10]
        long_body = target.body + " synthetic padding" * (j.MAX_BODY_CHARS // 10)
        changed = [replace(f, body=long_body) if f is target else f for f in self.world.filings]
        stages = pl.run(changed, linker=Linker(self.world.aliases), scorer=ReleaseReader(), decisions=self.decisions)
        self.assertEqual(stages.rejected_requests, {"body must be at most 200000 characters": 1})
        self.assertNotIn(target.article_id, stages.record_article.values())
        self.assertEqual(len(stages.records), len(self.world.filings) - 1)


class _NoOrigin:
    """A filing seen without its accession number (to show why the pipeline needs it)."""

    def __init__(self, filing):
        self.__dict__.update({k: getattr(filing, k) for k in ("article_id", "received_at", "published_at", "title",
                                                               "body", "source_tier", "stance", "official")})


class Boundaries(unittest.TestCase):
    def test_no_fetching_or_storing_code(self):
        """Path B is wired for text that is already in memory. Nothing here fetches or writes a filing."""
        for rel in ("core/didm/sim/filings.py", "core/didm/sim/pipeline.py", "core/didm/llm/judgement.py"):
            for node in ast.walk(ast.parse((ROOT / rel).read_text(encoding="utf-8"))):
                names = []
                if isinstance(node, ast.Import):
                    names = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom):
                    names = [node.module or ""]
                for name in names:
                    top = name.split(".")[0]
                    self.assertIn(top, ("__future__", "math", "re", "hashlib", "json", "dataclasses", "datetime", "typing",
                                        "numpy", "core"), f"{rel} imports {name}")
                    self.assertFalse(name.startswith(("core.didm.store", "core.didm.ingest", "data.")), f"{rel} imports {name}")
                if isinstance(node, ast.Attribute):
                    self.assertNotIn(node.attr, ("now", "today", "utcnow", "write_text", "write_bytes", "urlopen"), rel)
                elif isinstance(node, ast.Name):
                    self.assertNotIn(node.id, ("open", "print", "__import__", "exec", "eval"), rel)


if __name__ == "__main__":
    unittest.main()
