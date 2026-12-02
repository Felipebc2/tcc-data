"""Monthly extraction: one task per active source of sources.yaml and, at the end, the vault copy.

Airflow only schedules; all the work lives in the functions of the tcc_data package.
"""
import os
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pendulum
from airflow.sdk import DAG, get_current_context, task

from tcc_data.registry import read
from tcc_data.runner import runSource
from tcc_data.sources import loadSources
from tcc_data.vault import copyToVault, updateCurrentState

TZ = "America/Sao_Paulo"
PROJECT = Path(__file__).resolve().parents[1]
SOURCES = Path(os.environ.get("TCC_SOURCES", PROJECT / "sources.yaml"))
ROOT = Path(os.environ.get("TCC_DADOS", PROJECT / "dados"))
REGISTRY = PROJECT / "registro" / "extracoes.csv"


@task
def extract(sourceId: str) -> None:
    source = next(s for s in loadSources(SOURCES) if s.id == sourceId)
    runId = get_current_context()["run_id"]
    for r in runSource(source, ROOT, REGISTRY, runId, datetime.now(ZoneInfo(TZ))):
        print(f"{r.base}: {r.file} ({r.sizeBytes} bytes) {r.note}".rstrip())


@task(trigger_rule="all_done")  # copies what worked even if some base failed
def vault() -> None:
    target = Path(os.environ["TCC_VAULT_DATASETS"])
    for line in copyToVault(REGISTRY, ROOT, target, loadSources(SOURCES)):
        print(line)
    updateCurrentState(target / "Datasets.md", read(REGISTRY))


@task(trigger_rule="one_failed", retries=0)  # turns the run red if some base failed
def anySourceFailed() -> None:
    raise RuntimeError("at least one base failed: see the task grid")


with DAG(
    dag_id="extracao_mensal",
    schedule="0 3 1 * *",
    start_date=pendulum.datetime(2026, 12, 1, tz=TZ),
    catchup=False,
    max_active_runs=1,
    max_active_tasks=1,
    is_paused_upon_creation=False,
    default_args={"retries": 2, "retry_delay": timedelta(minutes=10)},
    tags=["tcc"],
):
    bases = [extract.override(task_id=s.id)(s.id) for s in loadSources(SOURCES) if s.active]
    bases >> vault()
    bases >> anySourceFailed()
