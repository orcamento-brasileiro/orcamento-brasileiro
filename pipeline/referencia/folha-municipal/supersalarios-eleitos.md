# Prefeitos, vices e vereadores acima do limite da Constituição (12ª publicação, 2026-12-05-42da1091)

Conferência de 05/12/2026 do `politicos.csv` publicado (438.520 linhas). Só leitura: nenhum dado foi alterado nem
apagado, nenhum robô foi corrigido e nada foi publicado.

- Casos, um por linha: [`supersalarios-eleitos.csv`](supersalarios-eleitos.csv). Contagens:
  [`supersalarios-eleitos-resumo.json`](supersalarios-eleitos-resumo.json).
- Como refazer (cerca de 10 s):
  `uv run --project pipeline python -m orcamento_pipeline.folha_municipal.supersalarios_eleitos --dados <pasta com politicos.csv> --bruto <data/raw do checkout principal>`
  ([código](../../src/orcamento_pipeline/folha_municipal/supersalarios_eleitos.py),
  [teste sem rede](../../tests/test_folha_municipal_supersalarios_eleitos.py)).
- O que se compara: o mandato atual (jan/2025 a nov/2026); vereador só na folha da Câmara, prefeito e vice só na da
  Prefeitura. O "valor típico" de cada pessoa é a **mediana dos meses**, só da folha principal: 13º, férias e folha
  complementar ficam fora quando o portal as marca. Os meses com 13º ou férias entram à parte, como "mês isolado".

**Resumo em uma frase.** Pelo valor bruto publicado, 2.442 eleitos (quase todos vereadores) recebem acima do limite
da Constituição todo mês. Mas, nos 20 casos abertos no portal, o próprio subsídio passou do limite em poucos: na
maioria o excesso vem de auxílio, diária, verba indenizatória ou folha complementar, ou de um abate-teto que o portal
lança como desconto. **O número de 2.442 é um teto da contagem, não uma lista de irregularidades.**

## A lei diz

Textos conferidos no Planalto em 05/12/2026.

| regra | onde | o que diz | valor usado |
|---|---|---|---|
| Teto geral | CF art. 37, XI | ninguém, nem quem tem mandato eletivo, recebe mais que o subsídio de ministro do STF; no município o limite é "o subsídio do Prefeito" | STF: R$ 44.008,52 desde fev/2024 e **R$ 46.366,19 desde fev/2025** (Lei 14.520/2023, art. 1º). Não há lei nova até dez/2026 (o STF discute um reajuste, sem projeto enviado) |
| Vereador | CF art. 29, VI | no máximo 20% (até 10 mil hab.), 30% (até 50 mil), 40% (até 100 mil), 50% (até 300 mil), 60% (até 500 mil) ou 75% (mais de 500 mil) do subsídio do deputado estadual | **20% = R$ 6.954,93; 30% = 10.432,39; 40% = 13.909,86; 50% = 17.387,32; 60% = 20.864,78; 75% = 26.080,98** |
| Deputado estadual | CF art. 27, §2º | no máximo 75% do deputado federal | 75% de R$ 46.366,19 = **R$ 34.774,64** em todos os estados (ver abaixo) |
| Gasto com vereadores | CF art. 29, VII | o total pago aos vereadores não passa de 5% da receita do município | receita de 2025 da DCA (Siconfi) |
| Parcela única | CF art. 39, §4º | o subsídio é parcela única, sem gratificação, adicional, abono, prêmio ou verba de representação | — |
| Verba indenizatória | CF art. 37, §11 | as parcelas indenizatórias previstas em lei não contam para o teto | — |
| Servidor eleito | CF art. 38, II | o servidor efetivo eleito prefeito se afasta do cargo e escolhe uma das duas remunerações | — |

Escolhas que favorecem o órgão, para não acusar à toa:

- **Deputado estadual a 75% do federal em todo lugar.** É o máximo da Constituição, e o levantamento do projeto
  (`politicos_estaduais.py`) acha esse valor em quase todas as Assembleias. Onde a Assembleia paga menos (o Maranhão,
  antes de fev/2026), o limite real do vereador é menor e haveria mais casos. Mato Grosso paga R$ 41.729,57 a
  deputado, acima da Constituição. Se esse valor fosse a base, 125 dos 183 casos de MT continuariam acima.
- **População: a maior** entre o Censo 2022 e as estimativas do IBGE de 2024 e 2025 (SIDRA, tabela 6579). O subsídio
  de 2025–2028 foi fixado em 2024, e a Câmara pode ter usado qualquer uma delas. Em 45 casos a faixa muda conforme a
  fonte. Em 173 a cidade está a menos de 5% de mudar de faixa (o CSV marca "perto da fronteira da faixa").
- **1% de folga** para arredondamento.
- **Art. 29-A** (total da Câmara e folha até 70% da receita da Câmara): fora. A folha coletada só tem os eleitos.

## O órgão publicou

O robô grava o **bruto** do portal. O bruto não é o subsídio. Nos portais abertos à mão (lista abaixo), o bruto
inclui, conforme a cidade:

- auxílio-alimentação e auxílio-saúde (Sena Madureira, Arcoverde, Mimoso do Sul);
- diárias pagas e descontadas no mesmo mês (Monte Castelo);
- "verba indenizatória" mensal (Barra do Bugres, Alto Taquari, Santa Terezinha);
- folha complementar com líquido zero (Costa Rica, na Fiorilli);
- verba de representação do presidente da Câmara (Arcoverde e, ao que parece, Garanhuns e Boa Vista);
- a remuneração do cargo efetivo de quem optou por ela, cortada por um abate-teto que o portal lança como **desconto**
  (Luz, Loanda, Itajaí). O bruto não desconta esse corte.

Muitos portais só dão o total: "outras vantagens" (Garanhuns), proventos sem verbas (Boa Vista, Nossa Senhora do
Socorro, Cuiabá) ou parte do bruto sem verba listada (Diamantino, Nobres). Por isso o "valor típico" é um limite
superior do subsídio: a conta não separa o que o portal não separa.

## Os dados mostram

Base: **37.688 pessoas** em 6.030 órgãos (31.4 mil vereadores em 2.925 Câmaras; 3.307 prefeitos e 2.970 vices em
3.143 Prefeituras). 35.9 mil têm valor típico (3 meses ou mais). Ficaram fora 9.944 linhas de antes de 2025 ou de
dez/2026, 4.723 linhas com o mandato no órgão errado (vereadores na folha da Prefeitura, da Betha), 2.198 sem nome e
265 sem código IBGE.

| verificação | casos | cidades | o que é |
|---|---:|---:|---|
| `acima_limite_todo_mes` | 2.442 | 473 órgãos | valor típico acima do limite. **1.725 sem aviso** (alta) e 717 com defeito de coleta conhecido (Núcleo Gov 675, Cuiabá 26, Interlegis 11, outros 5) |
| `acima_limite_mes_isolado` | 8.455 | 1.097 | só alguns meses acima: dezembro em 4.341 casos. Motivo provável: 13º (3.695), férias com 1/3 (3.683), acerto ou retroativo (202) |
| `vereador_acima_do_prefeito` | 86 | 17 | vereador com valor típico maior que o do prefeito |
| `vice_acima_do_prefeito` | 5 | 5 | vice acima do prefeito (2 conferidos: abate-teto, ver abaixo) |
| `muito_acima_do_porte` | 123 | 67 | 2× ou mais a mediana do mesmo cargo, no mesmo estado e na mesma faixa de população |
| `salto_mes_a_mes` | 434 | 227 | o mês seguinte vale 2,5× o anterior, fora da virada do ano. 321 vêm de um mês anterior parcial (posse, licença ou valor irrisório) |
| `mesmo_nome_dois_orgaos` | 411 | 272 | mesmo nome pago no mesmo mês em dois órgãos. 11 na mesma cidade: o presidente da Câmara assume como prefeito interino. 400 em cidades diferentes, quase todos homônimos. Os 3 pares com muitos nomes repetidos são folhas de outra cidade já conhecidas (Itapebi→Itororó, Saúde→Sobradinho, Pirenópolis→Rianápolis) |
| art. 29, VII (5% da receita) | 0 | — | 1.479 Câmaras com os 12 meses (dez/2025 a nov/2026) contra a receita de 2025. Maior parcela 2,8%, mediana 0,8%. Confins/MG ficou fora: a DCA de 2025 traz só R$ 776 mil de receita |

