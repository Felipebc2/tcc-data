# Extração automatizada das bases: plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Extrair todo dia 1º as seis bases da linha de base do TCC, calcular o SHA-256 de cada
arquivo, registrar cada extração num registro versionado e copiar o resultado para o vault.

**Architecture:** Um pacote Python simples (`tcc_data`) concentra a lógica: um extrator por tipo de
fonte, um módulo de registro e um de cópia para o vault, todos chamáveis pela linha de comando.
Uma DAG do Airflow, num único contêiner, só chama essas funções, uma tarefa por base, em sequência.
O navegador (Chromium headless, pilotado pelo Selenium) roda dentro do mesmo contêiner e só existe
durante a tarefa do painel.

**Tech Stack:** Python 3.11+, requests, PyYAML, Selenium, openpyxl, pytest, responses, ruff;
Apache Airflow (`airflow standalone`) em Docker Compose; GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-12-02-extracao-automatizada-design.md`

**Commits:** o autor roda os comandos de git. Os passos de commit trazem o comando pronto.

## Global Constraints

- Toda requisição se identifica com o User-Agent `tcc-data/0.1 (pesquisa academica, IDP)` (variável `TCC_USER_AGENT`); nenhum User-Agent de navegador, nenhum e-mail pessoal no código.
- Nunca contornar CAPTCHA, WAF ou limite; nunca usar login pessoal do gov.br em automação. Bloqueio vira falha registrada no Airflow.
- Arquivo bruto nunca é alterado nem sobrescrito depois de gravado no snapshot.
- Snapshots em `<raiz>/<órgão>/AAAA-MM/`, pelo mês da execução, com o nome original do arquivo da fonte.
- Registro: CSV só de acréscimo, com exatamente as colunas `extraido_em, base, orgao, url, arquivo, tamanho_bytes, sha256, data_referencia, modo, execucao, observacao`; `modo` é `automatico` ou `manual`.
- Datas e horas em ISO 8601; `extraido_em` com fuso (`America/Sao_Paulo`); `data_referencia` como `AAAA-MM-DD`.
- Segredos (`DADOS_GOV_CHAVE`) só em `.env`, que está no `.gitignore`; `dados/` também fora do git.
- Agendamento `0 3 1 * *` em `America/Sao_Paulo`, `catchup=False`, uma tarefa por vez.
- Caminho que o gabarito lê: `3. Efforts/TCC/Datasets/<órgão>/AAAA-MM/<arquivo>` no vault.

## Review Focus

- **Fonte fora do ar ou arquivo renomeado:** a sondagem não acha nada; a tarefa daquela base falha com mensagem clara, sem linha no registro, e as outras bases seguem (teste na Task 4).
- **Download interrompido no meio:** nenhum arquivo parcial fica no snapshot e nenhuma linha entra no registro (teste na Task 2).
- **Mesmo nome, hash diferente no mesmo mês:** o arquivo novo ganha sufixo de data e hora; o anterior fica intacto (teste na Task 2).
- **Exportação do Power BI truncada em 150.000 linhas:** a linha do registro leva `observacao = truncado` (teste na Task 7).
- **Vault não montado ou `TCC_VAULT_DATASETS` vazio:** a cópia é pulada com aviso, e a extração continua válida (teste na Task 8).

---

## Estrutura de arquivos

```
tcc-data/
  .gitignore, .env.example, pyproject.toml, README.md
  fontes.yaml                       configuração das bases (Task 3)
  registro/extracoes.csv            registro versionado (Tasks 1 e 5)
  tcc_data/
    __init__.py, __main__.py        CLI (subcomandos crescem por task)
    registro.py                     Extracao, sha256, leitura e acréscimo (Task 1)
    snapshot.py, executar.py        pastas, colisão de nome, fluxo de uma base (Task 2)
    fontes.py                       Fonte e carregamento do YAML (Task 3)
    extratores/__init__.py          ArquivoObtido, ExtracaoFalhou, EXTRATORES (Task 2)
    extratores/arquivo_direto.py    CGU (Task 4)
    extratores/dados_gov.py         PNAE (Task 6)
    extratores/painel_powerbi.py    Painel Correição (Task 7)
    vault.py                        cópia e tabela "Estado atual" (Task 8)
    inventario_cgu.py               inventário das outras bases (Task 10)
  dags/extracao_mensal.py           DAG (Task 9)
  Dockerfile, docker-compose.yml    ambiente (Task 9)
  .github/workflows/ci.yml          CI (Task 1, ampliada na Task 9)
  tests/                            um arquivo por módulo
  dados/                            snapshots (fora do git)
