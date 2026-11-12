"""Write PROGRESS.md (and an auto-refreshing PROGRESS.html) from the live state
of the project: what is running, what is queued, latest results, and what is
waiting on the student. Regenerated every minute by `--loop`.

    python -m tools.progress            # once
    python -m tools.progress --loop     # every 60 s (started detached)
"""
from __future__ import annotations

import argparse
import html
import json
import re
import subprocess
import time
from datetime import datetime
from pathlib import Path

from lahja.config import ROOT

RUNS = ROOT / "results" / "runs"
OUT_MD = ROOT / "PROGRESS.md"
OUT_HTML = ROOT / "PROGRESS.html"

# Queue plan: (run-name prefix, label, estimated minutes)
PLAN = [
    ("Tuning (development data)", [
        ("offline-dialect-dev", "Offline dialect checkpoint on dev sets (loop counts)", 6),
        ("stream-dev-h0", "Dev streaming, hold-back 0 s (3 sets x 10 min)", 35),
        ("stream-dev-h03", "Dev streaming, hold-back 0.3 s (2 sets x 10 min)", 23),
        ("stream-dev-h06", "Dev streaming, hold-back 0.6 s (2 sets x 10 min)", 23),
        ("phantom-tune", "Phantom captions, non-speech tuning half (1 h)", 64),
        ("stream-dev-stable", "Dev streaming, stable drafts (chosen, protocol C16)", 23),
    ]),
    ("Deadline runs for the report (protocol C17)", [
        ("stream-final", "Final config, 5 test sets x 10 min", 60),
        ("phantom-test", "Phantom captions, first hour of the non-speech test half", 64),
        ("stream-abl-noloopguard", "Ablation: loop guard off (5 sets x 10 min)", 60),
        ("capacity", "Capacity, 1 and 2 concurrent streams", 10),
    ]),
    ("Full runs after the deadline (scripts/queue_final.sh)", [
        ("stream-final-full", "Final config, 5 test sets x 30 min", 170),
        ("stream-final-replay2", "Replay of final on SADA and Egyptian", 68),
        ("phantom-test-full", "Phantom captions, non-speech test half (3 h)", 190),
        ("stream-abl-interval1", "Ablation: interval 1.0 s", 57),
        ("stream-abl-backtoback", "Ablation: back-to-back passes", 57),
        ("stream-abl-nostable", "Ablation: stable drafts off", 57),
        ("capacity-full", "Capacity, N = 1..3 concurrent streams", 25),
        ("stream-final-replay3", "Closing replay of final (drift check)", 68),
    ]),
]

MANUAL = [
    ("Align dev sets, rescore dev runs, tune cleaner, freeze configs/final.yaml",
     lambda: (ROOT / "configs" / "final.yaml").exists()),
]

WAITING = [
    ("Deepgram API key (`.env`: `DEEPGRAM_API_KEY=...`) for the commercial comparison", "#9",
     lambda: (ROOT / ".env").exists() and re.search(r"^DEEPGRAM_API_KEY=\S+", (ROOT / ".env").read_text(), re.M) is not None),
    ("Recorder installed (you approved it)", "#7", lambda: (ROOT / "data" / "tools" / "recorder.json").exists()),
    ("Contact creators from data/consent/candidates.md and tell me who agreed (MANUAL.md step 2)", "#8",
     lambda: (ROOT / "data" / "consent" / "creators.jsonl").exists()),
    ("GPU account for the L4 session (MANUAL.md step 4)", "#13", None),
]


def runs() -> list[dict]:
    out = []
    for d in sorted(RUNS.glob("*")):
        if not (d / "run.json").exists():
            continue
        meta = json.loads((d / "run.json").read_text())
        m = json.loads((d / "metrics.json").read_text()) if (d / "metrics.json").exists() else None
        out.append({"dir": d, "name": d.name.split("-", 2)[2].rsplit("-", 1)[0], "meta": meta, "metrics": m,
                    "finished": bool(meta.get("finished"))})
    return out


def find(rs: list[dict], prefix: str) -> dict | None:
    hits = [r for r in rs if r["name"] == prefix.rstrip("-") or (prefix.endswith("-") and r["name"] == prefix[:-1])
            or r["name"] == prefix]
    return hits[-1] if hits else None


def running_processes() -> list[str]:
    try:
        ps = subprocess.run(["ps", "-axo", "etime=,command="], capture_output=True, text=True).stdout
    except OSError:
        return []
    out = []
    for line in ps.splitlines():
        m = re.search(r"-m (eval\.\w+|tools\.\w+)(.*)", line)
        if m and "tools.progress" not in line:
            et = line.strip().split()[0]
            out.append(f"`{m.group(1)}{m.group(2)[:90]}` (running {et})")
    return out


def sessions_done(d: Path) -> int:
    return len(list(d.glob("events-*.jsonl")))


def fmt_min(m: float) -> str:
    m = max(0, int(round(m)))
    return f"{m // 60} h {m % 60:02d} min" if m >= 60 else f"{m} min"


