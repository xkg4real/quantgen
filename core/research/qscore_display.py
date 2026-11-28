"""Pure display contract for saved Q-SCORE results; no scoring, engines or I/O.

A recognized version is necessary but not sufficient to show a score. Current
results must describe exactly which factors entered their denominator. Saved
v0.2 scores retain their original meaning and are never relabelled as v0.3.
"""
from copy import deepcopy
import math
from types import MappingProxyType


NOMINAL_WEIGHTS = MappingProxyType({
    "technical": 35, "drawdown": 10, "tail_loss": 10, "valuation": 15,
    "short": 10, "orderbook": 5, "rebound": 15,
})
LEGACY_COMPONENT_KEYS = ("technical", "drawdown", "tail_loss")
SUPPORTED_METHODOLOGIES = frozenset(("Q-SCORE v0.2", "Q-SCORE v0.3"))


def _number(value):
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _points(value):
    return _number(value) and 0 <= value <= 100


def _mode(part):
    value = part.get("mode")
    if value is None or value == "":
        return "default"
    if (not isinstance(value, str) or len(value) > 80 or "|" in value
            or any(ord(char) < 32 or ord(char) == 127 for char in value)):
        return None
    return value


def _ready_keys(result):
    components = result.get("components", {})
    if result["methodology"] == "Q-SCORE v0.2":
        return tuple(key for key in LEGACY_COMPONENT_KEYS if key in components)
    return tuple(key for key in NOMINAL_WEIGHTS if components[key]["status"] == "ready")


def display_score(result):
    """Return an isolated, displayable result, or None for unknown/invalid data.

    This checks display provenance and the declared denominator, not predictive
    validity. It neither recalculates factor scores nor upgrades saved records.
    A legacy record may lack its optional component breakdown; invalid legacy
    parts are omitted without changing its original score.
    """
    if not isinstance(result, dict):
        return None
    method = result.get("methodology")
    if not isinstance(method, str) or method not in SUPPORTED_METHODOLOGIES:
        return None
    points, stars = result.get("score"), result.get("stars")
    if (result.get("status") != "ready" or not _points(points) or points != round(points, 2)
            or not isinstance(stars, int) or isinstance(stars, bool)
            or stars != min(5, 1 + int(points // 20))):
        return None
    result = deepcopy(result)
    components = result.get("components")
    if result["methodology"] == "Q-SCORE v0.2":
        components = components if isinstance(components, dict) else {}
        result["components"] = {
            key: part for key in LEGACY_COMPONENT_KEYS
            if isinstance(part := components.get(key), dict) and _points(part.get("score"))
            and (part.get("weight") is None or (_number(part["weight"]) and 0 <= part["weight"] <= 1))
        }
        # Coverage was not part of v0.2; never accept newly attached coverage
        # labels as a conversion of a saved legacy score to the current method.
        for name in ("coverage_pct", "coverage_status", "coverage_basis"):
            result.pop(name, None)
        return result
    if not isinstance(components, dict) or set(components) != set(NOMINAL_WEIGHTS):
        return None
    for key, part in components.items():
        if not isinstance(part, dict) or _mode(part) is None:
            return None
        if part.get("status") == "ready":
            if not _points(part.get("score")):
                return None
        elif not isinstance(part.get("status"), str) or not part["status"] or part.get("score") is not None:
            return None
    if any(components[key].get("status") != "ready" for key in LEGACY_COMPONENT_KEYS):
        return None
    available = _ready_keys(result)
    coverage = sum(NOMINAL_WEIGHTS[key] for key in available)
    supplied = result.get("coverage_pct")
    if (not _number(supplied) or supplied != coverage
            or result.get("coverage_status") != ("complete" if coverage == 100 else "partial")):
        return None
    basis = "|".join(key + ":" + _mode(components[key]) for key in available)
    if result.get("coverage_basis") != basis:
        return None
    for key, nominal in NOMINAL_WEIGHTS.items():
        part = components[key]
        weight = nominal / coverage if key in available else 0.0
        if (not _number(part.get("weight")) or not _number(part.get("target_weight"))
                or not math.isclose(part["weight"], weight, rel_tol=0, abs_tol=1e-12)
                or not math.isclose(part["target_weight"], nominal / 100, rel_tol=0, abs_tol=1e-12)):
            return None
    return result


def ready_component_keys(result):
    """Ordered factor keys actually included in a validated result's score."""
    valid = display_score(result)
    return _ready_keys(valid) if valid is not None else ()
