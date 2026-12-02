#nota #tcc #projeto-capstone #dados

# Extração automatizada das bases: documento de desenho

> **Nota (02/12/2026):** os nomes do código foram traduzidos para o inglês em camelCase (por
> exemplo `fontes.yaml` → `sources.yaml`, `verificar` → `verify`) e a DAG `extracao_mensal` foi
> dividida em uma DAG por portal (`cguExtraction`, `fndeExtraction`, `correicaoExtraction`). Os
> dados gravados não mudaram. Este documento é histórico: os nomes abaixo são os da época.

Desenho acordado com o autor em 02/12/2026. Quando o repositório próprio existir, este documento
vai para `docs/` dele, e esta nota passa a ser uma cópia.

## Intenção

O TCC precisa dizer com clareza **quando e como** cada base foi obtida. Hoje isso está num registro
manual (seção "Registro de obtenção" de [[Afazeres TCC]]), preenchido à mão a cada download. O
objetivo é que, a partir de dezembro de 2026, a extração rode sozinha todo dia 1º, calcule o
SHA-256 de cada arquivo e registre a extração sem intervenção.

Três razões sustentam isso:

1. **Procedência rastreável.** O Capítulo 3 vai descrever a extração com um diagrama, e cada nota
   do gabarito precisa apontar para um arquivo identificado por data e hash.
2. **Novas versões das bases.** O objetivo específico 4 verifica se as versões seguintes das bases
   passam pelo mesmo pipeline e mantêm a nota. Sem coleta periódica, não há versões seguintes.
3. **Base do Capstone II.** O mesmo ambiente (Airflow) vai orquestrar o pipeline de tratamento
   com práticas de DataOps. A extração é a primeira parte dele.

## Objetivos

- Extrair todo dia 1º as seis bases da linha de base: CEIS, CNEP, CEAF e CEPIM (CGU); repasses do
  PNAE (FNDE, via dados.gov.br); e sanções sem procedimento do MEC (Painel Correição em Dados).
- Para cada arquivo extraído, calcular o SHA-256 e acrescentar uma linha a um registro de
  extrações versionado no repositório.
- Lançar no mesmo registro as extrações de setembro e outubro de 2026, marcadas como manuais.
- Permitir acrescentar bases editando só um arquivo de configuração, sem mexer no código, para
  ampliar a amostra com outras bases do repositório de arquivos da CGU.
- Copiar os arquivos novos e o registro para o vault, onde o gabarito já lê as bases.
- Verificar o código a cada push com GitHub Actions.

## Fora do escopo (por agora)

- Transformação e carga das bases. É o Capstone II, e a escolha entre ETL e TL ainda está aberta.
- Execução em nuvem. Fica para o Capstone II (ver "Capstone II" em [[Afazeres TCC]]).
- Aplicar o gabarito automaticamente às bases novas.
- Analisar as bases novas da CGU. A extração só as coleta e inventaria.

## O que tornaria isso um fracasso, mesmo funcionando

- **Contornar controles de acesso**: driblar CAPTCHA, trocar de IP para escapar de limite, se
  passar por usuário humano. Se uma fonte bloquear, o caminho é a rota oficial (chave de API) ou o
  pedido por e-mail ou Fala.BR, e o bloqueio vira achado de pesquisa.
- **Registro que diz algo que não aconteceu**: lançar as extrações antigas como automáticas.
- **Alterar um arquivo bruto** depois de extraído, ou sobrescrever um snapshot anterior. O dado
  bruto é a linha de base e precisa ficar idêntico ao que a fonte entregou.
- **Segredo no git**: token do dados.gov.br ou chave de API versionados.

## Restrições

- **Máquina local.** Roda no notebook do autor (16 núcleos, 15 GB de RAM, Docker Compose 5.6), que
  pode estar desligado no dia 1º.
- **O repositório da CGU guarda só o arquivo mais recente.** Em 02/12/2026, o CNEP só existia com a
  data do próprio dia; as datas anteriores davam 403. Uma execução atrasada não perde o mês, mas
  pega a versão do dia em que rodar. A data real de cada arquivo precisa ir para o registro.
