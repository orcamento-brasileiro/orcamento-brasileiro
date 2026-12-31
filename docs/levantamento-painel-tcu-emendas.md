# Painel de Transferências e Emendas do TCU: quem foi pago com dinheiro de emenda

Levantamento de 16/12/2026. A pergunta: dá para ler os dados do "Painel de Transferências e Emendas –
Versão Controle Social" do TCU e trazer para o pipeline? O que mais importa é a página "Fornecedores"
(quem foi pago com dinheiro de emenda, em cada cidade); depois, "Contas bancárias".

Protótipo do leitor: `pipeline/src/orcamento_pipeline/painel_tcu_emendas.py` (`uv run painel-tcu-emendas`).
Carga semanal: `.github/workflows/painel-tcu-emendas.yml` (ainda não rodou). Nada foi publicado no site.
O fundo a fundo foi lido na mesma noite (ver "Fundo a fundo").

## Resumo

- **Dá para ler tudo, sem login e sem captcha**, pela mesma API que a página usa. O 401 que barrava o
  `conceptualschema` era o host errado: este painel fica no cluster `wabi-brazil-south-d-primary`, e a
  página descobre isso numa rota pública (`/public/routing/cluster/{tenant}`). Com o host certo,
  `conceptualschema` e `querydata` respondem, e as consultas podem ser montadas à mão, sem a definição
  dos visuais. `powerbi.host_do_link` faz isso para qualquer painel.
- **Os dados vão até 30/11/2026** (última transferência). O modelo foi atualizado em 10/12/2026 (uma quinta); a próxima
  atualização está marcada para quinta, 17/12/2026. Começa no fim de 2021.
- **O painel não liga cada pagamento a uma emenda.** Ele liga a emenda à conta bancária onde o dinheiro
  caiu, e a conta aos CNPJs que receberam dela (extratos do Banco do Brasil e da Caixa). Quando a conta é
  só daquela emenda, é a mesma coisa. **No Pix e nas transferências voluntárias (convênios) quase sempre é**:
  na conta típica, 99 a 100% do que entrou veio da emenda. **No fundo a fundo, depende da conta**: em 85 mil
  das 97 mil contas, 90% ou mais do que entrou é emenda (R$ 47 bi do dinheiro de emenda); nas outras 12 mil,
  sobretudo os fundos de saúde que recebem a emenda junto com o custeio do SUS, a emenda é uma parte
  pequena, e o valor por fornecedor é só uma estimativa (R$ 53 bi do dinheiro de emenda).
- **Casa com o que já temos pelo código da emenda** (12 dígitos, igual ao Portal da Transparência) e pelo
  código IBGE (o painel usa o código SIAFI, e o `federal.siafi_para_ibge` converte). No Pix, 4.376 das
  4.377 emendas estão no arquivo da CGU do explorador, e 43.873 dos 44.120 pares emenda × cidade têm o
  mesmo valor (R$ 31,16 bi no painel, R$ 31,13 bi na CGU).
- **O que acrescenta ao site:** o passo que faltava, de "a emenda chegou à prefeitura" para "a prefeitura
  pagou tal empresa". No Pix, R$ 17,1 bi dos R$ 31,2 bi já aparecem pagos a CNPJs, R$ 13,6 bi deles a
  empresas; nos convênios, R$ 24,1 bi dos R$ 34,1 bi, R$ 22,8 bi a empresas. No fundo a fundo, contando só
  as contas em que as emendas são ao menos metade do que entrou, R$ 28,4 bi pagos a CNPJ, R$ 15,8 bi a
  empresas (remédio e material hospitalar à frente) e R$ 7,9 bi a hospitais e entidades. Por emenda e por
  cidade, com nome, CNPJ e atividade (CNAE) de quem recebeu.
- **No fundo a fundo de 2022–2024, o painel dá a cidade exata de cada emenda de saúde**, que hoje o
  explorador estima pelo rateio do FNS (por parlamentar e ano). Por cidade, o painel bate com as planilhas
  do FNS (correlação 0,995), e a diferença para o que o explorador mostra hoje é de 14% do total.
