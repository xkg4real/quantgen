"""Origin clustering: articles that repeat one original text get one ``origin_cluster_id``
(PREREG_V0 4: "같은 origin_cluster_id는 1건으로 셈"; the 2025-04 cascade was one origin re-posted many times).

Online and point-in-time: articles are processed in the order we received them, and an article joins
the cluster of the EARLIEST earlier article it is similar enough to, looking back a fixed window. An
article's cluster never depends on anything received after it, so adding later articles cannot change
an earlier assignment.

The threshold 0.80 is the registered "similar" value of the novelty features (PREREG_V0 4.1). Using the
same value for near-duplicates and the 7-day look-back are choices of this first version
(docs/didm/ENTITIES_V0.md); they are not registered values.

Candidate search (DIDM-7/a). ``candidates="all"`` (the default, and the behaviour the first version
shipped with) compares every article with every earlier article in the look-back window.
``candidates="lsh"`` first narrows the earlier articles with MinHash banding (32 bands of 4 hashes) and
then applies the SAME exact Jaccard test to the candidates in the same order, so it can only differ
from the default by missing a pair, never by adding one. At similarity 0.80 a pair is missed with
probability (1 - 0.8**4)**32, about 5e-8; above 0.80 less. Because it is not identical by construction,
it is an option and not the default.

No model, no network, no clock.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Sequence

import numpy as np

from core.didm.entities import similarity as sim

NEAR_DUPLICATE = 0.80
LOOKBACK = timedelta(days=7)
LSH_BANDS, LSH_ROWS = 32, 4            # 128 hashes; candidate probability 1 - (1 - s**4)**32


class ClusterError(ValueError):
    pass


@dataclass(frozen=True)
class Item:
    article_id: str
    received_at: datetime
    text: str                       # headline, or headline plus lead; in memory only


@dataclass(frozen=True)
class Assignment:
    article_id: str
    origin_cluster_id: str
    rank_in_cluster: int            # 1 = the first article of the cluster (the origin as far as we saw)
    origin_article_id: str
    similarity_to_origin: float


def cluster_id(origin_article_id: str) -> str:
    """Stable identifier that satisfies the record schema's identifier rule."""
    return "cl-" + hashlib.sha256(origin_article_id.encode("utf-8")).hexdigest()[:20]


_SALTS: tuple[np.ndarray, np.ndarray] | None = None


def signatures(shingle_sets: Sequence[frozenset[str]]) -> list[np.ndarray | None]:
    """The same MinHash signature as similarity.minhash (128 values), computed with numpy; None for an
    empty set. Equality with the plain-Python version is tested."""
    global _SALTS
    if _SALTS is None:
        a = np.array([sim._hash64(b"a", k + 1) | 1 for k in range(sim.SIGNATURE_SIZE)], dtype=np.uint64)
        b = np.array([sim._hash64(b"b", k + 1) for k in range(sim.SIGNATURE_SIZE)], dtype=np.uint64)
        _SALTS = (a, b)
    a, b = _SALTS
    out: list[np.ndarray | None] = []
    for items in shingle_sets:
        if not items:
            out.append(None)
            continue
        base = np.array([sim._hash64(item.encode("utf-8"), 0) for item in items], dtype=np.uint64)
        with np.errstate(over="ignore"):
            out.append((a[:, None] * base[None, :] + b[:, None]).min(axis=1))      # wraps modulo 2**64
    return out


