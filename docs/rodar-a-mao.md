# O que rodar à mão

Este documento lista as cargas de dados que nenhum workflow do GitHub roda sozinho. A publicação diária
(`publicar.yml`, que chama `.github/scripts/dados.sh`) só copia o resultado delas, guardado em
`pipeline/referencia/`. Se ninguém rodar, o site continua no ar, mas com os números da última carga.

Elas ficam fora do GitHub por um destes motivos: a fonte pede captcha, só responde a endereços do Brasil (o robô
do GitHub roda fora do país) ou o download é grande demais.

No fim há também a lista do que já roda sozinho, para ficar claro o que não precisa lembrar.

Todos os comandos rodam da raiz do repositório.

## Resumo

| O quê | Quando | Comando |
| --- | --- | --- |
| [Acima do teto: Executivo federal](#acima-do-teto-executivo-federal) | todo mês | `uv run --project pipeline supersalarios-federal` |
| [Dívida ativa da União](#dívida-ativa-da-união) | a cada 3 meses | `uv run --project pipeline divida-ativa` |
| [Benefícios fiscais por empresa](#benefícios-fiscais-por-empresa) | a cada 6 meses | `uv run --project pipeline beneficios-fiscais` |
| [Pagamentos das prefeituras](#pagamentos-das-prefeituras-12-estados) | uma vez por ano | `uv run --project pipeline pagamentos --uf XX` |
| [Bolsa Família e BPC](#bolsa-família-e-bpc) | uma vez por ano | `uv run --project pipeline federal 2025 --beneficios ~/Downloads` |
| [Folha estadual do PR e de SC](#folha-estadual-do-pr-e-de-sc) | uma vez por ano | `uv run --project pipeline estado-pr 2025` e `estado-sc 2025` |
| [Postos e hospitais](#postos-e-hospitais) | uma vez por ano | `uv run --project pipeline unidades-saude` |
| [Internações dos moradores](#internações-dos-moradores) | uma vez por ano | `uv run --project pipeline internacoes` |
| [Ônibus noutra área](#ônibus-noutra-área) | uma vez por ano, em maio | `uv run --project pipeline onibus-area` |
| [Caminho dos impostos](#caminho-dos-impostos) | uma vez por ano | `uv run --project pipeline caminho-impostos` |
| [IBDM (índice das cidades)](#ibdm-índice-das-cidades) | uma vez por ano | `calculo.py` do protótipo e `uv run --project pipeline indice-cidades` |
| [Políticos: a parte das eleições](#políticos-a-parte-das-eleições-pr-142) | depois de cada eleição | `uv run --project pipeline politicos --tse` |
| [Emendas dos deputados estaduais](#emendas-dos-deputados-estaduais) | sozinha a cada 3 meses; à mão, quando precisar | `uv run --project pipeline emendas-estaduais` |
| [Histórico do FINBRA](#histórico-do-finbra) | raramente | `uv run --project pipeline finbra ~/Downloads/finbra` |
| [Enviar ao bucket](#enviar-ao-bucket-espelho) | depois das cargas que gravam Parquet | `uv run --project pipeline espelho` |

Quase toda carga termina igual: conferir os números, fazer commit da cópia em `pipeline/referencia/` e abrir um
PR. A publicação seguinte põe no ar.

### Regras para quem roda (pessoa ou Claude)

- **Captcha:** nos robôs de folha municipal, usar navegador real (Playwright) e CapSolver (como o `robos/ipm.py`). Nas
  cargas de LAI, quem resolve é o Guilherme, no navegador; um Claude para, avisa e diz qual página abrir.
- **"Só responde do Brasil":** rodar de uma máquina no Brasil. A máquina de casa que já roda o CE, o AL e o PI (ver
  `.github/scripts/fora-do-github/`) serve. Não usar proxy.
- **Bucket B2:** enviar ao bucket público (`uv run espelho`) é publicar. Um Claude pede o OK do Guilherme antes.
- **Disco:** algumas cargas baixam vários GB. A maioria lê o arquivo e apaga em seguida, mas precisa de espaço livre
  durante a leitura.

---

## Acima do teto: Executivo federal

```bash
uv run --project pipeline supersalarios-federal
```

- **O que baixa:** a folha dos servidores civis (SIAPE, ~80 MB por mês) e os honorários e jetons, do Portal da
  Transparência (CGU). Guarda só as somas por órgão; os zips são apagados.
- **Quando:** uma vez por mês. O dia não está definido. Os outros "acima do teto" rodam sozinhos entre os dias 20 e 25.
- **Cuidados:** depois de alguns downloads seguidos, o Portal pede captcha. Aí o comando para e monta a saída com os
  meses que já tem. Rodar de novo outro dia completa o resto. Só baixa os meses que faltam.
- **Depois:** commit de `pipeline/referencia/supersalarios-federal.json`.

## Dívida ativa da União

```bash
uv run --project pipeline divida-ativa
```

- **O que baixa:** a dívida ativa da PGFN do último trimestre (~1,5 GB) e o cadastro de CNPJ da Receita (~6,7 GB),
  para achar a cidade de cada empresa. Cada arquivo é lido e apagado.
- **Quando:** uma vez por trimestre, quando a PGFN publica o trimestre novo. Para escolher o trimestre e o mês do
  cadastro: `--trimestre 2026_trimestre_03 --receita 2026-11`.
- **Cuidados:** a PGFN às vezes só responde do Brasil. Se falhar de fora, rodar de uma máquina no Brasil.
- **Depois:** commit de `pipeline/referencia/divida-ativa.json`.

## Benefícios fiscais por empresa

```bash
uv run --project pipeline beneficios-fiscais
```

- **O que baixa:** a Dirbi da Receita (~1,6 GB por três anos) e o cadastro de CNPJ (~1,3 GB). Cruza com a dívida
  ativa e, se existirem no computador, com os Parquet dos contratos e das emendas.
- **Quando:** a cada atualização semestral da Dirbi (duas vezes por ano). Rodar depois da
  [dívida ativa](#dívida-ativa-da-união), com o mesmo trimestre: ela usa os zips da PGFN.
- **Cuidados:** grava dois Parquet em `data/publico/`, que a página `/impostos/empresas` lê do bucket.
- **Depois:** commit de `pipeline/referencia/beneficios-fiscais.json` e [enviar ao bucket](#enviar-ao-bucket-espelho)
  (pede o OK do Guilherme).

## Pagamentos das prefeituras (12 estados)

Para quem cada prefeitura pagou, pelos dados dos tribunais de contas. Um comando por estado:

```bash
uv run --project pipeline pagamentos            # Paraíba (TCE-PB)
uv run --project pipeline pagamentos --uf AC
uv run --project pipeline pagamentos --uf AM
uv run --project pipeline pagamentos --uf CE
uv run --project pipeline pagamentos --uf ES
uv run --project pipeline pagamentos --uf MG
uv run --project pipeline pagamentos --uf PE
uv run --project pipeline pagamentos --uf PR
uv run --project pipeline pagamentos --uf RS
uv run --project pipeline pagamentos --uf SC
uv run --project pipeline pagamentos --uf SP
uv run --project pipeline pagamentos --uf TO
```

| Estado | O que baixa | Do Brasil? | Observação |
| --- | --- | --- | --- |
| PB | ZIP do TCE-PB, ~190 MB | não precisa | |
| AC | painel do TCE-AC | **sim** | |
| SC | painel do TCE-SC | **sim** | horas (~3 milhões de empenhos) |
| PE | API do TCE-PE | **sim** | ~2 horas |
| SP | TCE-SP (2,1 GB) e TCM-SP (180 MB) | **sim** | |
| RS | ZIP do TCE-RS, 1,35 GB (14,7 GB por dentro) | **sim** | |
| AM | API do TCE-AM | não conferido | ~20 min; feito do Brasil |
| TO | planilhas do TCE-TO | não conferido | ~30 min; feito do Brasil |
| CE | API do TCE-CE | não conferido | algumas horas; feito do Brasil |
| ES | arquivos do TCE-ES, ~145 MB | não conferido | feito do Brasil |
| PR | pacote do TCE-PR, 1,4 GB | não conferido | sem captcha |
| MG | pacote "Empenhos" do TCE-MG, ~585 MB | — | **download à mão no navegador** (ver abaixo) |

- **MG:** o site do TCE-MG faz uma verificação anti-robô e não deixa baixar por programa. O Guilherme abre
  `dadosabertos.tce.mg.gov.br` → Jurisdicionado → Downloads, escolhe o ano e baixa "Empenhos". O arquivo sai como
  `{ano}-empenho.zip`; pode ficar em `~/Downloads` ou em `data/raw/tce-mg/`. Depois, `pagamentos --uf MG` lê o arquivo.
- **Quando:** uma vez por ano, para o ano fechado. O ano padrão é 2025; para outro, `--ano 2026`. Não está definido
  se vale rodar de novo no meio do ano para pegar correções dos tribunais.
- **Depois:** commit de `pipeline/referencia/pagamentos*.json` (um arquivo por estado; a PB é `pagamentos.json`).

## Bolsa Família e BPC

```bash
uv run --project pipeline federal 2025 --beneficios ~/Downloads
```

- **O que baixa:** nada. Os zips do Novo Bolsa Família e do BPC (um por mês, ~6,5 GB por ano) são baixados à mão no
  Portal da Transparência (página de download de dados), porque o Portal pede captcha em downloads seguidos. O comando
  lê os zips da pasta e guarda só a soma por cidade.
- **Quando:** uma vez por ano, quando o ano fecha. Hoje só tem 2025. Para 2026, baixar os 12 meses de cada um e trocar
  o ano no comando.
- **Cuidados:** quem baixa é o Guilherme, no navegador (captcha).
- **Depois:** commit de `pipeline/referencia/beneficios/*.csv`. Com os 12 meses de cada um, a publicação diária passa
  sozinha para o ano novo no `/mapa`, no gasto federal direto e no "saiu daqui, voltou" ([Quando o ano vira](#quando-o-ano-vira)).

## Folha estadual do PR e de SC

```bash
uv run --project pipeline estado-pr 2025
uv run --project pipeline estado-sc 2025
```

- **O que baixa:** a folha de pagamento do governo estadual, mês a mês. PR: ~32 MB de cadastro mais ~12 MB por mês.
  SC: ~22 MB por mês, e cada mês leva uns 45 segundos para sair do portal.
- **Quando:** uma vez por ano, para o ano fechado. 2025 já está feito e não muda.
- **Cuidados:** o servidor do PR para de responder por alguns minutos depois de alguns downloads. O comando espera e
  tenta de novo.
- **Depois:** commit de `pipeline/referencia/estado-pr.json` e `estado-sc.json`. A publicação usa o ano que estiver na
  cópia.

## Postos e hospitais

```bash
uv run --project pipeline unidades-saude
```

- **O que baixa:** do Ministério da Saúde: CNES, SIH (~1,1 GB), SIA (~28 GB por ano, lido na memória, sem ficar no
  disco), SISAB, vacinas do SI-PNI (~1,6 GB por mês) e a cobertura da atenção primária. É a carga mais pesada.
- **Quando:** uma vez por ano. O ano padrão é o último fechado. Os dados do DATASUS chegam com meses de atraso, então
  não há uma data certa. Para refazer só a atenção básica: `--so-atencao-basica`.
- **Depois:** commit de `pipeline/referencia/unidades-saude.json`.

## Internações dos moradores

```bash
uv run --project pipeline internacoes
```

- **O que baixa:** os arquivos RD do SIH (um por estado e mês, ~10 GB por ano), do espelho
  (`brutos/datasus/sih/`) quando já estão lá, ou do FTP do DATASUS, que sobem para o espelho. Cada arquivo é lido e
  apagado; fica o total por cidade em `data/raw/datasus/sih-agregado/`. Lê só o que falta. Precisa do CSV do CNES
  que o `unidades-saude` baixa (a cidade de cada hospital).
- **Quando:** uma vez por ano, quando os 12 meses do último ano estiverem no DATASUS. Para refazer só o resumo da
  página da cidade: `--so-resumo`.
- **Depois:** commit de `pipeline/referencia/internacoes.json`.

## Ônibus noutra área

```bash
uv run --project pipeline onibus-area
```

- **O que baixa:** a matriz de saldos (MSC) de dezembro das prefeituras que podem ter anotado o transporte coletivo fora
  de Urbanismo e Transporte. Serve ao aviso em "Para onde vai o dinheiro?", na página da cidade.
- **Quando:** uma vez por ano, em maio, depois que `cidades` tiver a DCA do ano novo. O aviso só aparece quando o ano da
  carga é o mesmo da página: sem a carga nova, ele some. Nenhum número errado fica no ar.
- **Cuidados:** rodar depois do `saude-entidades` do mesmo ano. Com o cache dele são ~10 minutos; sem ele, a API é
  consultada para mais cidades. Precisa de `site/public/data/cidades/municipios.json` atualizado.
- **Depois:** conferir a lista que o programa mostra e fazer commit de `pipeline/referencia/onibus-area.json`.

## IBDM (índice das cidades)

```bash
pipeline/.venv/bin/python docs/indice-desenvolvimento/prototipo/fonte_cultura.py   # cultura por perto (Munic e Ancine)
pipeline/.venv/bin/python docs/indice-desenvolvimento/prototipo/fonte_ambiente.py  # desmatamento e fogo (contexto, fora da nota)
pipeline/.venv/bin/python docs/indice-desenvolvimento/prototipo/calculo.py
pipeline/.venv/bin/python docs/indice-desenvolvimento/prototipo/calibra.py     # confere se pisos e metas mudaram
pipeline/.venv/bin/python docs/indice-desenvolvimento/prototipo/validar.py     # as quatro conferências
uv run --project pipeline indice-cidades
```

- **O que lê:** os arquivos que o protótipo usa, quase todos em `data/raw/` e baixados à mão: óbitos (SIM),
  nascimentos (SINASC), internações (SIH), vacinas, CadÚnico, RAIS, Censos 2010 e 2022, Saeb e Censo Escolar,
  Anatel, Munic (cultura), o cadastro de salas de cinema da Ancine e a projeção da população do IBGE (revisão de
  2024). Para o cartão de contexto, o desmatamento e o fogo do MapBiomas e os focos de calor do Inpe. A lista está em `docs/indice-desenvolvimento/metodologia.md`. O cálculo leva umas duas horas.
  Numa worktree, que não tem o `data/raw/`, rode com `ORCAMENTO_DADOS=<checkout principal>/data/raw`.
- **Cultura:** `fonte_cultura.py` baixa sozinha a Munic e o cadastro da Ancine se não estiverem em `data/raw/`.
  Para pegar as salas do ano, apague `data/raw/cultura/ancine/salas-de-exibicao-e-complexos.csv` antes. Se sair
  uma Munic nova com perguntas de cultura, ponha a edição em `EDICOES` (`fonte_cultura.py`).
- **Meio ambiente:** `fonte_ambiente.py` baixa sozinha as planilhas do MapBiomas (Coleção 11) e os focos do Inpe se
  não estiverem em `data/raw/`. Quando sair a Coleção 12, troque os dois endereços em `DESMATE` e `FOGO`: o site do
  MapBiomas muda o nome e a pasta dos arquivos a cada coleção (página de estatísticas, brasil.mapbiomas.org).
- **Quando:** uma vez por ano, quando o SIM e o SINASC do último ano saírem como definitivos (em geral no fim do ano
  seguinte), o que abre uma janela de três anos nova.
- **Conferir:** se `calibra.py` propõe pisos ou metas diferentes dos que estão em `calculo.py` e `dimensoes.py`,
  troque e rode de novo (a regra está na metodologia). `validar.py` deve continuar como na décima quarta rodada da
  metodologia: o estado a menos de 0,3 ano do IBGE, saltos de mais de 1.000 posições com motivo.
- **Depois:** commit de `pipeline/referencia/indice-cidades.json`.

## Caminho dos impostos

```bash
uv run --project pipeline semente aplicar
uv run --project pipeline caminho-impostos
```

- **O que baixa:** pouco. Usa o cache das contas anuais (DCA) de estados e prefeituras, que vem do
  `semente aplicar`, e a planilha do Resultado do Tesouro.
- **Quando:** uma vez por ano, depois que estados e prefeituras entregam a DCA do ano (as prefeituras até 30 de
  abril, os estados até 31 de maio). O ano está fixo em 2025 no código; para outro, `--ano 2026`.
- **Depois:** commit de `pipeline/referencia/caminho-impostos.json`.

## Políticos: a parte das eleições (PR #142)

```bash
uv run --project pipeline politicos --tse
```

- **O que baixa:** os dados abertos do TSE de 2018 e 2022 (candidaturas, bens, receitas de campanha e votos), uns 2 GB.
  Desde nov/2026 também monta os governadores e os deputados estaduais e distritais eleitos em 2022.
- **Quando:** depois de uma eleição nova, ou quando um suplente novo assume o mandato. O resto (cota, gabinete,
  assessores, emendas e a verba das Assembleias de SP, MG, GO, MS, PE e CE) roda sozinho no workflow
  `politicos.yml`, todo dia 5.
- **Atenção, eleição de 2026:** o código lê só 2018 e 2022 e a legislatura 57 (2023 a 2027). Para a legislatura que
  começa em fevereiro de 2027 (e os governadores que tomam posse em janeiro), o código precisa mudar antes de rodar
  o `--tse`.
- **Governadores:** o salário de cada um e a saída do cargo em 2026 são tabelas à mão em
  `pipeline/src/orcamento_pipeline/politicos_estaduais.py` (`SUBSIDIO_GOVERNADOR`, `SAIDA_GOVERNADOR`). Uma lei nova de
  salário entra ali, com a fonte.
- **Depois:** commit de `pipeline/referencia/politicos.json`. O workflow do dia 5 tira a parte do TSE dessa cópia.
  (Isso vale enquanto o release `dados-politicos` não tiver um `tse.json`; se tiver, ele tem prioridade.)
- **Natureza jurídica dos fornecedores (`--natureza`, ~1,3 GB da Receita):** não roda à mão. O workflow já roda
  em janeiro, abril, julho e outubro. Fora disso, dá para pedir no botão "Run workflow" do `politicos.yml`, com a
  opção marcada. Se a Receita falhar, a carga segue com o cache.

## Emendas por político (site e MCP): a lista de deputados e senadores

```bash
uv run --project pipeline mcp-emendas --cadastro
```

- **O que baixa:** os deputados federais e senadores desde 2011, dos dados abertos da Câmara e do Senado (menos de um minuto).
  É com essa lista que o MCP (mcp/README.md) e a página do político ligam o nome do autor na CGU a uma pessoa: separa quem tem o
  mesmo nome (pelo código do autor, dentro do número da emenda) e soma os nomes diferentes da mesma pessoa.
- **Quando:** a cada legislatura nova (a 58 começa em 1º de fevereiro de 2027; acrescente o número em `LEGISLATURAS`, em
  `pipeline/src/orcamento_pipeline/autores_emendas.py`), ou quando a carga dos políticos ou a geração do MCP avisar que um nome
  está "fora do cadastro". Nome que a lista não resolve entra à mão em `OUTRO_NOME` ou `CODIGO_DE`, no mesmo arquivo.
- **Depois:** commit de `pipeline/referencia/congresso-desde-2011.json`. As emendas em si não precisam de nada à mão: a
  publicação do site refaz os arquivos do MCP a cada vez. Na página do político elas mudam na carga do dia 5; para refazer só as
  emendas da cópia de referência, sem as outras fontes: `uv run --project pipeline politicos --so-emendas` (menos de um minuto).

## Emendas dos deputados estaduais

```bash
uv run --project pipeline emendas-estaduais
uv run --project pipeline emendas-estaduais --uf MG ES   # só alguns; os outros ficam como estavam
uv run --project pipeline emendas-mapa-estadual          # depois, sempre: refaz os dados do mapa com a mesma leitura
```

- **O que baixa:** as emendas dos 26 estados e do DF, cada uma do portal do próprio estado, vários ao mesmo tempo (de 2 a
  6 minutos, conforme a pressa do portal do DF; docs/levantamento-emendas-estaduais.md). Os 13 primeiros estão em `emendas_estaduais.py`; os outros 14, em
  `emendas_uf/`, um arquivo por estado. A cópia de referência guarda só os totais por cidade, por deputado e por área. O
  detalhe de cada emenda (número, quem recebeu, para quê) fica em `data/emendas-estaduais/linhas/`, fora do git, e vai para o
  mapa: só nomes de órgãos, entidades e empresas; nenhum nome de pessoa que recebeu e nenhum CPF.
- **O mapa** (`/emendas/mapa`, botão "Deputados estaduais"): `emendas-mapa-estadual` gera a pasta
  `data/publico/emendas-mapa-estadual/<versão>/` (~53 MB, 10 segundos) e o resumo com a versão. Para com erro se a soma de um
  estado não for a das páginas. As fotos são as de urna, do TSE, só dos eleitos em 2022. **A pasta vai ao bucket antes de o
  PR com o resumo entrar** (a carga trimestral faz isso; à mão, `uv run espelho`, com o OK do Guilherme); senão, o botão
  abre um mapa vazio.
- **Quando:** roda sozinha no dia 10 de janeiro, abril, julho e outubro, na máquina de casa, e no dia 11 o
  `emendas-estaduais.yml` abre o PR (docs/atualizacao-periodica.md). À mão, para um estado que falhou ou depois de mexer
  num leitor.
- **Se um estado foi segurado na conferência** (o PR diz qual e por quê): conferir no portal se a queda é de verdade. Se
  for, rodar `--uf XX` à mão e fazer commit da cópia de referência.
- **Os anos que saem do portal ficam:** a leitura troca só os anos que o portal ainda mostra. Os arquivos originais de
  cada carga, sem CPF, ficam no bucket, em `brutos/emendas-estaduais/<data>/`.
- **Cuidados:** o PA lê uma chave pública do JavaScript da página, e o AC, uma planilha Google publicada pela Seplan;
  se um dos dois mudar, o estado falha e fica como estava na cópia de referência (o comando sai com erro, para avisar).
  O RJ troca o nome dos arquivos a cada publicação: o comando acha os links na página. SC e SP saem dos painéis Power BI
  (powerbi.py, a mesma API que a página usa); SP tem um painel por ano: quando sair o de 2026, a chave dele (o "k" do
  link app.powerbi.com/view?r=…, em base64) entra em `PAINEIS_SP`. PE, AL, MA e CE só publicam o ano corrente: rodar em janeiro
  guarda o ano que fechou (depois o portal passa a mostrar só o novo). O painel de 2026 de SE é de uma empresa
  contratada (plataformatarget); o portal oficial indica o link. Depois de uma eleição, a
  ligação com /politicos precisa da base nova do TSE (`politicos --tse`) e de conferir os nomes sem ligação que o
  comando lista (a tabela APELIDOS, em `emendas_estaduais.py` ou no arquivo do estado).
- **DF e SE, lidos por páginas:** as páginas desses portais não têm ordem fixa, e a mesma emenda pode sair em duas páginas no
  lugar de outra que não sai em nenhuma (a contagem fecha mesmo assim). O DF é pedido numa ordem fixa e tem de somar o
  total que o portal mostra. SE é lido com dois tamanhos de página até fechar. Se não fechar, o estado conta como falha.
- **O que muda à mão a cada ano:** a BA publica um PDF por ano, e o endereço entra em `PDFS` (`emendas_uf/ba.py`). O painel
  do CE não diz o ano: quando a Assembleia trocar, a leitura para com erro; conferir de que ano é e mudar `ANO` e
  `CONFERENCIA` (`emendas_uf/ce.py`). Várias notas do site citam um
  ano; o PR da carga lista todas, para conferir. A de GO (até que mês há dados) se atualiza sozinha.
- **Depois:** commit de `pipeline/referencia/emendas-estaduais.json` e de `pipeline/referencia/emendas-mapa-estadual-resumo.json`.

## Histórico do FINBRA

```bash
uv run --project pipeline finbra ~/Downloads/finbra
uv run --project pipeline semente publicar
```

- **O que baixa:** nada. Os arquivos do FINBRA (contas anuais de todas as prefeituras, por ano e anexo) são baixados à
  mão em `siconfi.tesouro.gov.br` (consulta FINBRA), porque o site tem captcha. O comando lê os arquivos da pasta.
- **Quando:** raramente. Só para trazer anos antigos ou refazer o cache. Os anos recentes já vêm da API do SICONFI,
  sozinhos.
- **Cuidados:** quem baixa é o Guilherme, no navegador (captcha). O `semente publicar` envia o cache para o release
  `dados-siconfi` do GitHub; dá para mandar só os anexos que mudaram (`semente publicar dca-id dca-iab`).
- **Depois:** nada no git. A publicação pega o cache do release.

## Enviar ao bucket (espelho)

```bash
uv run --project pipeline espelho
```

- **O que faz:** envia ao bucket público do Backblaze B2 os Parquet de `data/publico/`, os JSONs do site e as cópias
  de referência. Só manda o que mudou de tamanho; nada é apagado lá.
- **Quando:** depois dos [benefícios fiscais](#benefícios-fiscais-por-empresa). A publicação diária também roda o espelho, mas o computador
  do GitHub não tem esses Parquet.
- **Cuidados:**
  - é publicar: um Claude pede o OK do Guilherme antes;
  - precisa da chave do B2 no computador (`b2 account authorize`);
  - no seu computador, o comando não envia a pasta `data/raw`: ela pode ter arquivos baixados à mão que não devem ser
    públicos. Os brutos só vão para o bucket pela publicação no GitHub.
- **Depois:** limpar o cache da Cloudflare. Os nomes dos Parquet são fixos e a borda guarda cada um por 30 dias; sem a
  limpeza, a busca pode ler pedaços do arquivo velho misturados com o novo. O jeito simples: rodar o workflow
  "Publicar" na `main` (botão "Run workflow"), que limpa o cache no fim. A limpeza só roda se os segredos
  `CF_PURGE_TOKEN` e `CF_ZONE_ID` estiverem gravados.

---

## Cópias de reserva

Algumas fontes rodam todo dia na publicação, mas, se falharem, o site usa uma cópia guardada em
`pipeline/referencia/`. Essa cópia não se atualiza sozinha. Não tem data certa: vale renovar de vez em quando,
rodando o comando no computador e fazendo commit.

- Estes comandos já regravam a própria cópia ao rodar: `divida-federal`, `contas-federal`, `ideb`, `escolas`,
  `matriculas`, `saneamento`, `analfabetismo`, `previdencia`, `gasto-federal 2025`, `saude`, `seguranca`, `populacao`,
  `receitas-uniao`, `cidades` (só a população, `moradores.json`).
- Homicídios das cidades: a lista de cidades contadas fica parada na cópia. Para incluir as que passaram de 50 mil
  moradores, rode `uv run --project pipeline seguranca --forcar`, que conta todos os anos de novo (~800 MB do DATASUS
  na primeira vez), e faça commit.
  De 2024 em diante ele usa os arquivos finais do FTP do DATASUS, porque o CSV de 2024 do OpenDataSUS voltou a uma
  versão antiga.
- Estes não regravam: CAPAG, emendas, imposto de renda por cidade e gasto de MG. Depois de rodar `capag`, `emendas`,
  `irpf` ou `estado-mg 2025`, copie o resultado à mão:

```bash
cp site/public/data/indicadores/capag.json pipeline/referencia/capag.json
cp site/public/data/indicadores/emendas.json pipeline/referencia/emendas.json
cp site/public/data/mapa/irpf-res.json pipeline/referencia/irpf-res.json
cp site/public/data/estados/mg/2025.json pipeline/referencia/estado-mg-2025.json
```

## Quando o ano vira

A publicação acha o ano sozinha (`.github/scripts/dados.sh`, desde 12/2026):

- **Ano fechado:** o anterior a partir de março; antes disso, o retrasado. Vale para o gasto do governo da Paraíba
  (`estado-pb`; se o ano novo ainda não saiu, fica o anterior).
- **Ano federal:** o dinheiro federal por cidade (`federal`), o gasto federal direto (`gasto-federal`), o fluxo da
  despesa (`fluxo`) e o "saiu daqui, voltou" só passam para o ano novo quando as somas do
  [Bolsa Família e do BPC](#bolsa-família-e-bpc) desse ano estiverem em `pipeline/referencia/beneficios/` (12 meses de
  cada). Até lá, ficam no último ano completo. O `/mapa` segue o ano do arquivo federal.
- **PR, SC e MG:** o ano da cópia de referência (`estado-pr.json`, `estado-sc.json`, `estado-mg-AAAA.json`). Um ano
  novo entra quando alguém fizer a carga dele.
- **Padrões dos comandos à mão:** `pagamentos --ano` e o `ANO` do `caminho-impostos` também são o último ano fechado
  (`fontes.ano_fechado`).

O que ainda tem ano escrito: o `ANO` do `saiu_voltou.py` é só o padrão (na publicação vale o do arquivo federal), e
as análises (`analise-*`) são estudos de um ano fixo.

---

## O que já roda sozinho

Não precisa lembrar destes. Os que abrem um PR em rascunho só pedem para você conferir e mesclar.

| Workflow | Quando | O que faz | O que você faz |
| --- | --- | --- | --- |
| `publicar.yml` | todo dia, 6h de Brasília, e a cada push na `main` | roda o `dados.sh`, gera e publica o site, envia ao bucket e limpa o cache | nada |
| `bimestral.yml` | dias 1 e 31, e toda segunda | relatório bimestral (RREO) das prefeituras, no release `dados-siconfi` | nada |
| `rgf-prefeituras.yml` | toda segunda de março a julho; dia 1 nos outros meses | dívida e gasto com pessoal das prefeituras, no release `dados-siconfi` | nada |
| `emendas-explorador.yml` | toda terça | explorador de emendas, mapa das emendas e quem apoiou as emendas de comissão (CGU); envia ao bucket e limpa o cache | conferir e mesclar o PR |
| `contratos.yml` | toda segunda de janeiro a abril | contratos do PNCP do último ano fechado; envia os Parquet ao bucket | conferir e mesclar o PR |
| `defesa.yml` | dia 15 | /defesa: orçamento, relatório do Tesouro, folha dos militares do último mês publicado e Banco Mundial | conferir e mesclar o PR |
| `supersalarios.yml` | dia 20 | juízes e promotores acima do teto (DadosJusBr) | conferir e mesclar o PR |
| `supersalarios-legislativo.yml` | dia 22 | Câmara, Senado e TCU acima do teto | conferir e mesclar o PR |
| `supersalarios-municipios.yml` | dia 23 | prefeituras da Paraíba acima do teto (TCE-PB) | conferir e mesclar o PR |
| `supersalarios-estados.yml` | dia 25 | Executivo de cada estado acima do teto | conferir e mesclar o PR |
| `folha-municipal.yml` | dia 11 | salário de prefeitos, vices e vereadores: confere a coleta do dia 10, publica no bucket | conferir e mesclar o PR |
| `politicos.yml` (PR #142) | dia 5 | cota, gabinete, assessores e emendas dos parlamentares; natureza jurídica em jan, abr, jul e out | conferir e mesclar o PR |
| `testar-fontes.yml` | só pelo botão | testa se as fontes das cargas à mão respondem de fora do Brasil | nada |

Fora do GitHub, mas também sozinho: no dia 24, a máquina de casa baixa a folha do CE, do AL e do PI, que recusam o
GitHub (timer `supersalarios-ce-al-pi`, cópia em `.github/scripts/fora-do-github/`). Se a máquina estiver desligada
no dia, o timer roda quando ela voltar. O workflow do dia 25 junta esses estados aos outros.

No dia 10, a mesma máquina coleta a folha dos eleitos municipais com todos os robôs (timer `folha-municipal-mensal`),
sem chave de resolvedor de captcha: o órgão que pede captcha fica como estava. O workflow do dia 11 confere e publica.