```

---

### Task 1: Esqueleto do pacote, registro de extrações e CI

**Files:**
- Create: `pyproject.toml`, `.gitignore`, `.env.example`, `tcc_data/__init__.py`, `tcc_data/registro.py`, `tests/test_registro.py`, `.github/workflows/ci.yml`

**Interfaces:**
- Produces:
  - `COLUNAS: tuple[str, ...]` com as 11 colunas, na ordem dos Global Constraints.
  - `@dataclass(frozen=True) class Extracao` com um campo por coluna (`tamanho_bytes: int`, os demais `str`; `data_referencia` e `observacao` podem ser `""`).
  - `sha256_arquivo(caminho: Path) -> str` (hex minúsculo, leitura em blocos).
  - `ler(caminho: Path) -> list[Extracao]` (arquivo inexistente devolve `[]`).
  - `acrescentar(caminho: Path, extracao: Extracao) -> None` (cria com cabeçalho se não existir; nunca reescreve linhas).
  - `hash_no_mes(registros: list[Extracao], base: str, mes: str, sha256: str) -> Extracao | None` (`mes` = `AAAA-MM`, comparado com o prefixo de `extraido_em`).

- [ ] **Step 1: Criar `.gitignore` (`.env`, `dados/`, `.tmp/`, `__pycache__/`, `.venv/`, `logs/`), `.env.example` (`DADOS_GOV_CHAVE=`, `TCC_VAULT_DATASETS=`, `TCC_DADOS=`), e `pyproject.toml` com dependências `requests`, `pyyaml`, `selenium`, `openpyxl` e extra `dev` com `pytest`, `responses`, `ruff`.** Este passo vem antes de qualquer `.env` existir.

- [ ] **Step 2: Escrever os testes**

```python
def test_sha256_conhecido(tmp_path):
    f = tmp_path / "a.txt"; f.write_bytes(b"abc")
    assert sha256_arquivo(f) == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"

def test_acrescentar_cria_cabecalho_e_preserva_linhas(tmp_path):
    reg = tmp_path / "extracoes.csv"
    acrescentar(reg, EX1); acrescentar(reg, EX2)
    assert reg.read_text().splitlines()[0] == ",".join(COLUNAS)
    assert ler(reg) == [EX1, EX2]

def test_hash_no_mes():
    assert hash_no_mes([EX1], EX1.base, EX1.extraido_em[:7], EX1.sha256) == EX1
    assert hash_no_mes([EX1], EX1.base, "2027-01", EX1.sha256) is None
