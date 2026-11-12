#!/bin/zsh
# Deepgram Nova-3 comparison (system 4), protocol C9: the language mode is chosen
# on dev data first (lowest pooled dev CER among the modes Lahja Live is also
# given information for: 'ar' and 'multi'; 'dialect' gets the set's dialect code,
# which Lahja Live never receives, so it is reported as a reference only).
# Sequential: the runs rebuild the same session files.
cd "$(dirname "$0")/.."
set -e
PY=.venv/bin/python
DEV=(gulf_sada22_dev egy_casablanca_dev msa_fleurs_dev)
TEST=(gulf_sada22 gulf_casablanca_uae egy_casablanca msa_fleurs cs_mixat_tri)
for mode in ar multi dialect; do
  $PY -m eval.deepgram_eval --sets $DEV --minutes 3 --language-mode $mode --name dev-$mode
done
MODE=$($PY - <<'PYEOF'
import glob, json
best = None
for mode in ("ar", "multi"):
    d = sorted(glob.glob(f"results/runs/*-deepgram-dev-{mode}-*"))[-1]
    sets = json.load(open(d + "/metrics.json"))["sets"]
    cer = sum(v["cer"] for v in sets.values()) / len(sets)
    print(f"dev {mode}: mean CER {cer:.4f}", file=__import__("sys").stderr)
    if best is None or cer < best[1]:
        best = (mode, cer)
print(best[0])
PYEOF
)
echo "CHOSEN_MODE $MODE"
$PY -m eval.deepgram_eval --sets $TEST --minutes 10 --language-mode $MODE
echo QUEUE_DEEPGRAM_DONE
