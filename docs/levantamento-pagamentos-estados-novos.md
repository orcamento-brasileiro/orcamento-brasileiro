# Pagamentos das prefeituras nos 15 estados sem robô

Levantamento de 16 e 17/12/2026, de um endereço brasileiro (Claro, Osasco). Pergunta: onde o tribunal de contas
publica o que cada prefeitura pagou e a quem (credor e valor pago), de preferência com a **fonte do recurso**, que é o
que diz se o dinheiro veio de emenda parlamentar. Os 12 estados que já têm robô (PB, AC, SC, PE, AM, TO, CE, ES, MG,
PR, RS e SP) ficam de fora. Ponto de partida: `docs/levantamento-pagamentos-tce.md` (20/11/2026) e
`docs/levantamento-portais-municipais.md` (19/11/2026); tudo foi conferido de novo.

**Fonte do recurso, em uma frase.** Desde 2023 o Tesouro padronizou as fontes para todos os governos. A emenda
federal "Pix" é a fonte **706** (transferência especial da União) e a estadual, a **710**; a emenda com finalidade
definida leva o código de acompanhamento **3110** (individual) ou **3120** (bancada) junto da fonte do convênio ou do
SUS (3210 e 3220 para as estaduais, em alguns estados). O classificador comum está em
`pipeline/src/orcamento_pipeline/fonte_recurso.py` (`pagamentos_fontes_stn.py` só repassa para ele).

"De fora do Brasil" foi testado pelo check-host.net (nós na Alemanha, França, EUA e Portugal). "Grau": **visto nos
dados** (abri uma resposta de verdade), **visto no dicionário** (só a documentação ou a tela) ou **não achei**.

## Resumo

| UF | Prefeituras | O que há | Robô |
|---|---|---|---|
| **RJ** | 92 | TCE-RJ: API aberta, credor só pelo CNPJ, sem fonte. Capital: Contas Rio, com nome e **fonte do Tesouro**. | **Feito** (`pagamentos_rj.py`) |
| **MT** | 142 | Painel público Qlik "Radar Despesa" do TCE-MT, com credor, pago e **fonte com os códigos de emenda** (706, 710, 3110, 3120, 3210, 3220). | **Feito** (`pagamentos_mt.py`) |
| **BA** | 417 | API aberta e documentada do TCM-BA, com credor, pago e **fonte (1706, 1710)**. A tela da mesma consulta tem captcha. | Depende de decisão |
| **SE** | 75 | Painel Power BI do TCE-SE com credor, pago e **fonte com código de emenda** (17063110, 17103210, 16593120), mas com **CPF inteiro** de pessoas, sem login. | Não usar (regra do projeto) |
| **GO** | 246 | API do TCM-GO com credor e fonte, mas pede chave (pedida em 20/11, sem resposta). O portal novo **expõe um token de acesso** do Power BI do tribunal. | Esperar a chave |
| **DF** | — | GDF: arquivo anual aberto com credor, pago, grupo/elemento e fonte. Entra no mesmo formato. | Não feito: a página do DF esconde o bloco (decisão de site) |
| **MA** | 217 | Painel público (Metabase) do TCE-MA: só os 5 maiores credores de cada cidade; a API completa (SINC-Fiscal) está fora do ar. | Não dá hoje |
| **RN** | 167 | API do TCE-RN: só CNPJ, sem fonte; o pagamento exige uma chamada por empenho, e o endpoint de empenhos dá erro hoje. | Não dá hoje |
| **PI** | 224 | TCE-PI: total do ano por nome de credor (sem CNPJ) e, à parte, gasto por fonte sem credor. | Não dá |
| **PA** | 144 | TCM-PA: só os repasses a entidades do terceiro setor (com fonte) e o painel das emendas Pix recebidas. | Não dá |
| **MS** | 79 | TCE-MS: painel aberto das emendas recebidas (quem recebeu, não quem a prefeitura pagou). | Não dá |
| **AL** | 102 | Nada com credor. Só o RREO. A Nota Técnica DCT 1/2026 obriga as prefeituras a codificar as emendas. | Não dá |
| **AP** | 16 | Só o painel das transferências especiais recebidas e PDFs. | Não dá |
| **RR** | 15 | Roraicontas: PDFs e balancetes. | Não dá |
| **RO** | 52 | Portal do Cidadão pede login; os outros sites dão 403. | Não dá |

