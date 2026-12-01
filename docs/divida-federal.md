# Dívida pública federal: fontes

Levantamento para a página `/divida` (item L do plano). Tudo conferido baixando os arquivos em
20/11/2026; em 30/11/2026 entraram o RMD de outubro e as fontes novas (custo da dívida interna e das
emissões, cronograma de vencimentos, reserva de liquidez, DLSP, reservas internacionais, Selic e IPCA).
Comando: `uv run divida-federal` (módulo `pipeline/src/orcamento_pipeline/divida_federal.py`).

## O que foi usado

### Tesouro Nacional: anexo do Relatório Mensal da Dívida (RMD)

- Página: <https://www.tesourotransparente.gov.br/publicacoes/relatorio-mensal-da-divida-rmd>.
  Sem captcha. O endereço sem ano e mês redireciona para a edição mais recente
  (em 30/11/2026: `/2026/10`, outubro, publicada no mesmo dia).
- Na página, o link `https://thot-arquivos.tesouro.gov.br/publicacao-anexo/<número>` com título
  `Anexo RMD_<Mês>_<aa>.zip` (3,6 MB). O número muda a cada edição, por isso o pipeline lê a página
  primeiro. O link responde 303 para `cdn.tesouro.gov.br`; o `HEAD` é recusado (405), só `GET` funciona.
- Dentro do zip, uma planilha com ~45 abas e a história mês a mês desde 2000 ou 2006. Valores em
  R$ bilhões, dívida "em poder do público" (sem os títulos que estão com o Banco Central):

  | Aba | O que tem | Desde |
  |-----|-----------|-------|
  | 2.1 | estoque da DPF por título (um mês por coluna) | dez/2000 |
  | 2.4 | composição da DPF: prefixado, índice de preços, taxa flutuante (Selic), câmbio | dez/2000 |
  | 2.7 | **detentores** dos títulos da DPMFi (dívida interna): instituições financeiras, fundos, previdência, não residentes, Tesouro Direto, governo, seguradoras, outros | jan/2007 (governo só desde jan/2011) |
  | 3.1 | vencimentos da DPF por faixa (até 12 meses, 1 a 2 anos…) | nov/2006 |
  | 3.7 | prazo médio da DPF, em anos | dez/2005 |
  | 4.2 | custo médio acumulado em 12 meses, % ao ano: linha "DPF" (`custo_medio`) e linha "DPMFi", a dívida interna (`custo_interna`) | dez/2005 |
  | 4.3 | custo médio das **emissões** em oferta pública da DPMFi (leilões e Tesouro Direto) nos últimos 12 meses, % ao ano, linha "DPMFi" (`custo_emissao`) | dez/2010 |
  | 3.4 | **cronograma de vencimentos** da DPMFi: quanto vence em cada mês, por título e no total, R$ milhões (`vencimentos`) | só a posição do mês do relatório |
  | 6.1 | **reserva de liquidez** do Tesouro (o "colchão"), R$ bilhões, e índice de liquidez, em meses de vencimentos cobertos (`caixa`) | jan/2015 |
  | 2.9 | **fatores de variação** da DPF, R$ milhões: títulos vendidos menos pagos (I.1), juros apropriados (I.2: juros e correção pela inflação, Selic e câmbio) e operações com o Banco Central (II) | jan/2007 |

  Notas: os detentores cobrem só a DPMFi (96% da DPF); a DPF externa não tem essa abertura. Na aba 2.7,
  mar/18 e abr/18 vêm como texto com asterisco (dados corrigidos). Desde set/2025, as cooperativas de
  crédito saíram de "outros" e foram para "instituições financeiras".

  Aba 4.3: tem dois blocos de colunas na mesma linha. Até dez/2020, um mês por coluna. De jan/2021 em
  diante, cada mês ocupa três colunas ("Taxa média", "Variação do Indexador" e "CME", o custo médio de
  emissão) e a linha "DPMFi" só traz a CME. A nota da aba avisa que desde jan/2021 a conta usa
  "nova metodologia" (taxas dos leilões, variação dos indexadores e volume das emissões na janela de
  12 meses). O pipeline junta os dois blocos numa série só: a passagem é suave (4,44% em dez/2020,
  4,67% em jan/2021), mas antes e depois de jan/2021 a conta não é a mesma.

  Aba 3.4: é uma foto ("Fechamento de 31/10/2026"), não uma série. Traz uma linha por mês de vencimento
  só para os 60 meses seguintes (nov/2026 a out/2031) e depois os resumos "Em 12 meses" … "Após 5 anos"
  e "Total". O pipeline lê só as linhas com data, coluna TOTAL: por isso o primeiro e o último ano de
  `vencimentos.anos` vêm incompletos (2026 só com novembro e dezembro, 2031 até outubro) e
  `vencimentos.total` (R$ 6.884,0 bi) é o que vence em 60 meses, não a DPMFi inteira (R$ 9.139,1 bi:
  outros R$ 2.255,1 bi vencem "após 5 anos"). Segundo a nota da aba, os valores são a posição da
  carteira "avaliada pelo preço da curva de rentabilidade intrínseca dos títulos" na data do fechamento.

  Aba 6.1: a coluna "Valor Prudencial (3 meses)" não é usada.

  Cada uma destas quatro fontes novas (4.2 linha DPMFi, 4.3, 3.4 e 6.1) é lida à parte: se uma aba mudar
  de formato, o pipeline avisa e mantém naquele campo o valor da cópia versionada, sem perder o resto.
