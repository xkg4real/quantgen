"""Names and comparable input scopes for multi-stock Q-SCORE displays; no I/O."""
from collections import Counter

from core.research.qscore_display import display_score, ready_component_keys

BASIC_COMPONENTS = frozenset(("technical", "drawdown", "tail_loss", "rebound"))


def basic_title(language="ko"):
    return "기초 Q-SCORE" if language == "ko" else "Basic Q-SCORE"


def basic_basis(result):
    """A common partial, price-only basis; legacy/enriched/unverified results are not ranked with it."""
    valid = display_score(result)
    if valid is None or valid["methodology"] != "Q-SCORE v0.3":
        return None
    keys = ready_component_keys(valid)
    if not keys or not set(keys) <= BASIC_COMPONENTS or valid["coverage_status"] != "partial":
        return None
    return valid["coverage_basis"], valid["coverage_pct"]


def common_basic_basis(results):
    """Select the most represented input scope, then greater coverage, with a stable tie-break.

    Point values never select a group. Callers keep other results visible but unranked.
    """
    counts = Counter(basis for result in results if (basis := basic_basis(result)) is not None)
    return max(counts, key=lambda basis: (counts[basis], basis[1], basis[0])) if counts else None


def scope_text(result, language="ko"):
    valid = display_score(result)
    if valid is None:
        return "산정 기준 확인 필요" if language == "ko" else "Unverified scoring basis"
    if valid["methodology"] == "Q-SCORE v0.2":
        return "v0.2 저장 점수" if language == "ko" else "Saved v0.2 score"
    coverage = f"{valid['coverage_pct']:g}%"
    if basic_basis(valid) is not None:
        return f"기초 · {coverage}" if language == "ko" else f"Basic · {coverage}"
    if valid["coverage_status"] == "complete":
        return f"전체 항목 · 반영 {coverage}" if language == "ko" else f"All factors · {coverage} coverage"
    return f"부분 · 반영 {coverage}" if language == "ko" else f"Partial · {coverage} coverage"


def scope_tooltip(result, language="ko"):
    valid = display_score(result)
    if valid is None:
        return ("계산 방법과 입력 범위를 확인할 수 없어 숫자와 별점을 표시하지 않아요." if language == "ko" else
                "The scoring method and input scope could not be verified, so no number or stars are shown.")
    if valid["methodology"] == "Q-SCORE v0.2":
        return ("이전 v0.2 방식으로 저장된 점수예요. v0.3 점수와 같은 순위로 비교하지 마세요." if language == "ko" else
                "A saved score from the earlier v0.2 method. Do not rank it together with v0.3 scores.")
    text = "Q-SCORE v0.3 · " + scope_text(valid, language)
    if basic_basis(valid) is not None:
        text += (" · 가격 이력으로 계산한 부분 점수예요. PER·PBR 비교, 공매도와 호가 자료는 반영하지 않았어요." if language == "ko" else
                 " · A partial score from price history. Valuation comparisons, short-sale data and order-book data are not included.")
    text += (" 자료 반영률은 사용한 항목의 비중이며 정확도나 수익 확률이 아니에요. 같은 입력 범위와 기준끼리 비교하세요." if language == "ko" else
             " Coverage describes the share of inputs used, not accuracy or a return probability. Compare the same inputs and basis.")
    return text
