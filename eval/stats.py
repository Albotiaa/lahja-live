"""Statistics for the evaluation (docs/EVAL_PROTOCOL.md, "Statistics" and
"Decision rules"), following the statistics critic's recommendations.

* Pooled CER/WER with percentile bootstrap CIs over utterances and, where a
  grouping exists, over clusters (FLEURS: same sentence; Casablanca: same
  source video, the seg_id prefix). Both are reported; when no grouping
  exists the interval understates uncertainty and the table says so.
* Paired comparisons of two systems on the same units: bootstrap of the
  pooled-CER difference (Bisani & Ney 2004 style) and a sign-flip
  randomisation test on per-cluster edit differences.
* Streaming: block bootstrap within sessions (blocks of consecutive
  utterances of about 30 s), because two sessions cannot support a session
  bootstrap.
* Rates of rare events (phantom captions): exact Poisson intervals.
* Verdicts against a target: met / not met / inconclusive from one-sided 95%
  bounds, fixed before the test runs.
"""
from __future__ import annotations

import random
import re
from collections import defaultdict
from typing import Callable, Iterable

import numpy as np

from lahja.delivery.normalise import for_scoring

B_DEFAULT = 10_000
SEED = 4312


# ------------------------------------------------------------ clusters

def cluster_key(set_id: str) -> Callable[[dict], str] | None:
    """Grouping of utterances that are not independent, where the data has one."""
    if set_id.startswith("msa_fleurs"):
        return lambda r: "s:" + for_scoring(r["ref"] if "ref" in r else r["text"])
    if "casablanca" in set_id:
        def key(r: dict) -> str:
            seg = (r.get("meta") or {}).get("seg_id")
            if not seg:
                raise KeyError(f"{r.get('id')}: no seg_id for Casablanca clustering")
            return "v:" + re.split(r"[_-]", str(seg))[0]
        return key
    return None


def groups(rows: list[dict], key: Callable[[dict], str] | None) -> list[list[dict]]:
    if key is None:
        return [[r] for r in rows]
    g: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        g[key(r)].append(r)
    return list(g.values())


# ------------------------------------------------------------ pooled rates

def _pool(gs: Iterable[list[dict]], e: str, n: str) -> float:
    edits = refs = 0
    for g in gs:
        for r in g:
            edits += r[e]
            refs += r[n]
    return edits / refs if refs else float("nan")


def bootstrap_rate(rows: list[dict], key=None, B: int = B_DEFAULT, e: str = "char_edits", n: str = "char_ref",
                   seed: int = SEED) -> dict:
    gs = groups(rows, key)
    rng = random.Random(seed)
    k = len(gs)
    stats = sorted(_pool((gs[rng.randrange(k)] for _ in range(k)), e, n) for _ in range(B))
    return {"estimate": _pool(gs, e, n), "ci95": [stats[int(0.025 * B)], stats[int(0.975 * B) - 1]],
            "n_units": k, "n_rows": len(rows)}


def paired_delta(rows_a: list[dict], rows_b: list[dict], key=None, B: int = B_DEFAULT,
                 e: str = "char_edits", n: str = "char_ref", seed: int = SEED) -> dict:
    """Pooled-rate difference b - a on the same units, with a paired bootstrap
    CI and a two-sided sign-flip randomisation p-value over clusters."""
    a = {r["id"]: r for r in rows_a}
    b = {r["id"]: r for r in rows_b}
    common = sorted(set(a) & set(b))
    for i in common:
        if a[i][n] != b[i][n]:
            raise ValueError(f"{i}: reference length differs between systems ({a[i][n]} vs {b[i][n]})")
    pairs = [{"id": i, "ref": a[i].get("ref"), "meta": a[i].get("meta"), "ea": a[i][e], "eb": b[i][e], "n": a[i][n]}
             for i in common]
    gs = groups(pairs, key)
    sums = [(sum(p["ea"] for p in g), sum(p["eb"] for p in g), sum(p["n"] for p in g)) for g in gs]
    tot_n = sum(s[2] for s in sums)
    delta = (sum(s[1] for s in sums) - sum(s[0] for s in sums)) / tot_n
    base = sum(s[0] for s in sums) / tot_n
    rng = random.Random(seed)
    k = len(sums)
    boots = []
    for _ in range(B):
        ea = eb = nn = 0
        for _ in range(k):
            s = sums[rng.randrange(k)]
            ea += s[0]
            eb += s[1]
            nn += s[2]
        boots.append((eb - ea) / nn)
    boots.sort()
    diffs = np.array([s[1] - s[0] for s in sums], dtype=float)
    obs = abs(diffs.sum())
    nrng = np.random.default_rng(seed)
    flips = nrng.choice([-1.0, 1.0], size=(B, k))
    p = float(((np.abs(flips @ diffs) >= obs - 1e-9).sum() + 1) / (B + 1))
    return {"delta": delta, "ci95": [boots[int(0.025 * B)], boots[int(0.975 * B) - 1]],
            "relative": delta / base if base else float("nan"), "p_signflip": p,
            "n_units": k, "n_pairs": len(common), "only_a": len(set(a) - set(b)), "only_b": len(set(b) - set(a))}


