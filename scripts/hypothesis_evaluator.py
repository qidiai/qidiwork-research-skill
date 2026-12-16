# Adapted from openJiuwen/jiuwenswarm PR !7492 (feature/sci-paper-agent, commit 47c74a8).
# Original: Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
# Licensed under the Apache License 2.0; see LICENSE and THIRD_PARTY_NOTICES.md.
"""Multi-dimensional hypothesis evaluator (decision aid).

Adapted from ``hypothesis_evaluator.py`` in openJiuwen/jiuwenswarm PR !7492
(fengzii, feature/sci-paper-agent).  Fixes from the 2026-12-16 audit:

* LLM scores are validated and clamped to 1..10; an out-of-range answer can no
  longer produce totals like 1506.
* Each dimension is scored from its own relevant text fields instead of one
  concatenated blob, reducing cross-contamination between dimensions.
* English keywords use word boundaries (``new`` no longer matches ``renew``).

The scores are a heuristic planning aid, not a substitute for scientific
judgement or empirical validation.  The original 3-dimension thresholds are
preserved: >=21 strong recommend, >=15 conditional, below 15 reject.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, ClassVar

LOG = logging.getLogger("qidi.hypothesis")

LLMCallback = Callable[[Mapping[str, Any]], Mapping[str, Any] | None]

DIM_FEASIBILITY = "feasibility"
DIM_NOVELTY = "novelty"
DIM_IMPACT = "impact"
DIMENSIONS = (DIM_FEASIBILITY, DIM_NOVELTY, DIM_IMPACT)

RECOMMEND_THRESHOLD = 21
MIN_THRESHOLD = 15
MIN_DIMENSION = 1
MAX_DIMENSION = 10


def _clamp_score(value: Any) -> int | None:
    """Coerce a score to an int in [1, 10]; return None when unusable."""

    if isinstance(value, bool) or value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or number in (float("inf"), float("-inf")):
        return None
    return int(max(MIN_DIMENSION, min(MAX_DIMENSION, round(number))))


@dataclass
class HypothesisScore:
    """Scores and recommendation for one hypothesis."""

    feasibility: int = 5
    novelty: int = 5
    impact: int = 5
    reasoning: str = ""

    def __post_init__(self) -> None:
        for name in DIMENSIONS:
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or not (MIN_DIMENSION <= value <= MAX_DIMENSION):
                raise ValueError(f"{name} must be an int in {MIN_DIMENSION}..{MAX_DIMENSION}, got {value!r}")

    @property
    def total(self) -> int:
        return self.feasibility + self.novelty + self.impact

    @property
    def recommendation(self) -> str:
        if self.total >= RECOMMEND_THRESHOLD:
            return "strong_recommend"
        if self.total >= MIN_THRESHOLD:
            return "conditional"
        return "reject"

    def to_dict(self) -> dict[str, Any]:
        return {
            "feasibility": self.feasibility,
            "novelty": self.novelty,
            "impact": self.impact,
            "total": self.total,
            "recommendation": self.recommendation,
            "reasoning": self.reasoning,
            "scale": "1-10 per dimension; total 3-30",
        }


class HypothesisEvaluator:
    """Rule scoring plus optional validated LLM refinement."""

    # English keywords match on word boundaries; Chinese keywords use substring.
    _FEASIBILITY_EN: ClassVar[list[str]] = [
        "experiment", "implement", "evaluate", "benchmark", "validate", "available",
        "feasible", "reproducible", "dataset", "sample", "compare", "control",
    ]
    _FEASIBILITY_ZH: ClassVar[list[str]] = ["实验", "实现", "评估", "验证", "可复现", "样本", "对照", "数据可得", "已公开", "可操作"]
    _NOVELTY_EN: ClassVar[list[str]] = ["novel", "new", "first", "unique", "unprecedented", "original", "innovation", "improve"]
    _NOVELTY_ZH: ClassVar[list[str]] = ["创新", "首次", "独特", "新方法", "新视角", "改进", "突破", "原创"]
    _IMPACT_EN: ClassVar[list[str]] = ["significant", "important", "practical", "real-world", "deployment", "application", "useful", "impact", "policy", "clinical"]
    _IMPACT_ZH: ClassVar[list[str]] = ["重要", "实际", "部署", "应用", "价值", "临床", "产业", "可推广", "政策", "科学意义"]

    def __init__(self, llm_callback: LLMCallback | None = None, *, history_limit: int = 100) -> None:
        self._llm_callback = llm_callback
        self._history: list[dict[str, Any]] = []
        self._history_limit = max(1, int(history_limit))

    @staticmethod
    def _text_of(hypothesis: Mapping[str, Any], keys: tuple[str, ...]) -> str:
        pieces = []
        for key in keys:
            value = hypothesis.get(key)
            if isinstance(value, str) and value.strip():
                pieces.append(value.strip())
            elif isinstance(value, (list, tuple)):
                pieces.extend(str(item) for item in value)
        return " ".join(pieces)

    @staticmethod
    def _keyword_hits(text: str, english: list[str], chinese: list[str]) -> int:
        lowered = text.lower()
        hits = 0
        for keyword in english:
            if re.search(r"(?<![a-z0-9_])" + re.escape(keyword.lower()) + r"(?![a-z0-9_])", lowered):
                hits += 1
        for keyword in chinese:
            if keyword in text:
                hits += 1
        return hits

    def _rule_based_score(self, hypothesis: Mapping[str, Any]) -> HypothesisScore:
        feasibility_text = self._text_of(hypothesis, ("approach", "method", "data", "dataset", "resources", "risks", "feasibility"))
        novelty_text = self._text_of(hypothesis, ("title", "problem", "novelty", "gap", "contribution"))
        impact_text = self._text_of(hypothesis, ("impact", "application", "benefit", "significance", "users"))
        return self._score_from_texts(feasibility_text, novelty_text, impact_text)

    def _score_from_texts(self, feasibility_text: str, novelty_text: str, impact_text: str) -> HypothesisScore:
        feasibility = 5 + 0.6 * self._keyword_hits(feasibility_text, self._FEASIBILITY_EN, self._FEASIBILITY_ZH)
        novelty = 5 + 0.7 * self._keyword_hits(novelty_text, self._NOVELTY_EN, self._NOVELTY_ZH)
        impact = 5 + 0.7 * self._keyword_hits(impact_text, self._IMPACT_EN, self._IMPACT_ZH)
        # Supporting detail is a weak signal only; do not let verbosity dominate.
        if len(feasibility_text) >= 120:
            feasibility += 0.5
        if len(novelty_text) >= 100:
            novelty += 0.5
        if len(impact_text) >= 100:
            impact += 0.5
        feasible_int = int(max(MIN_DIMENSION, min(MAX_DIMENSION, round(feasibility))))
        novel_int = int(max(MIN_DIMENSION, min(MAX_DIMENSION, round(novelty))))
        impact_int = int(max(MIN_DIMENSION, min(MAX_DIMENSION, round(impact))))
        return HypothesisScore(
            feasibility=feasible_int,
            novelty=novel_int,
            impact=impact_int,
            reasoning=(
                f"规则评分：可行性={feasible_int}（方法/数据/资源字段），创新性={novel_int}（标题/问题/创新字段），"
                f"影响力={impact_int}（影响/应用/价值字段）；关键词为启发式，需人工复核。"
            ),
        )

    def evaluate(self, hypothesis: Mapping[str, Any]) -> HypothesisScore:
        if not isinstance(hypothesis, Mapping):
            raise TypeError("hypothesis must be a mapping")
        rule = self._rule_based_score(hypothesis)
        if self._llm_callback is None:
            result = rule
        else:
            try:
                llm_payload = self._llm_callback(hypothesis)
            except Exception as exc:  # noqa: BLE001 - a bad callback must not crash scoring
                LOG.warning("LLM hypothesis callback failed: %s", exc)
                llm_payload = None
            if not isinstance(llm_payload, Mapping):
                if llm_payload is not None:
                    LOG.warning("LLM hypothesis callback returned %s; ignored", type(llm_payload).__name__)
                result = rule
            else:
                merged_values: dict[str, int] = {}
                for dim in DIMENSIONS:
                    llm_value = _clamp_score(llm_payload.get(dim))
                    if llm_value is None:
                        if dim in llm_payload:
                            LOG.warning("LLM score for %s invalid (%r); using rule score", dim, llm_payload.get(dim))
                        merged_values[dim] = getattr(rule, dim)
                    else:
                        merged_values[dim] = int(round((getattr(rule, dim) + llm_value) / 2))
                reasoning = str(llm_payload.get("reasoning", ""))[:500]
                result = HypothesisScore(
                    feasibility=merged_values[DIM_FEASIBILITY],
                    novelty=merged_values[DIM_NOVELTY],
                    impact=merged_values[DIM_IMPACT],
                    reasoning=("Rule+LLM 融合（各 50%，LLM 分数已钳制 1–10）。" + reasoning).strip(),
                )
        self._history.append({"hypothesis": str(hypothesis.get("title", "")), **result.to_dict()})
        if len(self._history) > self._history_limit:
            del self._history[: len(self._history) - self._history_limit]
        return result

    def evaluate_batch(self, hypotheses: list[dict[str, Any]]) -> list[tuple[dict[str, Any], HypothesisScore]]:
        scored = [(hypothesis, self.evaluate(hypothesis)) for hypothesis in hypotheses]
        scored.sort(key=lambda item: item[1].total, reverse=True)
        return scored

    def select_best(self, hypotheses: list[dict[str, Any]], min_score: int = MIN_THRESHOLD) -> dict[str, Any] | None:
        for hypothesis, score in self.evaluate_batch(hypotheses):
            if score.total >= min_score:
                best = dict(hypothesis)
                best["_score"] = score.to_dict()
                return best
        return None

    @property
    def history(self) -> list[dict[str, Any]]:
        return list(self._history)


def evaluate_hypothesis(hypothesis: Mapping[str, Any], *, llm_callback: LLMCallback | None = None) -> HypothesisScore:
    """Stateless rule (+ optional LLM) evaluation."""

    return HypothesisEvaluator(llm_callback=llm_callback).evaluate(hypothesis)


__all__ = [
    "DIM_FEASIBILITY",
    "DIM_IMPACT",
    "DIM_NOVELTY",
    "DIMENSIONS",
    "HypothesisEvaluator",
    "HypothesisScore",
    "LLMCallback",
    "MAX_DIMENSION",
    "MIN_DIMENSION",
    "MIN_THRESHOLD",
    "RECOMMEND_THRESHOLD",
    "evaluate_hypothesis",
]
