# A fonte do recurso nos portais de transparência das prefeituras, sistema por sistema

Levantamento de 16 e 17/12/2026. A pergunta é se o portal de transparência da própria prefeitura mostra **a quem ela
pagou** (o credor, com CNPJ) e **com que dinheiro** (a fonte do recurso). Interessam sobretudo as fontes de emenda
parlamentar:

- 706, "Transferência Especial da União" (a emenda Pix);
- 710, a transferência especial dos estados;
- o código de acompanhamento 3110 (emenda individual) ou 3120 (emenda de bancada).

A pergunta vale para os estados onde nenhum tribunal de contas tem robô no site. Ela vem do problema do painel do
TCU: quando a emenda Pix ou o fundo a fundo cai numa conta geral da prefeitura, o painel perde o rastro, mas a
prefeitura continua marcando a fonte em cada empenho.

Hoje há robô de tribunal para AC, AM, CE, ES, MG, PB, PE, PR, RS, SC, SP e TO (`pagamentos*.py`). Ficam de fora
AL, AP, BA, GO, MA, MS, MT, PA, PI, RJ, RN, RO, RR e SE. Os 15 estados sem robô estão sendo vistos por outra sessão,
pelo lado dos tribunais.

O mapa de qual cidade usa qual sistema é o da folha municipal (`pipeline/referencia/folha-municipal/orgaos.csv`). Os
moradores são as estimativas do IBGE para 2025.

**Graus:**

- **visto nos dados**: a resposta real do portal trouxe o campo;
- **não achei**: procurei e não estava lá;
- **não testado**: ficou para depois.

**Nota do robô:**

- **3**: a fonte vem em cada linha, numa API ou num arquivo que sai em poucos pedidos;
- **2**: a fonte só vem por filtro ou no detalhe de cada empenho;
- **1**: a fonte só aparece na tela, ou há captcha;
- **0**: o portal não mostra a fonte, ou o sistema não tem despesa.

## Resumo

- **A fonte aparece em quase todos os sistemas.** Dos 24 sistemas olhados, 19 mostram no portal da prefeitura a
  fonte de cada despesa junto com o credor, seja na linha, por filtro ou no detalhe. Em quase todos eles achei um
  pagamento de emenda a uma empresa com CNPJ. A prefeitura informa a mesma marcação que manda ao tribunal, e o
  portal a publica.
- **O melhor caminho para os estados sem robô de tribunal é a Núcleo Gov.** Ela atende 221 prefeituras desses estados,
  quase todas em Goiás, com 5,3 milhões de moradores. O protótipo de robô ficou pronto e rodou em 10 cidades:
  - os totais pagos ficam a no máximo 6% do que cada prefeitura declarou ao Tesouro;
  - a checagem de CPF passou.
- **Os próximos, pela cobertura nova:**
  - Fator: 149 cidades da BA, 3,8 milhões de moradores, nota 3;
  - Fiorilli: 135 cidades em MS, PI, MT, RJ e RR, nota 3. O SCPI da Fiorilli também atende boa parte do MA, por
    trás de outros portais;
  - Top Solutions: 64 cidades do RN, nota 3;
  - Pública: 27 cidades de RO, nota 3;
  - Agili: 42 cidades do MT, nota 3.
- **O CR2 (98 cidades do PA) não tem despesa própria.** Ele manda para o Governo Transparente, que recusa o acesso
  (403) em todo o site. O que o CR2 tem é um cadastro de emendas, com credor em texto e sem a fonte.
- **O IPM pede captcha** (Cloudflare Turnstile) antes de mostrar o primeiro empenho. Paramos ali.
- **A marcação muda conforme o tribunal do estado.** Os padrões vistos:
  - Goiás: a tabela do TCM-GO (`1.81.000` emenda individual, `1.80`/`1.82` transferência especial e bancada,
    `1.37` emenda estadual);
  - MG, MS, SC, BA e RJ: o código da STN com o de acompanhamento (`17063110`, `2.706.000.3110`);
  - RO: código próprio (`17060100`);
  - PR: código próprio (`21017`, `867`);
  - SP: o padrão AUDESP (`05.800.0279` com o texto "EMENDA PARLAMENTAR").

  O robô precisa ler as duas coisas: o código, quando há, e a palavra "emenda" ou "transferência especial" na
  descrição.
