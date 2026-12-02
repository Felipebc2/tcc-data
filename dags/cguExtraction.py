"""Monthly Airflow DAG for the Portal da Transparência (CGU): ceis, cnep, ceaf, cepim."""
from tcc_data.dagBuilder import buildDag

dag = buildDag("cguExtraction", "cgu", "Portal da Transparência (CGU): CEIS, CNEP, CEAF, CEPIM")
