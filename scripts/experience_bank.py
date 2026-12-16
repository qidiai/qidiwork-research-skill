# Adapted from openJiuwen/jiuwenswarm PR !7492 (feature/sci-paper-agent, commit 47c74a8).
# Original: Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
# Licensed under the Apache License 2.0; see LICENSE and THIRD_PARTY_NOTICES.md.
"""Tiered experience bank for analysis-playbook hints.

Adapted from the ``TieredEvolutionStore`` in openJiuwen/jiuwenswarm PR !7492
(``fengzii``, branch feature/sci-paper-agent, commit 47c74a8).  Fixes applied
here: queries age records before reading (TTL is effective without a separate
decay call), matching uses case-insensitive token overlap instead of a single
substring, and entries are treated only as planning hints, never as evidence.

Tiers: short (session, TTL 1h) -> mid (task, TTL 7d) -> long (durable).
A mid record is promoted after enough hits.  Only long records are persisted
to the optional SQLite mirror.
"""

from __future__ import annotations

import json
import logging
import re
import sqlite3
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping

LOG = logging.getLogger("qidi.experience")

TIER_SHORT = "short"
TIER_MID = "mid"
TIER_LONG = "long"
TIERS = (TIER_SHORT, TIER_MID, TIER_LONG)
TIER_WEIGHT = {TIER_SHORT: 1, TIER_MID: 2, TIER_LONG: 3}
SHORT_TTL_SEC = 3600
MID_TTL_SEC = 7 * 86400
PROMOTION_HIT_THRESHOLD = 3
DEFAULT_TASK_TYPE = "data-analysis"
TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9_\-]+")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS tiered_experience (
    record_id TEXT PRIMARY KEY,
    payload TEXT NOT NULL,
    task_type TEXT NOT NULL,
    hit_count INTEGER NOT NULL DEFAULT 0,
    deposited_at REAL NOT NULL,
    last_hit_at REAL NOT NULL
)
"""


@dataclass
class ExperienceRecord:
    record_id: str
    payload: dict[str, Any]
    tier: str = TIER_SHORT
    task_type: str = DEFAULT_TASK_TYPE
    hit_count: int = 0
    deposited_at: float = field(default_factory=time.time)
    last_hit_at: float = field(default_factory=time.time)

    def searchable_text(self) -> str:
        payload = self.payload
        pieces = [
            str(payload.get("text", "")),
            str(payload.get("query_pattern", "")),
            str(payload.get("title", "")),
            str(payload.get("summary", "")),
            " ".join(str(tag) for tag in payload.get("tags", []) or []),
        ]
        return " ".join(piece for piece in pieces if piece).lower()

    def age_sec(self, now: float) -> float:
        return max(0.0, now - self.deposited_at)


class TieredExperienceBank:
    """Three-tier experience store with TTL aging and hit-based promotion."""

    def __init__(
        self,
        *,
        sqlite_path: str | Path | None = None,
        short_ttl_sec: float = SHORT_TTL_SEC,
        mid_ttl_sec: float = MID_TTL_SEC,
        promotion_hit_threshold: int = PROMOTION_HIT_THRESHOLD,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._clock = clock
        self._short_ttl_sec = float(short_ttl_sec)
        self._mid_ttl_sec = float(mid_ttl_sec)
        self._promotion_hit_threshold = int(promotion_hit_threshold)
        self._tiers: dict[str, dict[str, ExperienceRecord]] = {tier: {} for tier in TIERS}
        self._lock = threading.RLock()
        self._sqlite_path = Path(sqlite_path) if sqlite_path is not None else None
        self._conn: sqlite3.Connection | None = None
        if self._sqlite_path is not None:
            self._sqlite_path.parent.mkdir(parents=True, exist_ok=True)
            self._conn = sqlite3.connect(self._sqlite_path, check_same_thread=False)
            self._conn.execute(_SCHEMA)
            self._conn.commit()
            self._load_long()

    # -- core API -----------------------------------------------------------
    def upsert(
        self,
        record_id: str,
        payload: Mapping[str, Any],
        *,
        tier: str = TIER_SHORT,
        task_type: str = DEFAULT_TASK_TYPE,
    ) -> ExperienceRecord:
        if tier not in TIERS:
            raise ValueError(f"unknown tier {tier!r}; expected one of {TIERS}")
        if not record_id or not isinstance(record_id, str):
            raise ValueError("record_id must be a non-empty string")
        if not isinstance(payload, Mapping):
            raise TypeError("payload must be a mapping")
        now = float(self._clock())
        with self._lock:
            existing = self.get(record_id)
            hit_count = existing.hit_count if existing is not None else 0
            deposited_at = existing.deposited_at if existing is not None else now
            record = ExperienceRecord(
                record_id=record_id,
                payload=dict(payload),
                tier=tier,
                task_type=task_type,
                hit_count=hit_count,
                deposited_at=deposited_at,
                last_hit_at=now,
            )
            for bucket in self._tiers.values():
                bucket.pop(record_id, None)
            self._tiers[tier][record_id] = record
            if tier == TIER_LONG:
                self._persist_long(record)
            return record

    def get(self, record_id: str) -> ExperienceRecord | None:
        with self._lock:
            for bucket in self._tiers.values():
                if record_id in bucket:
                    return bucket[record_id]
        return None

    def decay(self, *, now: float | None = None) -> dict[str, list[str]]:
        """Age short->mid and drop/promote expired mid records."""

        at = float(self._clock()) if now is None else float(now)
        with self._lock:
            degraded: list[str] = []
            dropped: list[str] = []
            promoted: list[str] = []
            for record_id, record in list(self._tiers[TIER_SHORT].items()):
                if record.age_sec(at) >= self._short_ttl_sec:
                    del self._tiers[TIER_SHORT][record_id]
                    record.tier = TIER_MID
                    self._tiers[TIER_MID][record_id] = record
                    degraded.append(record_id)
            for record_id, record in list(self._tiers[TIER_MID].items()):
                if record.age_sec(at) < self._mid_ttl_sec:
                    continue
                del self._tiers[TIER_MID][record_id]
                if record.hit_count >= self._promotion_hit_threshold:
                    record.tier = TIER_LONG
                    self._tiers[TIER_LONG][record_id] = record
                    self._persist_long(record)
                    promoted.append(record_id)
                else:
                    dropped.append(record_id)
            result = {"degraded": degraded, "dropped": dropped, "promoted": promoted}
            if any(result.values()):
                LOG.info("experience decay at=%.3f result=%s", at, result)
            return result

    def promote(self) -> list[str]:
        """Promote hot mid records to long immediately."""

        promoted: list[str] = []
        with self._lock:
            for record_id, record in list(self._tiers[TIER_MID].items()):
                if record.hit_count >= self._promotion_hit_threshold:
                    del self._tiers[TIER_MID][record_id]
                    record.tier = TIER_LONG
                    self._tiers[TIER_LONG][record_id] = record
                    self._persist_long(record)
                    promoted.append(record_id)
        if promoted:
            LOG.info("experience promoted records=%s", promoted)
        return promoted

    def query(
        self,
        query_text: str,
        *,
        top_k: int = 5,
        task_type: str | None = None,
        now: float | None = None,
    ) -> list[dict[str, Any]]:
        """Return records matching query tokens; increments hit counts.

        TTL aging runs first so expired short/mid records are not returned.
        Matching is deliberately simple and deterministic: exact query
        substring scores 3, each shared token scores 1.  Ties prefer longer-term
        tiers and then higher hit counts.  This is a planning aid, not a
        retrieval-quality claim.
        """

        if top_k <= 0:
            return []
        at = float(self._clock()) if now is None else float(now)
        self.decay(now=at)
        query = (query_text or "").strip().lower()
        if not query:
            return []
        query_tokens = set(TOKEN_RE.findall(query))
        with self._lock:
            scored: list[tuple[float, int, dict[str, Any], ExperienceRecord]] = []
            for tier in TIERS:
                for record in self._tiers[tier].values():
                    if task_type is not None and record.task_type != task_type:
                        continue
                    haystack = record.searchable_text()
                    if not haystack:
                        continue
                    score = 0.0
                    if query in haystack:
                        score += 3.0
                    tokens = set(TOKEN_RE.findall(haystack))
                    score += len(query_tokens & tokens)
                    if score <= 0:
                        continue
                    scored.append((score, TIER_WEIGHT[tier], record, record))
            scored.sort(key=lambda item: (item[0], item[1], item[2].hit_count, item[2].record_id), reverse=True)
            results: list[dict[str, Any]] = []
            for score, _weight, record, _ref in scored[:top_k]:
                record.hit_count += 1
                record.last_hit_at = at
                if record.tier == TIER_LONG:
                    self._persist_long(record)
                elif record.tier == TIER_MID and record.hit_count >= self._promotion_hit_threshold:
                    del self._tiers[TIER_MID][record.record_id]
                    record.tier = TIER_LONG
                    self._tiers[TIER_LONG][record.record_id] = record
                    self._persist_long(record)
                results.append(self._snapshot(record, score=score))
            return results

    def stats(self) -> dict[str, Any]:
        with self._lock:
            return {
                "short": len(self._tiers[TIER_SHORT]),
                "mid": len(self._tiers[TIER_MID]),
                "long": len(self._tiers[TIER_LONG]),
                "total": sum(len(bucket) for bucket in self._tiers.values()),
                "promotion_hit_threshold": self._promotion_hit_threshold,
                "short_ttl_sec": self._short_ttl_sec,
                "mid_ttl_sec": self._mid_ttl_sec,
                "persistent": self._conn is not None,
            }

    def close(self) -> None:
        with self._lock:
            if self._conn is not None:
                try:
                    self._conn.commit()
                finally:
                    self._conn.close()
                    self._conn = None

    def __enter__(self) -> "TieredExperienceBank":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    # -- internals ----------------------------------------------------------
    def _snapshot(self, record: ExperienceRecord, *, score: float | None = None) -> dict[str, Any]:
        snap: dict[str, Any] = {
            "record_id": record.record_id,
            "tier": record.tier,
            "task_type": record.task_type,
            "hit_count": record.hit_count,
            "payload": dict(record.payload),
        }
        if score is not None:
            snap["match_score"] = score
        return snap

    def _persist_long(self, record: ExperienceRecord) -> None:
        if self._conn is None:
            return
        self._conn.execute(
            "INSERT OR REPLACE INTO tiered_experience(record_id, payload, task_type, hit_count, deposited_at, last_hit_at) VALUES(?,?,?,?,?,?)",
            (record.record_id, json.dumps(record.payload, ensure_ascii=False), record.task_type, record.hit_count, record.deposited_at, record.last_hit_at),
        )
        self._conn.commit()

    def _load_long(self) -> None:
        if self._conn is None:
            return
        rows = self._conn.execute(
            "SELECT record_id, payload, task_type, hit_count, deposited_at, last_hit_at FROM tiered_experience"
        ).fetchall()
        for record_id, payload_text, task_type, hit_count, deposited_at, last_hit_at in rows:
            try:
                payload = json.loads(payload_text)
            except (TypeError, ValueError):
                LOG.warning("skipping corrupt persisted experience record_id=%s", record_id)
                continue
            if not isinstance(payload, dict):
                LOG.warning("skipping non-object persisted experience record_id=%s", record_id)
                continue
            self._tiers[TIER_LONG][record_id] = ExperienceRecord(
                record_id=record_id,
                payload=payload,
                tier=TIER_LONG,
                task_type=task_type,
                hit_count=int(hit_count),
                deposited_at=float(deposited_at),
                last_hit_at=float(last_hit_at),
            )


# -- seed loading and profile hints ----------------------------------------


def default_seed_path() -> Path:
    return Path(__file__).with_name("seed_experience.json")


def load_seed(bank: TieredExperienceBank, path: str | Path | None = None, *, tier: str = TIER_LONG) -> int:
    """Load ``seed_experience.json`` entries into ``bank``; returns count."""

    seed_path = Path(path) if path is not None else default_seed_path()
    if not seed_path.exists():
        LOG.warning("experience seed file not found: %s", seed_path)
        return 0
    payload = json.loads(seed_path.read_text(encoding="utf-8"))
    entries = payload.get("entries", payload) if isinstance(payload, dict) else payload
    count = 0
    for entry in entries or []:
        if not isinstance(entry, dict) or not entry.get("record_id"):
            continue
        bank.upsert(str(entry["record_id"]), entry.get("payload", {}), tier=str(entry.get("tier", tier)), task_type=str(entry.get("task_type", DEFAULT_TASK_TYPE)))
        count += 1
    LOG.info("loaded experience seed path=%s entries=%d", seed_path, count)
    return count


def profile_query_terms(profile: Mapping[str, Any]) -> list[str]:
    """Derive deterministic query terms from a profile's data traits."""

    terms: list[str] = []
    columns = profile.get("columns", [])
    flags = {flag for column in columns for flag in column.get("flags", [])}
    if "has_missing" in flags:
        terms.append("missing")
    if any(column.get("outlier_count_iqr", 0) > 0 for column in columns):
        terms.append("outlier")
    if profile.get("duplicates", {}).get("duplicate_rows", 0) > 0:
        terms.append("duplicate")
    if "constant" in flags:
        terms.append("constant")
    if profile.get("candidate_groups"):
        terms.append("group")
    if "looks_numeric_as_text" in flags:
        terms.append("conversion")
    if any(column.get("kind") == "categorical" and column.get("unique", 0) == 2 for column in columns):
        terms.append("binary")
    if any((profile.get("dataset", {}).get("n_rows") or 0) < 30 for _ in [0]):
        terms.append("small sample")
    if any(column.get("kind") == "numeric" for column in columns):
        terms.append("correlation")
    if not terms:
        terms.append("analysis")
    return terms


