"""Extracao mensal: uma tarefa por fonte ativa de fontes.yaml e, ao fim, a copia para o vault.

O Airflow so agenda; todo o trabalho fica nas funcoes do pacote tcc_data.
"""
import os
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pendulum
from airflow.sdk import DAG, get_current_context, task

from tcc_data.executar import executar_base
from tcc_data.fontes import carregar_fontes
from tcc_data.registro import ler
from tcc_data.vault import atualizar_estado_atual, copiar_para_vault

FUSO = "America/Sao_Paulo"
PROJETO = Path(__file__).resolve().parents[1]
FONTES = Path(os.environ.get("TCC_FONTES", PROJETO / "fontes.yaml"))
RAIZ = Path(os.environ.get("TCC_DADOS", PROJETO / "dados"))
REGISTRO = PROJETO / "registro" / "extracoes.csv"


@task
def extrair(fonte_id: str) -> None:
    fonte = next(f for f in carregar_fontes(FONTES) if f.id == fonte_id)
    execucao = get_current_context()["run_id"]
    for r in executar_base(fonte, RAIZ, REGISTRO, execucao, datetime.now(ZoneInfo(FUSO))):
        print(f"{r.base}: {r.arquivo} ({r.tamanho_bytes} bytes) {r.observacao}".rstrip())


@task(trigger_rule="all_done")  # copia o que deu certo mesmo se alguma base falhar
def vault() -> None:
    destino = Path(os.environ["TCC_VAULT_DATASETS"])
    for linha in copiar_para_vault(REGISTRO, RAIZ, destino, carregar_fontes(FONTES)):
        print(linha)
    atualizar_estado_atual(destino / "Datasets.md", ler(REGISTRO))


@task(trigger_rule="one_failed", retries=0)  # deixa a execucao vermelha se alguma base falhou
def alguma_base_falhou() -> None:
    raise RuntimeError("ao menos uma base falhou: veja a grade de tarefas")


with DAG(
    dag_id="extracao_mensal",
    schedule="0 3 1 * *",
    start_date=pendulum.datetime(2026, 12, 1, tz=FUSO),
    catchup=False,
    max_active_runs=1,
    max_active_tasks=1,
    is_paused_upon_creation=False,
    default_args={"retries": 2, "retry_delay": timedelta(minutes=10)},
    tags=["tcc"],
):
    bases = [extrair.override(task_id=f.id)(f.id) for f in carregar_fontes(FONTES) if f.ativo]
    bases >> vault()
    bases >> alguma_base_falhou()