def collect() -> dict:
    """Everything the progress views show, as plain data (written to
    results/progress.json for the panel beside the chat)."""
    rs = runs()
    now = datetime.now()
    sections, total_left, total_est, done_est = [], 0.0, 0.0, 0.0
    for title, items in PLAN:
        steps = []
        for prefix, label, est in items:
            r = find(rs, prefix)
            total_est += est
            if r and r["finished"]:
                m = r["metrics"] or {}
                invalid = m.get("valid") is False or any(
                    isinstance(v, dict) and v.get("valid") is False for v in (m.get("sets") or {}).values())
                steps.append({"label": label, "status": "invalid" if invalid else "done", "pct": 100,
                              "detail": "done" + (" (INVALID run)" if invalid else ""), "result": summarise(r)})
                done_est += est
            elif r:
                el = (now - datetime.fromisoformat(r["meta"]["started"])).total_seconds() / 60
                pct = min(99, int(100 * el / est))
                steps.append({"label": label, "status": "running", "pct": pct,
                              "detail": f"{fmt_min(el)} of ~{fmt_min(est)}, {sessions_done(r['dir'])} sessions done",
                              "result": ""})
                total_left += max(0, est - el)
                done_est += min(est, el)
            else:
                steps.append({"label": label, "status": "queued", "pct": 0, "detail": f"~{fmt_min(est)}", "result": ""})
                total_left += est
        sections.append({"title": title, "steps": steps})
    eta = now.timestamp() + total_left * 60
    return {
        "updated": now.strftime("%Y-%m-%d %H:%M:%S"),
        "left_min": round(total_left), "left_text": fmt_min(total_left),
        "eta": datetime.fromtimestamp(eta).strftime("%a %H:%M"),
        "overall_pct": round(100 * done_est / total_est) if total_est else 0,
        "running": running_processes(),
        "sections": sections,
        "manual": [{"label": label, "done": bool(done())} for label, done in MANUAL],
        "recordings": recordings_data(),
        "waiting": [{"label": label, "ref": ref, "done": bool(done and done())} for label, ref, done in WAITING],
        "offline": offline_data(rs),
    }


def offline_data(rs: list[dict]) -> dict:
    sets: dict[str, dict] = {}
    for r in rs:
        if r["name"] in ("offline-dialect", "offline-stock") and r["finished"]:
            for s, v in (r["metrics"].get("sets") or {}).items():
                sets.setdefault(s, {})[r["name"].split("-")[1]] = v.get("cer")
    return sets


def build(data: dict | None = None) -> str:
    d = data or collect()
    lines = ["# Lahja Live: progress", "",
             f"_Updated {d['updated']}, refreshed every minute. Generated by `tools/progress.py`._", "",
             f"**Overall: {d['overall_pct']}% · machine time left ~{d['left_text']} · ETA {d['eta']}**", "",
             "## Running now", ""]
    lines += [f"- {p}" for p in d["running"]] or ["- Nothing running."]
    lines.append("")
    icons = {"done": "✅", "running": "⏳", "queued": "⬜", "invalid": "⚠️"}
    for sec in d["sections"]:
        lines += [f"## {sec['title']}", "", "| | Step | Status | Result |", "|---|---|---|---|"]
        for s in sec["steps"]:
            lines.append(f"| {icons[s['status']]} | {s['label']} | {s['detail']} | {s['result']} |")
        lines.append("")
        if sec["title"].startswith("Tuning"):
            lines += [f"- {'✅' if m['done'] else '⬜'} {m['label']}" for m in d["manual"]] + [""]
    rec = d["recordings"]
    if rec:
        lines += ["## Own TikTok LIVE recordings", "", f"- Recorder: {rec['state']}",
                  f"- Last recorder message: `{rec['last'][:140]}`", f"- Raw recordings: {rec['files']} file(s), {rec['size_gb']:.2f} GB",
                  f"- Converted to 16 kHz: {rec['minutes_text']} (target: 30 min of speech per variety)", ""]
    lines += ["## Waiting on you (step-by-step instructions in MANUAL.md)", ""]
    lines += [f"- {'✅ done' if w['done'] else '⬜'} {w['label']} ({w['ref']})" for w in d["waiting"]] + [""]
    if d["offline"]:
        lines += ["## Offline baseline CER (%)", "", "| Test set | Stock | Dialect |", "|---|---|---|"]
        lines += [f"| {s} | {pc(v.get('stock'))} | {pc(v.get('dialect'))} |" for s, v in d["offline"].items()] + [""]
    lines += ["Details: `results/runs/`, tables: `results/tables/`, issues: `docs/ISSUES.md`, "
              "protocol: `docs/EVAL_PROTOCOL.md`, GitHub: https://github.com/Albotiaa/lahja-live", ""]
    return "\n".join(lines)