- **CPF de pessoa física não precisa ser tocado**: o pedido já filtra "Tipo Participante = CNPJ", e o campo
  anonimizado vem vazio para CPF. Firma individual e MEI têm CNPJ e entram, como no Portal.

## Como ler

Link do painel: `https://ir.tcu.gov.br/dji`, que leva a `app.powerbi.com/view?r=eyJrIjoiZTdjYmQx…`. O
`r` é um JSON em base64 com `k` (chave pública do relatório, `e7cbd1ff-710b-42de-bca8-c37e6dd66684`) e
`t` (a organização do TCU, `bf158188-9a11-44c2-b7fc-21e85613ba27`).

1. `GET https://wabi-brazil-south-api.analysis.windows.net/public/routing/cluster/{t}` devolve
   `FixedClusterUri = https://wabi-brazil-south-d-primary-redirect.analysis.windows.net/`. O host da API é
   o mesmo com `-api` no lugar de `-redirect`.
2. `GET {host}/public/reports/{k}/modelsAndExploration?preferReadOnlySession=true`, com o cabeçalho
   `X-PowerBI-ResourceKey: {k}`, dá o modelo (`1049771`), a data da carga e as 32 páginas. Os visuais vêm
   sem `config` (formato novo), mas isso não atrapalha: as consultas não dependem deles.
3. `POST {host}/public/reports/conceptualschema` com `{"modelIds":[1049771]}` dá as tabelas e colunas.
4. `POST {host}/public/reports/querydata?synchronous=true` com um `SemanticQueryDataShapeCommand`. Vem
   em lotes de até 30.000 linhas; o `RT` (RestartTokens) da resposta pede o lote seguinte. Somas e
   filtros funcionam como no painel (por exemplo, `Tipo de Emenda Expandido` diferente de "Não é Emenda",
   que é o filtro da própria página Fornecedores).

No host genérico (`wabi-brazil-south-api`), o passo 2 responde (com outro id de modelo, `11613120`, e
uma carga antiga de julho), mas os passos 3 e 4 dão 401. Era isso que o `powerbi.py` encontrava.

Tempo: o Pix inteiro sai em uns 2 minutos; Pix mais convênios, em 1,5 a 2 minutos (cerca de 20 pedidos,
com 1 segundo de pausa entre eles). O fundo a fundo leva 34 minutos com 2 segundos de pausa: 2,84
milhões de linhas de extrato em lotes de 30 mil, uns 22 segundos cada, e o Power BI não recusou nenhum.

## As tabelas

| Tabela | O que é | Colunas que importam |
|---|---|---|
| `fTransferências` | Cada repasse da União desde o fim de 2021, emenda ou não. 11,6 milhões de linhas, R$ 1,18 tri | `codigoAutorEmenda` (o código da emenda, 12 dígitos; `000000000001` = não é emenda), `Forma de Execução`, `Esfera Responsável pela Execução`, `codigoMunicipioFavorecidoFinal` (SIAFI), `cpfCnpjFavorecidoFinal`, `BAC` (banco + agência + conta), `Banco/Agência/Conta Favorecido`, `Data Emissão`, `valorFavorecidoFinal`, `funcionalCompleta`, `Número da Transferência Voluntária`, links para o convênio e o extrato |
| `fContas Correntes Participantes` | O extrato de cada conta que recebeu, somado por ano e por participante: quem pôs dinheiro (receita) e quem recebeu (despesa). 23,6 milhões de linhas, 735 mil contas, 2021–2026 | `BAC Titular`, `Ano do Pagamento`, `codigoMunicipioTitular` (SIAFI), `Tipo Participante` (CNPJ/CPF), `cpfCnpjParticipanteAnonimizado`, `CNPJ Raiz`, `Valor da Receita`, `Valor da Despesa` |
| `dParticipantes` | Cadastro de quem aparece nos extratos | `Nome do Participante`, `Nome Fantasia`, `Município/UF Participante`, `Atividade Econômica Principal` (CNAE), `Natureza jurídica`, `esferaParticipante` (Empresarial, Municipal, Estadual, Terceiro Setor, Consórcio, Federal, Pessoa Física…), situação cadastral, data de abertura |
| `dEmendas Parlamentares` | Cada emenda | `codigoAutorEmenda`, `Autor da Emenda`, `Ano da Emenda` (2015–2026), `Tipo de Emenda Expandido` (Individual, Bancada, Comissão, Relator Geral), partido e UF do autor |
| `dMunicipios IBGE` | Municípios | `CodSIAFI`, UF, nome, população, coordenadas. **Não tem o código IBGE**: usar a tabela do Tesouro |
| Outras | `dFuncional Programática` (função, subfunção, programa, ação), órgão, UO, unidade gestora, banco, calendário, `dTransferencias_total_bac`, e duas tabelas de medidas (`Medidas`, `Medidas (Apresentação)`) | As medidas não trazem a fórmula, só o resultado |