**Quem passa do limite todo mês** (os 1.725 sem aviso):

- **Prefeitos e vices:** só 3: Cacoal/RO (vice), Santa Terezinha/MT e Itajaí/SC. Os três foram conferidos (ver abaixo).
- **Vereadores:** três padrões.
  - **Câmara inteira:** 1.321 vereadores em 119 Câmaras. Todos ganham o mesmo, acima da faixa. Provável subsídio
    fixado acima do limite ou auxílio pago a todos.
  - **Só o presidente ou a mesa:** 235 vereadores em 229 Câmaras. Típico de PB e PE, onde o presidente ganha o dobro.
  - **Parte da Câmara:** 166 vereadores em 61 Câmaras.
- **Quanto acima:**
  - 768 passam até 10%;
  - 524, de 10% a 25%;
  - 286, de 25% a 50%;
  - 136, de 50% a 100%;
  - 9 passam do dobro.
- **Onde:**
  - **Por estado:** MG 246, PE 211, MT 183, RN 166, SE 159, PB 95, ES 81, SC 71. SP, PA e AL não têm nenhum caso.
  - **Por robô:** Betha 160, PortalTP 129, cidade360 98, GP 96, iData 96. Isso acompanha o tamanho de cada robô,
    não um defeito dele.

## Conferência no portal (05/12/2026)

Vinte casos abertos no portal, entre os de valor mais alto e os de mais pessoas. A consulta usou o mesmo endpoint do
robô ou o detalhe do contracheque, uma requisição por vez, sem captcha e sem login. Nenhum dado pessoal foi guardado.
Os vereditos estão no CSV (colunas `conferido` e `nota_conferencia`) e no código (`CONFERIDOS`). Três casos já tinham
sido vistos no `qualidade.md` (Cuiabá, Nobres e Cacoal).

