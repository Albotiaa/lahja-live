"""Figures for report Sections 9 and 10 (PNG, for the Word document).

Reads the same run directories and tables as report/build_sections.py and
writes results/figures/*.png. Figures whose runs have not finished are skipped.

    .venv/bin/python report/figures.py

Colours follow the validated default categorical palette of the dataviz
method (slots in fixed order; checked with its validate_palette.js: all hard
gates pass, contrast relief given by direct labels and the tables beside each
figure). Text uses ink colours, never series colours.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "report"))
import build_sections as B  # noqa: E402

FIG = ROOT / "results" / "figures"
SLOTS = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4"]
SURFACE, INK, INK2, MUTED, GRID, AXIS = "#fcfcfb", "#0b0b0b", "#52514e", "#898781", "#e1e0d9", "#c3c2b7"

plt.rcParams.update({
    "font.family": ["Helvetica Neue", "Helvetica", "Arial", "DejaVu Sans"],
    "font.size": 9, "axes.edgecolor": AXIS, "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
    "axes.facecolor": SURFACE, "figure.facecolor": SURFACE, "savefig.facecolor": SURFACE,
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": False,
})


def _finish(ax, fig, name: str) -> Path:
    ax.tick_params(length=0)
    fig.tight_layout()
    FIG.mkdir(parents=True, exist_ok=True)
    out = FIG / f"{name}.png"
    fig.savefig(out, dpi=220)
    plt.close(fig)
    return out


def _target(ax, x: float, label: str, vertical: bool = True) -> None:
    if vertical:
        ax.axvline(x, color=INK2, lw=1, ls=(0, (3, 3)), zorder=1)
        ax.text(x, 1.01, label, transform=ax.get_xaxis_transform(), ha="center", va="bottom", color=INK2, fontsize=8)
    else:
        ax.axhline(x, color=INK2, lw=1, ls=(0, (3, 3)), zorder=1)
        ax.text(1.0, x, " " + label, transform=ax.get_yaxis_transform(), ha="left", va="center", color=INK2, fontsize=8)


def offline_cer() -> Path | None:
    det = B.jtable("offline_baselines_detail.json")
    if not det:
        return None
    sets = [s for s in B.SETS if s in det][::-1]
    fig, ax = plt.subplots(figsize=(6.2, 3.1))
    h = 0.36
    for k, (key, label) in enumerate([("stock", "Stock large-v3-turbo"), ("dialect", "Dialect checkpoint")]):
        for i, s in enumerate(sets):
            d = det[s][key]
            y = i + (h / 2 + 0.02) * (1 if k == 0 else -1)
            ax.barh(y, 100 * d["estimate"], height=h, color=SLOTS[k], zorder=2, label=label if i == 0 else None)
            lo, hi = 100 * d["ci95"][0], 100 * d["ci95"][1]
            ax.plot([lo, hi], [y, y], color=INK, lw=1, zorder=3)
            ax.text(hi + 0.8, y, f"{100 * d['estimate']:.1f}", va="center", ha="left", color=INK2, fontsize=8)
    ax.set_yticks(range(len(sets)), [B.LABEL[s] for s in sets])
    ax.set_xlabel("CER (%), 95% CI")
    ax.xaxis.grid(True, color=GRID, lw=0.6, zorder=0)
    _target(ax, 15, "PR-03 target 15%")
    ax.legend(frameon=False, loc="lower right", fontsize=8)
    return _finish(ax, fig, "offline_cer")


def draft_rewrites() -> Path | None:
    variants = [("stream-dev-h0", "As decoded"), ("stream-dev-h03", "Hold-back 0.3 s"),
                ("stream-dev-h06", "Hold-back 0.6 s"), ("stream-dev-stable", "Stable drafts")]
    sets = B.dev_sets("stream-dev-stable")
    data = [(label, B.metrics(name).get("sets") or {}) for name, label in variants]
    data = [(l, m) for l, m in data if m]
    if not data or not sets:
        return None
    fig, ax = plt.subplots(figsize=(6.2, 2.9))
    w = 0.38
    for k, s in enumerate(sets):
        for i, (label, m) in enumerate(data):
            v = m.get(s, {}).get("rewrite_share")
            if v is None:
                continue
            x = i + (w / 2 + 0.02) * (-1 if k == 0 else 1)
            ax.bar(x, 100 * v, width=w, color=SLOTS[k], zorder=2, label=B.LABEL[s] if i == 0 else None)
            ax.text(x, 100 * v + 0.8, f"{100 * v:.1f}", ha="center", va="bottom", color=INK2, fontsize=8)
    ax.set_xticks(range(len(data)), [l for l, _ in data])
    ax.set_ylabel("Rewritten words (%)")
    ax.yaxis.grid(True, color=GRID, lw=0.6, zorder=0)
    _target(ax, 5, "PR-04 5%", vertical=False)
    ax.legend(frameon=False, loc="upper right", fontsize=8)
    return _finish(ax, fig, "draft_rewrites")


def latency_ecdf() -> Path | None:
    d = B.run("stream-final")
    if d is None:
        return None
    rows = [json.loads(l) for l in (d / "sessions.jsonl").read_text(encoding="utf-8").splitlines()] \
        if (d / "sessions.jsonl").exists() else []
    by_set: dict[str, list[float]] = {}
    for r in rows:
        by_set.setdefault(r["set"], []).extend(r.get("draft_lat") or [])
    if not any(by_set.values()):
        return None
    fig, ax = plt.subplots(figsize=(6.2, 3.1))
    for k, s in enumerate([s for s in B.SETS if by_set.get(s)]):
        xs = sorted(by_set[s])
        ys = [(i + 1) / len(xs) for i in range(len(xs))]
        ax.step(xs, ys, where="post", color=SLOTS[k], lw=2, label=f"{B.LABEL[s]} (n={len(xs)})", zorder=2)
    ax.set_xlim(0, 4)
    ax.set_ylim(0, 1.0)
    ax.set_xlabel("Draft latency (s): first display after the reference word ends")
    ax.set_ylabel("Share of words")
    ax.yaxis.grid(True, color=GRID, lw=0.6, zorder=0)
    _target(ax, 1.5, "1.5 s (PR-01 median)")
    _target(ax, 2.5, "2.5 s (PR-01 p95)")
    ax.legend(frameon=False, loc="lower right", fontsize=8)
    return _finish(ax, fig, "latency_ecdf")


def main() -> None:
    for f in (offline_cer, draft_rewrites, latency_ecdf):
        out = f()
        print(f"{f.__name__}: {out.relative_to(ROOT) if out else 'skipped (run not finished)'}")


if __name__ == "__main__":
    main()
