# tcc-data

Extração mensal e reprodutível das bases abertas usadas no TCC. Cada arquivo baixado recebe um
hash SHA-256, vai para um snapshot imutável em `dados/<orgao>/AAAA-MM/` e ganha uma linha no
registro `registro/extracoes.csv`. Ao fim, os arquivos e o registro são copiados para o vault do
Obsidian (`3. Efforts/TCC/Datasets/`). As fontes ficam em `fontes.yaml`.

## Ambiente automático (Airflow em Docker)

```bash
docker compose up -d      # constrói a imagem na primeira vez e sobe o Airflow
docker compose down       # desliga ao terminar
```

A DAG `extracao_mensal` roda às 03:00 (horário de Brasília) do dia 1º de cada mês, com uma tarefa
por fonte ativa e, no fim, a tarefa `vault`. **Ligue o ambiente todo dia 1º** (ou no primeiro dia
em que puder, no mesmo mês): se o horário já passou, a execução perdida do mês dispara sozinha
logo que o Airflow sobe. Não é preciso disparar à mão; uma execução manual (botão *Trigger* na
interface) cria uma execução extra, que só deve ser usada para repetir uma extração.
Execução vermelha quer dizer que ao menos uma base falhou (a tarefa `alguma_base_falhou` fica
vermelha e a `vault` copia o resto): veja na grade de tarefas qual foi.

- Interface: <http://localhost:8080>, usuário `admin`. A senha é gerada na primeira subida:
  `docker compose exec airflow cat /opt/airflow/simple_auth_manager_passwords.json.generated`.
- Pela linha de comando:
  `docker compose exec airflow airflow dags list-runs extracao_mensal` e
  `docker compose exec airflow airflow tasks states-for-dag-run extracao_mensal <run_id>`.
- O vault é montado em `/vault`; por padrão, a pasta Datasets do autor. Para outra pasta, defina
  `TCC_VAULT_HOST` no `.env` (caminho no host); a pasta tem de existir, senão a subida falha.
- A chave da API do dados.gov.br, quando houver, vai no `.env` como `DADOS_GOV_CHAVE=...`. O
  PNAE é baixado primeiro pelo endereço direto do FNDE (`produto_fnde` em `fontes.yaml`); se falhar,
  pela API (com chave) e, por fim, pela página pública (plano B).

## Registro e verificação

O registro `registro/extracoes.csv` só recebe linhas novas (nunca é reescrito). Para conferir se
todos os arquivos registrados existem e têm o hash anotado:

```bash
python -m tcc_data verificar --raiz dados
```

A cópia do vault se confere do mesmo jeito:
`python -m tcc_data verificar --raiz "<vault>/3. Efforts/TCC/Datasets"`.

## Uso manual (sem Airflow)

```bash
uv venv -p 3.12 .venv && uv pip install -e '.[dev]'
.venv/bin/python -m tcc_data extrair --base ceis    # ou --todas
.venv/bin/python -m tcc_data vault                   # copia para o vault (TCC_VAULT_DATASETS)
```

## Inventário da CGU

`inventario/catalogo_portal_2026-12-02.csv` foi extraído da página de lista "download-de-dados" do Portal da Transparência, salva pelo autor em 02/12/2026 (slug, título e frequência oficial de atualização). `python -m tcc_data inventario-cgu --saida PATH` sonda o repositório de arquivos com as candidatas de `inventario/candidatas_cgu.yaml` (aceita `sufixo` ou lista `sufixos`).
