#!/bin/zsh
# Phase 5a: everything used to choose settings. Development data only (protocol "Tuning").
cd "$(dirname "$0")/.."
set -e
PY=.venv/bin/python
$PY -m eval.baselines --model models/mlx/turbo-dialectal-v2 --name dialect-dev --sets gulf_sada22_dev egy_casablanca_dev msa_fleurs_dev
$PY -m eval.stream_eval --sets gulf_sada22_dev egy_casablanca_dev msa_fleurs_dev --minutes 10 --name dev-h0
$PY -m eval.stream_eval --sets gulf_sada22_dev egy_casablanca_dev --minutes 10 --name dev-h03 --set streaming.draft_holdback_s=0.3
$PY -m eval.stream_eval --sets gulf_sada22_dev egy_casablanca_dev --minutes 10 --name dev-h06 --set streaming.draft_holdback_s=0.6
$PY -m eval.nonspeech_eval --split tune --name tune
echo QUEUE_TUNING_DONE
