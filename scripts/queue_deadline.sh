#!/bin/zsh
# Deadline path (issue #21): test-set runs with configs/final.yaml, shortened so
# results exist the same evening. The full queue (scripts/queue_final.sh) runs after.
cd "$(dirname "$0")/.."
set -e
PY=.venv/bin/python
FINAL=configs/final.yaml
TEST=(gulf_sada22 gulf_casablanca_uae egy_casablanca msa_fleurs cs_mixat_tri)
$PY -m eval.stream_eval --config $FINAL --sets $TEST --minutes 10 --name final
$PY -m eval.nonspeech_eval --config $FINAL --split test --minutes 60 --name test
$PY -m eval.stream_eval --config $FINAL --sets $TEST --minutes 10 --name abl-noloopguard --set streaming.loop_guard_max_repeats=0
$PY -m eval.capacity --config $FINAL --set-id egy_casablanca --max-n 2 --minutes 3
echo QUEUE_DEADLINE_DONE