```

(`EX1`, `EX2`: duas `Extracao` de exemplo no próprio arquivo de teste, com `extraido_em="2026-12-01T03:00:05-03:00"`.)

- [ ] **Step 3: Rodar e ver falhar** — `pytest tests/test_registro.py -v` → FAIL (módulo inexistente).
- [ ] **Step 4: Implementar `tcc_data/registro.py`** com `csv` da biblioteca padrão, UTF-8, `newline=""`.
- [ ] **Step 5: Rodar** — `pytest tests/test_registro.py -v` → PASS; `ruff check .` → sem erros.
- [ ] **Step 6: CI** — `ci.yml` em `push` e `pull_request`: Python 3.11, `pip install -e .[dev]`, `ruff check .`, `pytest`.
- [ ] **Step 7: Commit (autor)**

```bash
git add .gitignore .env.example pyproject.toml tcc_data tests .github docs
git commit -m "feat: registro de extracoes com sha256 e CI"
```

---

### Task 2: Snapshot e fluxo de extração de uma base

**Files:**
- Create: `tcc_data/snapshot.py`, `tcc_data/executar.py`, `tcc_data/extratores/__init__.py`, `tcc_data/__main__.py`, `tests/test_executar.py`

**Interfaces:**
- Consumes: Task 1 (`Extracao`, `sha256_arquivo`, `ler`, `acrescentar`, `hash_no_mes`); `Fonte` da Task 3 (nos testes, um `Fonte` de exemplo).
- Produces:
  - `@dataclass class ArquivoObtido: caminho: Path; url: str; data_referencia: str = ""; observacao: str = ""`
  - `class ExtracaoFalhou(Exception)`
  - `EXTRATORES: dict[str, Callable[[Fonte, Path, datetime], list[ArquivoObtido]]]` (registrados pelas Tasks 4, 6 e 7; assinatura: `extrair(fonte, pasta_temporaria, agora)`).
  - `pasta_snapshot(raiz: Path, orgao: str, agora: datetime) -> Path` → `raiz/orgao/AAAA-MM`.
  - `caminho_livre(pasta: Path, nome: str, agora: datetime) -> Path` → `pasta/nome`, ou `pasta/<stem>_<AAAAMMDDTHHMMSS><sufixos>` se já existir.
  - `executar_base(fonte: Fonte, raiz: Path, registro: Path, execucao: str, agora: datetime) -> list[Extracao]`
  - CLI: `python -m tcc_data extrair (--base ID | --todas) [--execucao TEXTO] [--registro PATH]` (padrões `cli` e `registro/extracoes.csv`). Toda linha gravada por `executar_base` tem `modo=automatico`, porque foi o script que extraiu; `execucao` distingue a DAG (`run_id`) da linha de comando (`cli`). `modo=manual` só existe nas linhas retroativas da Task 5.

Fluxo de `executar_base`: chama o extrator numa pasta temporária `raiz/.tmp/<base>/`; para cada arquivo obtido calcula o hash; se `hash_no_mes` achar o mesmo hash, registra linha com `observacao="sem mudança"` apontando para o arquivo já existente e apaga o temporário; senão move para `caminho_livre(pasta_snapshot(...))` (preservando subpastas relativas, como `zip/`) e registra. Se o nome ganhou sufixo, `observacao` recebe `extração adicional`. Qualquer exceção do extrator apaga a pasta temporária e repropaga, sem tocar no registro. `arquivo` no registro é relativo à `raiz`.

- [ ] **Step 1: Escrever os testes** (com um extrator falso registrado em `EXTRATORES` via `monkeypatch`)

```python
def test_primeira_extracao_grava_e_registra(tmp_path): ...
    # assert (raiz / "cgu/2026-12/x.csv").exists(); ler(reg)[0].arquivo == "cgu/2026-12/x.csv"
def test_mesmo_hash_no_mes_vira_sem_mudanca(tmp_path): ...
    # segunda chamada: 1 arquivo em disco, 2 linhas, a 2ª com observacao == "sem mudança"
def test_hash_diferente_mesmo_nome_ganha_sufixo(tmp_path): ...
    # arquivo original intacto (mesmo hash de antes); novo em "x_20261201T040000.csv"; observacao == "extração adicional"
def test_falha_no_meio_nao_deixa_rastro(tmp_path): ...
    # extrator grava metade e levanta OSError → nenhum arquivo em cgu/2026-12, registro inexistente, .tmp vazio