| # | caso | o que o portal mostra | veredito |
|---:|---|---|---|
| 1 | **Boa Vista/RR, Câmara (Fiorilli).** Presidente com R$ 47.229,56 por mês | Folha Mensal de nov/2026 e jun/2026: 47.229,56 = 26.364,78 + 20.864,78. Os outros 23 vereadores recebem 26.364,78. Sem verbas publicadas | **portal igual: acima do limite** (2,26× a faixa de 60%; acima também do STF). Colegas 1,26× a faixa; se a cidade tivesse mais de 500 mil hab., seriam 1,01× |
| 2 | **Cacoal/RO, vice (Elotech)** | Folha "MENSAL" de 90.937,21 em fev/2026 e 82.699,10 em mar/2026, sem detalhe. Assume como prefeito em abr/2026 (qualidade.md, caso 11) | **portal igual: acima do limite** (acima do STF) |
| 3 | **Cuiabá/MT, Câmara (GP)**, 27 vereadores | O normal é 38.339,04. Jan/2026 tem 85.284,80 na folha MENSAL. Sem detalhe (qualidade.md, caso 9) | **portal igual: acima do limite** (1,47× a faixa de 75%) |
| 4 | **Garanhuns/PE, Câmara (portaltransparencia.app.br).** Presidente com R$ 35.774,64 | VENC_BASE 0 + OUTRAS_VANT 35.774,64 (= 2 × 17.387,32 + 1.000). Os 16 colegas têm 18.387,32. O detalhe pede login | **portal igual: acima do limite** (2,06×; colegas 1,06×) |
| 5 | **Arcoverde/PE, Câmara (Tenosoft).** Presidente com R$ 29.218 | Subsídio 13.909 + **verba de representação 13.909** + auxílio-alimentação 1.400. Os colegas têm 13.909 + 1.400 | **portal igual: acima do limite**, pela verba de representação, que é remuneratória (art. 39, §4º). Os colegas passam só pelo auxílio |
| 6 | **Nobres/MT, Câmara (Agili)** | `salarioBruto` 19.688–20.488 e `salarioBase` 10.430 (no limite). A API não diz o que é o resto (qualidade.md, caso 12) | **portal igual: acima do limite** (1,9×), sem as verbas |
| 7 | **Nossa Senhora do Socorro/SE, Câmara (Município Online)**, 21 vereadores | Salário 17.387,32 (no limite) e proventos 22.603,52 = 1,3× para todos. Abr/2026 = ×4/3 (provável 1/3 de férias). O detalhe não lista verbas | **portal igual: acima do limite**, com 30% a mais sem nome |
| 8 | **Santa Terezinha/MT, prefeito (Betha)**, R$ 53.740,40 | Duas matrículas. A de agente político tem subsídio 22.723,86 + verba indenizatória 10.225,37. A do cargo efetivo tem "afastamento para exercício de mandato eletivo" 20.791,17. Só a soma passa do teto | **portal igual: acima do limite** pela soma. A CF art. 38, II manda optar por uma das remunerações; pelo portal não dá para saber se as duas foram pagas |
| 9 | **Itajaí/SC, prefeito (e-Pública)**, R$ 51.455,29 | Subsídio publicado 52.560,47, menos "Desc.Teto Remun.Art.37-CF" 6.194,28 = **46.366,19 pagos**. Dez/2025 é o 13º | **portal igual**: o subsídio fixado passa do teto, mas o portal corta e paga o teto. O robô grava o bruto antes do corte |
| 10 | **Alto Taquari/MT, Câmara (GP)** | SUBSIDIO 10.808,61 + VERBA INDENIZATÓRIA 8.100 (out/2026); em nov/2026, só o subsídio | **verba de outra natureza** no grosso, mas o subsídio passa a faixa em R$ 376 (3,6%) |
| 11 | **Monte Castelo/SC, Câmara (Betha)** | Diárias de 5.250 a 9.000 pagas e descontadas no mesmo mês. Subsídio 6.227,79; presidente 7.250,96 | **verba de outra natureza**. O presidente passa a faixa em R$ 296 (4%) |
| 12 | **Diamantino/MT, Câmara (GP)** | SUBSIDIO 10.432,39 (no limite) + "Proventos" 2.500. Ficam **R$ 9.300 do bruto sem verba listada** | **verba de outra natureza**, com ressalva: parte do valor não tem nome |
| 13 | **Barra do Bugres/MT, Câmara (GP)** | SUBSIDIO 10.432,39 + VERBA INDENIZATORIA 6.259,43 todo mês | **verba de outra natureza** |
| 14 | **Sena Madureira/AC, Câmara (Betha)**, 13 vereadores | Salário-base 10.432,39 + auxílio-alimentação 2.500 + auxílio-saúde 2.500, desde 2026 | **verba de outra natureza** |
| 15 | **Costa Rica/MS, Câmara (Fiorilli)** | Folha Mensal 10.432,39 + "Folha Complementar c/ Encargos" (múltiplos de 1.251,12) com líquido zero | **verba de outra natureza**. Depois desta conferência a conta usa só a folha principal, e a Câmara saiu da lista |
| 16 | **Mimoso do Sul/ES, Câmara (PortalTP)**, 14 vereadores | Salário-base 7.800 + "Outras Remunerações" 8.996,34. As outras remunerações são o **VENCIMENTO 7.800 repetido** + vale-alimentação 1.196,34. IR e INSS são calculados sobre um vencimento só | **verba de outra natureza**, e o portal parece contar o vencimento duas vezes. O subsídio, 7.800, fica abaixo do limite |
| 17 | **Luz/MG, vice acima do prefeito (Betha)** | Vice médico efetivo: 19.241,54 + quinquênio 1.924,15, menos ABATE TETO 3.275,79 = 17.889,90, igual ao subsídio do prefeito | **verba de outra natureza**: o abate-teto aparece como desconto |
| 18 | **Loanda/PR, vice acima do prefeito (Elotech)** | Vice médico efetivo: vencimento 20.927,68 + quinquênio 4.185,54, menos REDUTOR 3.691,34 = 21.421,88, igual ao prefeito | **verba de outra natureza**: o redutor aparece como desconto |
| 19 | **Luiziana/PR, prefeito com R$ 220** | O único provento publicado é o auxílio-alimentação de 220. O salário-base cadastrado é 19.300 e o IRRF, 3.980 | **não deu para conferir**: o portal omite a verba principal. Por isso os 9 vereadores e o vice "acima do prefeito" não valem |
| 20 | **Mendes Pimentel/MG, "sem nome, matrícula 66"**, R$ 24.750 | A matrícula 66 recebe 4.500 por mês | **erro da análise** (não do robô): a primeira versão juntava todos os "sem nome" da Câmara numa só pessoa. Corrigido |

