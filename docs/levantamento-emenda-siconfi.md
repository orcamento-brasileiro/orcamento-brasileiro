# Emenda parlamentar na contabilidade das prefeituras (MSC do SICONFI)

Levantamento de 17/12/2026. A pergunta: a Matriz de Saldos Contábeis (MSC), que cada prefeitura manda todo
mês ao Tesouro, diz quanto ela gastou com o dinheiro de emenda parlamentar, e em quê? Se disser, dá para
seguir a emenda nas 5.569 cidades mesmo quando o dinheiro cai numa conta geral, onde o painel do TCU perde
o rastro (docs/levantamento-painel-tcu-emendas.md).

Robô: `pipeline/src/orcamento_pipeline/emendas_msc.py` (`uv run emendas-msc`). Saída em
`pipeline/referencia/emendas-msc.json`. Nada foi publicado no site.

## Resumo

- **Serve, mas não em toda cidade.** A marca de emenda existe e é padronizada desde 2023. No teste com 26
  cidades de 17 estados (2023 a 2025 somados), **12 marcam a emenda federal em 70% a 130% do que a CGU diz
  ter pago a elas**. Dessas, **10 marcam também a despesa** (o empenhado com a marca passa da metade do que
  chegou). As outras 14 marcam só uma parte: algumas, só a receita (Parnaíba marca R$ 89 mi recebidos e nenhum
  centavo gasto), e outras quase nada (Nova Iguaçu marca 5%).
- **Então cada cidade leva uma nota de qualidade**, calculada com a CGU (ver "Qualidade"), e o site só
  deve mostrar as que batem. Na carga completa, ver `resumo` na saída.
- **A fonte 706 (a Pix) não serve sozinha.** A regra é usá-la só na transferência especial, mas várias
  prefeituras põem nela todas as emendas individuais, inclusive o fundo a fundo da saúde (Anápolis: R$ 77,5
  mi na fonte 706, contra R$ 15,7 mi de Pix pela CGU; Sobral, Serra do Navio, Pitangueiras, Portel e
  Macapá também). Outras acertam a Pix com precisão (Pelotas 19,1 = 19,1; Coronel Fabriciano 5,8 = 5,8;
  Nova Iguaçu 2,3 = 2,3). O robô guarda o tipo, mas a comparação boa é a do total.
- **A MSC não diz a quem foi pago.** Diz em que área (função), em que tipo de gasto (pessoal, custeio,
  obra) e em que fase (empenhado, liquidado, pago), por fonte. O "a quem" segue com o painel do TCU e os
  tribunais de contas.
- **Achado de passagem, fora desta tarefa:** o `saude-entidades` (e a análise `os-saude`) soma as contas
  6.2.2.1.3.03 e .04 da MSC de encerramento como "liquidado". No encerramento, o liquidado e não pago sai da
  .03 e vai para a .07, então essa soma dá só o **pago**. Em Pitangueiras, saúde de 2025: o módulo dá R$
  49,39 mi, que é exatamente o pago da DCA; o liquidado é R$ 53,09 mi (.04 + .07). A conferência com a DCA
  não pega isso porque aceita qualquer valor entre o pago e o empenhado.

## Os códigos (confirmados)

