UV ?= uv
export PYTHONPATH := $(CURDIR)/src
RUN = $(UV) run --locked --offline --no-sync

.PHONY: demo check repeat api ui
demo:
	PYTHONHASHSEED=317 $(RUN) evidence-first demo
repeat: demo
	PYTHONHASHSEED=317 $(RUN) evidence-first demo --output artifacts/repeat
	$(RUN) evidence-first compare artifacts/run-summary.json artifacts/repeat/run-summary.json
check:
	$(RUN) python scripts/build_fixtures.py
	$(RUN) ruff check .
	$(RUN) ruff format --check .
	PYTHONHASHSEED=317 $(RUN) pytest
api:
	$(RUN) uvicorn evidence_first.api:app --host 127.0.0.1 --port 8000 --no-access-log
ui:
	$(RUN) streamlit run app/streamlit_app.py --server.address 127.0.0.1 --server.headless true --browser.gatherUsageStats false