A página **Fornecedores** é uma busca por fornecedor: a tabela de cima soma `Valor da Despesa` por
participante (filtrada para contas que receberam emenda), e a de baixo mostra, para o fornecedor
escolhido, de que entes (`fTransferências.cpfCnpjFavorecidoFinal`) vieram os pagamentos. A página
**Contas bancárias** é a mesma `fContas Correntes Participantes` vista conta a conta. As duas cabem no leitor.

## O que o painel cobre

Repasses de emenda por forma de execução (R$ bi, fim de 2021 a 30/11/2026):

| Forma | Valor | Emendas | Contas | Cidades | Linhas de extrato pagas a CNPJ |
|---|---|---|---|---|---|
| Fundo a fundo (saúde e outros) | 104,4 | 13.191 | 104.457 | 5.570 | 3,3 milhões |
| Transferência voluntária (convênio) | 34,1 | 13.958 | 45.541 | 5.267 | 258 mil |
| Transferência especial (Pix) | 31,2 | 4.377 | 38.216 | 5.475 | 141 mil |
| Transferência legal | 0,6 | 476 | 2.806 | 1.616 | — |
| Outras | 0,3 | 231 | 159 | 79 | — |

Por tipo de emenda: individual R$ 95,5 bi, bancada R$ 29,3 bi, comissão R$ 24,6 bi, relator-geral R$ 21,3 bi.
O Pix é só emenda individual. Fundeb, PAC e as transferências que não são emenda (R$ 1,01 tri) também estão
no painel, mas fora do filtro.

Por ano do repasse (todas as transferências, não só emenda): 2021 R$ 10 bi (só o fim do ano), 2022 R$ 167 bi,
2023 R$ 213 bi, 2024 R$ 242 bi, 2025 R$ 281 bi, 2026 R$ 270 bi (até novembro).

## O protótipo e os números

`uv run painel-tcu-emendas --formas pix,voluntaria` grava em `data/painel-tcu-emendas/` (fora do git):

- `transferencias.parquet`: emenda, forma, conta, código SIAFI e IBGE da cidade, CNPJ de quem recebeu, ano,
  valor. 100 mil linhas para Pix e convênios.
- `contas.parquet`: o total que entrou e saiu de cada conta (todos os participantes, para o rateio). 78 mil
  contas.
- `fornecedores.parquet`: emenda × conta × ano × CNPJ, com nome, atividade, natureza jurídica e esfera do
  fornecedor, o que a conta pagou a ele (`pago_conta`), a parte da emenda no que entrou na conta
  (`parte_emenda`) e o rateio (`pago_emenda`). 387 mil linhas. Nenhum CPF.

Resultados (Pix e convênios):

