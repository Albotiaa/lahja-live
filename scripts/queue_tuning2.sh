#!/bin/zsh
# Phase 5a, part 2 (protocol C15): draft display candidates on development data only.
cd "$(dirname "$0")/.."
set -e
PY=.venv/bin/python
DEV=(gulf_sada22_dev egy_casablanca_dev)
$PY -m eval.stream_eval --sets $DEV --minutes 10 --name dev-stable --set streaming.draft_min_passes=2
$PY -m eval.stream_eval --sets $DEV --minutes 10 --name dev-stable-h03 --set streaming.draft_min_passes=2 --set streaming.draft_holdback_s=0.3
$PY -m eval.stream_eval --sets $DEV --minutes 10 --name dev-nodrafts --set streaming.show_drafts=false
echo QUEUE_TUNING2_DONE