```

- [ ] **Step 2: Rodar e ver falhar** — `pytest tests/test_executar.py -v` → FAIL.
- [ ] **Step 3: Implementar** `snapshot.py`, `extratores/__init__.py`, `executar.py` e o subcomando `extrair` em `__main__.py` (argparse; raiz de `TCC_DADOS`, padrão `./dados`; registro em `registro/extracoes.csv`).
- [ ] **Step 4: Rodar** → PASS.
- [ ] **Step 5: Commit (autor)** — `git add tcc_data tests && git commit -m "feat: fluxo de extracao com snapshot imutavel"`

---

### Task 3: Configuração das fontes

**Files:**
- Create: `tcc_data/fontes.py`, `fontes.yaml`, `tests/test_fontes.py`

**Interfaces:**
- Produces: `@dataclass(frozen=True) class Fonte: id: str; orgao: str; tipo: str; ativo: bool; vault: bool; params: dict` e `carregar_fontes(caminho: Path) -> list[Fonte]` (valida `tipo` contra `{"arquivo_direto", "dados_gov", "painel_powerbi"}`, ids únicos; erro claro com o id problemático).

`fontes.yaml` com as seis bases da linha de base, todas `ativo: true`, `vault: true`:

| id | orgao | tipo | params |
|---|---|---|---|
| `ceis` | `cgu` | `arquivo_direto` | `conjunto: ceis`, `sufixo: CEIS` |
| `cnep` | `cgu` | `arquivo_direto` | `conjunto: cnep`, `sufixo: CNEP` |
| `ceaf` | `cgu` | `arquivo_direto` | `conjunto: ceaf`, `sufixo: CEAF` (ZIP `<data>_CEAF.zip`; o CSV dentro é `<data>_Expulsoes.csv`) |
| `cepim` | `cgu` | `arquivo_direto` | `conjunto: cepim`, `sufixo: CEPIM` |
| `pnae_repasses` | `fnde` | `dados_gov` | `nome_conjunto: "Programa Nacional de Alimentação Escolar (PNAE)"`, `recurso_contem: PNAE_Repasses_Alunos_Escolas_Atendidas` |
| `sancoes_sem_procedimento_mec` | `correicao` | `painel_powerbi` | `url: https://centralpaineis.cgu.gov.br/visualizar/corregedorias`, `aba: Analítico`, `tabela: sanções sem procedimento`, `filtro_orgao: Ministério da Educação`, `nome_arquivo: sancoes_sem_procedimento_mec.xlsx` |

Os quatro `arquivo_direto` compartilham `url: https://dadosabertos-download.cgu.gov.br/PortalDaTransparencia/saida/{conjunto}/{data}_{sufixo}.zip` e `dias_sondagem: 15`.

- [ ] **Step 1: Testes** — `test_carrega_seis_bases` (6 fontes, ids acima); `test_tipo_invalido_falha` (`ValueError` com o id no texto); `test_id_duplicado_falha`.
- [ ] **Step 2: FAIL** → **Step 3: implementar** → **Step 4: PASS** (`pytest tests/test_fontes.py -v`).
- [ ] **Step 5: `extrair --todas` passa a iterar `carregar_fontes()` filtrando `ativo`.** Commit (autor): `git add fontes.yaml tcc_data tests && git commit -m "feat: configuracao das fontes"`

---

### Task 4: Extrator `arquivo_direto` (CGU)

**Files:**
- Create: `tcc_data/extratores/arquivo_direto.py`, `tests/test_arquivo_direto.py`

**Interfaces:**
- Consumes: `ArquivoObtido`, `ExtracaoFalhou`, `EXTRATORES` (Task 2), `Fonte` (Task 3).
- Produces: `extrair(fonte: Fonte, pasta: Path, agora: datetime) -> list[ArquivoObtido]`, registrado como `EXTRATORES["arquivo_direto"]`.

Comportamento (substitui `Datasets/baixar.sh`): sonda de `agora` para trás até `dias_sondagem` dias com `GET` e `Range: bytes=0-0` (200 ou 206 = existe; o repositório responde 403 para arquivo inexistente); baixa o ZIP em streaming para `pasta/zip/<nome original>`, extrai o conteúdo em `pasta/`; devolve o ZIP e cada arquivo extraído, com `data_referencia` tirada do nome (`AAAAMMDD` → `AAAA-MM-DD`). Pausa de 2 s entre requisições. Nenhuma data encontrada → `ExtracaoFalhou("<id>: nenhum arquivo nos últimos N dias")`.

- [ ] **Step 1: Testes** (com `responses`; ZIP montado em memória com `zipfile`):
  - `test_acha_data_mais_recente_e_extrai` — 403 para hoje, 206 para ontem → devolve `zip/20261130_CNEP.zip` e `20261130_CNEP.csv`, `data_referencia == "2026-11-30"`.
  - `test_user_agent_honesto` — toda requisição registrada por `responses` tem `User-Agent` começando com `tcc-data/`.
  - `test_nada_encontrado_falha` — 403 em todos os dias → `ExtracaoFalhou`.