# ------------------------------------------------------------ streaming blocks

def make_blocks(utts: list[dict], block_s: float = 30.0) -> list[list[dict]]:
    """Consecutive utterances of one session grouped into blocks of about `block_s`."""
    blocks, cur, start = [], [], None
    for u in utts:
        if start is None:
            start = u["offset"]
        cur.append(u)
        if u["offset"] + u["duration"] - start >= block_s:
            blocks.append(cur)
            cur, start = [], None
    if cur:
        if blocks and (cur[-1]["offset"] + cur[-1]["duration"] - cur[0]["offset"]) < block_s / 2:
            blocks[-1].extend(cur)
        else:
            blocks.append(cur)
    return blocks


def block_bootstrap(sessions: list[list[list[dict]]], stat: Callable[[list[dict]], float],
                    B: int = 2000, seed: int = SEED) -> list[float]:
    """Resample blocks with replacement within each session (stratified by
    session) and evaluate `stat` on the pooled units. Returns [lo, hi]."""
    rng = random.Random(seed)
    vals = []
    for _ in range(B):
        units: list[dict] = []
        for blocks in sessions:
            k = len(blocks)
            for _ in range(k):
                units.extend(blocks[rng.randrange(k)])
        v = stat(units)
        if v == v:   # drop NaN
            vals.append(v)
    vals.sort()
    if not vals:
        return [float("nan"), float("nan")]
    return [vals[int(0.025 * len(vals))], vals[int(0.975 * len(vals)) - 1]]


# ------------------------------------------------------------ rare events

def poisson_ci(k: int, hours: float) -> dict:
    """Exact (Garwood) Poisson CI for a rate per hour, plus one-sided 95% bounds."""
    from scipy.stats import chi2
    lo = 0.0 if k == 0 else chi2.ppf(0.025, 2 * k) / 2 / hours
    hi = chi2.ppf(0.975, 2 * k + 2) / 2 / hours
    up1 = chi2.ppf(0.95, 2 * k + 2) / 2 / hours
    lo1 = 0.0 if k == 0 else chi2.ppf(0.05, 2 * k) / 2 / hours
    return {"events": k, "hours": hours, "rate": k / hours, "ci95": [lo, hi], "upper95_one_sided": up1,
            "lower95_one_sided": lo1}


# ------------------------------------------------------------ verdicts

def verdict(estimate: float, ci95: list[float], target: float, lower_is_better: bool = True) -> str:
    """Pre-registered rule (docs/EVAL_PROTOCOL.md): 'met' if the whole 95%
    interval is on the passing side of the target (a one-sided 97.5% bound,
    slightly conservative), 'not met' if the whole interval is on the failing
    side, otherwise 'inconclusive'. The point estimate is always shown."""
    lo, hi = ci95
    if lower_is_better:
        if hi <= target:
            return "met"
        if lo > target:
            return "not met"
    else:
        if lo >= target:
            return "met"
        if hi < target:
            return "not met"
    return "inconclusive"
