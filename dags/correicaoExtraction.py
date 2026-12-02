"""Monthly Airflow DAG for CGU's Painel Correição: sancoes_sem_procedimento_mec."""
from tcc_data.dagBuilder import buildDag

dag = buildDag("correicaoExtraction", "correicao", "Painel Correição (CGU): sanções sem procedimento, MEC")