- **Acesso testado em 02/12/2026:**

  | Fonte | Situação | Rota |
  |---|---|---|
  | `dadosabertos-download.cgu.gov.br` | baixa com identificação honesta, sem fingir navegador | download direto |
  | `portaldatransparencia.gov.br` (site) | desafio de CAPTCHA (AWS WAF) contra robôs | não usar |
  | `api.portaldatransparencia.gov.br` | 403 sem chave | chave gratuita por cadastro com e-mail |
  | `dados.gov.br` (API) | 401 sem token | token gerado no perfil gov.br |
  | `centralpaineis.cgu.gov.br` (Power BI) | sem restrição declarada | Selenium pela interface |

- **Exportação do Power BI limitada a 150.000 linhas**, com aviso só no rodapé da planilha.
- **Caminho das bases.** O `Gabarito/aplicar_gabarito.py` lê `Datasets/<órgão>/AAAA-MM/<arquivo>`
  (por exemplo, `cgu/2026-10/20261026_CNEP.csv`). A cópia para o vault mantém essa convenção.
- **Datas em ISO 8601**, como no gabarito.

## Abordagens consideradas

| Abordagem | Ganho | Custo | Escolha |
|---|---|---|---|
| Airflow + Selenium em Docker, local | serve aos dois Capstones; histórico de execuções e nova tentativa automática; argumento de DataOps | vários contêineres; depende da máquina ligada | **escolhida** |
| Scripts Python com systemd timer | leve | sem histórico nem nova tentativa; o Capstone II reconstruiria isso | descartada |
| Coleta no GitHub Actions (nuvem) | roda com o notebook desligado | arquivos grandes e Power BI no CI dão trabalho; dispensa o Airflow | descartada |

Papel do GitHub Actions, também escolhido entre três opções: **o Airflow agenda e recupera
execuções perdidas, e o Actions só verifica o código a cada push.** Disparar o Airflow pelo
Actions, com um runner local, criaria dois agendadores, e o GitHub cancela o job depois de 24 h
com a máquina desligada.

## Decisões do autor

- Airflow, Selenium e Docker, rodando na máquina do autor.
- A lógica fica em scripts Python simples, que o Airflow só chama, para o ambiente ficar leve e os
  scripts poderem rodar também fora do Airflow.
- Agendamento todo dia 1º.
- Repositório próprio, criado pelo autor, fora do vault: `tcc-data`.
- Os dados são baixados para o repositório (fora do git) e copiados para o vault.
- O registro de extrações é versionado no repositório e copiado para o vault.
- CGU: o `baixar.sh` vira um extrator com nome melhor e lista de bases configurável. O passo
  seguinte é inventariar as outras bases do repositório de arquivos da CGU para ampliar a amostra.
- PNAE: tentar a API do dados.gov.br; se não der, scraping com Selenium.
- Painel Correição: scraping com Selenium.

## Desenho

```mermaid
flowchart TD
  A[Airflow: dia 1] --> B[Arquivo direto: CGU]
  A --> C[dados.gov.br: PNAE]
  A --> D[Selenium: Painel]
  B --> E[SHA-256 e registro]
  C --> E
  D --> E
  E --> F[Cópia para o vault]
```

**Configuração das fontes (proposta).** Um arquivo `fontes.yaml` lista cada base com: um
identificador, o órgão, o tipo de extrator (`arquivo_direto`, `dados_gov` ou `painel_powerbi`), os
parâmetros do extrator (URL ou padrão de URL, conjunto e recurso, filtros do painel) e um campo
`ativo`. Acrescentar uma base da CGU é acrescentar um bloco nesse arquivo.

**Extratores (proposta).** Um módulo Python por tipo, cada um com uma função que recebe a
configuração de uma base, baixa para a pasta do snapshot e devolve os arquivos obtidos:

- `arquivo_direto`: generaliza o `baixar.sh`. Sonda a data do arquivo, baixa o ZIP, guarda o ZIP
  original e extrai o conteúdo. Downloads em sequência, com pausa entre requisições.
- `dados_gov`: usa a API do dados.gov.br com o token para achar o link do recurso e baixa o
  arquivo. Só o recurso que o gabarito usa (`PNAE_Repasses_Alunos_Escolas_Atendidas`), não o
  demonstrativo de 213 MB. Se a API não der acesso ao recurso, abre a página pública do conjunto
  no Selenium, **sem login** com a conta gov.br do autor (decisão do Claude, a conferir:
  automatizar o login pessoal, possivelmente com verificação em duas etapas, seria se passar por
  usuário humano). Se a página pública não bastar, a falha vira achado de pesquisa.
  **Ordem das rotas do PNAE (decisão do autor, 02/12/2026):** 1) endereço direto do artefato do
  FNDE (`.../plataforma-antonieta-de-barros-api/products/data-products/82/artifact`, parâmetro
  `produto_fnde`), o mesmo que o botão "Exportar artefato" chama; não é documentado, e o autor aceitou
  usá-lo por ser a requisição que qualquer visitante faz (User-Agent honesto, sem contornar nada);
  2) API do dados.gov.br, com chave; 3) página pública no Selenium. Cada rota que falha passa à
  seguinte. O nome do arquivo vem do `Content-Disposition` (só o nome base) e tem de casar com
  `recurso_contem`. A data de referência fica vazia na rota direta: o `updatedAt` dos metadados
  não é a data "Arquivo atualizado em" da página.
- `painel_powerbi`: abre o painel no Selenium, aplica os filtros da configuração, exporta e
  renomeia o `data.xlsx` com um nome descritivo. Na linha de base, só a exportação
  `sancoes_sem_procedimento_mec` (Analítico, sanções sem procedimento, filtro Ministério da
  Educação). Se a planilha trouxer o aviso de limite de linhas,
  registra a observação "truncado".

**Identificação.** Todas as requisições se identificam como o projeto de pesquisa, por exemplo
`tcc-extracao/<versão> (pesquisa acadêmica, IDP)`, sem e-mail pessoal no código.

**Snapshots.** Cada execução grava em `<órgão>/AAAA-MM/`, pelo mês da execução, com o nome original
do arquivo da fonte. Arquivo bruto nunca é alterado nem sobrescrito. Se o arquivo do mês já existir
com o mesmo hash, a extração registra "sem mudança" e não baixa de novo.

**Registro de extrações (proposta).** Um CSV só de acréscimo, versionado, com uma linha por
arquivo:

| Coluna | Conteúdo |
|---|---|
| `extraido_em` | data e hora da extração, ISO 8601 com fuso |
| `base` | identificador da base no `fontes.yaml` |
| `orgao` | órgão publicador |
| `url` | endereço de onde o arquivo veio |
| `arquivo` | caminho relativo, como `cgu/2026-12/20261201_CNEP.csv` |
| `tamanho_bytes` | tamanho do arquivo |
| `sha256` | hash do arquivo |
| `data_referencia` | data do dado declarada pela fonte (no nome do arquivo ou na página) |
| `modo` | `automatico` ou `manual` |
| `execucao` | identificador da execução do Airflow, ou `registro retroativo` |
| `observacao` | truncado, sem mudança, aviso da fonte etc. |

As linhas de setembro e outubro de 2026 saem da tabela "Registro de obtenção" de [[Afazeres TCC]],
com `modo = manual` e `execucao = registro retroativo`. Os ZIPs originais de outubro da CGU também
entram: os hashes estão no parágrafo "SHA-256 dos ZIPs originais de outubro" de [[Afazeres TCC]],
logo depois dos achados de acesso. Esses ZIPs foram guardados em `cgu/2026-10/zip/`; a
`observacao` registra isso. O ZIP do CEAF se chama `<data>_CEAF.zip` na fonte (por exemplo,
`20261026_CEAF.zip`); só o CSV dentro dele é que se chama `<data>_Expulsoes.csv`. As linhas de
setembro têm só a data, sem hora, e entram assim.