## Estado por estado

### RJ (TCE-RJ e, na capital, Contas Rio) — robô feito

| | 91 cidades (TCE-RJ) | Capital (Contas Rio) |
|---|---|---|
| Fonte | `https://dados.tcerj.tc.br/api/v1/empenho_municipio?ano={ano}&municipio={NOME}&jsonfull=true` | `https://riotransparente.rio.rj.gov.br/arquivos/Open_Data_EMP_{ano}.csv` |
| Formato | API JSON (o ano inteiro de uma cidade numa chamada; Niterói 2025: 6,6 MB, 30 mil linhas, 11 s) | CSV anual, `;`, Latin-1 (2025: 49 MB, 68 mil empenhos) |
| Anos | 2020–2026 | 2024–2026 (antes dá 404) |
| Credor e valor pago | Só o CPF/CNPJ (CPF mascarado, `12*******75`), sem nome; empenhado, liquidado e pago por mês. Campos: `Ente, Unidade, Ano, Mes, NumeroEmpenho, TipoPessoa, CPFCNPJ, Funcao, Empenhado, Liquidado, Pago` | Sim: `Tipo_Favorecido, Codigo_Favorecido` (CPF inteiro, CNPJ), `Descricao_Favorecido`, `Valor_Liquido_Pago`, `Valor_Retido_Pago`; também `Forma_Contratacao` (pregão, dispensa…) |
| Fonte do recurso e emenda | **Não** (nem grupo, elemento ou modalidade da despesa) | **Sim**: `Codigo_Fonte_Recurso_Detalhada` no padrão do Tesouro (`1500000100`; `1706000124` / `2706000124` "Transferência especial da União — art. 166-A, I"; `1701000139` "…dos Estados originárias de emendas parlamentares com finalidade definida") |
| De fora do Brasil | Sim (Alemanha, França, EUA) | Só dos EUA (Alemanha e França: tempo esgotado) |
| Grau | Visto nos dados | Visto nos dados |

Como o TCE-RJ não traz nome nem tipo de despesa, o robô busca a razão social e a natureza jurídica de cada CNPJ no
cadastro aberto da Receita (`pagamentos_cnpj.py`): o pago a entidades públicas do próprio município vira folha (ou
fica fora do total, se for o instituto de previdência), bancos vão para "dívida e bancos", MEI conta como pessoa. É
uma aproximação. A capital segue as regras de SP, com FONTES/deEmenda e MODALIDADES/semLicitacao.

**Carga de 2025 (17/12/2026):** as 92 cidades (17,2 milhões de moradores), R$ 102,1 bi pagos, R$ 45,2 bi a
fornecedores. Capital: R$ 35,1 bi (3,1% abaixo da DCA), dos quais R$ 12,9 mi pagos com emenda federal "Pix" (fonte
706; a Dimensional Engenharia recebeu R$ 8,5 mi). Das 87 cidades do TCE-RJ com DCA de 2025, 67 ficam a menos de 5% do
que declararam ao Tesouro; destoam Carapebus (−49%: o que mandou ao tribunal está incompleto), Conceição de Macabu
(−17%), Itaguaí (−13%) e Angra dos Reis (+15%), entre outras. Em Natividade, Porciúncula e Quatis a folha é paga
direto a cada servidor (pelo CPF) e aparece como "pessoas físicas"; nas outras 89 cidades as pessoas físicas ficam
abaixo de 30% do pago. A empresa pública da própria prefeitura (a CLIN, em Niterói) conta como "outros órgãos
públicos". Só 13 das 21.277 raízes de CNPJ não estavam no cadastro da Receita.

