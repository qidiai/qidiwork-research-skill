from __future__ import annotations

from pathlib import Path

import pytest

from experience_bank import (
    MID_TTL_SEC,
    SHORT_TTL_SEC,
    TIER_LONG,
    TIER_MID,
    TIER_SHORT,
    TieredExperienceBank,
    load_seed,
    suggest_for_profile,
)
from hypothesis_evaluator import HypothesisEvaluator, HypothesisScore, evaluate_hypothesis
from trajectory_compressor import TrajectoryCompressor, points_from_otlp


# -- experience bank -------------------------------------------------------


def test_experience_query_auto_ages_expired_short_records():
    now = [1000.0]
    bank = TieredExperienceBank(short_ttl_sec=10, mid_ttl_sec=20, promotion_hit_threshold=2, clock=lambda: now[0])
    bank.upsert("r", {"text": "missing values need an explicit rule"}, tier=TIER_SHORT)
    now[0] += 11
    results = bank.query("missing")
    assert len(results) == 1
    assert results[0]["tier"] == TIER_MID
    assert bank.get("r").tier == TIER_MID


def test_experience_expired_mid_is_dropped_or_promoted():
    now = [1000.0]
    bank = TieredExperienceBank(short_ttl_sec=10, mid_ttl_sec=20, promotion_hit_threshold=2, clock=lambda: now[0])
    bank.upsert("cold", {"text": "missing values cold rule"}, tier=TIER_MID)
    bank.upsert("hot", {"text": "missing values hot rule"}, tier=TIER_MID)
    bank.query("missing")  # both hit once
    bank.query("hot")  # hot hits twice and is promoted
    assert bank.get("hot").tier == TIER_LONG
    now[0] += 21
    decay = bank.decay()
    assert "cold" in decay["dropped"]
    assert bank.get("cold") is None
    assert "missing" in bank.query("missing")[0]["payload"]["text"] or bank.get("hot") is not None


def test_experience_bank_persists_long_only(tmp_path: Path):
    db = tmp_path / "exp.sqlite3"
    with TieredExperienceBank(sqlite_path=db) as bank:
        bank.upsert("long", {"text": "durable missing rule"}, tier=TIER_LONG)
        bank.upsert("short", {"text": "temporary missing rule"}, tier=TIER_SHORT)
    with TieredExperienceBank(sqlite_path=db) as reopened:
        assert reopened.get("long") is not None
        assert reopened.get("long").payload["text"] == "durable missing rule"
        assert reopened.get("short") is None
        assert reopened.stats()["long"] == 1


def test_experience_bank_validation_and_seed_hints():
    bank = TieredExperienceBank()
    with pytest.raises(ValueError):
        bank.upsert("x", {"text": "x"}, tier="forever")
    with pytest.raises(ValueError):
        bank.upsert("", {"text": "x"})
    count = load_seed(bank)
    assert count >= 10
    profile = {
        "columns": [
            {"name": "value", "kind": "numeric", "flags": ["has_missing"], "outlier_count_iqr": 2},
            {"name": "group", "kind": "categorical", "unique": 2, "flags": []},
        ],
        "duplicates": {"duplicate_rows": 1},
        "candidate_groups": ["group"],
        "dataset": {"n_rows": 20},
    }
    hints = suggest_for_profile(profile)
    ids = {h["record_id"] for h in hints}
    assert "exp_missing_explicit" in ids
    assert "exp_outlier_is_not_error" in ids
    assert all(h["disclaimer"] for h in hints)


# -- hypothesis evaluator --------------------------------------------------


def test_hypothesis_llm_scores_are_clamped_and_cannot_explode_total():
    def bad_callback(_hypothesis):
        return {"feasibility": 999, "novelty": 999, "impact": 999, "reasoning": "out of range"}

    score = evaluate_hypothesis({"title": "ordinary", "approach": "implement experiment"}, llm_callback=bad_callback)
    assert 1 <= score.feasibility <= 10
    assert 1 <= score.novelty <= 10
    assert 1 <= score.impact <= 10
    assert score.total <= 30
    assert score.recommendation == "strong_recommend"


def test_hypothesis_new_keyword_does_not_match_renew():
    score = evaluate_hypothesis({"title": "renew ordinary thing"})
    assert score.novelty == 5


def test_hypothesis_dimensions_are_scored_from_their_own_fields():
    hypothesis = {
        "title": "ordinary hypothesis",
        "problem": "ordinary problem",
        "approach": "implement validate benchmark experiment",
        "impact": "important clinical real-world application",
    }
    score = evaluate_hypothesis(hypothesis)
    assert score.feasibility > 5
    assert score.impact > 5
    assert score.novelty == 5
    assert score.total == score.feasibility + score.novelty + score.impact