**Segunda extração no mesmo mês (decisão do Claude, a conferir).** A versão do mês é a primeira
extração bem-sucedida, a do dia 1º. Uma extração posterior no mesmo mês com o mesmo hash só gera
"sem mudança". Com hash diferente, o arquivo é guardado ao lado do primeiro, nunca por cima: na
CGU o nome já traz a data (`20261203_CNEP.csv`); nas fontes de nome fixo (PNAE e Painel), o nome
ganha a data e hora da extração. A linha entra no registro com a observação "extração adicional",
e o gabarito continua lendo a versão do dia 1º.

**Cópia para o vault.** A última tarefa copia os arquivos novos para `3. Efforts/TCC/Datasets/`
(mesma estrutura de pastas) e o registro para a mesma pasta, e atualiza a tabela "Estado atual" de
[[Datasets]] a partir dele. O vault entra no contêiner como volume.

**Agendamento.** Todo dia 1º, de madrugada, no fuso de Brasília. **O ambiente não sobe sozinho
com o sistema** (decisão do autor, 02/12/2026, para não ocupar memória fixa): o autor o liga com
`docker compose up` quando vai trabalhar no TCC e se programa para ligá-lo todo dia 1º. Ao subir,
o Airflow roda a execução perdida mais recente, uma vez só (sem refazer meses anteriores, que
pegariam o mesmo arquivo). O navegador do Selenium só sobe durante a tarefa do painel. Se o
ambiente só for ligado dias depois, a versão do mês fica com a data real de extração, que o
registro guarda.

**Falhas.** Cada base é uma tarefa separada, com novas tentativas, de modo que uma falha não
impede as outras. A falha aparece no Airflow; o registro só recebe arquivos efetivamente obtidos.

**Segredos.** Token do dados.gov.br e eventual chave da API do Portal da Transparência num `.env`
fora do git.

**Verificação no GitHub Actions.** A cada push: lint, os testes dos extratores com as respostas
HTTP simuladas, a importação das DAGs sem erro e a validação do formato do registro.

**Achados (02/12/2026).** A CGU substitui, no mesmo dia, o arquivo de mesma data: o
`20261202_CEIS.zip` tinha 3.396.023 bytes às 13:01 e 3.438.997 bytes por volta de 13:37. O nome
do arquivo não identifica o conteúdo; só o hash identifica. As exportações do Power BI também não
são reprodutíveis byte a byte (duas exportações iguais dão hashes diferentes).

## Fica para quem construir

- Versões do Airflow, do Selenium e das bibliotecas; executor e banco de metadados do Airflow
  (o mais leve que funcione).
- Estrutura de pastas do repositório, nomes de módulos e o nome definitivo dos arquivos de
  configuração e do registro.
- Número de novas tentativas, intervalo entre requisições e horário exato da madrugada.
- Como inventariar as outras bases da CGU (documentação pública, testes de URL), desde que sem
  contornar o CAPTCHA do site.

## Outras bases da CGU (decisão do autor, 02/12/2026)

- **Agora:** só o inventário, uma lista das bases disponíveis no repositório de arquivos da CGU com
  o tamanho de cada uma, sem baixar.
- **Depois:** o autor escolhe quais ativar. Toda base nova entra no `fontes.yaml` com
  `ativo: false`.
- **Vault:** só as bases ativadas para análise são copiadas para o vault; as grandes (vários GB por
  mês, como servidores e despesas) ficam apenas no repositório.

## Depende do autor

- Repositório criado em 02/12/2026: `~/repo/tcc-data` (GitHub `Felipebc2/tcc-data`, ramo `main`).
- Pedir o token do dados.gov.br no perfil gov.br e, se for preciso, a chave da API do Portal da
  Transparência.

#### Link Reverso
[[Datasets]]
