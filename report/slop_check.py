"""Check the report text for signs of AI-generated writing.

Combines four open sources:
* the humanizer skill's checklist (Wikipedia "Signs of AI writing");
* slop-forensics word/bigram/trigram lists (sam-paech/slop-forensics, MIT);
* proselint (amperser/proselint, BSD-3-Clause);
* write-good (btford/write-good, MIT).

    .venv/bin/python report/slop_check.py report/Lahja_Live_Sections_4-10.docx --tools <dir with lintvenv and node_modules>

Prints every hit with its paragraph so the generator text can be revised, and
a summary count per check. Exit code 0 always: this is a reading aid.
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

from docx import Document

PATTERNS = {
    "ai-vocabulary": r"\b(additionally|align(s|ed)? with|crucial|delv(e|es|ing)|enduring|enhanc(e|es|ing)|foster(s|ing)?|"
                     r"garner|highlight(s|ed|ing)?|interplay|intricate|intricacies|key role|landscape|pivotal|showcas(e|es|ing)|"
                     r"tapestry|testament|underscor(e|es|ed|ing)|valuable|vibrant|seamless(ly)?|robust|leverag(e|es|ing)|"
                     r"comprehensive|holistic|cutting-edge|state-of-the-art|realm|myriad|plethora|notably|furthermore|moreover)\b",
    "significance-puffery": r"\b(serves? as|stands? as|is a testament|marks? a (shift|turning point)|setting the stage|"
                            r"plays? a (vital|crucial|key|pivotal) role|deeply rooted|ever-evolving|game-chang)",
    "negative-parallelism": r"\b(not only\b.*\bbut\b|it'?s not just|not just .*, it'?s)",
    "filler": r"\b(in order to|due to the fact that|it is important to note|it is worth noting|at this point in time|"
              r"has the ability to|in the event that|it should be noted)\b",
    "authority-trope": r"\b(at its core|in reality|fundamentally|the real question|what really matters|the deeper issue)\b",
    "signposting": r"\b(let'?s (dive|explore|break)|here'?s what|in this section we)\b",
    "hedging-stack": r"\b(could potentially|might possibly|may potentially|arguably)\b",
    "em-dash": r"—",
    "curly-quotes": r"[“”‘’]",
    "generic-conclusion": r"\b(the future looks|exciting times|step in the right direction|paves the way)\b",
}


def paragraphs(path: Path) -> list[str]:
    doc = Document(str(path))
    out = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    for t in doc.tables:
        for row in t.rows:
            for c in row.cells:
                if c.text.strip():
                    out.append(c.text.strip())
    return out


def slop_lists(tools: Path) -> tuple[set, set, set]:
    def load(name):
        p = tools / name
        return {" ".join(x).lower() for x in json.loads(p.read_text())} if p.exists() else set()
    return load("slop_list.json"), load("slop_list_bigrams.json"), load("slop_list_trigrams.json")


def run_proselint(tools: Path, text: str) -> list[str]:
    exe = tools / "lintvenv" / "bin" / "proselint"
    if not exe.exists():
        return ["proselint not installed"]
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as f:
        f.write(text)
        path = f.name
    r = subprocess.run([str(exe), "-o", "compact", "check", path], capture_output=True, text=True)
    if r.returncode not in (0, 1):
        return [f"proselint failed to run: {r.stderr[:200]}"]
    lines = text.splitlines()
    out = []
    for l in r.stdout.splitlines():
        m = re.match(r".*?:(\d+):(\d+): (.*)", l)
        if m:
            ln, col = int(m.group(1)), int(m.group(2))
            ctx = lines[ln - 1][max(0, col - 30):col + 40] if 0 < ln <= len(lines) else ""
            out.append(f"{m.group(3)[:110]} [{ctx!r}]")
    return out


def run_write_good(tools: Path, paras: list[str]) -> list[str]:
    script = ("const wg=require('write-good');const ps=JSON.parse(require('fs').readFileSync(0,'utf8'));"
              "const out=[];ps.forEach((p,i)=>wg(p,{passive:true,illusion:true,so:true,thereIs:true,weasel:true,"
              "adverb:false,tooWordy:true,cliches:true,eprime:false}).forEach(s=>out.push({i,reason:s.reason,"
              "text:p.substr(Math.max(0,s.index-25),s.offset+50)})));console.log(JSON.stringify(out));")
    r = subprocess.run(["node", "-e", script], input=json.dumps(paras), capture_output=True, text=True, cwd=tools)
    if r.returncode != 0:
        return [f"write-good failed: {r.stderr[:200]}"]
    return [f"para {o['i']}: {o['reason']} [{o['text']!r}]" for o in json.loads(r.stdout)]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("docx", type=Path)
    ap.add_argument("--tools", type=Path, required=True)
    ap.add_argument("--quiet", action="store_true", help="summary only")
    a = ap.parse_args()
    paras = paragraphs(a.docx)
    text = "\n\n".join(paras)
    counts: Counter[str] = Counter()
    hits: list[str] = []
    for name, rx in PATTERNS.items():
        for i, p in enumerate(paras):
            for m in re.finditer(rx, p, re.I):
                counts[name] += 1
                hits.append(f"[{name}] para {i}: …{p[max(0, m.start() - 40):m.end() + 40]}…")
    uni, bi, tri = slop_lists(a.tools)
    words = re.findall(r"[a-z]+", text.lower())
    for n, lst, label in ((1, uni, "slop-word"), (2, bi, "slop-bigram"), (3, tri, "slop-trigram")):
        grams = Counter(" ".join(words[i:i + n]) for i in range(len(words) - n + 1))
        for g, c in grams.items():
            if g in lst:
                counts[label] += c
                hits.append(f"[{label}] '{g}' x{c}")
    pl = run_proselint(a.tools, text)
    wg = run_write_good(a.tools, paras)
    counts["proselint"] = len(pl)
    counts["write-good"] = len(wg)
    lens = [len(s.split()) for s in re.split(r"(?<=[.!?])\s+", text) if len(s.split()) > 3]
    if not a.quiet:
        for h in hits + [f"[proselint] {x}" for x in pl] + [f"[write-good] {x}" for x in wg]:
            print(h)
    print("\nSUMMARY:", dict(counts))
    if lens:
        print(f"sentences: {len(lens)}, mean {statistics.fmean(lens):.1f} words, sd {statistics.pstdev(lens):.1f} "
              "(a low sd means uniform rhythm)")


if __name__ == "__main__":
    main()