- **Limite importante:** a emenda de saúde que chega fundo a fundo nem sempre vem numa fonte de emenda. Muitas
  prefeituras a lançam na fonte geral do SUS ("Atenção Primária", "MAC"). Algumas a separam no detalhamento, como
  Anápolis ("Emendas Parlamentares Individuais - MAC"). Onde não separam, o portal não distingue a emenda do resto do
  dinheiro do SUS.

## Tabela geral

Prefeituras e moradores pelo mapa da folha. "Sem tribunal" são as cidades dos 14 estados sem robô de tribunal.

| Sistema | Prefeituras | Moradores | Sem tribunal | Moradores sem tribunal | Onde está a fonte | Emenda vista (exemplo) | Nota |
|---|---:|---:|---:|---:|---|---|---|
| **Núcleo Gov** | 253 | 5,9 mi | 221 (GO 217) | 5,30 mi | em cada empenho (Megasoft, Centi); por filtro de fonte (sgdespesas) | Abadiânia/GO, fonte 1.81.000 | **3** (protótipo feito) |
| **Fator** | 149 | 3,8 mi | 149 (BA) | 3,78 mi | em cada empenho, STN de 8 dígitos com o código de acompanhamento | Cícero Dantas/BA, 17063110 | **3** |
| **Fiorilli** (SCPI) | 447 | 8,1 mi | 135 (MS 38, PI 35, MT 33, RJ 10, RR 8) | 3,08 mi | em cada linha da "Despesas Gerais", com Fonte STN, código de acompanhamento e "Emenda Parlamentar" | Alcinópolis/MS, 1.706 / 3110 | **3** |
| **CR2** | 166 | 6,1 mi | 141 (PA 98, PI 24) | 5,33 mi | não tem despesa própria; cadastro de emendas com execução, sem a fonte | Dom Inocêncio/PI, credor em texto | **2** (só o cadastro de emendas) |
| **Top Solutions** | 64 | 1,3 mi | 64 (RN) | 1,26 mi | API por fonte, fonte em cada empenho | Ceará-Mirim/RN, 17060000 | **3** |
| **Pública** (publicaro) | 27 | 0,7 mi | 27 (RO) | 0,73 mi | em cada empenho, com filtro "só emendas" e o vínculo da emenda | Buritis/RO, fonte 706 | **3** |
| **Agili** | 46 | 1,1 mi | 42 (MT 41) | 0,92 mi | em cada empenho (`fonteRecurso`) | Aripuanã/MT, 1.706.3110000 | **3** |
| **PortalTP** | 164 | 4,5 mi | 23 (BA 14, RJ 9) | 1,18 mi | em cada empenho e pagamento, STN de 12 dígitos | Canavieiras/BA, 170600000000 | **3** |
| **Betha** | 378 | 9,2 mi | 46 (MS 17, MT 12, RJ 8, RO 7) | 1,38 mi | filtro pela descrição; código só no detalhe; CNPJ mascarado | Angélica/MS, 27063110 | **2** |
| **cidade360** (Pronim TB) | 205 | 5,7 mi | 15 (RJ 14) | 1,14 mi | relatório por fonte até o empenho; detalhe com "Nº/Ano Emenda Parlamentar" | Araruama/RJ, 2706 | **2** |
| **GP** (gp.srv.br) | 32 | 1,2 mi | 32 (MT 31) | 1,17 mi | só no detalhe de cada empenho | não achei emenda federal | **2** |
| **Elotech** | 165 | 3,9 mi | 18 (RO 12) | 0,55 mi | filtro por fonte na API e no detalhe | Cacoal/RO, 17060100 | **2** |
| **io.org.br** (IMAP) | 72 | 1,5 mi | 72 (BA 67) | 1,46 mi | só no detalhe (4 dígitos, sem código de acompanhamento); a maioria manda a despesa para outro sistema | não achei | **2** (onde a despesa é própria) |
| **Sudoeste** (Webrun) | 21 | 0,8 mi | 21 (BA) | 0,78 mi | só no detalhe (4 dígitos) | Macaúbas/BA, histórico cita "EMENDA PARLAMENTAR" | **2** |
| **3Tecnos / Município Online** | 33 + 21 | 0,9 + 1,4 mi | 33 + 15 (SE 36) | 1,42 mi | no JSON de cada empenho, STN de 8 dígitos | Eunápolis/BA, 16603110 | **2** |
| **administracaopublica** | 25 | 0,7 mi | 25 (MA 19, PI 6) | 0,69 mi | módulo de emendas preenchido à mão; a despesa geral fica no SCPI da Fiorilli | Arari/MA | **3** só no módulo de emendas |
| **Web Service Sistemas** | 30 | 0,6 mi | 30 (MA) | 0,59 mi | sem despesa; manda para o SCPI da Fiorilli ou o Governo Transparente | — | **0** (o sistema) |
| **KBF** | 14 | 0,8 mi | 14 (BA) | 0,76 mi | só faz a folha; a despesa vai para o Município Online ou a Fator | — | **0** (o sistema) |
| **SMARAPD** | 27 | 3,5 mi | 0 | — | em cada empenho (vínculo) | Ituiutaba/MG, 1.706.000.3110 | **3** |
| **cidadesmg** | 118 | 1,5 mi | 0 | — | em cada empenho, padrão do TCE-MG | 2710003210, 1600003110 | **3** |
| **Siplan** | 93 | 0,7 mi | 0 | — | filtro por fonte; o código de acompanhamento só no detalhe | Andrelândia/MG, 2.706.000 / 3110 | **2** |
| **Memory** | 120 | 1,4 mi | 0 | — | só no detalhe; módulo de emendas barato | 1.600.000.3120 | **2** |
| **IPM** (Atende.Net) | 224 | 8,4 mi | 0 | — | não vista: captcha antes dos dados | não testado | **1** |