Erro do robô: nenhum nesses vinte. O robô gravou o que o portal mostra. Mas gravar só o bruto esconde o abate-teto,
as diárias devolvidas e a folha complementar.

## Os casos mais fortes, já conferidos

São casos em que o portal mostra o valor acima do limite. **Não afirmam irregularidade**: pode haver lei local,
decisão judicial, verba indenizatória não separada pelo portal ou acúmulo permitido.

1. **Boa Vista/RR:** o presidente da Câmara recebe R$ 47.229,56 por mês na Folha Mensal. É mais que o ministro do STF
   e 2,26× o limite do vereador. Os 23 colegas recebem R$ 26.364,78 (1,26×).
2. **Cacoal/RO:** o vice teve R$ 90.937,21 (fev/2026) e R$ 82.699,10 (mar/2026) na folha mensal, acima do STF.
3. **Cuiabá/MT:** os 27 vereadores recebem R$ 38.339,04 por mês (1,47×), e R$ 85.284,80 em jan/2026.
4. **Garanhuns/PE:** o presidente recebe R$ 35.774,64 (2,06×), cerca de o dobro do subsídio mais R$ 1.000.
5. **Arcoverde/PE:** o presidente recebe subsídio + verba de representação do mesmo valor, R$ 27.818 (2×), mais
   auxílio de R$ 1.400.
6. **Nobres/MT:** os vereadores recebem R$ 19.688 a R$ 20.488 (1,9×). O salário-base está no limite e o resto não
   tem nome.
7. **Nossa Senhora do Socorro/SE:** os 21 vereadores recebem 1,3× o limite (R$ 22.603,52), sem verba nomeada.
8. **Santa Terezinha/MT:** o prefeito aparece com duas matrículas (mandato e cargo efetivo) no mesmo mês, somando
   R$ 53.740,40.
9. **Itajaí/SC:** o subsídio fixado do prefeito (R$ 52.560,47) passa do teto. O portal corta e paga R$ 46.366,19.
10. **Alto Taquari/MT e Monte Castelo/SC:** o próprio subsídio passa a faixa por pouco (3,6% e 4%).

Fica em aberto **Diamantino/MT** (R$ 9.300 do bruto sem verba listada).

## A lei da cidade, nos 7 casos mais fortes (fontes públicas, 05/12/2026)

