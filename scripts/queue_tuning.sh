#!/bin/zsh
# Phase 5a: runs used to tune the cleaner (dev speech + non-speech tuning half). No test data.
cd "$(dirname "$0")/.."
while pgrep -f "eval\.(baselines|align)" >/dev/null; do sleep 15; done
set -e
.venv/bin/python -m eval.stream_eval --sets gulf_sada22_dev egy_casablanca_dev msa_fleurs_dev --minutes 10 --name dev
.venv/bin/python -m eval.nonspeech_eval --split tune --name tune
echo QUEUE_TUNING_DONE
