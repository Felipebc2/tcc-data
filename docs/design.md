# tcc-data: desenho atual

Este documento descreve o sistema como ele está hoje: o que faz, como está organizado, que garantias
oferece e quais são os limites conhecidos. O desenho e o plano originais, de 02/12/2026, estão em
[`history/`](history/).

## 1. Propósito e escopo

O `tcc-data` obtém todo mês as bases de dados abertos usadas no TCC, registra a procedência de cada
arquivo (origem, data, tamanho e SHA-256) e guarda cada versão sem nunca alterá-la. O registro
permite afirmar, para qualquer análise, exatamente qual arquivo foi usado e de onde ele veio.

O escopo se limita a fontes federais:

| Base (id) | Órgão | Fonte |
|---|---|---|
| `ceis`, `cnep`, `ceaf`, `cepim` | CGU | repositório de arquivos do Portal da Transparência |
| `pnae_repasses` | FNDE | Plataforma Antonieta de Barros, listada no dados.gov.br |
| `sancoes_sem_procedimento_mec` | CGU | Painel Correição em Dados (Power BI) |

Transformação e carga ficam fora do escopo; o sistema cobre só a extração.

## 2. Arquitetura

```mermaid
flowchart TD
  A[Airflow: dia 1, 03:00] --> B[cguExtraction]
  A --> C[fndeExtraction]
  A --> D[correicaoExtraction]
  B --> E[runner: snapshot, SHA-256, registro]
  C --> E
  D --> E
  E --> F[vault: cópia e Estado atual]
```

- **Pacote `tcc_data`.** Toda a lógica fica em funções Python comuns, usáveis pela linha de comando
  (`python -m tcc_data`) e pelo Airflow.
- **Airflow 3.3.2** (`airflow standalone`) num único contêiner Docker, com Chromium e chromedriver
  para o Selenium. O Airflow só agenda e chama as funções do pacote.
- **Configuração das fontes** em `sources.yaml`: para cada base, `id`, `agency`, `type` (o
  extrator), `active`, `vault` e os parâmetros do extrator. O campo `agency` decide em qual DAG a
  base entra.

| Módulo | Papel |
|---|---|
| `sources.py` | lê `sources.yaml` |
| `runner.py` | executa uma fonte: extrai numa pasta temporária, calcula o hash, decide e grava |
| `snapshot.py` | caminhos imutáveis dos snapshots |
| `registry.py` | registro CSV, cálculo de SHA-256 e trava de arquivo |
| `extractors/` | `directFile` (CGU), `dadosGov` (PNAE), `powerBiPanel` (painel) |
| `browser.py` | Chromium pelo Selenium, invisível por padrão |
| `vault.py` | cópia para o vault e tabela "Estado atual" |
| `dagBuilder.py` | monta as três DAGs |

## 3. DAGs

Uma DAG por portal, todas montadas pela mesma função (`buildDag`):

| DAG | Bases |
|---|---|
| `cguExtraction` | `ceis`, `cnep`, `ceaf`, `cepim` |
| `fndeExtraction` | `pnae_repasses` |
| `correicaoExtraction` | `sancoes_sem_procedimento_mec` |

- Agenda `0 3 1 * *` no fuso `America/Sao_Paulo`, `catchup=False`, uma execução e uma tarefa por vez,
  duas novas tentativas com dez minutos de intervalo, ativa ao ser criada.
- Início em 02/12/2026: a extração de dezembro de 2026 já foi feita pela DAG anterior,
  `extracao_mensal`, e a primeira execução das DAGs atuais é em 01/01/2027.
- Uma tarefa por base ativa do portal. No fim, a tarefa `vault` roda mesmo que alguma base falhe
  (`trigger_rule="all_done"`), e a tarefa `anySourceFailed` deixa a execução vermelha se alguma
  falhou. Um portal sem base ativa gera uma DAG vazia, em vez de uma DAG que falharia todo mês.
- Com `catchup=False`, ligar o ambiente depois do dia 1º dispara uma única vez a execução perdida
  mais recente, nunca uma cascata de meses.

## 4. Extratores

**`directFile` (CGU).** O repositório guarda só o arquivo mais recente de cada cadastro, com a data no
nome (`<AAAAMMDD>_<SUFIXO>.zip`); datas que não existem respondem 403. O extrator sonda a data de
hoje e volta até `probeDays` dias (15), com requisições de um byte (`Range: bytes=0-0`) e pausa de
2 s entre elas. Ao achar o arquivo, guarda o ZIP original em `zip/` e extrai o conteúdo ao lado,
recusando caminhos absolutos ou com `..`. A data de referência é a do nome do arquivo. Detalhe da
fonte: o ZIP do CEAF se chama `<data>_CEAF.zip`, mas o CSV dentro dele é `<data>_Expulsoes.csv`.

**`dadosGov` (PNAE).** Três rotas, nesta ordem; cada falha passa à seguinte:

1. endereço direto do artefato no FNDE (`fndeProduct: 82`), a mesma requisição que o botão
   "Exportar artefato" da página pública faz; não é documentado, e a observação do registro diz
   isso;
2. API do dados.gov.br com a chave `DATA_GOV_API_KEY` (na prática, a API devolve como link uma
   página do FNDE, não o arquivo);
3. página pública aberta pelo Selenium, sem login.

Só o arquivo de repasses (`PNAE_Repasses_Alunos_Escolas_Atendidas`) é baixado.

**Medição mensal da API.** Com a chave configurada, toda extração do PNAE consulta a API, qualquer
que seja a rota que entregou o arquivo, e confere se o link do recurso devolve o arquivo ou uma
página. O resultado vai para a `observacao` do registro (`API do dados.gov.br: entrega o arquivo`,
`... link é página, não o arquivo` ou `... falhou (<motivo>)`). É uma medição de acessibilidade da
via oficial, repetida todo mês. Em 02/12/2026 o link era uma página HTML.

**`powerBiPanel` (Painel Correição).** O Selenium abre o painel, vai à aba "Analítico", aplica o
filtro "Ministério da Educação" na tabela "Sanções não associadas a procedimentos" e exporta. O
rodapé da planilha é lido para conferir o filtro aplicado e o aviso de limite de exportação
(150.000 linhas); com o aviso, a linha do registro recebe `truncado`. A data de referência é o "dia
de referência" exibido no painel.

## 5. Snapshots e registro

**Snapshots.** Cada arquivo vai para `<raiz>/<orgao>/AAAA-MM/` (mês da extração), com o nome original
da fonte. Nada é sobrescrito: se o nome já existe, o novo ganha data e hora (`_AAAAMMDDTHHMMSS`) e,
se preciso, `_2`, `_3`. O download acontece numa pasta temporária, apagada no fim, para que um
download interrompido não deixe resto.

**Registro.** `registro/extracoes.csv`, só com acréscimo de linhas, uma por arquivo, com 11 colunas:

| Coluna | Conteúdo |
|---|---|
| `extraido_em` | data e hora da extração, ISO 8601 com fuso |
| `base` | id da base em `sources.yaml` |
| `orgao` | órgão (pasta do snapshot) |
| `url` | origem do arquivo |
| `arquivo` | caminho relativo à raiz dos dados |
| `tamanho_bytes` | tamanho |
| `sha256` | hash do arquivo |
| `data_referencia` | data do dado declarada pela fonte |
| `modo` | `automatico` ou `manual` |
| `execucao` | id da execução do Airflow, `cli` ou `registro retroativo` |
| `observacao` | `sem mudança`, `extração adicional`, `truncado`, rota usada, resultado da API do dados.gov.br |

Regras do mês: a versão do mês é a primeira extração bem-sucedida. Uma extração posterior com o
mesmo hash gera só uma linha `sem mudança`, sem guardar o arquivo de novo. Com hash diferente, o
arquivo novo fica ao lado e a linha recebe `extração adicional`. As extrações de setembro e outubro
de 2026, anteriores ao sistema, foram lançadas com `modo = manual` e
`execucao = registro retroativo`, com os hashes anotados na época.

**Trava.** As três DAGs podem rodar ao mesmo tempo e escrevem no mesmo registro e na mesma nota do
vault. A gravação no registro e toda a etapa do vault passam por uma trava exclusiva de arquivo
(`registro/.lock`, com `fcntl.flock`). A leitura do registro que decide `sem mudança` e
`extração adicional` fica fora da trava; isso é seguro porque cada base pertence a uma única DAG.

## 6. Vault, verificação e integração contínua

- **Vault.** A tarefa `vault` (ou `python -m tcc_data vault`) copia, sem sobrescrever, os arquivos das
  bases com `vault: true` para `Datasets/<orgao>/AAAA-MM/`, copia o registro como
  `registro_extracoes.csv` e regenera a tabela "Estado atual" de `Datasets.md`.
- **Verificação.** `python -m tcc_data verify --root <pasta>` recalcula o SHA-256 de cada arquivo do
  registro e aponta arquivo ausente ou hash diferente; funciona em `dados/` e na cópia do vault.
- **Integração contínua** (GitHub Actions, a cada push): lint (`ruff`), testes (`pytest`), construção
  da imagem Docker e testes das DAGs dentro dela. Os testes de rede usam respostas HTTP gravadas
  (biblioteca `responses`); as do dados.gov.br são respostas reais da API, capturadas em 02/12/2026.
  Um teste valida o formato do registro versionado.

## 7. Configuração e operação

Variáveis de ambiente (no `.env`, fora do git):