def suggest_for_profile(profile: Mapping[str, Any], *, seed_path: str | Path | None = None, top_k: int = 3) -> list[dict[str, Any]]:
    """Return experience-bank hints for the traits found in a profile."""

    bank = TieredExperienceBank()
    load_seed(bank, seed_path)
    seen: dict[str, dict[str, Any]] = {}
    for term in profile_query_terms(profile):
        for item in bank.query(term, top_k=top_k):
            record_id = item["record_id"]
            if record_id in seen:
                continue
            payload = item.get("payload", {})
            seen[record_id] = {
                "record_id": record_id,
                "tier": item.get("tier"),
                "text": payload.get("text", ""),
                "tags": payload.get("tags", []),
                "query_term": term,
                "disclaimer": "Planning hint only; verify against the current data and task.md before acting.",
            }
    hints = list(seen.values())
    LOG.info("experience hints count=%d terms=%s", len(hints), profile_query_terms(profile))
    return hints


__all__ = [
    "DEFAULT_TASK_TYPE",
    "ExperienceRecord",
    "MID_TTL_SEC",
    "PROMOTION_HIT_THRESHOLD",
    "SHORT_TTL_SEC",
    "TIERS",
    "TIER_LONG",
    "TIER_MID",
    "TIER_SHORT",
    "TieredExperienceBank",
    "default_seed_path",
    "load_seed",
    "profile_query_terms",
    "suggest_for_profile",
]
