# Day-to-day commands. `make` alone shows this help.
.DEFAULT_GOAL := help
SHELL := /bin/bash

PY     := .venv/bin/python
HEALTH := http://127.0.0.1:8080/api/v2/monitor/health
DAGS   := cguExtraction fndeExtraction correicaoExtraction

.PHONY: help up down restart build status watch backup health logs runs setup test

help: ## Show this help
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-10s %s\n", $$1, $$2}'

up: ## Start Airflow (builds the image only if it does not exist yet)
	docker compose up -d

down: ## Stop Airflow
	docker compose down

restart: ## Stop and start again
	docker compose down && docker compose up -d

build: ## Rebuild the image (after changing the code, Dockerfile or dependencies)
	docker compose build

status: ## Tell whether Airflow is up or down
	@if [ -z "$$(docker compose ps -q --status running airflow 2>/dev/null)" ]; then \
		echo "Airflow: down"; \
	elif curl -fs -o /dev/null $(HEALTH); then \
		echo "Airflow: up (healthy)"; \
	else \
		echo "Airflow: up (starting or unhealthy: no answer at $(HEALTH))"; \
	fi

health: ## Airflow health JSON
	@curl -fs $(HEALTH) && echo || echo "Airflow did not answer at $(HEALTH) (is it up? use make up)"

logs: ## Follow the Airflow logs (Ctrl+C to quit)
	docker compose logs -f airflow

runs: ## List the runs of the three DAGs
	@for d in $(DAGS); do echo "== $$d"; docker compose exec airflow airflow dags list-runs $$d; done

watch: ## Watch Selenium extract BASE (default: the panel) into .tmp, registry untouched
	rm -rf .tmp/watch && TCC_SHOW_BROWSER=1 TCC_DATA_DIR=.tmp/watch/dados $(PY) -m tcc_data extract \
		--base $(or $(BASE),sancoes_sem_procedimento_mec) --registry .tmp/watch/extracoes.csv

backup: ## One zip per month of dados/ in backup/ (for the manual Drive copy)
	scripts/backup.sh

setup: ## Create the local Python environment (.venv)
	uv venv -p 3.12 .venv && uv pip install -e '.[dev]'

test: ## Tests and lint
	$(PY) -m pytest -q && .venv/bin/ruff check .