def assign(items: Sequence[Item], *, threshold: float = NEAR_DUPLICATE, lookback: timedelta = LOOKBACK,
           exact: bool = True, candidates: str = "all") -> list[Assignment]:
    """One assignment per item, in the order received (ties by article_id).

    ``exact`` compares shingle sets (Jaccard). ``exact=False`` compares MinHash signatures, which is
    approximate. ``candidates`` chooses which earlier articles are compared: "all" (default) or "lsh"
    (MinHash banding, then the exact test on the candidates only; see the module text).
    """
    if not 0.0 < threshold <= 1.0 or lookback <= timedelta(0):
        raise ClusterError("threshold must be in (0, 1] and lookback positive")
    if candidates not in ("all", "lsh"):
        raise ClusterError("candidates is all or lsh")
    if candidates == "lsh":
        if not exact:
            raise ClusterError("candidates='lsh' is used with the exact comparison")
        return _assign_lsh(items, threshold, lookback)
    ids = [it.article_id for it in items]
    if len(set(ids)) != len(ids):
        raise ClusterError("duplicate article_id")
    for it in items:
        if not isinstance(it.received_at, datetime) or it.received_at.tzinfo is None:
            raise ClusterError("received_at must be a timezone-aware datetime")
    order = sorted(items, key=lambda it: (it.received_at.astimezone(timezone.utc), it.article_id))
    prepared = []
    for it in order:
        sh = sim.shingles(it.text)
        prepared.append((it, sh, sim.minhash(sh) if (sh and not exact) else None))
    origin_of: dict[str, str] = {}
    size: dict[str, int] = {}
    out: list[Assignment] = []
    for i, (item, sh, sig) in enumerate(prepared):
        when = item.received_at
        best: tuple[str, float] | None = None
        for other, osh, osig in prepared[:i]:                      # earlier items only, earliest first
            if when - other.received_at > lookback or not sh or not osh:
                continue
            score = sim.jaccard(sh, osh) if exact else sim.signature_similarity(sig, osig)
            if score >= threshold:
                best = (origin_of[other.article_id], score)
                break                                              # the earliest similar article decides
        if best is None:
            origin_of[item.article_id] = item.article_id
            size[item.article_id] = 1
            out.append(Assignment(item.article_id, cluster_id(item.article_id), 1, item.article_id, 1.0))
        else:
            origin, score = best
            origin_of[item.article_id] = origin
            size[origin] += 1
            out.append(Assignment(item.article_id, cluster_id(origin), size[origin], origin, score))
    return out


def _assign_lsh(items: Sequence[Item], threshold: float, lookback: timedelta) -> list[Assignment]:
    ids = [it.article_id for it in items]
    if len(set(ids)) != len(ids):
        raise ClusterError("duplicate article_id")
    for it in items:
        if not isinstance(it.received_at, datetime) or it.received_at.tzinfo is None:
            raise ClusterError("received_at must be a timezone-aware datetime")
    order = sorted(items, key=lambda it: (it.received_at.astimezone(timezone.utc), it.article_id))
    shingle_sets = [sim.shingles(it.text) for it in order]
    sigs = signatures(shingle_sets)
    buckets: dict[tuple[int, bytes], list[int]] = {}
    origin_of: dict[str, str] = {}
    size: dict[str, int] = {}
    out: list[Assignment] = []
    for i, item in enumerate(order):
        best: tuple[str, float] | None = None
        keys = []
        if sigs[i] is not None:
            keys = [(band, sigs[i][band * LSH_ROWS:(band + 1) * LSH_ROWS].tobytes()) for band in range(LSH_BANDS)]
            found: set[int] = set()
            for key in keys:
                bucket = buckets.get(key)
                if not bucket:
                    continue
                # positions in a bucket are in order of receipt: drop the ones outside the look-back for good
                stale = 0
                while stale < len(bucket) and item.received_at - order[bucket[stale]].received_at > lookback:
                    stale += 1
                if stale:
                    del bucket[:stale]
                found.update(bucket)
            for j in sorted(found):                                   # earliest first, as in the full comparison
                other = order[j]
                score = sim.jaccard(shingle_sets[i], shingle_sets[j])
                if score >= threshold:
                    best = (origin_of[other.article_id], score)
                    break
        if best is None:
            origin_of[item.article_id] = item.article_id
            size[item.article_id] = 1
            out.append(Assignment(item.article_id, cluster_id(item.article_id), 1, item.article_id, 1.0))
        else:
            origin, score = best
            origin_of[item.article_id] = origin
            size[origin] += 1
            out.append(Assignment(item.article_id, cluster_id(origin), size[origin], origin, score))
        for key in keys:
            buckets.setdefault(key, []).append(i)
    return out