- [ ] **Step 2: FAIL** → **Step 3: implementar** (pausa injetável para os testes não dormirem) → **Step 4: PASS**.
- [ ] **Step 5: Verificação real, fora do registro oficial** — `TCC_DADOS=.tmp/dados python -m tcc_data extrair --base cnep --registro .tmp/extracoes.csv` → linha nova em `.tmp/extracoes.csv` e arquivos em `.tmp/dados/cgu/2026-12/`. O registro oficial só recebe linhas depois das retroativas (Task 5).
- [ ] **Step 6: Commit (autor)** — `git add tcc_data tests && git commit -m "feat: extrator arquivo_direto para a CGU"`

---

### Task 5: Registro retroativo e verificação de integridade

**Files:**
- Modify: `registro/extracoes.csv`
- Create: subcomando `verificar` em `tcc_data/__main__.py`, `tests/test_verificar.py`

**Interfaces:**
- Consumes: `ler`, `sha256_arquivo` (Task 1).
- Produces: `verificar(registro: Path, raiz: Path) -> list[str]` (lista de problemas: arquivo ausente ou hash diferente; vazia = tudo certo) e `python -m tcc_data verificar --raiz PATH` (código de saída 1 se houver problema).

- [ ] **Step 1: Teste** — `test_verificar_aponta_hash_divergente` e `test_verificar_ok` com arquivos em `tmp_path`.
- [ ] **Step 2: FAIL** → **Step 3: implementar** → **Step 4: PASS**.
- [ ] **Step 5: Lançar as linhas retroativas** no registro oficial, que ainda deve estar vazio: as 18 linhas da tabela "Registro de obtenção" de `Afazeres TCC.md` e os 4 ZIPs de outubro (hashes no parágrafo "SHA-256 dos ZIPs originais de outubro"). Para todas: `modo=manual`, `execucao=registro retroativo`; `extraido_em` só com a data (`2026-09-08` ou `2026-10-26`); `arquivo` relativo à raiz de `Datasets/` (ex.: `cgu/2026-09/20260905_CEIS.csv`, `correicao/2026-10/tac_mec.xlsx`). `base` usa os ids da Task 3 quando houver; as demais usam o nome do arquivo sem extensão. Nos ZIPs, `observacao="ZIP renomeado ao ser guardado em cgu/2026-10/zip/"`.
- [ ] **Step 6: Copiar os dados antigos para o repositório** — `cp -rn "<vault>/3. Efforts/TCC/Datasets/"{cgu,fnde,correicao} dados/`.
- [ ] **Step 7: Verificação** — `python -m tcc_data verificar --raiz dados` → sem problemas (22 arquivos conferidos). Se algum hash divergir, parar e avisar o autor; não corrigir o registro para bater com o disco.
- [ ] **Step 8: Commit (autor)** — `git add registro tcc_data tests && git commit -m "feat: registro retroativo de setembro e outubro e verificacao"`

---

### Task 6: Extrator `dados_gov` (PNAE)

**Files:**
- Create: `tcc_data/extratores/dados_gov.py`, `tests/test_dados_gov.py`, `tests/fixtures/dados_gov_*.json`

**Interfaces:**
- Consumes: Task 2 e Task 3.
- Produces: `extrair(fonte, pasta, agora) -> list[ArquivoObtido]`, registrado como `EXTRATORES["dados_gov"]`.

API: `https://dados.gov.br/dados/api/publico/conjuntos-dados?nomeConjuntoDados=<nome>&pagina=1` e `.../conjuntos-dados/{id}`, cabeçalho `chave-api-dados-abertos: $DADOS_GOV_CHAVE` (documentação em `https://dados.gov.br/v3/api-docs`). Escolhe o recurso cujo título ou URL contém `recurso_contem` e baixa o arquivo em streaming. Sem chave, ou API sem acesso ao recurso: plano B com o mesmo Chromium headless da Task 7, só na página pública do conjunto, **sem login**. Nada funcionou → `ExtracaoFalhou` com o motivo.