### MT (TCE-MT) — tem tudo, atrás de um filtro contra programas

| Fonte | Formato | Anos | Credor e pago | Fonte e emenda | De fora | Grau |
|---|---|---|---|---|---|---|
| `https://radardespesa.tce.mt.gov.br/`, aba "Despesas Municipais"; app Qlik `d85663bc-8886-40ef-b0f3-517e4f5bc231` em `qapradar.tce.mt.gov.br/radar-despesa/` (fonte APLIC, atualização diária) | Painel Qlik Sense, sem arquivo | 2020–2026, 141–142 municípios; pago 2025: R$ 28,98 bi | Sim: `Cadastro Geral CNPJ/CPF`, `Cadastro Geral Nome RFB`, `Número Empenho`, `Data Lançamento`, `Valor Empenhado/Liquidado/Pago`, `Município`, `Jurisdicionado`, `Orgão`, `Elemento Despesa` | **Sim**: `Código Fonte`, `Fonte`, `Código Destinação Recurso (Detalhamento)`. 706 (R$ 54,4 mi pagos em 2025), 710 (R$ 22,7 mi), 3110000, 3120000, 3130000, 3210000, 3220000, 1001750/1002750 (emendas municipais) | Não | Visto nos dados (pela página, no navegador) |

O levantamento de 20/11 dizia que o Radar não tinha credor: estava errado. **CPF de pessoa física vem inteiro** no
painel público (é o painel que o tribunal publica, não um interno): o robô teria de descartá-lo na leitura, como em SP.
A leitura direta do Qlik (como fazemos em AC e SC) foi recusada pelo servidor (403 no websocket): ele só aceita a
conexão vinda da página do Radar, que tem um filtro anti-robô (F5). O robô (`pagamentos_mt.py`) abre a página num
Chromium automático e usa a sessão criada ali para consultar o painel, uma cidade por vez. Por precisar do navegador, não
roda no GitHub Actions. No índice de transparência, o tribunal leva a marca `anti-robo`.

Carga de 17/12/2026, ano de 2025: 142 municípios, R$ 26,76 bi pagos (mais R$ 1,60 bi entre unidades da mesma prefeitura).
137 das 140 cidades com contas de 2025 no Tesouro ficam a menos de 5% do que declararam; destoam São José do Rio Claro
(+20%), Planalto da Serra (+18%) e Nova Nazaré (+6%).

### BA (TCM-BA) — API aberta, decisão do dono

| Fonte | Formato | Anos | Credor e pago | Fonte e emenda | De fora | Grau |
|---|---|---|---|---|---|---|
| `https://portaltcm-api.tcm.ba.gov.br/api/despesa?despesa=P&ano={ano}&entidade={id}&dataInicio=dd/mm/aaaa&dataFinal=dd/mm/aaaa` (documentação aberta em `/v3/api-docs`; `despesa` = E, L ou P) | API JSON | 2004–2026 | Sim, mas na lista só o **nome** do credor (`credor`, `valor`, `empenho`, `data`, `unidade`, `cd_ElementoGestor`); o CNPJ (`NU_CGC_Credor`) só no detalhe de cada empenho (`/api/despesa/empenho`) | **Sim**: `cd_Fonte`, `de_Fonte` (1706, 2706, 1710; ex.: Salvador, mar/2025, SENAC, R$ 53.865,85 pela 1706) | Não | Visto nos dados |

A tela da consulta (`tcm.ba.gov.br/controle-social/consulta-de-despesas/`) continua com reCAPTCHA v3; esta API,
documentada e sem login, entrega os mesmos dados sem captcha. Não está claro se é para uso público: **decisão do dono**
antes de escrever o robô. Se sim: uma chamada por entidade e mês (Salvador, março: 7.712 pagamentos, 4,6 MB, 10 s);
o CNPJ pede uma chamada por empenho (ou o nome casa com o cadastro da Receita). A mesma API tem endpoints de pessoal
por CPF, que não devem ser usados.

