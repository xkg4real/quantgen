"""Synthetic saved-score/report compatibility; no engine, provider or Qt startup."""
from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timezone
import ast
import csv
import io
import json
from pathlib import Path
import unittest
from html import escape

from core.market import stock_report as R
from core.research.qscore_display import display_score, ready_component_keys


STAMP = datetime(2026, 11, 28, 0, 0, tzinfo=timezone.utc)


def legacy_result():
    """A saved v0.2 result remains a v0.2 record; no recalculation."""
    return dict(status="ready", score=76.25, stars=4, methodology="Q-SCORE v0.2",
                source="KIS REST", sessions=252, as_of="2026-11-27",
                components={"technical": {"score": 80.0, "weight": .70},
                            "drawdown": {"score": 70.0, "weight": .15},
                            "tail_loss": {"score": 65.0, "weight": .15}})


def current_result(*, complete=True):
    """Literal v0.3 display fixture, not a price-prediction calibration."""
    nominal = {"technical": 35, "drawdown": 10, "tail_loss": 10, "valuation": 15,
               "short": 10, "orderbook": 5, "rebound": 15}
    included = set(nominal) if complete else {"technical", "drawdown", "tail_loss", "rebound"}
    coverage = 100 if complete else 70
    components = {}
    for key, weight in nominal.items():
        part = {"status": "ready" if key in included else "unavailable",
                "score": 76.25 if key in included else None,
                "weight": weight / coverage if key in included else 0.0,
                "target_weight": weight / 100}
        if key not in ("technical", "drawdown", "tail_loss"):
            part["mode"] = "synthetic_fixture" if key in included else "unavailable"
        components[key] = part
    basis = "|".join(key + ":" + components[key].get("mode", "default") for key in nominal if key in included)
    return dict(status="ready", score=76.25, stars=4, methodology="Q-SCORE v0.3",
                source="KIS REST", sessions=252, as_of="2026-11-27", components=components,
                coverage_pct=coverage, coverage_status="complete" if complete else "partial",
                coverage_basis=basis)


def report(score, language="en"):
    return R.build_report(language=language, name="SYNTHETIC", code="TEST_ONLY",
                          qscore=score, exported_at=STAMP)


def html(report):
    """Exercise the actual pure HTML builder without importing optional Qt."""
    source = Path(__file__).resolve().parents[1] / "quantgen_desktop/stock_report.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_html")
    namespace = {"escape": escape, "R": R}
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(source), "exec"), namespace)
    return namespace["_html"](report)


