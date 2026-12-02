from datetime import timedelta
from pathlib import Path

import pytest

pytest.importorskip("airflow")

DAGS = Path(__file__).resolve().parents[1] / "dags"
GROUPS = {
    "cguExtraction": {"ceis", "cnep", "ceaf", "cepim"},
    "fndeExtraction": {"pnae_repasses"},
    "correicaoExtraction": {"sancoes_sem_procedimento_mec"},
}


@pytest.fixture(scope="module")
def bag():
    from airflow.dag_processing.dagbag import DagBag

    b = DagBag(dag_folder=str(DAGS))
    assert b.import_errors == {}
    return b


def testOneDagPerPortal(bag):
    assert set(bag.dags) == set(GROUPS)


@pytest.mark.parametrize("dagId", GROUPS)
def testDagShape(bag, dagId):
    dag = bag.dags[dagId]
    bases = GROUPS[dagId]
    assert set(dag.task_ids) == bases | {"vault", "anySourceFailed"}
    assert dag.catchup is False
    assert dag.max_active_runs == 1 and dag.max_active_tasks == 1
    assert dag.is_paused_upon_creation is False
    assert dag.timetable.expression == "0 3 1 * *"
    assert str(dag.timezone.name) == "America/Sao_Paulo"
    assert dag.default_args["retries"] == 2 and dag.default_args["retry_delay"] == timedelta(minutes=10)
    vault = dag.get_task("vault")
    assert vault.trigger_rule == "all_done"
    assert vault.upstream_task_ids == bases
    watcher = dag.get_task("anySourceFailed")
    assert watcher.trigger_rule == "one_failed"
    assert watcher.upstream_task_ids == bases
    assert watcher.downstream_task_ids == set()


@pytest.mark.parametrize("dagId", GROUPS)
def testStartsAfterTheDecemberRun(bag, dagId):
    """December 2026 already ran under the old dag_id: the first run must be January 2027."""
    import pendulum
    from airflow.serialization.encoders import coerce_to_core_timetable
    from airflow.timetables.base import TimeRestriction

    dag = bag.dags[dagId]
    tz = "America/Sao_Paulo"
    assert dag.start_date == pendulum.datetime(2026, 12, 2, tz=tz)
    first = coerce_to_core_timetable(dag.timetable).next_dagrun_info(
        last_automated_data_interval=None,
        restriction=TimeRestriction(earliest=dag.start_date, latest=None, catchup=True),
    )
    assert first.run_after == pendulum.datetime(2027, 1, 1, 3, 0, tz=tz)


def testGroupWithNoActiveSourceHasNoTasks(tmp_path, monkeypatch):
    """A portal with every base inactive must not get a watcher that fails every month."""
    from tcc_data import dagBuilder

    src = tmp_path / "sources.yaml"
    src.write_text(
        "sources:\n"
        "  - {id: x, agency: fnde, type: directFile, active: false, vault: false, params: {}}\n"
    )
    monkeypatch.setattr(dagBuilder, "SOURCES", src)
    dag = dagBuilder.buildDag("emptyExtraction", "fnde", "empty")
    assert dag.task_ids == []
