PY := .venv/bin/python

.PHONY: setup test serve data align baselines stream phantom tables submission

setup:            ## virtualenv, dependencies, model conversion
	/opt/homebrew/bin/python3.13 -m venv .venv
	.venv/bin/pip install -r requirements.lock
	$(PY) -c "from huggingface_hub import snapshot_download as d; [d(r, local_dir=f'models/hf/{r.replace(\"/\",\"__\")}', allow_patterns=['*.json','*.safetensors','*.txt']) for r in ['oddadmix/whisper-large-v3-turbo-arabic-dialectal-v2','openai/whisper-large-v3-turbo']]"
	$(PY) -m tools.convert_mlx models/hf/oddadmix__whisper-large-v3-turbo-arabic-dialectal-v2 models/mlx/turbo-dialectal-v2
	$(PY) -m tools.convert_mlx models/hf/openai__whisper-large-v3-turbo models/mlx/turbo-stock

test:
	$(PY) -m pytest -p no:cacheprovider

serve:            ## dashboard at http://127.0.0.1:8765
	$(PY) -m lahja.server

data:             ## public test/dev sets and the non-speech set
	$(PY) -m eval.prepare_public
	$(PY) -m eval.prepare_nonspeech

align:
	$(PY) -m eval.align gulf_sada22 gulf_casablanca_uae egy_casablanca msa_fleurs cs_mixat_tri

baselines:        ## systems 1 and 2: offline stock vs dialect checkpoint
	$(PY) -m eval.baselines --model models/mlx/turbo-dialectal-v2 --name dialect
	$(PY) -m eval.baselines --model models/mlx/turbo-stock --name stock

stream:           ## system 3: the streaming pipeline, real time
	$(PY) -m eval.stream_eval --sets gulf_sada22 gulf_casablanca_uae egy_casablanca msa_fleurs cs_mixat_tri --minutes 10 --name baseline

phantom:          ## PR-05 on the non-speech test half
	$(PY) -m eval.nonspeech_eval --split test --name test

tables:           ## rebuild every results table from results/runs
	$(PY) -m eval.tables

submission:       ## dist/Lahja_Live_submission.zip: tracked source, both reports (no audio, models or .env)
	mkdir -p dist
	rm -f dist/Lahja_Live_submission.zip
	git archive --format=zip --prefix=lahja-live/ -o dist/Lahja_Live_submission.zip HEAD
	cd report && zip -q ../dist/Lahja_Live_submission.zip Lahja_Live_Final_Report_4p.docx Lahja_Live_Sections_4-13.docx
	@echo "wrote dist/Lahja_Live_submission.zip; add the executed notebook downloaded from Colab before submitting"
