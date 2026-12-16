# Painel de Transferências e Emendas do TCU: quem foi pago com dinheiro de emenda

Levantamento de 16/12/2026. A pergunta: dá para ler os dados do "Painel de Transferências e Emendas –
Versão Controle Social" do TCU e trazer para o pipeline? O que mais importa é a página "Fornecedores"
(quem foi pago com dinheiro de emenda, em cada cidade); depois, "Contas bancárias".

Protótipo do leitor: `pipeline/src/orcamento_pipeline/painel_tcu_emendas.py` (`uv run painel-tcu-emendas`).
Nada foi publicado no site.

## Resumo

- **Dá para ler tudo, sem login e sem captcha**, pela mesma API que a página usa. O 401 que barrava o
  `conceptualschema` era o host errado: este painel fica no cluster `wabi-brazil-south-d-primary`, e a
  página descobre isso numa rota pública (`/public/routing/cluster/{tenant}`). Com o host certo,
  `conceptualschema` e `querydata` respondem, e as consultas podem ser montadas à mão, sem a definição
  dos visuais. `powerbi.host_do_link` faz isso para qualquer painel.
- **Os dados vão até 30/11/2026** (última transferência). O modelo foi atualizado em 10/12/2026; a próxima
  atualização está marcada para 17/12/2026. Começa no fim de 2021.
- **O painel não liga cada pagamento a uma emenda.** Ele liga a emenda à conta bancária onde o dinheiro
  caiu, e a conta aos CNPJs que receberam dela (extratos do Banco do Brasil e da Caixa). Quando a conta é
  só daquela emenda, é a mesma coisa. **No Pix e nas transferências voluntárias (convênios) quase sempre é**:
  na conta típica, 99 a 100% do que entrou veio da emenda. No fundo a fundo da saúde, não: a conta do fundo
  recebe a emenda junto com todo o resto, e a emenda é em média cerca de 1/6 do que entra.
- **Casa com o que já temos pelo código da emenda** (12 dígitos, igual ao Portal da Transparência) e pelo
  código IBGE (o painel usa o código SIAFI, e o `federal.siafi_para_ibge` converte). No Pix, 4.376 das
  4.377 emendas estão no arquivo da CGU do explorador, e 43.873 dos 44.120 pares emenda × cidade têm o
  mesmo valor (R$ 31,16 bi no painel, R$ 31,13 bi na CGU).
- **O que acrescenta ao site:** o passo que faltava, de "a emenda chegou à prefeitura" para "a prefeitura
  pagou tal empresa". No Pix, R$ 17,1 bi dos R$ 31,2 bi já aparecem pagos a CNPJs, R$ 13,6 bi deles a
  empresas; nos convênios, R$ 24,1 bi dos R$ 34,1 bi, R$ 22,8 bi a empresas. Por emenda e por cidade, com
  nome, CNPJ e atividade (CNAE) de quem recebeu.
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
com 1 segundo de pausa entre eles).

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
  fundo o rateio vira estimativa grossa: a conta do fundo de saúde recebe a emenda junto com o custeio do
  SUS, e a emenda é cerca de 1/6 do que entra. Para o fundo a fundo seria melhor mostrar "a conta que
  recebeu a emenda pagou…" do que "a emenda pagou…".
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
4. Fundo a fundo: só depois de decidir como mostrar o rateio; são 3,3 milhões de linhas.

Passos para virar parte do pipeline: rodar depois de cada atualização do TCU (a última foi em 10/12 e a
próxima está marcada para 17/12, uma semana depois), gravar no espelho como os outros Parquets do explorador, e juntar o fornecedor ao
`emendas-pagamentos.parquet` pelo código da emenda e pelo IBGE.