Os sistemas sem cidade fora dos tribunais (SMARAPD, cidadesmg, Siplan, Memory e IPM) servem de comparação. Também
dariam a fonte mês a mês onde o tribunal só tem o arquivo anual (MG).

**Atenção:** a coluna `empresa` do mapa é a do sistema de **folha**. Para a despesa, várias cidades marcadas como
io.org.br, KBF, Web Service Sistemas e administracaopublica mandam para outro sistema (Fator, Município Online, SCPI
da Fiorilli, Governo Transparente). Um robô de despesa tem de seguir o link do menu "Despesas" de cada portal.

## Sistema por sistema

### Núcleo Gov (acessoainformacao.&lt;cidade&gt;.go.gov.br): nota 3, protótipo feito

Testado em Abadiânia, Panamá, Anápolis, Palestina de Goiás e em mais 7 cidades de GO, no protótipo. Todos os 253
portais do mapa foram visitados, um pedido por página inicial, para saber qual módulo de despesa cada um usa. O
resultado está em `pipeline/referencia/despesa-municipal/nucleogov-modulos.csv`.

| Pergunta | Resposta | Grau |
|---|---|---|
| Despesa pública, sem login? | Sim. O portal mostra a despesa do sistema de contabilidade da prefeitura por um de três módulos | visto nos dados |
| Credor, valores? | Megasoft: CNPJ e nome em `cnpjENomeDoFornecedor`, com o **CPF inteiro** da pessoa física. Centi: o CPF já vem mascarado. Os três trazem empenhado, liquidado e pago, com as anulações | visto nos dados |
| Fonte? | Megasoft: `tituloDaFonte` em cada empenho ("1.81.000 - Emendas Parlamentares Individuais"). Centi: `FonteRecurso` e `DestinacaoRecurso` em cada empenho. sgdespesas: não está na linha, mas o filtro `fonte` funciona e a lista de fontes separa as emendas ("180.000 Emendas Parlamentares Individuais UNIAO Transf. Especial", "137.000 ...ESTADO...") | visto nos dados |
| API? | `POST <portal>/api` com `{"multi_request": true, "params": "{\"a\":{\"acao\":\"megasoft/empenhos\",...}}"}`, a mesma da folha. Megasoft: 1.000 empenhos por página, o ano todo. Centi: um período por pedido, sem paginação. sgdespesas: `limit "início, 1000"` | visto nos dados |
| Custo de um ano | Megasoft: cerca de 7 a 15 pedidos. Centi: cerca de 12 a 40 pedidos (o mês com empenhos demais volta **vazio**, sem erro, e o robô divide o mês). sgdespesas: um ou dois pedidos por fonte de emenda (cerca de 20 a 30 fontes) | visto nos dados |
| Cobertura sem tribunal | 221 prefeituras. Megasoft em 108 (1,08 mi de moradores) e Centi em 71 (1,67 mi) dão a despesa inteira. sgdespesas em 30 (2,15 mi; Anápolis, Aparecida de Goiânia, Formosa...) dá só as fontes de emenda. Ficam fora do protótipo: 3 com o módulo da Fiorilli, 2 com o "despesas" antigo (BA), 2 com o da SGP e 5 sem módulo ou com o portal novo em React | visto nos dados |

Exemplos de pagamento com fonte de emenda:

- Abadiânia: CONSTRUARQ CONSTRUCAO E ARQUITETURA LTDA (13.369.492/0001-39), R$ 777 mil pagos, fonte 1.81.000,
  "pavimentação em bloquetes".
- Anápolis: HOSPITAL E MATERNIDADE THEREZINHA DE JESUS (21.583.042/0038-64), R$ 1,54 mi pagos, fonte 137.000
  (emenda estadual).

### Fator (transparencia.fatorsistemas.com.br): nota 3

Testado em Abaré, Cícero Dantas e Livramento de Nossa Senhora (BA). De passagem: Iaçu, Palmeiras e Jeremoabo, marcadas
no mapa como io.org.br ou KBF, mandam a despesa para a Fator.

| Pergunta | Resposta | Grau |
|---|---|---|
| Despesa pública? | Sim, sem login e sem captcha (o script do reCAPTCHA está comentado na página) | visto nos dados |
| Credor, valores? | Nome e CPF/CNPJ, empenhado e pago | visto nos dados |
| Fonte? | No detalhe, que vem na mesma resposta da lista: "Fonte do Recurso" em código STN de 8 dígitos com o código de acompanhamento (15000000, 16003110, 17063110, 27063110). Também há o filtro `fonte=<id>`, mas o id muda por cidade e por ano (sai do `<select id="fonte">` de `despesa.php`) | visto nos dados |
| API? | `GET dados/carregaDespesa.php?id=pm_<cidade>&...`, o período inteiro numa resposta. Os campos de seleção múltipla têm de ir **vazios**; com `-1`, a resposta volta sem nada | visto nos dados |
| Custo de um ano | Poucos pedidos com o filtro de fonte; sem o filtro, cerca de 3 MB a cada 10 dias | visto nos dados |

Exemplos:

- Abaré: Paralela Engenharia (22.491.677/0001-02), R$ 313 mil, fonte 27063110.
- Cícero Dantas: TP Locações (37.015.700/0001-60), R$ 104.649,50, fonte 17063110. São 21 pagamentos nessa fonte em
  2025.

### Fiorilli (SCPI, "Portal da Transparência" em ASP.NET): nota 3

Testado em Alcinópolis/MS, Cáceres/MT e Beneditinos/PI. Dom Inocêncio/PI estava fora do ar.

| Pergunta | Resposta | Grau |
|---|---|---|
| Despesa pública? | Sim, a tela "Despesas Gerais" (`DespesasPorEntidade.aspx`) | visto nos dados |
| Credor, valores? | Fornecedor e CPF/CNPJ (o CPF vem meio mascarado), empenhado, liquidado e pago | visto nos dados |
| Fonte? | Em cada linha: Fonte (706), Cód. Fonte/CO (3110), Fonte STN (1.706), "Compl. Fonte STN" ("3110-Transf.União Emenda Parlam. individual", 3210, 3130) e "Emenda Parlamentar (EP)". Beneditinos não tem as colunas Compl./EP, só a Fonte STN | visto nos dados |
| API? | Com 4 pedidos (Default.aspx, `RecuperarDados`, a página e o POST de exportação) sai o CSV do ano inteiro. A exportação ignora os filtros de data e de coluna | visto nos dados |
| Custo de um ano | 4 pedidos; Alcinópolis 2026 deu 3,3 MB e 5.579 linhas, 342 delas com o código 3110 | visto nos dados |

Exemplo: Alcinópolis, empenho 1946 de 05/11/2026, CONSTRUMAX CONSTRUCOES LTDA (04.109.075/0001-66), R$ 1.699.383,05
empenhados, fonte 1.706 / 3110. O SCPI também atende cidades do MA marcadas no mapa como Web Service Sistemas e
administracaopublica, em impulsecloud, gestaopublica.cloud, contabilgov.cloud, adtrcloud e IPs soltos (não testado
lá).

### CR2 (portalcr2.com.br): nota 2, só pelo cadastro de emendas

Testado em Abaetetuba, Acará e Alenquer, no PA, e em Dom Inocêncio, no PI.

| Pergunta | Resposta | Grau |
|---|---|---|
| Despesa pública? | O módulo "Despesas" só tem links para outro sistema. No PA o destino é quase sempre o Governo Transparente, que respondeu **403 "Access denied"** em todo o site, no curl e no navegador. No PI, é o SCPI da Fiorilli | visto nos dados |
| Credor, valores? | Na API Bubble aberta (`/api/1.1/obj/<tipo>`), `emendas_parlamentares` (11.897) ligada a `execucao_financeira` (17.290 linhas, 16.241 com credor): credor em texto, número do empenho, empenhado, liquidado e pago | visto nos dados |
| Fonte? | Não há código de fonte. A emenda traz o parlamentar, o código e a modalidade | não achei |
| Custo | Cerca de 300 pedidos para todos os clientes de uma vez | visto nos dados |

