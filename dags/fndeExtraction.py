"""Monthly Airflow DAG for FNDE (dados.gov.br): pnae_repasses."""
from tcc_data.dagBuilder import buildDag

dag = buildDag("fndeExtraction", "fnde", "FNDE (dados.gov.br): PNAE")
