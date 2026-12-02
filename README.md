# tcc-data

Extração mensal e reprodutível das bases abertas usadas no TCC. Cada arquivo baixado recebe um
hash SHA-256, vai para um snapshot imutável em `dados/<orgao>/AAAA-MM/` e ganha uma linha no
registro `registro/extracoes.csv`. Ao fim, os arquivos e o registro são copiados para o vault do
Obsidian (`3. Efforts/TCC/Datasets/`). As fontes ficam em `sources.yaml`.

O código (módulos, funções, mensagens, comandos) está em inglês, em camelCase; os dados gravados
(colunas do registro, ids das bases, pastas, textos de `observacao`) continuam em português.

## Ambiente automático (Airflow em Docker)

```bash
make up        # sobe o Airflow (constrói a imagem só na primeira vez)
make build     # reconstrói a imagem depois de mudar código, Dockerfile ou dependências
make watch     # abre o navegador e mostra o Selenium extraindo o painel (em .tmp, sem tocar no registro)
make backup    # um zip por mês dos dados em backup/, para a cópia manual no Drive
make status    # diz se o Airflow está ligado ("Airflow: up (healthy)") ou desligado
make down      # desliga ao terminar
make           # lista todos os comandos
```

Há uma DAG por portal, todas às 03:00 (horário de Brasília) do dia 1º de cada mês, com uma
tarefa por fonte ativa daquele portal e, no fim, a tarefa `vault`:

| DAG | Portal | Bases |
|---|---|---|
| `cguExtraction` | Portal da Transparência (CGU) | ceis, cnep, ceaf, cepim |
| `fndeExtraction` | FNDE (dados.gov.br) | pnae_repasses |
| `correicaoExtraction` | Painel Correição (CGU) | sancoes_sem_procedimento_mec |

As três começam em 02/12/2026 (a execução de dezembro já foi feita pela antiga DAG
`extracao_mensal`), então a primeira execução delas é a de 01/01/2027. Elas podem rodar ao mesmo
tempo: o acréscimo ao registro e a etapa do vault esperam uma trava exclusiva
(`registro/.lock`). **Ligue o ambiente todo dia 1º** (ou no primeiro dia em que puder, no mesmo
mês): se o horário já passou, a execução perdida do mês dispara sozinha logo que o Airflow sobe.
Não é preciso disparar à mão; uma execução manual (botão *Trigger* na interface) cria uma execução
extra, que só deve ser usada para repetir uma extração. Execução vermelha quer dizer que ao menos
uma base falhou (a tarefa `anySourceFailed` fica vermelha e a `vault` copia o resto): veja na grade
de tarefas qual foi.

- Interface: <http://localhost:8080>, usuário admin, senha admin (só local: a porta só escuta em
  127.0.0.1).
- Pela linha de comando: `make runs` (execuções das três DAGs) e
  `docker compose exec airflow airflow tasks states-for-dag-run cguExtraction <run_id>`.
- `make health` mostra o JSON de saúde do Airflow; `make logs` acompanha os logs.
- O vault é montado em `/vault`; por padrão, a pasta Datasets do vault do TCC. Para outra pasta, defina
  `TCC_VAULT_HOST_DIR` no `.env` (caminho no host); a pasta tem de existir, senão a subida falha.
- A chave da API do dados.gov.br, quando houver, vai no `.env` como `DATA_GOV_API_KEY=...`. O
  PNAE é baixado primeiro pelo endereço direto do FNDE (`fndeProduct` em `sources.yaml`); se falhar,
  pela API (com chave) e, por fim, pela página pública (plano B). Com a chave, toda extração também
  confere se a API entrega o arquivo e anota o resultado na `observacao` do registro.

## Registro e verificação

O registro `registro/extracoes.csv` só recebe linhas novas (nunca é reescrito). Para conferir se
todos os arquivos registrados existem e têm o hash anotado:

```bash
.venv/bin/python -m tcc_data verify --root dados
```

A cópia do vault se confere do mesmo jeito:
`.venv/bin/python -m tcc_data verify --root "<vault>/3. Efforts/TCC/Datasets"`.

## Uso manual (sem Airflow)

```bash
make setup                                          # cria a .venv
make test                                           # testes e lint
.venv/bin/python -m tcc_data extract --base ceis    # ou --all
.venv/bin/python -m tcc_data vault                  # copia para o vault (TCC_VAULT_DIR)
```

## Inventário da CGU

`inventario/` guarda o levantamento de 02/12/2026: o catálogo oficial do Portal da Transparência
(`catalogo_portal_2026-12-02.csv`, extraído da página "download-de-dados", com slug, título e
frequência de atualização), a lista de candidatas e o resultado parcial da sondagem. O comando que
fez a sondagem foi removido quando o escopo ficou restrito às seis bases atuais; ele continua no
histórico do git.

## Cópia de segurança

`make backup` confere os hashes (`verify`) e grava em `backup/` (fora do git) um zip por mês,
`tcc-data_AAAA-MM.zip`, com os arquivos brutos do mês na mesma estrutura do vault
(`<orgao>/AAAA-MM/...`), uma cópia do registro e um `SHA256SUMS.txt`. Depois de baixar um zip,
`sha256sum -c SHA256SUMS.txt` (na pasta extraída) confere os arquivos.

## Documentação

- [`docs/design.md`](docs/design.md): arquitetura, decisões, limitações e trade-offs atuais.
- [`docs/history/`](docs/history/): o desenho e o plano de implementação originais (02/12/2026),
  mantidos como registro histórico, com os nomes de código da época.