A qualidade depende da prefeitura. Dom Inocêncio lança pagamentos a fornecedores; Acará só lança o repasse da União.
**Aviso:** a mesma API lista como legíveis os tipos `user`, `ouvidoria_sic`, `manifestacao`,
`mensagens_manifestacao` e `log`. Não foram abertos, mas podem expor dado pessoal.

### Top Solutions (RN): nota 3

Testado em Ceará-Mirim e em mais cidades do RN. Assú não publica despesa ali (a API responde DPT001).

| Pergunta | Resposta | Grau |
|---|---|---|
| Despesa pública? | Sim, API JSON aberta em `<órgão>.apitransparencia.topsolutionsrn.com.br` | visto nos dados |
| Credor, valores? | Credor e CNPJ (o CPF vem mascarado), empenhado, liquidado e pago | visto nos dados |
| Fonte? | `despesa/despesaporclassificacaoasync?strClassificarPor=fonte` dá o resumo por fonte, e `despesa/empenhospordespesaasync?classificacaoPor=fonte&codId=27003110` dá os empenhos de cada fonte. A fonte tem 8 dígitos, com o código de acompanhamento (17060000, 27003110, 26003120, 27103210) | visto nos dados |
| Custo de um ano | De 1 a 100 pedidos | visto nos dados |

Exemplo: Ceará-Mirim, M2 ENGENHARIA EIRELI (19.119.769/0001-51), R$ 1.990.000,00, fonte 17060000.

### Pública (transparencia.&lt;cidade&gt;.ro.gov.br, Laravel com Inertia): nota 3

Testado em Ariquemes e Buritis.

| Pergunta | Resposta | Grau |
|---|---|---|
| Despesa pública? | Sim; com os cabeçalhos `X-Inertia`, a página devolve JSON | visto nos dados |
| Fonte? | `FONTECODIGO` ("706 - Transferência Especial da União", sem o código de acompanhamento), `VINCULO` (costuma trazer o nome do parlamentar ou o número da emenda) e `FK_EP_EMENDA`. O filtro `despesEmendas=S` dá só as emendas: 1.288 empenhos em Ariquemes, 84 em Buritis | visto nos dados |
| Exportação? | `export=csv`, tudo num pedido. **O CSV traz o CPF inteiro** de pessoa física; o JSON mascara | visto nos dados |

Exemplo: Buritis, MJ CONTRUÇÕES LTDA (07.783.504/0001-74), R$ 560.361,80, fonte 706, "Emenda Parlamentar n°
202544860013".

### Agili (transparencia.agilicloud.com.br): nota 3

Testado em Aripuanã e Carlinda, no MT.

| Pergunta | Resposta | Grau |
|---|---|---|
| Despesa pública? | Sim | visto nos dados |
| Fonte? | `fonteRecurso` em cada linha ("1.706.3110000 - ...emendas parlamentares individuais"), com o CNPJ, o favorecido e os valores | visto nos dados |
| API? | `POST api/contabilidade/despesas/empenhosporexercicio/obterdadosempenhosporexercicio` com o cabeçalho `uc: <órgão>` em minúsculas (o urllib do Python troca para `Uc`, e o servidor recusa). Aceita `size=500`. Cada consulta cobre no máximo 366 dias. Os ids das fontes de emenda saem de `GetFonteRecurso?filtro=3110` | visto nos dados |
| Custo de um ano | Cerca de 25 pedidos em Aripuanã | visto nos dados |

Exemplo: Aripuanã, empenho 7295/2026, H R CONSTUCOES LTDA (36.297.259/0001-93), R$ 4.722,18, fonte 1.706.3110000.

### PortalTP (&lt;cidade&gt;-&lt;uf&gt;.portaltp.com.br): nota 3

Testado em Canavieiras/BA e Aperibé/RJ. Belo Campo/BA devolve lista vazia e parece não publicar mais por ali.

