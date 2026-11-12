#!/bin/zsh
# Phase 5b: full test-set runs with the frozen configuration (docs/EVAL_PROTOCOL.md).
# Runs after scripts/queue_deadline.sh (C17), which already made stream-final
# (10 min per set), phantom-test (60 min), abl-noloopguard and capacity 1-2.
# Order (rule R5): final configuration first, replays, phantom test, ablations,
# capacity, and a last replay of the final configuration to expose drift.
cd "$(dirname "$0")/.."
set -e
PY=.venv/bin/python
FINAL=configs/final.yaml
[ -f $FINAL ] || { echo "configs/final.yaml missing: finish tuning first"; exit 1; }
TEST=(gulf_sada22 gulf_casablanca_uae egy_casablanca msa_fleurs cs_mixat_tri)

$PY -m eval.stream_eval --config $FINAL --sets $TEST --minutes 30 --name final-full
$PY -m eval.stream_eval --config $FINAL --sets gulf_sada22 egy_casablanca --minutes 30 --name final-replay2
$PY -m eval.nonspeech_eval --config $FINAL --split test --name test-full
$PY -m eval.stream_eval --config $FINAL --sets $TEST --minutes 10 --name abl-interval1 --set streaming.interval_s=1.0
$PY -m eval.stream_eval --config $FINAL --sets $TEST --minutes 10 --name abl-backtoback --set streaming.interval_s=0.0
$PY -m eval.stream_eval --config $FINAL --sets $TEST --minutes 10 --name abl-nostable --set streaming.draft_min_passes=1
$PY -m eval.capacity --config $FINAL --set-id egy_casablanca --max-n 3 --minutes 3 --name capacity-full
$PY -m eval.stream_eval --config $FINAL --sets gulf_sada22 egy_casablanca --minutes 30 --name final-replay3
echo QUEUE_FINAL_DONE
