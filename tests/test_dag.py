from pathlib import Path

import pytest

pytest.importorskip("airflow")

DAGS = Path(__file__).resolve().parents[1] / "dags"


def test_dag_carrega():
    from airflow.dag_processing.dagbag import DagBag

    bag = DagBag(dag_folder=str(DAGS))
    assert bag.import_errors == {}
    dag = bag.dags["extracao_mensal"]
    bases = {"ceis", "cnep", "ceaf", "cepim", "pnae_repasses", "sancoes_sem_procedimento_mec"}
    assert set(dag.task_ids) == bases | {"vault", "alguma_base_falhou"}
    assert dag.catchup is False
    assert dag.max_active_runs == 1 and dag.max_active_tasks == 1
    vault = dag.get_task("vault")
    assert vault.trigger_rule == "all_done"
    assert vault.upstream_task_ids == bases
    vigia = dag.get_task("alguma_base_falhou")
    assert vigia.trigger_rule == "one_failed"
    assert vigia.upstream_task_ids == bases
    assert vigia.downstream_task_ids == set()