| | Pix | Convênio |
|---|---|---|
| Repassado pela União | R$ 31,2 bi | R$ 34,1 bi |
| Desse valor, em contas com extrato no painel | 92,5% | 98,6% |
| Parte da emenda no que entrou na conta (mediana) | 100% | 99% |
| Pago a CNPJ (rateado) | R$ 17,1 bi | R$ 24,1 bi |
| … a empresas | R$ 13,6 bi | R$ 22,8 bi |
| … a prefeituras (outra conta da própria prefeitura) | R$ 2,0 bi | R$ 0,7 bi |
| … a governos estaduais | R$ 0,9 bi | R$ 0,2 bi |
| … a entidades (terceiro setor) | R$ 0,3 bi | R$ 0,4 bi |
| Fornecedores distintos (CNPJ) | 38.891 | 64.981 |
| Emendas com algum fornecedor | 3.813 de 4.377 | 12.962 de 13.958 |

No Pix, das 5,0 mil contas sem extrato, 3,7 mil são da Caixa (de 21,6 mil), 1,0 mil do Banco do Brasil e
246 do Banco do Nordeste (o painel só tem extratos do BB e da Caixa).

Exemplo do que sai, conta a conta: a emenda Pix 202412460010 depositou R$ 300 mil em dezembro de 2024 na
conta 001-0106437662 de Cocal de Telha (PI); em 2025 a conta pagou R$ 155.920,13 a uma construtora,
R$ 149.900,00 a uma empresa de fretamento de ônibus, e R$ 1.483,55 foram para a prefeitura. A mesma emenda
depositou R$ 400 mil na conta de Boqueirão do Piauí, que em 2025 pagou os R$ 400 mil a uma revenda de
veículos. Em Portel (PA), as emendas Pix e de convênio pagaram, entre outras, uma empresa de terraplenagem
(R$ 2,5 milhões), uma de esquadrias de madeira (R$ 1,2 milhão) e duas distribuidoras de material hospitalar.

No Pix, a atividade de quem mais recebe é construção: edifícios (R$ 4,8 bi), serviços de engenharia
(R$ 1,1 bi), rodovias (R$ 0,8 bi), ruas e praças (R$ 0,6 bi), terraplenagem (R$ 0,5 bi). Depois vêm
material de construção, carros, combustível e produção musical (R$ 0,19 bi).

## Fundo a fundo

`uv run painel-tcu-emendas --formas fundo --pausa 2` grava em `data/painel-tcu-emendas/fundo/` (358 MB):
170 mil repasses, 97 mil contas, 2,71 milhões de pagamentos a CNPJ (conta × ano × CNPJ) e o cadastro de
393 mil CNPJs. Como a mesma conta de fundo recebe muitas emendas (até 295), o rateio emenda × conta ×
ano × CNPJ dá 34 milhões de linhas.

A parte das emendas no que entrou em cada conta (`parte_emendas_conta` em `fornecedores.parquet`,
`parte_emendas` em `contas.parquet`) separa dois mundos:

| Emendas / tudo o que entrou na conta | Contas | Dinheiro de emenda |
|---|---|---|
| 90 a 100% | 85.019 | R$ 47,4 bi |
| 50 a 90% | 3.457 | R$ 3,2 bi |
| 20 a 50% | 3.640 | R$ 16,1 bi |
| 5 a 20% | 4.524 | R$ 27,1 bi |
| menos de 5% | 697 | R$ 6,7 bi |

Somando tudo o que entrou nas 97 mil contas (R$ 618 bi), a emenda é 16%: as poucas contas grandes, dos
fundos de saúde, pesam muito.

| Fundo a fundo | Todas as contas | Contas com ≥ 50% de emenda |
|---|---|---|
| Repassado pela União | R$ 104,5 bi (96,2% em contas com extrato) | R$ 50,6 bi |
| Pago a CNPJ, estimado (`pago_emenda`) | R$ 78,8 bi | R$ 28,4 bi |
| … a empresas | R$ 34,6 bi | R$ 15,8 bi |
| … a hospitais e entidades (terceiro setor) | R$ 18,5 bi | R$ 7,9 bi |
| … a outras contas da prefeitura | R$ 22,7 bi | R$ 3,8 bi |
| Empresas diferentes | 360 mil | 103 mil |
| CNPJs diferentes | 393 mil | 120 mil |
| Linhas (emenda × conta × CNPJ, anos somados) | 16,9 milhões | 642 mil |