- [ ] **Step 1: Capturar as respostas reais (autor, com a chave no `.env`)** — gravar a resposta da busca e a do detalhe do conjunto em `tests/fixtures/`, sem cabeçalhos de requisição. Conferir que a chave não aparece nos arquivos (`grep -r "$DADOS_GOV_CHAVE" tests/` vazio).
- [ ] **Step 2: Testes** — `test_escolhe_recurso_de_repasses` (a partir das fixtures, devolve `PNAE_Repasses_Alunos_Escolas_Atendidas.txt.gz`); `test_chave_vai_no_cabecalho`; `test_sem_chave_usa_plano_b` (`monkeypatch` do plano B, conferindo que foi chamado).
- [ ] **Step 3: FAIL** → **Step 4: implementar** → **Step 5: PASS**.
- [ ] **Step 6: Verificação real** — `python -m tcc_data extrair --base pnae_repasses` → arquivo em `dados/fnde/2026-12/`.
- [ ] **Step 7: Commit (autor)** — `git add tcc_data tests && git commit -m "feat: extrator dados_gov para o PNAE"`

---

### Task 7: Extrator `painel_powerbi` (Painel Correição)

**Files:**
- Create: `tcc_data/extratores/painel_powerbi.py`, `tests/test_painel_powerbi.py`

**Interfaces:**
- Consumes: Task 2 e Task 3.
- Produces:
  - `extrair(fonte, pasta, agora) -> list[ArquivoObtido]`, registrado como `EXTRATORES["painel_powerbi"]`.
  - `exportacao_truncada(xlsx: Path) -> bool` (procura "Exported data exceeded the allowed volume" nas últimas 20 linhas de cada aba).

Chromium headless local (`--headless=new`), pasta de download = `pasta`; abre `url`, entra na `aba`, aplica `filtro_orgao`, abre o menu da `tabela` e exporta os dados; espera o `data.xlsx` terminar e o renomeia para `nome_arquivo`. `data_referencia` = "dia de referência" exibido no painel, se legível; senão `""`. Truncada → `observacao="truncado"`. Seletores em constantes no topo do módulo, com a data em que foram conferidos.

- [ ] **Step 1: Testes** — `test_detecta_truncamento` e `test_exportacao_completa` com XLSX gerados pelo `openpyxl` no teste.
- [ ] **Step 2: FAIL** → **Step 3: implementar `exportacao_truncada`** → **Step 4: PASS**.
- [ ] **Step 5: Mapear os seletores com o autor** — rodar com `headless=False` e anotar os seletores dos cliques (o Power BI não tem API pública para isso).
- [ ] **Step 6: Verificação real** — `python -m tcc_data extrair --base sancoes_sem_procedimento_mec` → XLSX em `dados/correicao/2026-12/`, sem `truncado` (o recorte do MEC tinha 9.687 linhas em outubro).
- [ ] **Step 7: Commit (autor)** — `git add tcc_data tests && git commit -m "feat: extrator do Painel Correicao via Selenium"`

---

### Task 8: Cópia para o vault e tabela "Estado atual"

**Files:**
- Create: `tcc_data/vault.py`, `tests/test_vault.py`; subcomando `vault` no `__main__.py`

**Interfaces:**
- Consumes: `ler` (Task 1), `carregar_fontes` (Task 3).
- Produces:
  - `copiar_para_vault(registro: Path, raiz: Path, vault: Path | None, fontes: list[Fonte]) -> list[str]` — copia, sem sobrescrever, os arquivos do registro cujas bases têm `vault: true`; copia o próprio registro para `vault/registro_extracoes.csv`; `vault` ausente ou inexistente → devolve `["vault indisponível: cópia pulada"]` sem levantar erro.
  - `atualizar_estado_atual(md: Path, registros: list[Extracao]) -> None` — substitui só a tabela da seção `## Estado atual` de `Datasets.md` (até o próximo `## `) por uma tabela da última extração de cada base: `Base | Arquivo | Tamanho | Data de referência | Extraído em | Modo`.

- [ ] **Step 1: Testes** — `test_copia_so_bases_do_vault`; `test_nao_sobrescreve_no_vault`; `test_vault_ausente_pula_com_aviso`; `test_estado_atual_troca_so_a_secao` (texto antes e depois da seção intacto).
- [ ] **Step 2: FAIL** → **Step 3: implementar** → **Step 4: PASS**.
- [ ] **Step 5: Verificação real** — `TCC_VAULT_DATASETS=<vault>/3.\ Efforts/TCC/Datasets python -m tcc_data vault` → arquivos de dezembro no vault e tabela atualizada em `Datasets.md`.
- [ ] **Step 6: Commit (autor)** — `git add tcc_data tests && git commit -m "feat: copia para o vault"`

---