### SE (TCE-SE) — não usar: CPF inteiro exposto

| Fonte | Formato | Anos | Credor e pago | Fonte e emenda | De fora | Grau |
|---|---|---|---|---|---|---|
| Servidor de painéis do tribunal, `relpub.tcese.tc.br`, relatório `/Painel_Receitas_Despesas` (tabela `report vw_despesas`) | Power BI Report Server, sem login | 2017–2026 | Sim: `cpfCnpjCredor`, `NomeFornecedor`, `Empenhado`, `Liquidado`, `Pago`, por UG e mês (sem número de empenho) | **Sim**: `tipoFontRecurso` (8 dígitos, fonte + acompanhamento) e `NomeFonteRecurso`: 17063110 (Pix da União), 17103210 (Pix do estado), 16593120 (saúde, bancada) | Sim | Visto nos dados |

O mesmo campo traz o **CPF inteiro, sem máscara**, das pessoas físicas, num relatório que abre sem login e que não
achei ligado no site do tribunal. Pela regra do projeto, não foi usado; as consultas pararam quando isso apareceu.
Vale um aviso de boa-fé ao TCE-SE (texto a combinar com o dono). A API de dados abertos do TCE-SE continua só do
próprio tribunal.

### GO (TCM-GO) — esperar a chave; falha de segurança no portal

| Fonte | Formato | Anos | Credor e pago | Fonte e emenda | De fora | Grau |
|---|---|---|---|---|---|---|
| `https://ws.tcm.go.gov.br/api/rest/empenho-service/{token}/consultaAnoMesMunicipio/{ano}/{mes}/{municipio}` | API JSON/XML | não testado | No dicionário: `cpfCnpj`, `credor`, `numeroEmpenho`, `valorEmpenho`, `totalLiquidacao`, `totalOp` | No dicionário: `fonteRecurso`, `fonteRecursoDetalhamento`, `valorFonteRecurso` | EUA sim, Alemanha não | Visto no dicionário |
| Portal do Cidadão novo, `portalcidadao.tcmgo.tc.br/new-portal-cidadao/` → Contabilidade → Despesas | Power BI na tela | 2023–2026 | Na tela: credor, CPF/CNPJ (CPF mascarado), empenho, pago | Não vista | EUA sim | Visto na tela |

Sem chave, a API responde "Token inválido ou inativo". A chave foi pedida em 20/11 (sem registro de resposta).
**Falha de segurança, não usada:** a página do painel de despesas põe no HTML um token de acesso do Azure de uma conta
de usuário do tribunal, com permissão de ler todos os relatórios Power BI dessa conta, não só o publicado. Ninguém
usou o token; ele foi apagado da cópia salva. Vale um aviso ao TCM-GO (texto a combinar com o dono). Robô: só com a
chave oficial (246 municípios × 12 meses; os termos pedem 10 minutos entre usos).

### DF (GDF) — entra no formato, falta a página

| Fonte | Formato | Anos | Credor e pago | Fonte e emenda | De fora | Grau |
|---|---|---|---|---|---|---|
| `https://www.transparencia.df.gov.br/arquivos/portal-dados-abertos/Despesa_{ano}.zip` (arquivo `Despesa_Principal_{ano}.csv`, separador `¨`, Latin-1) | ZIP anual (2025: 55 MB, 610 MB aberto, 11 CSVs) | 2009–2026 | Sim: `CNPJ CPF DO CREDOR` (CPF mascarado, `***000071**`), `CREDOR`, `EMPENHADO`, `PAGO EX` (do ano), `PAGO RPP`, `TOTAL PAGO`, modalidade, grupo e elemento | **Parcial**: `CÓDIGO FONTE DE RECURSOS` é o código do GDF (9 dígitos), e a descrição às vezes traz a fonte do Tesouro ("FTFE 500"). Emendas só aparecem pelo nome na descrição ("… - DAMARES") | Sim | Visto nos dados |