| Pergunta | Resposta | Grau |
|---|---|---|
| Fonte? | `fonte_recurso` em cada empenho e pagamento, código de 12 dígitos e descrição ("170600000000 - Transferencia Especial da Uniao") | visto nos dados |
| API? | `GET /api/transparencia.asmx/json_empenhos?ano=AAAA&mes=M` (e `json_pagamentos`, `json_liquidacoes`), um mês por pedido. O CNPJ vem inteiro e o CPF mascarado | visto nos dados |
| Custo de um ano | 12 pedidos por tipo | visto nos dados |

Exemplo: Canavieiras, pagamento de 23/12/2025, ARQTEC ARQUIVOS DIGITAIS LTDA (52.702.827/0001-40), R$ 28.657,49,
fonte 170600000000. Em Aperibé, não achei emenda nos meses olhados.

### Betha (transparencia.betha.cloud): nota 2

Testado em Angélica/MS, Canarana/MT e Abdon Batista/SC. Usa o mesmo token anônimo do robô da folha.

- `POST /busca-textual/{consulta}` com `{"descricaoRecurso": [...], "anoExercicio": [...]}` filtra pela descrição da
  fonte.
- O código com o de acompanhamento (27063110, 17063110000000) só aparece em `/busca/{consulta}/detalhes/{id}`.
- **O CNPJ vem mascarado** (`03.688.640/****-**`, só os 8 primeiros dígitos).
- Um ano custa de 70 a 220 pedidos.
- Vi emenda em Angélica e em Abdon Batista; em Canarana, não achei nos meses olhados.

### cidade360 (Pronim TB): nota 2

Testado em Araruama/RJ e Agudo/RS. Não há API JSON: são páginas ASP que guardam o filtro na sessão.

- Para chegar ao empenho, é preciso descer fonte → detalhamento → natureza → credor → empenho.
- O detalhe do empenho traz a fonte (2706, 1706), o detalhamento, o CNPJ e um campo "Nº/Ano Emenda Parlamentar".
- Um ano só com as fontes de emenda dá de 20 a 60 pedidos.

### GP (gp.srv.br): nota 2

Testado em Alta Floresta e Barra do Garças, no MT.

- A fonte só aparece no detalhe de cada empenho, no fim da dotação. São cerca de 24 mil pedidos por ano em Alta
  Floresta.
- O filtro por fonte só muda o quadro por função.
- A tela "Emendas Impositivas" é das emendas dos vereadores (fonte 1.500.0000750).
- Não achei emenda federal.

### Elotech (&lt;cidade&gt;.oxy.elotech.com.br): nota 2

Testado em Cacoal/RO e Altamira do Paraná/PR.

- `GET /portaltransparencia-api/empenhos/lista?...&fonteRecurso=<código>&size=1000` filtra por fonte.
- O CNPJ completo vem no nome do credor.
- Exemplo: Cacoal, fonte 17060100 "Transferência Especial da União - Emenda Individual".
- Um ano custa de 5 a 10 pedidos, só com as fontes de emenda.

### io.org.br (IMAP): nota 2 onde a despesa é própria

Das 9 prefeituras olhadas, só Itabela tem despesa própria (`sai2.io.org.br/v3/despesa/empenho`, POST com
`gov-path`).

- O ano inteiro vem num pedido.
- A fonte só vem no detalhe, com 4 dígitos e sem o código de acompanhamento.
- A lista manda o **CPF inteiro**.
- As outras prefeituras mandam a despesa para o Município Online, o Kalana ou a Fator; em Apuarema, Caravelas,
  Itatim e Milagres a API própria veio vazia.
- Não achei emenda.

### Sudoeste (Webrun): nota 2

A grade de um mês vem num pedido, mas pesado (16 MB em Guanambi), e sem a fonte.

- A fonte fica no detalhe (`openform.do?formID=8818&filter=T1.CHAVE=O-<cod>`), com 4 dígitos.
- Exemplo: Macaúbas, ambulância de R$ 281.300 na fonte 1601, com o histórico citando "EMENDA PARLAMENTAR Nº
  10931270000124007".
- Dá para filtrar pelo histórico antes de pedir o detalhe.

### 3Tecnos e Município Online: nota 2

É o mesmo caso: o `tecnos3.py` da folha já atende os dois.

- A lista sai por postback ASP.NET, um mês por vez, com CNPJ e histórico.
- A fonte sai em JSON de `GET /Servicos/Despesa.aspx?...&operacao=Empenhos&sequencial=..`, com `cd_fonteRecurso` de
  8 dígitos e `nu_emendaParlamentar` (vazio nos casos vistos).
- Exemplo: Eunápolis, APAE (63.171.045/0001-49), R$ 100 mil, fonte 16603110.
- Custo: cerca de 3.000 pedidos por ano numa cidade média.