- O texto do RMD (PDF, link `publicacao/<número>`, que devolve uma página com o PDF num iframe) traz os
  mesmos números em prosa: serviu para conferir.

### Banco Central: SGS

API sem chave: `https://api.bcb.gov.br/dados/serie/bcdata.sgs.<série>/dados?formato=json&dataInicial=01/01/2014&dataFinal=31/12/2099`.
Os códigos foram achados no portal de dados abertos do BC (`dadosabertos.bcb.gov.br/api/3/action/package_search`).

| Série | O que é |
|-------|---------|
| 13761 | dívida bruta do governo geral (DBGG), R$ milhões, metodologia desde 2008 |
| 13762 | DBGG, % do PIB |
| 4607  | juros nominais do Governo Federal, fluxo do mês, R$ milhões (NFSP sem desvalorização cambial) |
| 5751  | os mesmos juros, acumulados em 12 meses, % do PIB |
| 4382  | PIB acumulado em 12 meses, R$ milhões |
| 4513  | dívida líquida do setor público (DLSP), % do PIB (`dlsp_pib`) |
| 3546  | reservas internacionais, total, série mensal, US$ milhões (`reservas`, em US$ bilhões) |
| 432   | meta da taxa Selic, % ao ano, **diária** (`selic`: o valor do último dia de cada mês) |
| 13522 | IPCA acumulado em 12 meses, % (`ipca12`) |

A série 432 é diária e a API só aceita janela de até 10 anos em série diária (com mais, responde 406):
o pipeline pede 2014–2023 e 2024–2033. A série traz também dias à frente (em 30/11/2026, ia até
09/12/2026); como as listas param no mês do RMD, isso não chega ao arquivo. As quatro séries novas
são opcionais como as abas novas: se uma falhar, fica o valor da cópia versionada.

Escolhemos os juros do **Governo Federal** (4607), e não os do "Governo Federal e Banco Central"
(4606) nem os do setor público consolidado (4616), porque a página fala da dívida do Tesouro.

### Dívida dos estados (bloco "E os estados?")

API do SICONFI, `rgf` com `no_anexo=RGF-Anexo 02`, `co_esfera=E`, 3º quadrimestre do último ano fechado,
uma consulta por estado (27). Guardamos a dívida consolidada, a linha "Reestruturação da Dívida de
Estados e Municípios" (a dívida renegociada com a União, Lei 9.496/1997 e seguintes), a dívida
consolidada líquida e a receita corrente líquida ajustada. Fim de 2025: R$ 1.255,9 bi de dívida
consolidada (o mesmo total de `site/public/data/estados/divida.json`), dos quais R$ 768,2 bi (61%) na
linha de reestruturação. Cuidado: nem todo estado usa essa linha. O Rio Grande do Sul lança a dívida
com a União em "Empréstimos internos" (R$ 108 bi), por isso a página diz "pelo menos" e não mostra a
divisão estado a estado. Os conjuntos do CKAN com a dívida dos estados por credor
(`estoque-da-divida-de-estados-e-do-distrito-federal`, `saldos-devedores-e-fluxo-de-recebimentos-de-haveres-financeiros-por-mutuario`)
pararam em 2017 e 2019.