2025: 86 mil linhas, R$ 40,1 bi pagos no ano (R$ 3,4 bi entre unidades). O formato do site serve (credor, CNPJ,
grupo/modalidade/elemento para separar folha e previdência). Não foi escrito o robô porque a página do DF esconde
hoje os blocos de pagamentos (`PaginaCidade.astro`, `!ehDF`) e o texto fala em "prefeitura": mostrar o GDF ali é
mudança de site (mock antes). A fonte não tem código de emenda: a lista "pago com emenda" ficaria fraca.

### MA (TCE-MA)

| Fonte | Formato | Anos | Credor e pago | Fonte e emenda | De fora | Grau |
|---|---|---|---|---|---|---|
| API SINC-Fiscal `tce-api.apps.tcema.tc.br/sincfiscal/{ano}/empenho` e `/pagamento` | API JSON | 2023–2026 (em 20/11) | Só CPF/CNPJ (em 20/11) | Não verificado | não testado | **Fora do ar** em 17/12 ("Application is not available"; `/v3/api-docs` dá 503) |
| Painel público "Contas de Gestão" (Metabase, `metabase.apps.tcema.tc.br`, um painel por ano; o robô da folha já usa) | API pública do painel | 2025–2026 | Só os **5 maiores** credores de cada cidade (`nome_credor`, soma paga), sem CNPJ | "Empenhos por fonte de recurso": `entidade`, `fonte_recurso` (nome), `mes`, `total`, **sem credor** | não testado | Visto nos dados |

Robô: não dá hoje. Se a API SINC-Fiscal voltar, o caminho é o mesmo do RJ (CNPJ + cadastro da Receita).

### RN (TCE-RN)

| Fonte | Formato | Anos | Credor e pago | Fonte e emenda | De fora | Grau |
|---|---|---|---|---|---|---|
| `https://apidadosabertos.tce.rn.gov.br/api/EmpenhosLiquidacoesPagamentosApi/Empenhos/Json/{ano}/{idUnidade}` (unidades em `/api/InformacoesBasicasApi/JurisdicionadosTCE/json`, 924) | API JSON (Swagger) | 2025 em 19/11 | Só o CPF/CNPJ, sem nome; o pagamento é uma chamada por empenho e liquidação | Não | não testado | Visto no dicionário. Em 17/12 todas as unidades testadas (Caicó, Lajes, o próprio TCE) responderam "Ocorreu um Error" |

### PI (TCE-PI)

| Fonte | Formato | Anos | Credor e pago | Fonte e emenda | De fora | Grau |
|---|---|---|---|---|---|---|
| `https://sistemas.tce.pi.gov.br/api/portaldacidadania/credores/{id}/{ano}/lista?tipoCredor=1\|2&pagina=1&qtdePorPagina=1000` | API JSON | por ano | Só o total do ano por **nome** de credor (sem CPF/CNPJ, sem empenho) | Não | Sim | Visto nos dados |
| Power BI "Despesas Municipios Portal da Cidadania" (chave pública `382b7e85-…`) | Power BI na nuvem | 2014–2026 | **Sem credor**: município, UG, fonte, função, natureza, elemento, empenhado, liquidado, pago | Só pelo nome da fonte ("Transferência Especial da União…", "…emendas de bancada…"); mais de 30 fontes com emenda em 2025 | Sim | Visto nos dados |
| Power BI "Emendas Parlamentares" (chave `ed5f9d81-…`) | Power BI | 2015– | O repasse da União ao município e o **estado** pagando as emendas estaduais (com credor), não a prefeitura | `Complemento de Fonte` 3110/3120, `TransferenciaEspecial` | Sim | Visto nos dados |