### administracaopublica (MA, PI) e Web Service Sistemas (MA)

A despesa geral não é desses sistemas: o site manda para o SCPI da Fiorilli ou para o Governo Transparente.

- O módulo "Execução Orçamentária e Financeira das Emendas" da administracaopublica traz, numa página, a emenda, o
  empenho, o credor com CNPJ, o valor e a fonte. Arari/MA tem 71 linhas.
- Esse módulo é preenchido à mão: Buriti Bravo está vazio, e Flores do Piauí marcou uma emenda estadual com a fonte
  500 (recurso livre).
- O módulo "Emendas Federais" da Web Service lista as emendas recebidas, sem credor.

### KBF: nota 0

Só faz a folha. Eunápolis manda a despesa para o Município Online e Jeremoabo para a Fator.

### SMARAPD, cidadesmg, Siplan e Memory (só em SP e MG)

- **SMARAPD**: `POST /paiportalserver/modulovisao/filter`, com Referer e Origin do portal. Filtrar o vínculo por
  "706" dá só as emendas. Exemplo: Ituiutaba/MG, 1.706.000.3110 e 2.710.000.3210. Em Pitangueiras/SP vem o padrão
  AUDESP com o texto "EMENDA PARLAMENTAR". **Pitangueiras publica o CPF de pessoa física sem máscara.**
- **cidadesmg**: JSF, fonte de 10 dígitos em cada linha, 100 linhas por página, cerca de 55 pedidos por ano. O curl
  com User-Agent de navegador passou pela Cloudflare.
- **Siplan**: a lista filtra por fonte (`2.706.000`); o código 3110 e o campo "Emenda Impositiva" só aparecem no
  detalhe (1,5 MB por empenho). O portal limita a velocidade, e o erro 500 mostra o stack trace do Laravel.
- **Memory**: OData com os parâmetros em cookies. A fonte só vem no detalhe (5.272 pedidos por ano em Alvarenga), mas
  o módulo de emendas é barato. O nome de MEI vem com o CPF embutido.

### IPM (Atende.Net): nota 1

Testado em Agrolândia/SC e Aceguá/RS. Empenho Emitido e Pagamentos abrem sem login, mas o botão Consultar dispara um
Cloudflare Turnstile interativo. Paramos ali, sem resolver nem contornar.

## Avisos ao dono

Dados pessoais à mostra (nada disso foi guardado):

- a Megasoft (Núcleo Gov) e o io.org.br mandam o CPF inteiro na API pública;
- o SMARAPD de Pitangueiras mostra o CPF sem máscara;
- o CSV da Pública traz o CPF inteiro;
- na Memory, o nome de MEI vem com o CPF.

O robô joga fora o CPF e o nome de toda pessoa física.

Outros avisos:

- **CR2:** a API Bubble lista como legíveis `user`, `ouvidoria_sic` e `manifestacao`. Não foram abertos.
- **Captcha:** o IPM tem Cloudflare Turnstile antes dos dados.
- **Acesso recusado:** o Governo Transparente (despesa da maior parte do PA) respondeu 403 em todo o site, deste IP.

## O protótipo (Núcleo Gov)

```
uv run despesa-municipal coletar nucleogov --uf GO --ano 2025 --municipios Abadiânia Panamá ...
uv run despesa-municipal resumo nucleogov --ano 2025
uv run despesa-municipal checar nucleogov --ano 2025     # a checagem de 11 dígitos
```

O código está em `pipeline/src/orcamento_pipeline/despesa_municipal/` e segue o molde da folha: um robô por sistema
em `robos/`, o mesmo mapa `orgaos.csv` e a mesma pausa entre pedidos.

- **Saída:** grava em `data/despesa-municipal/nucleogov-<ano>.csv`, fora do git e do bucket. A situação de cada
  cidade fica em `pipeline/referencia/despesa-municipal/estado/nucleogov.csv`.
- **Colunas:** uma linha por empenho, com unidade, número, data, credor, CNPJ, empenhado, liquidado, pago, fonte
  (código e descrição), a fonte em português simples (as mesmas categorias de `pagamentos_sp.FONTES`), elemento,
  modalidade de licitação e histórico.
- **Pessoa física:** sai sem nome, sem CPF e sem histórico.

Rodado em 17/12/2026 para 2025, em 10 cidades de Goiás com 589 mil moradores (63.709 empenhos):