def test_hypothesis_callback_failure_and_invalid_values_fall_back_to_rules():
    def raises(_hypothesis):
        raise RuntimeError("llm offline")

    rule = evaluate_hypothesis({"title": "ordinary", "approach": "experiment"})
    fallback = evaluate_hypothesis({"title": "ordinary", "approach": "experiment"}, llm_callback=raises)
    assert fallback.total == rule.total
    invalid = evaluate_hypothesis({"title": "ordinary", "approach": "experiment"}, llm_callback=lambda _: {"feasibility": "bad", "novelty": None, "impact": []})
    assert invalid.total == rule.total
    non_mapping = evaluate_hypothesis({"title": "ordinary"}, llm_callback=lambda _: "nope")
    assert 3 <= non_mapping.total <= 30


def test_hypothesis_history_is_bounded_and_score_validates_range():
    evaluator = HypothesisEvaluator(history_limit=2)
    for i in range(3):
        evaluator.evaluate({"title": f"candidate {i}", "approach": "implement experiment"})
    assert len(evaluator.history) == 2
    with pytest.raises(ValueError):
        HypothesisScore(feasibility=0, novelty=5, impact=5)
    ranked = evaluator.evaluate_batch(
        [
            {"title": "ordinary", "approach": "something"},
            {"title": "new approach", "problem": "new unique gap", "approach": "experiment validate benchmark", "impact": "important clinical application"},
        ]
    )
    assert ranked[0][1].total >= ranked[-1][1].total


# -- trajectory compressor -------------------------------------------------


def _span(name: str, start: int, end: int, score: float | None = None, tokens: int = 0) -> dict:
    attributes = []
    if score is not None:
        attributes.append({"key": "gen_ai.evaluation.score.value", "value": {"doubleValue": score}})
    attributes.append({"key": "gen_ai.usage.input_tokens", "value": {"intValue": str(tokens // 2)}})
    attributes.append({"key": "gen_ai.usage.output_tokens", "value": {"intValue": str(tokens - tokens // 2)}})
    attributes.append({"key": "gen_ai.operation.name", "value": {"stringValue": "invoke_agent"}})
    return {"name": name, "startTimeUnixNano": str(start), "endTimeUnixNano": str(end), "attributes": attributes}


def test_otlp_points_are_sorted_and_missing_score_is_not_duration():
    payload = {
        "resourceSpans": [
            {
                "scopeSpans": [
                    {
                        "spans": [
                            _span("late", 2_000_000_000, 2_001_000_000, score=2.0),
                            _span("early", 1_000_000_000, 1_001_000_000, score=1.0),
                            _span("no-score", 3_000_000_000, 3_001_000_000),
                        ]
                    }
                ]
            }
        ]
    }
    points = points_from_otlp(payload)
    assert [p.metadata["name"] for p in points] == ["early", "late", "no-score"]
    assert [p.step for p in points] == [0, 1, 2]
    assert points[0].score == 1.0 and points[1].score == 2.0
    assert points[2].score is None
    assert points[2].metadata["duration_ms"] == pytest.approx(1.0)
    assert points[0].tokens == 0


def test_compressor_keeps_turning_points_and_compresses_small_trajectory():
    compressor = TrajectoryCompressor()
    points = [{"step": i, "score": s} for i, s in enumerate([1.0, 1.0, 1.0, 1.0, 9.0, 1.0])]
    result = compressor.compress(points)
    assert result.original_points == 6
    assert result.compressed_points < result.original_points
    assert result.key_turning_points == [4, 5]
    assert result.compression_ratio < 1.0
    assert sum(seg.point_count for seg in result.segments) <= 6


def test_compressor_four_points_and_empty_input():
    compressor = TrajectoryCompressor()
    result = compressor.compress([{"step": i, "score": 1.0} for i in range(4)])
    assert result.original_points == 4
    assert result.compressed_points < 4
    assert result.compression_ratio == 0.5
    empty = compressor.compress(None)
    assert empty.segments == []
    assert empty.original_points == 0
    assert empty.compressed_points == 0
    assert empty.compression_ratio == 0.0
    with pytest.raises(TypeError):
        compressor.compress(123)


def test_compressor_handles_missing_scores():
    compressor = TrajectoryCompressor()
    result = compressor.compress([{"step": 0, "score": None}, {"step": 1, "score": None}, {"step": 2, "score": None}, {"step": 3, "score": None}, {"step": 4, "score": None}])
    assert result.key_turning_points == []
    assert result.compressed_points < result.original_points
    assert result.segments[0].avg_score is None