Anexo II da Portaria STN 710/2021, que vale para estados e municípios desde o orçamento de 2023 (Portaria
Conjunta STN/SOF 20/2021), na redação da Portaria STN 636/2026. Lidos em: tabela padrão de fontes do
TCE-RN, versão 3 (https://www.tce.rn.gov.br/as/download/SIAI2022/Tabela_Padrao_dos_Codigos_de_Fontes_de_Recurso_V_3.pdf);
orientação do TCE-ES sobre emendas (https://www.tcees.tc.br/wp-content/uploads/formidable/39/Orientacao-Emendas-Parlamentares.pdf);
Comunicado Técnico 05/2026 da AMM, com o texto da Portaria 636/2026 anexo (https://www.amm.org.br/fotos_downloads/856.pdf).

A fonte tem 4 dígitos na MSC: o 1º diz o exercício (1 do ano, 2 de anos anteriores) e os outros 3 são a fonte
padronizada. O complemento (CO, campo `complemento_fonte`) marca a emenda.

| Marca | O que é |
|---|---|
| fonte 706 | Transferência especial da União: a emenda individual "Pix" (art. 166-A da Constituição) |
| fonte 710 | Transferência especial dos estados: a Pix das constituições estaduais |
| CO 3110 / 3111 | Transferência da União por emenda individual (/ em calamidade pública) |
| CO 3120 / 3121 | Transferência da União por emenda de bancada (/ calamidade) |
| CO 3130 | Transferência da União por emenda de comissão |
| CO 3140 | Transferência da União por emenda de relator |
| CO 3210 / 3211 | Transferência do estado por emenda individual estadual (/ calamidade) |
| CO 3220 / 3221 | Transferência do estado por emenda de bancada estadual (/ calamidade) |
| EP 1110 a 1190 | Emendas do próprio orçamento do ente (as dos vereadores, no município). Criado pela Portaria 636/2026, **só a partir de 2027** |

A emenda com finalidade definida (o fundo a fundo da saúde, o convênio) não tem fonte própria: entra na fonte
da área (600 e 601 do SUS, 700 dos convênios da União, 749…) e só se distingue pelo CO. A regra manda pôr o
CO na receita, no controle das contas e na despesa paga com ela.

## Como aparece na MSC

API: `https://apidatalake.tesouro.gov.br/ords/siconfi/tt/msc_orcamentaria`, com `id_ente`,
`an_referencia`, `me_referencia=12`, `co_tipo_matriz`, `classe_conta=6` e `id_tv`. Cada linha traz
`conta_contabil`, `fonte_recursos`, `complemento_fonte`, `funcao`, `subfuncao`, `natureza_despesa`,
`natureza_receita`, `valor` e `natureza_conta`. A API não filtra por conta nem por fonte (testado): vem a
classe 6 inteira, de 1.500 a 10.000 linhas por cidade e ano, 5.000 por página, uma consulta por segundo.

Contas da classe 6 (PCASP) usadas:

| Conta | O que é |
|---|---|
| 6.2.1.2 (621200000) | Receita realizada: o que chegou. Rendimento de aplicação (natureza 1.3.2.1) à parte |
| 6.2.2.1.3.01 a .03 | Empenhado a liquidar, em liquidação, liquidado a pagar (durante o ano) |
| 6.2.2.1.3.04 | Liquidado e pago |
| 6.2.2.1.3.05 a .07 | No encerramento, o que ficou sem pagar: a liquidar e em liquidação (restos não processados) e liquidado (restos processados) |
| 6.3.1.4 e 6.3.2.2 | Restos a pagar pagos no ano (empenhos de anos anteriores) |

Empenhado = .01 a .07; liquidado = .03 + .04 + .07; pago = .04, mais os restos pagos à parte.

**Matriz:** a mensal de dezembro (MSCC), saldo final (`ending_balance`), já traz o encerramento, e mais
prefeituras a mandam: Sobral não mandou a de encerramento (MSCE) de nenhum ano, e Campina Grande só a de 2023.
O sinal é o contrário do movimento (o saldo dessas contas é credor). Em Pitangueiras, 2025, a MSCC de
dezembro e a MSCE dão os mesmos valores (receita de emenda R$ 4,362 mi; restos pagos R$ 0,169 mi), e o
empenhado e o pago da saúde batem com a DCA (R$ 57,95 mi e R$ 49,39 mi). Se a MSCC de dezembro faltar, o
robô usa a MSCE.

## O protótipo: 26 cidades, 2023 a 2025

Cidades de todos os portes, de 17 estados, com Pitangueiras (SP), Portel (PA) e Votorantim (SP). "CGU" é o
que a prefeitura e os fundos municipais receberam de emenda federal pelo Portal da Transparência
(`pipeline/referencia/emendas.json`, coluna da prefeitura; no fundo a fundo da saúde até 2024, o rateio
do FNS). "Pix CGU" é a transferência especial paga ao CNPJ da prefeitura. "MSC" é a receita com a marca de
emenda federal (fonte 706 ou CO 3110 a 3140), sem rendimentos. Valores somados dos três anos.

| Cidade | Habitantes | CGU: chegou à prefeitura (R$ mi) | MSC: marcado como emenda (R$ mi) | MSC ÷ CGU | Pix CGU | Fonte 706 na MSC | Empenhado ÷ recebido | Pago (com restos) ÷ recebido | Leitura |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Chapecó (SC) | 282.648 | 12,0 | 40,8 | 3,38 | 3,4 | 6,6 | 169% | 169% | acima |
| Anápolis (GO) | 420.300 | 69,2 | 77,5 | 1,12 | 15,7 | 77,5 | 83% | 83% | bate |
| São Félix do Xingu (PA) | 64.651 | 66,0 | 73,0 | 1,11 | 4,6 | 3,2 | 41% | 40% | parcial |
| Pelotas (RS) | 336.150 | 69,7 | 73,0 | 1,05 | 19,1 | 19,1 | 72% | 49% | bate |
| Juiz de Fora (MG) | 567.730 | 81,9 | 77,6 | 0,95 | 7,6 | 7,1 | 81% | 86% | bate |
| Serra do Navio (AP) | 5.003 | 28,8 | 27,1 | 0,94 | 17,2 | 27,1 | 59% | 59% | bate |
| Pitangueiras (SP) | 34.361 | 4,1 | 3,6 | 0,87 | 0,8 | 3,6 | 68% | 48% | bate |
| Portel (PA) | 67.580 | 45,6 | 38,3 | 0,84 | 5,5 | 21,7 | 80% | 77% | bate |
| Bela Vista do Toldo (SC) | 5.939 | 6,0 | 4,6 | 0,76 | 1,2 | 2,0 | 75% | 65% | bate |
| Rio Branco (AC) | 389.001 | 198,0 | 140,9 | 0,71 | 20,9 | 25,1 | 88% | 78% | bate |
| Macapá (AP) | 489.676 | 569,1 | 402,0 | 0,71 | 172,1 | 222,7 | 51% | 50% | bate |
| Arapiraca (AL) | 243.906 | 259,9 | 183,1 | 0,70 | 24,8 | 20,8 | 80% | 79% | bate |
| Parnaíba (PI) | 170.491 | 138,6 | 88,7 | 0,64 | 0,6 | 0,6 | 0% | 0% | só a receita |
| Campina Grande (PB) | 443.911 | 120,4 | 75,6 | 0,63 | 7,1 | 6,6 | 29% | 28% | só a receita |
| Feira de Santana (BA) | 660.806 | 20,8 | 12,9 | 0,62 | 1,5 | 3,9 | 40% | 40% | parcial |
| Sobral (CE) | 216.519 | 70,6 | 43,0 | 0,61 | 3,4 | 43,0 | 97% | 102% | parcial |
| Ubaíra (BA) | 19.142 | 17,2 | 10,3 | 0,60 | 8,8 | 6,8 | 59% | 59% | parcial |
| Londrina (PR) | 581.382 | 112,6 | 66,8 | 0,59 | 21,6 | 7,8 | 16% | 24% | só a receita |
| Dourados (MS) | 264.017 | 66,5 | 38,6 | 0,58 | 13,9 | 12,6 | 27% | 24% | só a receita |
| Imperatriz (MA) | 285.806 | 62,9 | 29,2 | 0,46 | 4,9 | 4,5 | 11% | 11% | só a receita |
| Coronel Fabriciano (MG) | 108.708 | 15,3 | 6,8 | 0,44 | 5,8 | 5,8 | 53% | 32% | parcial |
| Votorantim (SP) | 133.510 | 14,1 | 5,3 | 0,38 | 3,2 | 4,7 | 107% | 87% | parcial |
| Mossoró (RN) | 278.587 | 74,1 | 11,1 | 0,15 | 10,9 | 11,1 | 86% | 69% | parcial |
| Cachoeiro de Itapemirim (ES) | 198.342 | 21,4 | 3,2 | 0,15 | 4,2 | 0,0 | 80% | 76% | parcial |
| Araguaína (TO) | 183.024 | 211,1 | 31,3 | 0,15 | 26,7 | 31,3 | 84% | 84% | parcial |
| Nova Iguaçu (RJ) | 843.220 | 44,5 | 2,3 | 0,05 | 2,3 | 2,3 | 0% | 0% | não marca |

O que a tabela responde:

- **A fonte de emenda vem preenchida?** Em 25 das 26 cidades, sim, ao menos em parte. Só Nova Iguaçu marca
  quase nada (a Pix e mais nada). Mas o preenchimento varia muito: Parnaíba marca a receita (fonte 600 com
  CO 3110, 3120 e 3130) e gasta sem marca; Campina Grande, Londrina, Dourados e Imperatriz marcam menos de
  um terço da despesa.
- **O valor bate em ordem de grandeza com a CGU?** Nas que marcam, sim: 12 ficam entre 0,70 e 1,12 da
  CGU. Chapecó passa (3,4 vezes: R$ 14,8 mi na fonte 604, dos agentes comunitários de saúde, marcados com
  CO 3110, o que parece erro de marcação). A diferença que sobra vem também da data (a CGU conta o dia do
  pagamento, a prefeitura o da receita) e do rateio do FNS, que é uma estimativa até 2024.
- **Que parte das cidades marca direito?** No protótipo, 10 de 26 (38%) passam nos dois testes. Mais 3
  ficam perto (São Félix do Xingu, Ubaíra, Sobral). A proporção do país sai da carga completa.
- **Para onde vai, nas que batem:** saúde é a maior parte (Juiz de Fora 90%, Portel 90%, Anápolis 83%,
  Arapiraca 84%); urbanismo aparece forte em Rio Branco (63%) e Macapá (47%); São Félix do Xingu põe 84% em
  transporte. As emendas estaduais também aparecem (Juiz de Fora: R$ 49,6 mi; Chapecó: R$ 19,9 mi).

## Qualidade

Somando os anos, por cidade (função `qualidade` do robô):

- **bate**: o recebido marcado fica entre 70% e 130% do que a CGU diz, e o empenhado marcado é pelo menos
  metade do recebido;
- **so_receita**: o empenhado marcado é menos de 30% do recebido;
- **parcial**: marca entre 10% e 70% do que a CGU diz;
- **acima**: marca mais de 130%;
- **nao_marca**: menos de 10%;
- **sem_emenda**: nem a CGU nem a MSC passam de R$ 50 mil;
- **sem_msc**: não mandou a MSC de dezembro.

Os cortes são do protótipo; podem mudar depois de ver a distribuição do país.

## Como mostrar (proposta, sem implementar)

Só nas cidades "bate", com a voz "a prefeitura informou". Por exemplo, para Portel em 2023–2025: "De cada
R$ 100 de emenda federal que chegou à prefeitura, ela informou ao Tesouro ter pago R$ 77, quase tudo (9 de cada 10) na saúde."
Mock no Claude Design, para aprovação antes de qualquer código no site.

## Limites

- Autodeclarado: a nota de qualidade compara com a CGU, mas a cidade que marca a receita e erra a despesa
  com o mesmo valor passa.
- A MSC não diz a quem foi pago nem qual emenda. Uma cidade com dez emendas de saúde vê tudo somado.
- O pago do ano inclui os restos a pagar de emendas de antes de 2023, e o recebido em 2025 pode ser gasto
  em 2026. Por isso a conta "de cada R$ 100" deve somar vários anos.
- A MSC de 2026 só fecha em janeiro de 2027.