| Cidade | Módulo | Empenhos | Pago | Declarado ao Tesouro (DCA) | Diferença | Pago com fonte de emenda |
|---|---|---:|---:|---:|---:|---:|
| Abadiânia | Megasoft | 6.313 | R$ 99,9 mi | R$ 94,3 mi | +6% | R$ 1,34 mi |
| Aporé | Centi | 13.553 | R$ 70,1 mi | R$ 68,1 mi | +3% | R$ 1,36 mi |
| Britânia | Megasoft | 6.919 | R$ 50,1 mi | R$ 49,8 mi | +1% | 0 |
| Corumbá de Goiás | Megasoft | 4.632 | R$ 56,5 mi | R$ 58,4 mi | −3% | R$ 2,04 mi |
| Nova Glória | Megasoft | 5.178 | R$ 40,7 mi | R$ 39,5 mi | +3% | R$ 0,98 mi |
| Panamá | Centi | 7.162 | R$ 35,9 mi | R$ 35,5 mi | +1% | 0 |
| Perolândia | Centi | 9.673 | R$ 61,7 mi | R$ 60,1 mi | +3% | R$ 0,70 mi |
| Pires do Rio | Centi | 10.120 | R$ 181,6 mi | R$ 175,3 mi | +4% | 0 |
| Anápolis | sgdespesas | 84 | só as fontes de emenda | — | — | R$ 37,5 mi |
| Formosa | sgdespesas | 75 | só as fontes de emenda | — | — | R$ 2,8 mi |

O pago passa um pouco do declarado porque o portal traz todos os órgãos da cidade juntos. Abadiânia, por exemplo,
inclui a Câmara e o SAAE. O repasse da prefeitura à Câmara aparece então duas vezes: quando a prefeitura repassa e
quando a Câmara paga. O zero de emenda em Britânia, Panamá e Pires do Rio é o que a prefeitura informou: elas não
usaram fonte de emenda em 2025, ou lançaram a emenda de saúde na fonte do SUS (ver "Limite importante").

**Cobertura nova, se rodar em todas:**

- 179 prefeituras de GO e MT com a despesa inteira (Megasoft e Centi), 2,75 milhões de moradores;
- mais 30 com só as fontes de emenda (sgdespesas), 2,15 milhões.

Ao todo, 209 cidades e 4,9 milhões de moradores em estados sem robô de tribunal. Uma cidade pequena leva de 1 a
5 minutos com 1,5 s entre pedidos.

## A carga e o site (17/12/2026)

Rodada em 17/12/2026 para 2025, com ordem do dono, nas 253 prefeituras da Núcleo Gov: 188 com a despesa inteira
(167 GO, 20 TO, 1 MT), 31 só com as fontes de emenda (sgdespesas, nas cidades maiores) e 34 sem módulo de despesa.
1.333.618 empenhos, nenhum CPF. O pago com fonte de emenda soma R$ 344 mi nas cidades completas e R$ 186 mi nas de
"só emendas".

No site entra só Goiás (`uv run pagamentos-nucleogov --ano 2025` grava `pagamentos-go.json`):

- **Tocantins** fica com o tribunal, que já cobre todas as cidades; **MT** tem uma só prefeitura.
- **Só as cidades completas.** As de "só emendas" dariam um total errado. Campos Verdes também sai: o portal
  entregou 4% do que ela declarou ao Tesouro.
- **Câmara e autarquias:** o repasse entre as unidades do município (modalidade de aplicação 91) não entra no pago,
  como nos tribunais. Depois disso, 143 de 166 cidades ficam a menos de 5% do pago declarado ao Tesouro (DCA); a maior
  parte das outras fica de 5% a 10% acima (o portal junta autarquias que nem sempre vão à DCA).
- **Ano:** o do empenho, como na DCA: o pago dos empenhos de 2025.
- **Pessoa física** vem sem documento, então a página mostra o valor e não o número de pessoas.
- **Marcação da emenda** (fonte_recurso.medir): o marcado como emenda federal é 24% do que o Portal da Transparência diz
  ter pago às cidades, e 115 de 166 cidades que receberam marcaram algum pagamento (69%). Fica abaixo de SP (45%, 77%)
  e da PB (34%, 92%), acima do CE (12%, 38%). GO entrou em `NO_SITE`; a página diz que é o que a prefeitura informou.

O que ficou de fora, para depois:

- as 31 cidades de "só emendas" (Anápolis, Formosa, Caldas Novas…): dá para mostrar quem recebeu o dinheiro de emenda,
  mas não o bloco "Com que dinheiro";