### Task 9: Airflow em Docker e DAG mensal

**Files:**
- Create: `Dockerfile`, `docker-compose.yml`, `dags/extracao_mensal.py`, `tests/test_dag.py`, `README.md`
- Modify: `.github/workflows/ci.yml`

**Interfaces:**
- Consumes: `carregar_fontes`, `executar_base`, `copiar_para_vault`, `atualizar_estado_atual`.
- Produces: DAG `extracao_mensal`.

DAG: `schedule="0 3 1 * *"`, fuso `America/Sao_Paulo`, `start_date=2026-12-01`, `catchup=False`, `max_active_runs=1`, `max_active_tasks=1`, `retries=2`, `retry_delay=10 min`. Uma tarefa por fonte ativa (geradas ao ler `fontes.yaml`), chamando `executar_base(..., execucao=<run_id>)` com `modo=automatico`; ao fim, a tarefa `vault` com `trigger_rule="all_done"`, para copiar mesmo se uma base falhar.

Imagem: `apache/airflow` mais Chromium, chromedriver e o pacote (`pip install -e .`). Compose: um serviço `airflow` com `airflow standalone`, `restart: "no"`, porta 8080, volumes `./dags`, `./dados`, `./registro`, `./fontes.yaml`, o `AIRFLOW_HOME` persistido e o vault (`${TCC_VAULT_DATASETS}` montado em `/vault`), `env_file: .env`.

- [ ] **Step 1: Teste** — `test_dag_carrega` (com `pytest.importorskip("airflow")`): `DagBag` sem erros, `extracao_mensal` com 6 tarefas de base mais `vault`, `catchup is False`.
- [ ] **Step 2: Implementar a DAG, o Dockerfile e o compose.**
- [ ] **Step 3: CI** — novo job que faz `docker build` e roda `pytest tests/test_dag.py` dentro da imagem.
- [ ] **Step 4: Verificação real** — `docker compose up -d`; abrir `localhost:8080`; disparar `extracao_mensal` à mão; as 6 tarefas e o `vault` verdes; `python -m tcc_data verificar --raiz dados` sem problemas; `docker compose down`.
- [ ] **Step 5: README** — como subir, como disparar, onde ver o registro, e o lembrete de ligar o ambiente todo dia 1º.
- [ ] **Step 6: Commit (autor)** — `git add Dockerfile docker-compose.yml dags tests README.md .github && git commit -m "feat: DAG mensal no Airflow em Docker"`

---

### Task 10: Inventário das outras bases da CGU

**Files:**
- Create: `tcc_data/inventario_cgu.py`, `inventario/candidatas_cgu.yaml`, `tests/test_inventario_cgu.py`; subcomando `inventario-cgu`

**Interfaces:**
- Consumes: a sondagem da Task 4 (extrair a função de sondagem para reuso, sem duplicar).
- Produces: `inventariar(candidatas: list[dict], agora: datetime) -> list[dict]` e `python -m tcc_data inventario-cgu --saida inventario/cgu_AAAA-MM-DD.csv` com as colunas `conjunto, padrao, disponivel, data_arquivo, tamanho_bytes, url`.

`candidatas_cgu.yaml` lista os conjuntos do repositório de arquivos da CGU com o padrão de data de cada um (`diario` `AAAAMMDD`, `mensal` `AAAAMM`, `anual` `AAAA`), montado a partir da documentação pública do Portal da Transparência, **sem acessar as páginas protegidas pelo CAPTCHA**. Tamanho pelo cabeçalho `Content-Range` da requisição `Range: bytes=0-0`; nada é baixado por inteiro.

- [ ] **Step 1: Testes** — `test_tamanho_pelo_content_range` (206 com `Content-Range: bytes 0-0/208552` → `208552`); `test_indisponivel_registrado` (403 em tudo → `disponivel=False`).
- [ ] **Step 2: FAIL** → **Step 3: implementar** → **Step 4: PASS**.
- [ ] **Step 5: Rodar e entregar a lista ao autor**, que escolhe o que ativar. Bases novas entram no `fontes.yaml` com `ativo: false` e `vault: false`.
- [ ] **Step 6: Commit (autor)** — `git add tcc_data tests inventario && git commit -m "feat: inventario das bases da CGU"`