### FMI: comparação com outros países (pergunta "Isso é muito?")

- Fonte: World Economic Outlook, pela API de dados do FMI (SDMX 2.1), sem chave:
  `https://api.imf.org/external/sdmx/2.1/data/WEO/{países}.{indicadores}.A?startPeriod={ano}&endPeriod={ano}`.
  O endereço antigo (`www.imf.org/external/datamapper/api`) recusa programas; este responde.
- Indicadores, todos do governo geral e em % do PIB: `GGXWDG_NGDP` (dívida bruta), `GGXCNL_NGDP`
  (resultado nominal) e `GGXONLB_NGDP` (resultado primário). **Juros líquidos = primário − nominal**, que é
  como o FMI define o primário. Exemplo de 2025, Brasil: −0,13 − (−7,43) = 7,3.
- Ano: o último fechado (o anterior ao do RMD).
- **Quais países.** A página mostra os do G20 (18, sem o México: ver a conferência abaixo), porque é um grupo
  que não fomos nós que escolhemos. A primeira versão tinha 14 países escolhidos à mão, e "o Brasil é o 1º da
  lista" valia só para aquela lista. O programa pede ao FMI todos os países de uma vez (a chave sem código de
  país) e grava em `mundo` a posição do Brasil entre os que têm os três números: em 2025, 28º em dívida e 5º em
  juros, de 183 (pagam mais: Egito, Paquistão, Sri Lanka e Malawi).
- **Conferência dos países do alto da lista (01/12/2026).** Em 2025, na conta com os números do FMI, pagam mais
  juros que o Brasil (7,3% do PIB): Egito (9,8), Paquistão (7,8), Sri Lanka (7,6) e Malawi (7,4).
  - Banco Mundial (`GC.XPN.INTP.CN` sobre o PIB), mesmo ano nas duas fontes: Sri Lanka 8,9 contra 8,9 (2023);
    Malawi 7,3 contra 6,6 (2024); Zâmbia 7,1 contra 6,5 (2024). Batem.
  - Egito e Paquistão não têm o dado no Banco Mundial. Pela imprensa e pelos governos: Egito, 9,8% do PIB no
    ano fiscal de 2024 (nota do Banco Mundial) e cerca de 10,6% em 2024/25; Paquistão, 7,4% projetado pelo
    governo para 2025. Coerente com a conta, mas não é conferência por dado.
  - Nas 122 economias com as duas fontes no mesmo ano, 110 ficam a até 1 ponto do PIB e a correlação é de 0,92.
    Fora disso, o FMI dá bem mais só no México (fora da lista), no Burundi e na Índia (onde o Banco Mundial
    conta só o governo central, e os estados pagam o resto); dá bem menos onde o governo recebe juros
    (Noruega, Canadá, Dinamarca) e no Brasil de 2024 (6,0 contra 8,0).
  - Do Brasil ao Paquistão a distância é de 0,5 ponto. Por isso a página diz "entre os cinco que mais pagam
    juros", e não a posição exata. Pelo Banco Mundial, o Brasil de 2024 (8,0%) é o segundo entre 127 países.
- **Dispersão.** `mundo.pontos` guarda um [código do FMI, dívida, juros] por país, para o gráfico da página; o
  nome em português é posto pelo site (`site/src/lib/paises.ts`, com o `Intl.DisplayNames` do Node). O gráfico
  é interativo: o ponto mais perto do mouse ou do dedo mostra o país e os números, e "Só o G20" esconde os outros. Em 2025
  a relação é positiva mas fraca (correlação de 0,46): em geral quem deve mais paga mais, com exceções grandes.
  Os 36 países com dívida a até 20 pontos do PIB da do Brasil pagam 3,6% do PIB na mediana; o Brasil paga 7,3%.
  Ficam fora do quadro (0 a 220% de dívida, −1% a 10,5% de juros) o Kuwait e a Noruega, que recebem mais juros
  do que pagam.