class SavedQScoreReportTests(unittest.TestCase):
    def assert_hidden_everywhere(self, captured):
        data = json.loads(R.report_json(captured))["q_score"]
        self.assertIsNone(data["score"])
        self.assertIsNone(data["stars"])
        self.assertEqual(data["parts"], [])
        rows = list(csv.DictReader(io.StringIO(R.indicator_csv(captured).decode("utf-8-sig"))))
        self.assertEqual(next(r for r in rows if r["key"] == "q_score")["value"], "")
        self.assertFalse([r for r in rows if r["key"].startswith("q_score.")])
        for output in (html(captured), "\n".join(R.report_lines(captured))):
            self.assertNotIn("76.25", output)
            self.assertNotIn("★", output)
        self.assertTrue(data["reason"])

    def test_saved_v02_keeps_its_original_method_score_and_three_components(self):
        original = legacy_result()
        saved = deepcopy(original)
        for language in ("ko", "en"):
            with self.subTest(language=language):
                captured = report(original, language)
                data = R.report_dict(captured)["q_score"]
                self.assertEqual(data["methodology"], "Q-SCORE v0.2")
                self.assertEqual((data["score"], data["stars"]), (76.25, 4))
                self.assertEqual([p["key"] for p in data["parts"]], ["technical", "drawdown", "tail_loss"])
                self.assertIn("Q-SCORE v0.2", html(captured))
        self.assertEqual(original, saved)

    def test_unknown_or_missing_method_hides_numbers_in_every_output(self):
        for method in (None, "", "Q-SCORE", "Q-SCORE v0.4", "Q-SCORE v0.3 corrupted"):
            for language in ("ko", "en"):
                with self.subTest(method=method, language=language):
                    result = legacy_result()
                    result["methodology"] = method
                    self.assert_hidden_everywhere(report(result, language))

    def test_unknown_direct_box_cannot_bypass_report_validation(self):
        for language in ("ko", "en"):
            with self.subTest(language=language):
                invalid = R.QScoreBox("ready", score=76.25, stars=4, methodology="Q-SCORE v0.9",
                                      parts=(("technical", "Technical", .7, 80),))
                self.assert_hidden_everywhere(report(invalid, language))
                # Exporters also defend against a replaced or deserialized report field.
                self.assert_hidden_everywhere(replace(report(legacy_result(), language), qscore=invalid))


    def test_current_complete_and_partial_keep_their_actual_factor_basis(self):
        for complete, count, coverage in ((True, 7, 100), (False, 4, 70)):
            for language in ("ko", "en"):
                with self.subTest(complete=complete, language=language):
                    original = current_result(complete=complete)
                    captured = report(original, language)
                    data = R.report_dict(captured)["q_score"]
                    self.assertEqual(data["methodology"], "Q-SCORE v0.3")
                    self.assertEqual((data["score"], data["stars"]), (76.25, 4))
                    self.assertEqual(data["coverage_pct"], coverage)
                    self.assertEqual(data["coverage_basis"], original["coverage_basis"])
                    self.assertEqual(len(data["parts"]), count)
                    self.assertEqual(tuple(p["key"] for p in data["parts"]), ready_component_keys(original))
                    self.assertIn(str(coverage) + "%", html(captured))
                    self.assertIn("전체 점수" if complete and language == "ko" else
                                  "부분 점수" if language == "ko" else
                                  "full score" if complete else "partial score", html(captured))
                    csv_rows = list(csv.DictReader(io.StringIO(R.indicator_csv(captured).decode("utf-8-sig"))))
                    self.assertEqual(len([r for r in csv_rows if r["key"].startswith("q_score.")]), count)

    def test_inconsistent_current_denominator_never_leaks_a_ready_score(self):
        mutations = (
            lambda r: r.update(coverage_pct=100),
            lambda r: r.update(coverage_status="complete"),
            lambda r: r.update(coverage_basis=r["coverage_basis"] + "|valuation:default"),
            lambda r: r["components"]["technical"].update(weight=.35),
            lambda r: r["components"]["valuation"].update(weight=.15),
            lambda r: r["components"]["valuation"].update(score=0),
            lambda r: r["components"]["technical"].update(target_weight=.70),
            lambda r: r["components"]["technical"].update(status="unavailable", score=None),
            lambda r: r["components"].pop("valuation"),
            lambda r: r["components"].update(future={"status": "ready", "score": 100}),
            lambda r: r["components"]["rebound"].update(mode="bad|injected"),
            lambda r: r["components"]["rebound"].update(mode="x" * 81),
        )
        for index, mutate in enumerate(mutations):
            with self.subTest(mutation=index):
                result = current_result(complete=False)
                mutate(result)
                self.assertIsNone(display_score(result))
                self.assertEqual(ready_component_keys(result), ())
                self.assert_hidden_everywhere(report(result))

    def test_malformed_numbers_stars_and_versions_are_not_displayable(self):
        for method in ("Q-SCORE v0.2", "Q-SCORE v0.3"):
            for value in (True, False, float("nan"), float("inf"), -1, 101, 79.999, "76.25", 10 ** 1000):
                with self.subTest(method=method, score=type(value).__name__):
                    result = current_result() if method.endswith("3") else legacy_result()
                    result["score"] = value
                    self.assertIsNone(display_score(result))
            for stars in (True, 0, 6, 3, 4.0, "4"):
                result = current_result() if method.endswith("3") else legacy_result()
                result["stars"] = stars
                self.assertIsNone(display_score(result))
        for method in ([], {}, None, "Q-SCORE v0.4"):
            result = current_result()
            result["methodology"] = method
            self.assertIsNone(display_score(result))

    def test_display_contract_isolated_copy_preserves_legacy_without_upgrading_it(self):
        legacy = dict(status="ready", score=76.25, stars=4, methodology="Q-SCORE v0.2",
                      coverage_pct=100, coverage_status="complete", coverage_basis="unearned")
        valid = display_score(legacy)
        self.assertEqual(valid["methodology"], "Q-SCORE v0.2")
        self.assertNotIn("coverage_pct", valid)
        self.assertEqual(ready_component_keys(valid), ())
        self.assertEqual(legacy["coverage_pct"], 100)
        current = current_result()
        valid = display_score(current)
        valid["components"]["technical"]["score"] = 0
        self.assertEqual(current["components"]["technical"]["score"], 76.25)

    def test_direct_legacy_box_cannot_smuggle_unknown_component_numbers(self):
        captured = report(legacy_result())
        invalid = replace(captured.qscore, parts=captured.qscore.parts + (("unknown", "Unknown", .1, 99),))
        self.assert_hidden_everywhere(replace(captured, qscore=invalid))

    def test_direct_current_box_must_keep_coverage_and_component_modes(self):
        captured = report(current_result(complete=False))
        for broken in (replace(captured.qscore, coverage_pct=100),
                       replace(captured.qscore, coverage_basis=""),
                       replace(captured.qscore, component_modes=()),
                       replace(captured.qscore, stars=5)):
            self.assert_hidden_everywhere(replace(captured, qscore=broken))


if __name__ == "__main__":
    unittest.main()