def recordings_data() -> dict:
    raw = ROOT / "data" / "recordings" / "raw"
    consent = ROOT / "data" / "consent" / "creators.jsonl"
    if not consent.exists():
        return {}
    creators = [json.loads(l) for l in consent.read_text(encoding="utf-8").splitlines() if l.strip()]
    running = any("tools.record_live" in p for p in running_processes())
    log = ROOT / "results" / "recorder.log"
    last = log.read_text(errors="ignore").strip().splitlines()[-1] if log.exists() and log.stat().st_size else ""
    files = [f for f in raw.rglob("*") if f.is_file() and f.suffix.lower() in {".mp4", ".flv", ".ts", ".m4a"}] if raw.exists() else []
    mins: dict[str, float] = {}
    man = ROOT / "data" / "manifests" / "own_recordings_raw.jsonl"
    if man.exists():
        for l in man.read_text(encoding="utf-8").splitlines():
            r = json.loads(l)
            mins[r["dialect"] or "?"] = mins.get(r["dialect"] or "?", 0) + r["duration"] / 60
    live_now = re.findall(r"recording now: (.*)$", last)
    return {"state": f"running, watching {len(creators)} consented creators" if running else "NOT running",
            "running": running, "watching": len(creators), "last": last,
            "live_now": live_now[0] if live_now else "", "files": len(files),
            "size_gb": sum(f.stat().st_size for f in files) / 1e9, "minutes": mins,
            "minutes_text": ", ".join(f"{k} {v:.0f} min" for k, v in mins.items()) or "none yet"}


def pc(x) -> str:
    return "" if x is None else f"{100 * x:.1f}"


def summarise(r: dict) -> str:
    m = r["metrics"] or {}
    if "phantom_captions_per_hour" in m:
        return f"{m['phantom_captions_per_hour']} phantom/h over {m['hours']} h"
    if "capacity_meeting_pr01" in m:
        return f"capacity meeting PR-01: {m['capacity_meeting_pr01']}"
    parts = []
    for s, v in (m.get("sets") or {}).items():
        if not isinstance(v, dict) or v.get("cer") is None:
            continue
        p = f"{s.replace('_dev', ' dev')}: CER {pc(v['cer'])}"
        if v.get("rewrite_share") is not None:
            p += f", rewrites {pc(v['rewrite_share'])}"
        d = (v.get("draft_latency_s") or {}).get("median")
        if d is not None:
            p += f", draft {d:.2f} s"
        parts.append(p)
    return "; ".join(parts)


def to_html(md: str) -> str:
    body = []
    in_table = False
    for line in md.splitlines():
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            if set("".join(cells)) <= set("-: "):
                continue
            if not in_table:
                body.append("<table>")
                in_table = True
                body.append("<tr>" + "".join(f"<th>{inline(c)}</th>" for c in cells) + "</tr>")
                continue
            body.append("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in cells) + "</tr>")
            continue
        if in_table:
            body.append("</table>")
            in_table = False
        if line.startswith("# "):
            body.append(f"<h1>{inline(line[2:])}</h1>")
        elif line.startswith("## "):
            body.append(f"<h2>{inline(line[3:])}</h2>")
        elif line.startswith("- "):
            body.append(f"<p class='li'>{inline(line[2:])}</p>")
        elif line.strip():
            body.append(f"<p>{inline(line)}</p>")
    if in_table:
        body.append("</table>")
    return f"""<!doctype html><html><head><meta charset="utf-8"><meta http-equiv="refresh" content="60">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Lahja Live progress</title>
<style>body{{font:15px/1.55 -apple-system,Inter,system-ui,sans-serif;color:#0a0f1f;max-width:980px;margin:32px auto;padding:0 16px}}
h1{{font-size:24px}}h2{{font-size:17px;margin-top:28px}}table{{border-collapse:collapse;width:100%;font-size:14px}}
td,th{{border-bottom:1px solid #eaecf0;padding:6px 8px;text-align:left;vertical-align:top}}th{{color:#667085;font-weight:600}}
code{{background:#f7f8fa;border-radius:4px;padding:1px 4px;font-size:13px}}.li{{margin:4px 0}}em{{color:#667085}}</style>
</head><body>{''.join(body)}</body></html>"""


def inline(s: str) -> str:
    s = html.escape(s)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"_(Updated[^_]+)_", r"<em>\1</em>", s)
    return s


def write_once() -> None:
    data = collect()
    md = build(data)
    pj = ROOT / "results" / "progress.json"
    tmpj = pj.with_suffix(".tmp")
    tmpj.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmpj.replace(pj)
    tmp = OUT_MD.with_suffix(".tmp")
    tmp.write_text(md, encoding="utf-8")
    tmp.replace(OUT_MD)
    OUT_HTML.write_text(to_html(md), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--loop", action="store_true")
    a = ap.parse_args()
    while True:
        try:
            write_once()
        except Exception as exc:   # keep the loop alive, but say so in the file
            OUT_MD.write_text(f"# Lahja Live: progress\n\nProgress generator error at {datetime.now():%H:%M:%S}: {exc!r}\n")
        if not a.loop:
            break
        time.sleep(60)


if __name__ == "__main__":
    main()