Entre as empresas, o que mais recebe é atacado de remédios (R$ 5,5 bi, todas as contas), material médico e
hospitalar (R$ 2,3 bi), combustível (R$ 1,8 bi), consultas médicas (R$ 1,4 bi), construção e carros novos
(R$ 1,1 bi cada). Entre as entidades, hospitais (R$ 8,5 bi) e apoio à gestão de saúde (R$ 2,8 bi).

Limites da estimativa:

- `pago_conta` é exato (o que o extrato diz que a conta pagou ao CNPJ no ano). `pago_emenda` é uma conta
  nossa: `pago_conta` × (emenda ÷ tudo o que entrou na conta). Supõe que cada real que saiu da conta é
  proporcional a cada real que entrou, o que não é verdade quando a emenda vem com destino certo (uma
  compra, um hospital) e o resto é custeio.
- Nas contas em que a emenda é pequena, o rateio espalha cada pagamento entre centenas de emendas: 10
  milhões das 16,9 milhões de linhas ficam abaixo de R$ 100. Mesmo assim o explorador leva todas as contas
  (decisão de 16/12): cada linha traz `pago_conta` (exato), `pago_emenda` (estimado), `parte_emenda` e
  `parte_emendas_conta`, para o site marcar ou filtrar o que é estimativa. Um corte continua possível com
  `--juntar --parte-minima 0.5`, por exemplo.
- R$ 22,7 bi foram para outras contas da própria prefeitura: dali em diante o painel não segue.
- Anos somados: o rateio usa tudo o que entrou na conta de 2021 a 2026, não ano a ano.

Conferência com o que já temos:

- **CGU, pelo código da emenda**: 13.178 das 13.191 emendas do fundo a fundo estão no arquivo da CGU do
  explorador. Somado por emenda (2022 em diante), 12.976 de 13.022 aparecem, 10.979 com diferença de até 5%;
  total R$ 101,7 bi no painel e R$ 104,3 bi na CGU (o ano da CGU é o do pagamento).
- **Por emenda × cidade × ano**: em 2025 e 2026, 99% dos pares batem a menos de 5% (desde 2025 o Portal já
  registra o fundo de saúde de destino). Em 2022–2024, só 5 a 16%: nesses anos o explorador não sabe a
  cidade de cada emenda de saúde e a estima pelo rateio do FNS, que é por parlamentar e ano, não por emenda.
- **FNS, por cidade** (2022–2024 somados, só os CNPJs de fundos de saúde que aparecem nas planilhas do FNS):
  R$ 50,6 bi no painel, R$ 51,4 bi nas propostas do FNS, R$ 52,5 bi de saúde no explorador. Correlação por
  cidade de 0,995 entre o painel e o FNS (0,913 com o explorador); 3.781 das 5.562 cidades a menos de 10% do
  FNS (3.054 do explorador). Somando as diferenças cidade a cidade, a distância para o painel é de 8% do total no FNS e de 14% no explorador.
  Parte da diferença do explorador é saúde que não vem por fundo a fundo; o ano do FNS é o da proposta.

## Como casa com o que já temos

- **Código da emenda**: `codigoAutorEmenda` = `emenda` do `explorador_emendas.py` (o "Código da Emenda"
  da CGU). No Pix, 4.376 de 4.377; nos convênios, 13.685 de 13.958 (os que faltam devem ser emendas
  ainda sem pagamento no arquivo da CGU de 30/11, ou de outro ano; não conferido um a um).
- **Cidade**: `codigoMunicipioFavorecidoFinal` e `codigoMunicipioTitular` são códigos SIAFI; o
  `federal.siafi_para_ibge` (tabela do Tesouro) converte. Só 2 linhas de 47 mil ficaram sem IBGE no Pix.
- **Autor**: vem de `dEmendas Parlamentares` (nome, partido, UF), mas o código da emenda já leva ao autor
  do explorador; não é preciso casar por nome.
- **Valor**: no Pix, emenda × cidade bate com a CGU em 99,4% dos pares (diferença menor que R$ 1).

## Limites