- A dívida do Brasil no FMI (93,3% em 2025) é maior que a DBGG do Banco Central (78,6% em dez/2025):
  o FMI conta os títulos do Tesouro na carteira do Banco Central. Para comparar países vale a do FMI.
  Conferido em 30/11/2026: a série 4537 do SGS (DBGG na metodologia usada até 2007, a mesma do FMI) dá
  93,33% em dez/2025. A página mostra as duas contas lado a lado, antes da lista de países.
- **Conferência dos juros com outra fonte (01/12/2026).** Banco Mundial, juros pagos pelo governo central
  (`GC.XPN.INTP.CN` sobre `NY.GDP.MKTP.CN`), contra a conta primário − nominal do FMI, os dois de 2024, em % do PIB:

  | País | FMI (primário − nominal) | Banco Mundial (juros pagos) |
  |---|---|---|
  | África do Sul | 5,2 | 5,4 |
  | Itália | 3,6 | 3,9 |
  | Estados Unidos | 3,2 | 3,6 |
  | Argentina | 1,7 | 1,4 |
  | Chile | 0,8 | 1,1 |
  | Brasil | 6,0 | 8,0 |
  | **México** | **5,9** | **3,9** |

  As fontes medem coisas um pouco diferentes (FMI: juros líquidos do governo geral; Banco Mundial: juros brutos
  do governo central), e por isso o FMI costuma dar um pouco menos. No México dá bem mais: o resultado nominal
  do FMI para o país é o de todo o setor público, com requisitos financeiros que não são juros. **O México fica
  de fora** da lista e da posição no mundo (`SEM_JUROS_COMPARAVEIS`). Colômbia, China, Índia e Japão não têm o dado no Banco Mundial para 2024; os números
  deles batem com o que os próprios governos divulgam, mas não foram conferidos por API.
- Se a API falhar, fica o bloco `paises` da cópia versionada.

### Orçamento (saúde, educação e juros pagos)

Dos arquivos do Explorer (`site/public/data/explorer/<ano>.json`, Portal da Transparência), no build:
valor pago (realizado) da função 10 (saúde), da função 12 (educação) e do grupo de despesa 2 (juros e
encargos da dívida).

## Conferência com o RMD de outubro de 2026

Texto do relatório (PDF "Texto_RMD Outubro", 23 páginas) baixado e lido em 30/11/2026.

| Número | Planilha (pipeline) | Texto do RMD |
|--------|--------------------|--------------|
| Estoque da DPF | R$ 9.500,57 bi | R$ 9.500,57 bilhões |
| Vence em 12 meses | 20,29% | 20,29% |
| Prazo médio | 4,04 anos | 4,04 anos |
| Custo médio 12 meses (DPF) | 12,72% a.a. | 12,72% a.a. |
| Custo médio 12 meses da DPMFi (aba 4.2) | 12,99% a.a. (set: 13,03%) | 12,99% a.a. (set: 13,03%) |
| Custo médio das emissões da DPMFi (aba 4.3) | 13,78% a.a. (set: 13,89%) | 13,78% a.a. (set: 13,89%) |
| Reserva de liquidez (aba 6.1) | R$ 1.254,09 bi (set: R$ 1.272,56 bi; out/2025: R$ 1.047,61 bi) | R$ 1.254,09 bilhões (set: R$ 1.272,56 bilhões; out/2025: R$ 1.047,61 bilhões) |
| Índice de liquidez (aba 6.1) | 8,10 meses | 8,10 meses |
| Instituições financeiras | 30,96% (R$ 2.829,74 bi) | 30,96% (R$ 2.829,74 bilhões) |
| Previdência | 22,84% (R$ 2.087,43 bi) | 22,84% (R$ 2.087,43 bilhões) |
| Fundos | R$ 2.039,41 bi | R$ 2.039,41 bilhões |
| Não residentes | 9,99% | 9,99% |
| Tesouro Direto | 3,12% | 3,12% |
| Seguradoras | 3,34% | 3,34% |
| Taxa flutuante (Selic) | 51,89% | 51,89% |