Busca só em fonte pública: site e SAPL das Câmaras, diários oficiais e notícias. Sem pedido de LAI, sem formulário,
sem login. Em todos os 7 casos o **subsídio fixado na lei fica no limite da Constituição ou abaixo dele**. O que
passa do limite vem de **outras leis ou resoluções da própria cidade** (auxílios, gratificação, "verba
indenizatória", parcela do presidente) ou de um ato que não foi achado.

| cidade | o ato do subsídio diz | o portal mostra | de onde vem a diferença | ponto em aberto |
|---|---|---|---|---|
| **Boa Vista/RR, Câmara** | Res. 253/2023: R$ 20.864,78 (60% do deputado estadual), desde fev/2025 | vereador 26.364,78; presidente 47.229,56 | Res. 211/2017: "auxílio-transporte" de R$ 5.500 fixo, em dinheiro, "não sendo considerado remuneração" | **o presidente recebe mais um subsídio inteiro (R$ 20.864,78), e nenhum ato foi achado para isso.** A Res. 190/2015 dá 8/10 do subsídio aos outros membros da Mesa, não ao presidente, e ninguém aparece com esses 8/10 na folha |
| **Cacoal/RO, Prefeitura** | Lei 5.504/2024: prefeito R$ 33.000, vice **R$ 24.500**, sem extras | vice 90.937,21 (fev/2026) e 82.699,10 (mar/2026) | nada achado: nenhuma lei, resolução ou notícia explica 3,4 a 3,7 vezes o subsídio | **ato não achado**; só o contracheque detalhado mostra o que foi pago |
| **Cuiabá/MT, Câmara** | Lei 7.038/2024: R$ 26.080,98 (75% do deputado estadual), com 13º | 38.339,04 por mês; presidente 85.284,80 em jan/2026 | Lei 6.904/2023: **gratificação de comissão de 35%** (9.128,34); Lei 6.758/2022: auxílio-saúde de 12% (3.129,72). A soma bate no centavo. Fora da folha: verba indenizatória de 75% sem prestação de contas, **em dobro para o presidente** (Leis 6.910 e 6.919/2023). Jan/2026: provável venda de 30 dias de férias (Lei 7.442/2025) | a CF art. 39, §4º veda gratificação somada ao subsídio |
| **Nobres/MT, Câmara** | Lei 1.820/2024 (R$ 12.000) reduzida pelo Dec. Leg. 4/2025 a **R$ 10.430** (30% do deputado estadual) | 19.688 a 20.488 | Lei 1.751/2023: **verba indenizatória de 60% sem comprovação de gasto**; auxílio-alimentação de 1.000 a 1.800 (Lei 1.800/2024); auxílio-saúde de 1.000 (Lei 1.799/2024); gratificação de comissão de até 1.000 (Lei 1.801/2024). A soma bate exato | verba "indenizatória" fixa e sem comprovação; gratificação somada ao subsídio |
| **Arcoverde/PE, Câmara** | Lei 2.740/2024: R$ 13.909 (no limite), com 13º | presidente 29.218; colegas 15.309 | Lei 2.740/2024, art. 5º: ao presidente, "verba de natureza indenizatória" de **100% do subsídio**; Lei 2.792/2025: auxílio-alimentação de R$ 1.400, "indenizatório" | a lei chama de indenizatória uma parcela fixa de 100% do subsídio; o portal a lança como "verba de representação" |
| **Garanhuns/PE, Câmara** | Lei 5.245/2024: R$ 17.387,32 (no limite) | vereador 18.387,32; presidente 35.774,64 | Lei 5.315/2024: auxílio-alimentação de R$ 1.000, "indenizatório"; Lei 5.311/2024: férias com 1/3 em janeiro | **o presidente recebe mais um subsídio inteiro, e nenhum ato foi achado.** A Câmara declara no portal que de 2021 a 2026 não criou verba indenizatória. O valor do presidente passa também o do prefeito, R$ 34.774,64 (Lei 5.246/2024), que é o limite no município (CF art. 37, XI) |
| **Nossa Senhora do Socorro/SE, Câmara** | **lei dos vereadores de 2025–2028 não achada** (a Lei 1.770/2024 é candidata; a lista de atos da Câmara pula de julho a dezembro de 2024) | 22.603,52 = 1,3 × 17.387,32 para os 21 | não achado. O valor varia com o mês (1,0× em janeiro, 1,15× em julho), o que sugere uma parcela por sessão. A página de verba indenizatória da Câmara diz "NÃO HOUVE" | **lei e origem dos 30% não achadas** |

Fontes:
- **Boa Vista:**
  [Res. 253/2023](https://sapl.boavista.rr.leg.br/media/sapl/public/normajuridica/2023/4107/res-253-2023.pdf),
  [Res. 211/2017](https://sapl.boavista.rr.leg.br/media/sapl/public/normajuridica/2017/533/533_texto_integral.pdf),
  [Res. 190/2015](https://sapl.boavista.rr.leg.br/media/sapl/public/normajuridica/2015/161/161_texto_integral.pdf)
- **Cacoal:**
  [Lei 5.504/2024](https://sapl.cacoal.ro.leg.br/media/sapl/public/normajuridica/2024/3550/lei_no_5.504_-_pmc-2024.pdf)
- **Cuiabá:**
  [Lei 7.038/2024](https://legislativo.camaracuiaba.mt.gov.br/Arquivo/Documents/legislacao/html/L70382024.html),
  [Lei 6.904/2023](https://legislativo.camaracuiaba.mt.gov.br/Arquivo/Documents/legislacao/html/L69042023.html),
  [Lei 6.910/2023](https://legislativo.camaracuiaba.mt.gov.br/Arquivo/Documents/legislacao/html/L69102023.html),
  [Lei 7.442/2025](https://legislativo.camaracuiaba.mt.gov.br/Arquivo/Documents/legislacao/html/L74422025.html)
- **Nobres:**
  [Lei 1.820/2024](https://amm.diariomunicipal.org/publicacao/1447810/),
  [Dec. Leg. 4/2025](https://amm.diariomunicipal.org/publicacao/1569008/),
  [Lei 1.751/2023](https://amm.diariomunicipal.org/publicacao/1214438/)
- **Arcoverde:**
  [Lei 2.740/2024](https://www.arcoverde.pe.leg.br/docs/legislacao/LEI_2740.pdf),
  [Lei 2.792/2025](https://www.arcoverde.pe.leg.br/docs/legislacao/LEI_2792.pdf)
- **Garanhuns:**
  [Lei 5.245/2024](http://cloud.it-solucoes.inf.br/transparenciaMunicipal/download/34-20240503120729.pdf),
  [Lei 5.315/2024](http://cloud.it-solucoes.inf.br/transparenciaMunicipal/download/34-20241230130859.pdf),
  [Lei 5.246/2024](http://cloud.it-solucoes.inf.br/transparenciaMunicipal/download/34-20240503120808.pdf)
- **Nossa Senhora do Socorro:**
  [Lei 1.772/2024, do prefeito](https://doem.org.br/se/nossasenhoradosocorro/diarios/previsualizar/g3aBz5a1)

**A lei diz / o órgão publicou / os dados mostram.** A Constituição diz que o subsídio é parcela única, sem
gratificação nem verba de representação (art. 39, §4º), e que verba indenizatória prevista em lei não conta para o
teto (art. 37, §11). As Câmaras publicaram leis que chamam de "indenizatórias" parcelas fixas, pagas todo mês e sem
comprovação de gasto: auxílio-transporte, auxílio-alimentação, 60% ou 100% do subsídio. Se essas parcelas são mesmo
indenizatórias é uma questão para o Tribunal de Contas e o Ministério Público; este relatório não decide isso. Os
dados mostram que, somadas ao subsídio, elas levam o pagamento mensal acima do limite da Constituição.

**Santa Terezinha/MT, prefeito (pesquisa à parte, 05/12/2026).**
- [Lei 978/2025](https://santaterezinha.mt.gov.br/publicacoes/lei-municipal-no-978-2025/), de 30/01/2025, cria uma
  "verba de natureza indenizatória" de **45% do subsídio**, "para auxílio alimentação e despesas pessoais de qualquer
  natureza". A prestação de contas é um relatório mensal, e a lei proíbe pagar a verba nas férias (art. 6º, I). No
  portal, os R$ 10.225,37 são 45% de R$ 22.723,86.
- **O TCE-MT já apura essa verba:** uma denúncia à Ouvidoria e uma cautelar negada pelo relator em 30/04/2026
  ([VG Notícias, 04/05/2026](https://www.vgnoticias.com.br/cidades/tce-apura-verba-de-r-10-mil-para-alimentacao-de-prefeito/145832)).
- A lei do subsídio de R$ 22.723,86 não foi achada. O site da Prefeitura não publica as leis de 2024, e a lista da
  Câmara (NúcleoGov) só abre no navegador.
- A matrícula do cargo efetivo (R$ 20.791,17, "afastamento para exercício de mandato eletivo") não aparece na
  reportagem. Ela aparece todos os meses, de dez/2025 a nov/2026, e como "Licença" desde jun/2026. Em jul/2026, a
  matrícula de prefeito tem 1,5 vez o mês normal.
- **Ponto em aberto:** se as duas remunerações foram pagas juntas (CF art. 38, II).

Os pontos sem ato achado, que um pedido de apuração pode levantar sem acusar ninguém:

- a parcela extra dos presidentes de Boa Vista e Garanhuns;
- os pagamentos do vice de Cacoal em fev/2026 e mar/2026;
- os 30% de Nossa Senhora do Socorro;
- as duas remunerações do prefeito de Santa Terezinha.

## O que isso quer dizer para o site

- **Não mostrar "acima do teto" pelo bruto.** Nos vinte abertos, perto da metade dos "acima" era auxílio, diária,
  verba indenizatória ou abate-teto. Antes de publicar uma Câmara, abrir o detalhe e separar subsídio de verba.
  Betha (`/api/busca/{consulta}/detalhes/{id}`), Tenosoft (`fol2_detalhe_vantagem_descontos`), e-Pública
  (`listEventos`), Elotech (`vencimentos-descontos`, campo `redutorConstitucional`) e PortalTP (`&detalhe=`) dão as
  verbas. Fiorilli, Município Online e portaltransparencia.app.br não dão.
- **Abate-teto e diárias devolvidas** entram no bruto e saem como desconto. O líquido não ajuda (tem consignado).
- **Folha complementar da Fiorilli:** a conta só com a folha principal resolve Costa Rica. O robô deveria gravar o
  tipo da folha (qualidade.md, item 6).
- **PortalTP com vencimento repetido** (Mimoso do Sul): conferir as outras 17 Câmaras da PortalTP na lista (130 vereadores) antes
  de usar.
- **Presidente da Câmara:** em PB e PE é comum o dobro (verba de representação). Mostrar com a nota das três vozes:
  "a Constituição veda verba de representação sobre o subsídio (art. 39, §4º) e limita o vereador a X%; a Câmara
  publicou Y".

## Limites desta conferência

- O limite do vereador usa o máximo do deputado estadual (75% do federal) e a maior população entre Censo e
  estimativas: há menos casos apontados do que haveria com o valor de cada Assembleia.
- O "valor típico" é o bruto mediano. Não separa verba indenizatória nem abate-teto onde o portal não separa. Os vinte
  casos abertos são os maiores, não uma amostra ao acaso: não dá para estimar daqui quantos dos 2.442 sobram.
- O art. 37, XI dá o subsídio do prefeito como limite no município. Aqui se compara com o que o prefeito **recebe**,
  e ele pode ter optado pelo salário do cargo efetivo ou ter o subsídio omitido no portal (Luiziana). Por isso
  `vereador_acima_do_prefeito` e `vice_acima_do_prefeito` são só pistas.
- O art. 29, VII usa a receita bruta de 2025 da DCA (a última) contra os 12 meses mais recentes da folha, nas Câmaras
  com os 12 meses (1.479 de 2.925).
- Os 675 casos da Núcleo Gov (Câmaras de GO) ficam com aviso: o bruto vem da soma dos proventos da Megasoft e não foi
  aberto no portal.