- **Rateio, não rastreio.** O painel não diz que tal nota foi paga com tal emenda. No Pix e nos convênios a
  conta costuma ser só da emenda (33,7 mil das 38,2 mil contas Pix recebem uma emenda só), então o
  valor é praticamente o pago. Quando a conta recebe mais de uma emenda (4,5 mil contas Pix),
  ou tem contrapartida da prefeitura, cada fornecedor é dividido pela parte de cada emenda. No fundo a
  fundo, ver os limites da estimativa na seção "Fundo a fundo".
- **A pista some quando o dinheiro muda de conta.** R$ 2,0 bi do Pix foram para outra conta da própria
  prefeitura; dali em diante o painel não segue.
- **Só Banco do Brasil e Caixa.** Contas em outros bancos (Banco do Nordeste, bancos estaduais) aparecem
  sem extrato.
- **Somado por ano.** Cada linha do extrato é o total do ano por participante, sem data nem número do
  documento. Não dá para ligar a um empenho ou a uma nota.
- **"Não consta dos extratos"**: repasses que estão no Tesouro mas não aparecem no extrato entram como
  receita de participante vazio (R$ 7,7 bi nas contas Pix). Não afeta os fornecedores, só o denominador
  do rateio.
- **A fonte é o TCU, mas o dado é do banco e do Tesouro**: o próprio TCU avisa que é um painel de
  acompanhamento. Os nomes e a atividade vêm do cadastro da Receita.
- **O painel pode mudar.** É um relatório do TCU, sem arquivo nem API documentada. O nome das tabelas e
  colunas pode mudar numa atualização. O leitor falha alto se uma consulta for recusada.
- **Versão Cidadão** (`ir.tcu.gov.br/djh`) não foi olhada; deve ser o mesmo modelo com menos páginas.

## O que dá para fazer no site

1. **Na ficha da emenda** (explorador): "quem recebeu o dinheiro desta emenda", com nome, CNPJ, atividade e
   valor, para Pix e convênio. É o passo que faltava.
2. **Na página da cidade**: "para quem foi o dinheiro das emendas", somando por fornecedor e por atividade
   (construção, material hospitalar, veículos…). Com a ressalva de que é o que saiu da conta da emenda.
3. **Por fornecedor**: quais cidades e quais autores pagaram a mesma empresa (é o que a página Fornecedores
   do TCU faz). Útil para achar empresa que recebe de muitas emendas de um mesmo autor. Cuidado com o tom:
   mostrar o que os dados mostram, sem afirmar irregularidade.
4. Fundo a fundo: as contas em que as emendas são a maior parte do que entrou podem ir como as do Pix. Nas
   outras, mostrar "a conta do fundo que recebeu a emenda pagou…", e não "a emenda pagou…".
5. **Trocar o rateio do FNS** (2022–2024) pela cidade que o painel dá para cada emenda de saúde.

## Carga semanal

`.github/workflows/painel-tcu-emendas.yml`, quinta às 18h UTC e sexta às 12h UTC, e à mão
(`workflow_dispatch`, com a opção de forçar). O TCU recarrega às quintas: a carga de quinta, 10/12, saiu às
11h50 UTC, e a seguinte está marcada para quinta, 17/12, às 08h30 UTC. A sexta é só uma segunda chance para
carga atrasada:

1. `painel-tcu-emendas --versao` pergunta a data da carga do TCU. Se `brutos/painel-tcu-emendas/<data>/` já
   existe no bucket, termina sem baixar nada.
2. Dois runners ao mesmo tempo: Pix e convênios (2 min) e fundo a fundo (uns 35 min). Cabem com folga nas
   6 horas de uma tarefa; não foi preciso baixar só o que mudou. Cada um confere, no fim, se a carga do TCU
   não mudou no meio do download.