Cronograma (aba 3.4): o texto não traz os vencimentos mês a mês, então a conferência é indireta. Os 12
primeiros meses lidos (nov/2026 a out/2027) somam R$ 1.900,6 bi, 20,80% do total da aba (R$ 9.139,10 bi),
e o texto diz que a DPMFi a vencer em até 12 meses é 20,80% e que o estoque da DPMFi é R$ 9.139,10 bilhões.
Os maiores meses são março e setembro (vencimentos de LFT): mar/2027 com R$ 588,0 bi e set/2027 com
R$ 507,3 bi.

Banco Central em out/2026: DBGG 83,70% do PIB, DLSP 69,70% do PIB, reservas internacionais
US$ 365,0 bi, meta da Selic 13,75% a.a., IPCA em 12 meses 4,63%. Estes números vêm só da API do SGS:
não foram conferidos contra outra publicação. DPF em % do PIB, calculada: 70,6%.

Fatores de variação (aba 2.9): a soma de cada ano bate com a diferença de estoque entre dezembros
(2025: 439,1 + 880,0 = 1.319,0 = 8.635,09 − 7.316,07). De jan/2014 a out/2026, a dívida cresceu
R$ 7,38 tri: R$ 6,45 tri de juros apropriados e R$ 0,94 tri de títulos vendidos além dos pagos.

## Cuidados

- **Duas contas de juros.** Os juros nominais do BC (R$ 868 bi em 2025) contam tudo o que a dívida
  acumulou no ano, pago ou não. O orçamento (grupo 2, R$ 364 bi pagos em 2025) conta o que saiu do caixa,
  e parte dos juros entra lá como amortização ou refinanciamento. A página usa o BC para o custo e cita
  o orçamento, com link para o Explorer.
- **DPF × DBGG.** A DPF (Tesouro) é a dívida do governo federal com o público. A DBGG (BC) soma estados,
  prefeituras e as operações compromissadas do BC. A página mostra as duas. Para comparar países vale a
  conta do FMI (ver "FMI: comparação com outros países").
- **Saúde e educação** são o gasto federal pago, inclusive o que a União repassa a estados e prefeituras.
- **Quando uma fonte falha.** O programa roda a cada publicação. Se uma fonte não responder, o que falta
  vem da versão anterior mais nova entre duas: a última publicada, lida do espelho
  (`tratados/federal/divida.json`), e a cópia versionada em `pipeline/referencia/`, que só muda quando
  alguém roda o programa e commita. "Mais nova" é pelo mês do RMD e, no empate, por `gerado_em`. Se o
  Tesouro inteiro falhar, a página fica com essa versão anterior; a cópia versionada não é tocada.
  `--sem-baixar` continua só copiando a cópia versionada, sem rede.
  Na prática isso acontece quase sempre: o site do Tesouro (`www.tesourotransparente.gov.br`) derruba as
  conexões que vêm do GitHub ("Connection reset by peer"). Em 12 publicações de 29 e 30/11/2026, o download
  funcionou em 2. O CAPAG, que usa o mesmo site, falha e funciona nas mesmas publicações, e as 4 tentativas
  dele (65 segundos) nunca recuperaram: ou a máquina daquela publicação passa, ou não passa. Por isso não há
  repetição de tentativas aqui; o que resolve é guardar a última versão que baixou.
  Um limite: o espelho só reenvia arquivo que mudou de tamanho. Mês novo sempre muda; uma revisão de valor
  com o mesmo número de caracteres não muda, e aí o espelho fica com a versão anterior.

## Não usado (e por quê)

- CKAN do Tesouro Transparente, conjunto `estoque-da-divida-publica-federal`: CSV de 12 MB com o estoque
  por título, sem detentores; o anexo do RMD já traz tudo num arquivo só.
- CKAN, `fatores-de-variacao-da-divida-publica-federal`: os mesmos fatores da aba 2.9 do anexo, que
  já usamos.
- Não há conjunto de detentores no CKAN (a busca por "detentores" volta vazia).
- Do anexo do RMD, continuam sem uso: 2.1 (estoque por título), 3.6 (cronograma da dívida externa),
  4.1 (custo médio mensal) e a coluna "Valor Prudencial" da 6.1. As abas 3.4, 4.3 e 6.1
  e a linha "DPMFi" da 4.2 passaram a ser usadas em 30/11/2026.
