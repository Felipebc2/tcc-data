from pathlib import Path

import pytest

pytest.importorskip("airflow")

DAGS = Path(__file__).resolve().parents[1] / "dags"


def testDagLoads():
    from airflow.dag_processing.dagbag import DagBag

    bag = DagBag(dag_folder=str(DAGS))
    assert bag.import_errors == {}
    dag = bag.dags["extracao_mensal"]
    bases = {"ceis", "cnep", "ceaf", "cepim", "pnae_repasses", "sancoes_sem_procedimento_mec"}
    assert set(dag.task_ids) == bases | {"vault", "anySourceFailed"}
    assert dag.catchup is False
    assert dag.max_active_runs == 1 and dag.max_active_tasks == 1
    vault = dag.get_task("vault")
    assert vault.trigger_rule == "all_done"
    assert vault.upstream_task_ids == bases
    watcher = dag.get_task("anySourceFailed")
    assert watcher.trigger_rule == "one_failed"
    assert watcher.upstream_task_ids == bases
    assert watcher.downstream_task_ids == set()