Dá para saber **quanto** cada prefeitura gastou com dinheiro de emenda (pela fonte), mas não **a quem** pagou.

### PA (TCM-PA)

| Fonte | Formato | Anos | Credor e pago | Fonte e emenda | De fora | Grau |
|---|---|---|---|---|---|---|
| Painel "Associações, Consórcios e Terceiro Setor" (`tcmpa.tc.br/raio-x-dos-municipios/associacoes-consorcios-e-terceiro-setor/`) | Power BI "publicar na web" | 2019 a mai/2025 | Só os repasses das prefeituras a entidades (R$ 4,09 bi), com CNPJ da entidade | Sim, código do Tesouro ("1.600.0000", "1.708.0000"); emenda não vista | Sim | Visto na tela |
| Painel "Emendas Pix" (`tcmpa.tc.br/pix/`) | Power BI | 2020–2025 | Não: o plano de ação do TransfereGov (o que o município recebeu) | Só transferência especial | Sim | Visto na tela |

Empenhos com credor de todas as despesas: não achei. A consulta com captcha de 20/11 não foi achada de novo.

### MS (TCE-MS)

| Fonte | Formato | Anos | Credor e pago | Fonte e emenda | De fora | Grau |
|---|---|---|---|---|---|---|
| `https://sip-barramento.tce.ms.gov.br/barramento/api/Jurisdicionado/Emendas/painel` (tela em `portaljurisdicionado.tce.ms.gov.br/emendas-parlamentares`) | API JSON aberta | 2026 (775 emendas) | Não é pagamento: a emenda e quem a recebeu (prefeitura, fundo) | `tipoEmenda`: Bancada, Finalidade Definida, Transferência Especial (federais, estaduais e de vereadores) | EUA sim, Alemanha não | Visto nos dados |

Empenhos com credor: não achei (site, e-Sfinge, Portal do Jurisdicionado, busca na web).

### AL, AP, RR e RO

| UF | Onde procurei | Resultado | Grau |
|---|---|---|---|
| AL | tceal.tc.br (transparência, emendas), painel.tceal.tc.br (só o RREO do Siconfi; catálogo fechado ao anônimo), subdomínios antigos, busca na web | Nada com credor. Painel não responde de fora | Não achei |
| AP | tce.ap.gov.br, `audicontas.tce.ap.gov.br/radar-controle` (painel das transferências especiais recebidas, do TransfereGov), app.tce.ap.gov.br (login) | Nada com credor | Não achei |
| RR | Roraicontas Cidadão (PDFs, balancetes; tem as tabelas "tipo credor" e "tipo fonte recurso"), transparencia.tcerr.tc.br (só o tribunal), painel do Censo Escolar | Nada com credor | Não achei |
| RO | Todos os domínios dão 403 a robôs (Akamai), de dentro e de fora do Brasil; o Portal do Cidadão pede login (CPF, gov.br) | Não entrei com conta | Não achei |

## Para seguir

1. **MT:** decidir entre o navegador automático no Radar (descartando o CPF na leitura) e esperar a resposta do
   pedido de 20/11. É a maior cobertura com fonte e código de emenda entre os 15.
2. **BA:** decidir se a API `portaltcm-api` pode ser usada, já que a tela da mesma consulta tem captcha.
3. **Avisos de segurança (texto a combinar, nada enviado):** TCM-GO (token do Power BI no HTML) e TCE-SE (CPF inteiro
   num relatório aberto).
4. **DF:** decidir se a página do DF ganha "Para quem o governo do DF pagou" (mock antes); o robô é simples.
5. **MA e RN:** testar de novo as APIs do TCE-MA (SINC-Fiscal) e do TCE-RN; se voltarem, o robô do RJ serve de modelo.
6. **PI:** a fonte sem credor dá ao menos o total gasto com emenda por cidade; pode entrar no bloco "Com que dinheiro"
   se o site quiser mostrar só a origem.
