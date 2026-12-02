UV ?= uv
RUN = $(UV) run --locked --offline --no-sync

.PHONY: demo check api ui
demo:
	PYTHONHASHSEED=317 $(RUN) evidence-first demo
check:
	$(RUN) ruff check .
	$(RUN) ruff format --check .
	PYTHONHASHSEED=317 $(RUN) pytest
api:
	$(RUN) uvicorn evidence_first.api:app --host 127.0.0.1 --port 8000 --no-access-log
ui:
	$(RUN) streamlit run app/streamlit_app.py --server.address 127.0.0.1 --browser.gatherUsageStats false
