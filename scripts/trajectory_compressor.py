# Adapted from openJiuwen/jiuwenswarm PR !7492 (feature/sci-paper-agent, commit 47c74a8).
# Original: Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
# Licensed under the Apache License 2.0; see LICENSE and THIRD_PARTY_NOTICES.md.
"""Trajectory-aware compressor for multi-round analysis / tuning traces.

Adapted from ``trajectory_compressor.py`` in openJiuwen/jiuwenswarm PR !7492
(Fengzii, feature/sci-paper-agent).  Fixes from the 2026-12-16 audit:

* OTLP spans are sorted by ``startTimeUnixNano`` before assigning step indices
  (the original enumerated wire order, not chronological order).
* Evaluation score and span duration are no longer mixed as the same numeric
  quantity.  A span without ``gen_ai.evaluation.score.value`` gets
  ``score=None``; duration stays in ``metadata["duration_ms"]``.
* An empty trajectory produces no phantom segment.
* Small trajectories (e.g. 4 points) can still be compressed; the retention
  floor is ceil(n * max_ratio) and endpoints are always kept.

The module has no third-party dependencies.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

LOG = logging.getLogger("qidi.trajectory")

DEFAULT_TURNING_THRESHOLD = 0.5
DEFAULT_MIN_SEGMENT_LEN = 3
DEFAULT_MAX_COMPRESSION_RATIO = 0.3

OTLP_SCORE_KEY = "gen_ai.evaluation.score.value"
OTLP_INPUT_TOKENS_KEY = "gen_ai.usage.input_tokens"
OTLP_OUTPUT_TOKENS_KEY = "gen_ai.usage.output_tokens"
OTLP_OPERATION_NAME_KEY = "gen_ai.operation.name"
_NANOS_PER_MS = 1_000_000.0


@dataclass
class TrajectoryPoint:
    step: int
    score: float | None = None
    tokens: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class CompressedSegment:
    start_step: int
    end_step: int
    representative: TrajectoryPoint
    point_count: int
    avg_score: float | None
    score_variance: float


@dataclass
class CompressionResult:
    segments: list[CompressedSegment]
    original_points: int
    compressed_points: int
    compression_ratio: float
    key_turning_points: list[int]

    def to_dict(self) -> dict[str, Any]:
        return {
            "segments": [
                {
                    "start": s.start_step,
                    "end": s.end_step,
                    "representative_score": s.representative.score,
                    "point_count": s.point_count,
                    "avg_score": round(s.avg_score, 4) if s.avg_score is not None else None,
                    "score_variance": round(s.score_variance, 4),
                }
                for s in self.segments
            ],
            "original_points": self.original_points,
            "compressed_points": self.compressed_points,
            "compression_ratio": round(self.compression_ratio, 4),
            "key_turning_points": self.key_turning_points,
        }


class TrajectoryCompressor:
    """Keep turning points and endpoints of a trajectory."""

    def __init__(
        self,
        turning_threshold: float = DEFAULT_TURNING_THRESHOLD,
        min_segment_len: int = DEFAULT_MIN_SEGMENT_LEN,
        max_ratio: float = DEFAULT_MAX_COMPRESSION_RATIO,
    ) -> None:
        self._turning_threshold = float(turning_threshold)
        self._min_segment_len = max(0, int(min_segment_len))
        self._max_ratio = max(0.0, min(1.0, float(max_ratio)))

    def compress(self, trajectory: Any) -> CompressionResult:
        points = self._coerce_points(trajectory)
        n = len(points)
        if n == 0:
            return CompressionResult(segments=[], original_points=0, compressed_points=0, compression_ratio=0.0, key_turning_points=[])
        if n <= self._min_segment_len:
            return CompressionResult(
                segments=[self._make_segment(points)],
                original_points=n,
                compressed_points=n,
                compression_ratio=1.0,
                key_turning_points=[],
            )
        turning_points = self._detect_turning_points(points)
        key_indices = self._select_key_indices(n, turning_points)
        segments = self._build_segments(points, key_indices)
        return CompressionResult(
            segments=segments,
            original_points=n,
            compressed_points=len(key_indices),
            compression_ratio=len(key_indices) / n,
            key_turning_points=[points[i].step for i in turning_points],
        )

    # -- input adaptation ---------------------------------------------------
    def _coerce_points(self, source: Any) -> list[TrajectoryPoint]:
        if source is None:
            return []
        if isinstance(source, TrajectoryPoint):
            return [source]
        if isinstance(source, (list, tuple)):
            return self._coerce_point_sequence(source)
        payload = _trajectory_payload(source)
        if payload is not None:
            return points_from_otlp(payload)
        raise TypeError("trajectory must be a sequence of TrajectoryPoint/point mappings, an object with to_otlp(), or an OTLP mapping")

    @staticmethod
    def _coerce_point_sequence(source: Sequence[Any]) -> list[TrajectoryPoint]:
        points: list[TrajectoryPoint] = []
        for index, item in enumerate(source):
            if isinstance(item, TrajectoryPoint):
                points.append(item)
            elif isinstance(item, Mapping):
                raw_score = item.get("score")
                score = _coerce_float(raw_score) if raw_score is not None else None
                step = _coerce_int(item.get("step"))
                tokens = _coerce_int(item.get("tokens")) or 0
                metadata = item.get("metadata")
                points.append(TrajectoryPoint(step=index if step is None else step, score=score, tokens=max(0, tokens), metadata=dict(metadata) if isinstance(metadata, Mapping) else {}))
            else:
                raise TypeError(f"trajectory item {index} must be TrajectoryPoint or mapping, got {type(item).__name__}")
        return points

    # -- turning points -----------------------------------------------------
    def _detect_turning_points(self, points: list[TrajectoryPoint]) -> list[int]:
        scores = [p.score for p in points]
        finite = [s for s in scores if s is not None and math.isfinite(s)]
        if len(finite) < 2:
            return []
        turning: set[int] = set()
        for index in range(1, len(points)):
            before = scores[index - 1]
            current = scores[index]
            if before is not None and current is not None and math.isfinite(before) and math.isfinite(current):
                if abs(current - before) >= self._turning_threshold:
                    turning.add(index)
        return sorted(turning)

    def _select_key_indices(self, total: int, turning_points: list[int]) -> list[int]:
        # Never drop below the retention floor; always keep the two endpoints.
        min_points = max(2, int(math.ceil(total * self._max_ratio)))
        key = {0, total - 1}
        key.update(i for i in turning_points if 0 <= i < total)
        if len(key) < min_points:
            # Evenly spread extra indices while avoiding duplicates/endpoints.
            for slot in range(1, min_points - 1):
                key.add(round(slot * (total - 1) / (min_points - 1)))
        return sorted(key)

    def _build_segments(self, points: list[TrajectoryPoint], key_indices: list[int]) -> list[CompressedSegment]:
        segments: list[CompressedSegment] = []
        start = 0
        for end in key_indices:
            if end < start:
                continue
            snippet = points[start: end + 1]
            if snippet:
                segments.append(self._make_segment(snippet))
            start = end + 1
        return segments

    @staticmethod
    def _make_segment(trajectory: list[TrajectoryPoint]) -> CompressedSegment:
        scores = [p.score for p in trajectory if p.score is not None and math.isfinite(p.score)]
        avg = float(sum(scores) / len(scores)) if scores else None
        var = float(sum((s - avg) ** 2 for s in scores) / len(scores)) if len(scores) > 1 and avg is not None else 0.0
        return CompressedSegment(
            start_step=trajectory[0].step,
            end_step=trajectory[-1].step,
            representative=trajectory[-1],
            point_count=len(trajectory),
            avg_score=avg,
            score_variance=var,
        )


# -- OTLP parsing -----------------------------------------------------------


def _trajectory_payload(source: Any) -> Mapping[str, Any] | None:
    to_otlp = getattr(source, "to_otlp", None)
    if callable(to_otlp):
        payload = to_otlp()
        return payload if isinstance(payload, Mapping) else None
    if isinstance(source, Mapping):
        return source
    return None


def points_from_otlp(payload: Mapping[str, Any]) -> list[TrajectoryPoint]:
    """Flatten OTLP spans into chronological trajectory points.

    Spans are sorted by ``startTimeUnixNano`` (stable; missing timestamps keep
    input order).  ``score`` comes only from ``gen_ai.evaluation.score.value``;
    if absent it is None and duration is kept separately in metadata.
    """

    spans: list[tuple[float, int, Mapping[str, Any]]] = []
    if not isinstance(payload, Mapping):
        return []
    counter = 0
    for resource_span in _as_mapping_list(payload.get("resourceSpans")):
        for scope_span in _as_mapping_list(resource_span.get("scopeSpans")):
            for span in _as_mapping_list(scope_span.get("spans")):
                start = _coerce_float(span.get("startTimeUnixNano"))
                spans.append((start if start is not None else float("inf"), counter, span))
                counter += 1
    spans.sort(key=lambda item: (item[0], item[1]))
    points: list[TrajectoryPoint] = []
    for index, (_start, _order, span) in enumerate(spans):
        attributes = _decode_attributes(span.get("attributes"))
        score = _coerce_float(attributes.get(OTLP_SCORE_KEY))
        if score is not None and not math.isfinite(score):
            score = None
        tokens = (_coerce_int(attributes.get(OTLP_INPUT_TOKENS_KEY)) or 0) + (_coerce_int(attributes.get(OTLP_OUTPUT_TOKENS_KEY)) or 0)
        metadata: dict[str, Any] = {"duration_ms": _span_duration_ms(span)}
        if "name" in span and isinstance(span.get("name"), str):
            metadata["name"] = span["name"]
        if isinstance(attributes.get(OTLP_OPERATION_NAME_KEY), str):
            metadata["operation"] = attributes[OTLP_OPERATION_NAME_KEY]
        points.append(TrajectoryPoint(step=index, score=score, tokens=tokens, metadata=metadata))
    return points


def _decode_attributes(raw: Any) -> dict[str, Any]:
    decoded: dict[str, Any] = {}
    if isinstance(raw, Mapping):
        for key, value in raw.items():
            decoded[str(key)] = _decode_attribute_value(value)
    elif isinstance(raw, list):
        for item in raw:
            if isinstance(item, Mapping) and "key" in item:
                decoded[str(item["key"])] = _decode_attribute_value(item.get("value"))
    return decoded


def _decode_attribute_value(encoded: Any) -> Any:
    if not isinstance(encoded, Mapping):
        return encoded
    for key in ("stringValue", "intValue", "doubleValue", "boolValue"):
        if key in encoded:
            return encoded[key]
    if "arrayValue" in encoded:
        array = encoded["arrayValue"]
        values = array.get("values") if isinstance(array, Mapping) else array
        if isinstance(values, list):
            return [_decode_attribute_value(value) for value in values]
    return None


def _span_duration_ms(span: Mapping[str, Any]) -> float:
    start = _coerce_float(span.get("startTimeUnixNano"))
    end = _coerce_float(span.get("endTimeUnixNano"))
    if start is None or end is None or end < start:
        return 0.0
    return (end - start) / _NANOS_PER_MS


def _as_mapping_list(value: Any) -> list[Mapping[str, Any]]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, Mapping)]


def _coerce_float(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _coerce_int(value: Any) -> int | None:
    number = _coerce_float(value)
    return int(number) if number is not None else None


__all__ = [
    "DEFAULT_MAX_COMPRESSION_RATIO",
    "DEFAULT_MIN_SEGMENT_LEN",
    "DEFAULT_TURNING_THRESHOLD",
    "CompressedSegment",
    "CompressionResult",
    "TrajectoryCompressor",
    "TrajectoryPoint",
    "points_from_otlp",
]