3. `painel-tcu-emendas --acumular <carga anterior>` traz o que o TCU já tirou do painel (ver "A janela de cinco
   anos", abaixo).
4. `painel-tcu-emendas --juntar --parte-minima 0` monta os Parquets do explorador, com todas as contas: 17,25
   milhões de linhas (Pix 160 mil, convênios 154 mil, fundo a fundo 16,9 milhões), R$ 120 bi estimados. Um
   arquivo só teria 170 MB, de 4 a 8 vezes os maiores do explorador hoje (20 a 43 MB), e uma consulta por
   emenda ou por CNPJ leria o arquivo inteiro. Por isso saem **um por UF da cidade que recebeu**, com nome fixo:
   `explorador/emendas-fornecedores/<UF>.parquet` (205 MB ao todo). SP é o maior (4,2 milhões de linhas, 60 MB;
   só a capital, com a conta do fundo municipal de saúde, tem 1,9 milhão), depois MG (24 MB), RS (17 MB),
   PR e SC (15 MB); os outros têm até 11 MB. Cada arquivo vem ordenado por cidade e emenda, em grupos de 20
   mil linhas: o navegador baixa só os pedaços da cidade pedida. Quatro linhas de 2026 cujo código SIAFI
   ainda não está na tabela do Tesouro (os fornecedores são de Mato Grosso) ficam em `sem-uf.parquet`. Para
   a ficha de uma emenda, o site precisa saber a UF das cidades que ela atendeu; o explorador já tem isso. Sobem um a
   um (não com `sync`, que pularia arquivo novo do mesmo tamanho), e o cache da Cloudflare é limpo.
5. O bruto (as quatro tabelas de cada forma, 370 MB) vai para `brutos/painel-tcu-emendas/<data da carga>/`,
   uma pasta por carga: o TCU sobrescreve o painel, e assim fica o histórico. O nome segue o `brutos/` que o
   bucket já usa (contratos.yml), não `raw/`.

### A janela de cinco anos

O painel só mostra os repasses dos últimos cinco anos, e a janela anda toda semana. O extrato das contas não encolhe:
só os repasses somem, e com eles as emendas e o que elas pagaram. Repasses de emenda de 2021, por carga (Pix,
convênios e fundo a fundo, R$ bi):

| Carga do TCU | Repasses de 2021 | Repasses de 2022 |
|---|---|---|
| 10/12/2026 | 3,44 | 23,67 |
| 17/12/2026 | 3,00 | 23,67 |
| 24/12/2026 | 1,04 | 23,67 |
| 31/12/2026 | 0 (começa em 3/1/2022) | 23,67 |

Foi o que derrubou o total da carga de 24/12 em R$ 2 bi (2.726 cidades), e ao longo de 2027 tiraria todo o ano de 2022. Por
isso cada carga leva junto, da anterior, os repasses feitos antes do primeiro dia que o painel ainda mostra, com o
extrato das contas que só apareciam por causa deles, e o rateio é refeito com tudo. Dentro da janela vale só a carga
nova, com as correções do TCU. A primeira carga guardada é a de 10/12/2026: o que é anterior a dezembro de 2021 nunca
esteve nos nossos arquivos.

Se o extrato das mesmas contas encolher mais de 1% (o TCU pode passar a tirar também os anos antigos do extrato), a
rotina para sem publicar nada: aí será preciso guardar também o extrato por ano.

### Pagamentos que contavam em dobro (até a carga de 24/12/2026)

- O Power BI começa cada página pela última linha da anterior, e o leitor contava as duas: umas 100 linhas por carga, em
  lugares diferentes a cada semana. Quando caía numa conta, dobrava tudo o que ela pagou. `ler()` agora tira a repetida.
- Em 22 contas, a mesma emenda chegou por convênio e por fundo a fundo, e `--juntar` contava os pagamentos duas vezes
  (R$ 15 mi; Serra Negra do Norte/RN, R$ 5 mi a mais). A forma agora sai da própria pasta.

Os brutos de 10, 17 e 24/12 no bucket ainda têm as repetições; `--acumular` as tira do que traz deles.

Fora da main, nada vai para o bucket: o Parquet fica como artefato. **Ninguém testou se o Power BI aceita
pedidos dos servidores do GitHub**: conferir na primeira execução manual.

Falta, depois: juntar o fornecedor ao `emendas-pagamentos.parquet` e à ficha da emenda no site.