| Variável | Uso | Padrão |
|---|---|---|
| `DATA_GOV_API_KEY` | chave da API do dados.gov.br | sem chave: rotas 1 e 3 do PNAE |
| `TCC_DATA_DIR` | raiz dos dados brutos | `dados/` |
| `TCC_VAULT_DIR` | pasta `Datasets` do vault para a cópia | `/vault` no contêiner |
| `TCC_VAULT_HOST_DIR` | pasta `Datasets` no computador, montada em `/vault` | pasta do vault do TCC |
| `TCC_SOURCES` | arquivo de fontes | `sources.yaml` |
| `TCC_USER_AGENT` | identificação das requisições | `tcc-data/0.1 (pesquisa academica, IDP)` |
| `TCC_SHOW_BROWSER` | `1` mostra o navegador do Selenium | invisível |

Comandos (`make` sozinho lista todos):

| Comando | Função |
|---|---|
| `make up` / `make down` / `make restart` | liga, desliga, reinicia o Airflow (sem reconstruir a imagem) |
| `make build` | reconstrói a imagem, necessário depois de mudar código ou dependências |
| `make status` / `make health` | diz se o Airflow está ligado; mostra o JSON de saúde |
| `make logs` / `make runs` | acompanha os logs; lista as execuções das três DAGs |
| `make watch` | extração com o navegador visível, numa pasta temporária, sem tocar no registro |
| `make backup` | `verify` e um zip por mês em `backup/`, para a cópia manual externa |
| `make setup` / `make test` | cria a `.venv`; roda testes e lint |

A interface do Airflow responde só em `127.0.0.1:8080`, com usuário `admin` e senha `admin`.

## 8. Acesso às fontes

- Toda requisição se identifica como `tcc-data/0.1 (pesquisa academica, IDP)`, inclusive no
  navegador. Nada se passa por navegador comum ou por pessoa.
- Nada contorna CAPTCHA, firewall de aplicação, limite de acesso ou login. Um bloqueio vira falha
  registrada.
- As requisições são sequenciais e com pausa. Em 02/12/2026, cerca de 200 sondagens seguidas ao
  repositório da CGU (inventário de outras bases) fizeram o repositório exigir CAPTCHA; o
  inventário foi interrompido, e o bloqueio expirou sozinho. O comando de inventário foi removido
  depois, com o escopo restrito às seis bases. A extração mensal faz cerca de dez
  requisições.

## 9. Limitações conhecidas

- **O ambiente só roda quando é ligado.** Um mês sem ligar é um mês perdido para a CGU, que guarda só
  a versão mais recente. Não houve extração em novembro de 2026 por esse motivo.
- **Rota não documentada do FNDE**, que pode mudar sem aviso (há duas rotas de reserva).
- **Painel Power BI:** a exportação não se reproduz byte a byte (duas exportações iguais dão hashes
  diferentes), o limite de 150.000 linhas só é detectado pelo rodapé, e uma mudança visual no painel
  quebra os seletores do Selenium.
- **Mesmo nome, conteúdo diferente:** a CGU substitui no mesmo dia o arquivo de mesma data (o
  `20261202_CEIS.zip` mudou de tamanho entre 13:01 e 13:37 de 02/12/2026). Só o hash identifica o
  conteúdo.
- **Arquivos brutos fora do git.** O registro prova a integridade, mas não recupera um arquivo
  perdido; por isso o `make backup`.

## 10. Principais trade-offs

| Escolha | Ganho | Custo |
|---|---|---|
| Registro em CSV versionado | legível, com diferenças visíveis no git, sem infraestrutura | sem transações; exige trava e teste de formato |
| Deduplicação só dentro do mês | cada pasta de mês é completa sozinha | arquivo igual em meses diferentes ocupa espaço de novo |
| Uma trava global | simples e suficiente para uma rotina mensal | as DAGs esperam umas pelas outras |
| Airflow standalone local, ligado à mão | leve, sem servidor | não é configuração de produção; meses podem ser perdidos |
| Respostas HTTP gravadas nos testes | testes rápidos, sem rede, repetíveis | não detectam mudança na fonte (a execução mensal detecta) |
| Código em inglês, dados em português | registro idêntico ao citado no TCC | mistura de idiomas entre código e colunas |

## 11. Histórico

- **02/12/2026, manhã e início da tarde.** Desenho aprovado e implementado em dez tarefas, cada uma
  com implementação, revisão independente e correções ([`history/`](history/)).
- **02/12/2026.** Primeira extração automática, a execução `scheduled__2026-12-01T06:00:00+00:00`,
  disparada pelo próprio agendador ao ligar o ambiente, sem disparo manual. O PNAE saiu idêntico byte
  a byte à coleta manual de outubro.
- **02/12/2026, tarde.** Nomes do código traduzidos para o inglês, a DAG única separada em três (uma
  por portal), trava no registro, comandos `make` e variáveis de ambiente em inglês, `make watch` e
  `make backup`, e a auditoria de simplificação (inventário da CGU removido, ajudantes de download
  e espera compartilhados, medição mensal da API do dados.gov.br no PNAE).
