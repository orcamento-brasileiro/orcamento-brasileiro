# Qualidade da folha municipal (10ª publicação, 2026-12-05-df4767cc)

Conferência de 05/12/2026 do `politicos.csv` publicado: 411.651 linhas, 5.756 órgãos (pelo par IBGE + órgão).
Só leitura: nenhum dado foi alterado nem apagado e nenhum robô foi corrigido.

- Casos, um por linha: [`qualidade.csv`](qualidade.csv) (`ibge, uf, municipio, orgao, empresa, nome, competencia, tipo, detalhe, gravidade`).
- Como refazer: `uv run --project pipeline python -m orcamento_pipeline.folha_municipal.qualidade --dados <pasta com politicos.csv e estado.csv> --bruto <data/raw do checkout principal>`
  ([código](../../src/orcamento_pipeline/folha_municipal/qualidade.py)). Leva cerca de 1 minuto.
- Comparações: população do Censo 2022; candidatos e eleitos de 2024 do TSE (`consulta_cand_2024.zip`, só nome, cargo e
  resultado); teto do vereador pela CF art. 29, VI, sobre o maior subsídio possível de deputado estadual (75% do
  federal: R$ 34.774,64 desde fev/2025), o que deixa o teto folgado; teto de prefeito e vice = subsídio do STF
  (R$ 46.366,19 desde fev/2025); cadeiras de cada Câmara = vereadores eleitos em 2024 no TSE.

Gravidade: **alta** = dado errado ou que engana se for para o site como está; **média** = precisa de nota ou de
conferência antes de mostrar; **baixa** = informativo (13º no mês, licença, mês faltando no meio).

## Resumo

- **16.660 casos**: 422 altos, 3.525 médios, 12.713 baixos. **293 órgãos** têm pelo menos um caso alto e 1.862 têm
  caso alto ou médio (de 5.756).
- **Dado pessoal: nada encontrado.** Nenhum CPF nem PIS com dígito verificador válido em nenhuma coluna (fora `fonte`),
  nenhuma máscara de CPF, nada de agência ou conta. As 238 datas que aparecem estão na `situacao` e são de
  desligamento ou exoneração ("desligado em dd/mm/aaaa"), não de nascimento.
- **Os erros mais graves são de órgão trocado, não de valor.** Em 39 cidades da Betha a folha da Prefeitura traz os
  vereadores da Câmara (3.343 pessoa-meses contados duas vezes se o site somar os órgãos); 4 Prefeituras e Câmaras
  trazem a folha de outra cidade; 3 Câmaras têm um mês com os vereadores de outra Câmara.
- **Mandato antigo:** 63 órgãos só têm meses até 2024 ou antes (até 2016 em Ibiara/PB); outros 48 misturam linhas de
  antes de 2025 com as atuais. 436 órgãos param antes de set/2026.
- **Teto:** 174 Câmaras pagam acima do teto da faixa de população todo mês (18 longe demais, acima de 1,5× ou com pico
  acima de 2,5×) e 441 pessoas, em 281 órgãos, passam do teto todo mês, quase sempre o presidente da Câmara (em PE é comum o
  presidente ganhar o dobro dos colegas, conferido em Jurema). Meses isolados acima do teto: 1.059 órgãos, quase todos
  13º, férias ou acerto (dezembro e janeiro).
- **Na tela do portal:** dos 19 casos conferidos, 13 estão iguais ao portal (o erro é do portal ou é um valor real),
  3 são erro do robô (Betha, Interlegis, Fiorilli com várias folhas no mês), 2 são erro do mapa e 1 era alarme falso
  da tabela TSE→IBGE (corrigido na checagem).
- **Publicação:** 354 órgãos (25.706 linhas) estão no `politicos.csv` mas não no `estado.csv` publicado (ex.: Câmara
  de Cuiabá, 46 órgãos da GP). O `publicar` junta tudo o que está em `politicos/<robô>.csv` quando o robô tem algum
  `estado/<robô>.csv`, mesmo que o estado juntado não liste o órgão; ninguém conferiu essas linhas.

## Problemas por tipo

| tipo | alta | média | baixa | órgãos | o que é |
|---|---:|---:|---:|---:|---|
| `fora_de_escala` | 178 | 0 | 0 | 90 | bruto 15× acima ou abaixo do normal da pessoa (ex.: R$ 8,09 em Anhembi, R$ 1,51 em Jaramataia) |
| `so_mandato_anterior` | 63 | 0 | 0 | 63 | órgão sem nenhum mês de 2025–2026 |
| `cargo_no_orgao_errado` | 45 | 14 | 0 | 59 | vereador na folha da Prefeitura ou prefeito/vice na da Câmara |
| `nome_nos_dois_orgaos` | 33 | 50 | 0 | 83 | mesma pessoa no mesmo mês na Prefeitura e na Câmara (conta em dobro) |
| `nome_vazio` | 26 | 0 | 0 | 26 | 1.437 linhas sem nome (Fiorilli 18 órgãos, Quality 4, SGP Cloud 2) |
| `vereadores_acima_do_maximo` | 25 | 86 | 18 | 129 | mais vereadores pagos no mês do que cadeiras (suplentes, servidores, grafias) |
| `camara_acima_teto` | 18 | 156 | 0 | 174 | a Câmara inteira acima do teto da faixa todo mês |
| `acima_teto_todo_mes` | 10 | 431 | 0 | 281 | uma pessoa acima do teto todo mês (quase sempre presidente) |
| `prefeito_nao_eleito_2024` | 7 | 131 | 17 | 118 | prefeito/vice que não é eleito de 2024; alto = é o eleito de outra cidade |
| `mesmos_nomes_em_outra_cidade` | 5 | 0 | 0 | 5 | duas Câmaras com os mesmos vereadores |
| `ibge_invalido` | 4 | 0 | 1 | 5 | sem código IBGE (Arês/RN, Barão de Monte Alto/MG, Gracho Cardoso/SE) |
| `vereadores_nao_batem_tse` | 3 | 0 | 3 | 6 | a maioria dos vereadores não foi candidata na cidade em 2024 |
| `mes_de_outra_cidade` | 3 | 0 | 0 | 3 | um mês com os vereadores de outra Câmara |
| `liquido_maior_que_bruto` | 1 | 61 | 0 | 7 | líquido acima do bruto (SMARapd, Agape, Geosiap) |
| `nome_com_lixo` | 1 | 0 | 0 | 1 | palavra de coluna no nome ("… SUBSIDIOS") |
| `bruto_zero_ou_negativo` | 0 | 520 | 309 | 305 | bruto ≤ 0; baixo quando é zero o ano todo (vereador licenciado) |
| `liquido_zero_ou_negativo` | 0 | 517 | 0 | 227 | bruto > 0 e líquido ≤ 0 |
| `acima_teto_mes_isolado` | 0 | 383 | 7.171 | 1.059 | mês acima do teto com o resto normal: 13º, férias, acerto, rescisão |
| `linhas_sem_estado` | 0 | 354 | 0 | 354 | órgão no `politicos.csv` sem linha no `estado.csv` |
| `parou_antes` | 0 | 210 | 226 | 436 | último mês antes de set/2026 (médio se antes de jun/2026) |
| `bruto_abaixo_500` | 0 | 203 | 0 | 125 | bruto entre R$ 0 e R$ 500 |
| `mais_de_um_prefeito` | 0 | 144 | 0 | 144 | 2+ prefeitos pagos no mesmo mês (interino, troca) |
| `mes_faltando` | 0 | 139 | 480 | 619 | meses faltando no meio da série de 2025–2026 |
| `prefeitura_sem_prefeito` | 0 | 53 | 0 | 53 | Prefeitura com dados, sem nenhum mês de prefeito |
| `bruto_igual_liquido` | 0 | 24 | 0 | 24 | ≥ 90% das linhas com bruto = líquido |
| `liquido_some` | 0 | 24 | 0 | 4 | líquido some a partir de um mês (Descalvado desde abr/2026) |
| `poucos_vereadores` | 0 | 20 | 0 | 20 | mediana de menos de 5 vereadores por mês |
| `coletado_sem_linhas` | 0 | 4 | 0 | 4 | `estado.csv` diz coletado e não há linhas |
| `nome_cortado` | 0 | 1 | 0 | 1 | nomes cortados em 9 letras (Alpinópolis; o portal já corta) |
| `duas_linhas_no_mes` | 0 | 0 | 2.433 | 484 | 2+ linhas da mesma pessoa no mês (13º, férias, complementar) |
| `salto_mes_a_mes` | 0 | 0 | 1.092 | 531 | variação ≥ 2,5× de um mês para o seguinte, fora de dez/jan |
| `bruto_vazio` | 0 | 0 | 394 | 104 | linha sem bruto |
| `prefeitura_sem_vice` | 0 | 0 | 206 | 206 | nenhum mês de vice em 2025–2026 |
| `sem_liquido` | 0 | 0 | 176 | 176 | órgão sem nenhum líquido |
| `competencia_mes_corrente` | 0 | 0 | 129 | 129 | linhas em dez/2026, mês em curso |
| `linhas_mandato_anterior` | 0 | 0 | 48 | 48 | linhas de antes de 2025 junto com as atuais |
| `nome_invalido` | 0 | 0 | 10 | 10 | nome com uma palavra só, número ou cargo no nome |

Nenhuma competência no futuro (depois de dez/2026) nem fora do formato AAAA-MM.

## Os casos mais graves, conferidos na tela do portal

Conferência em 05/12/2026, por requisição leve com `comum.UA`, sem captcha nem login. Nenhum dado pessoal foi guardado.

| # | caso | o que o portal mostra | veredito |
|---:|---|---|---|
| 1 | **Betha, ~39 Prefeituras com os vereadores** (ex.: São Miguel do Oeste/SC, consulta 33193: 15 vereadores a R$ 6.722,45 também na Câmara) | A consulta da Prefeitura junta as entidades e tem o filtro "Entidade" (`nomeEntidade`): Prefeitura com e sem acento e Câmara. Com o filtro da Prefeitura saem só prefeito e vice | **erro do robô** |
| 2 | **Candeal/BA (Prefeitura)**, Impublicações | A fonte gravada é `id=ba_pm_sobradinho`: prefeito e vice são os eleitos de Sobradinho/BA. E a "Câmara de Sobradinho/BA" (fora do `estado.csv`) usa o `id=ba_cm_saude`, os mesmos 9 vereadores da Câmara de Saúde | **erro do robô ou do mapa** (visto pela fonte, sem abrir o portal) |
| 3 | **Miraselva/PR (Prefeitura)**, Equiplano: prefeito e vice de Presidente Castelo Branco | O `orgaos.csv` aponta Miraselva para `presidentecastelobrancopr.equiplano.com.br` (entidade 432, "Prefeitura Municipal de Presidente Castelo Branco") | **erro do mapa**; o robô aceita entidade de outra cidade |
| 4 | **Pirenópolis/GO (Câmara)**, Núcleo Gov: os 9 vereadores são os de Rianápolis/GO | A API da Núcleo Gov de Pirenópolis devolve a folha da Megasoft da Câmara de Rianápolis | **portal igual** (erro do portal) |
| 5 | **Maracaçumé/MA (Câmara)**, dez/2025: 16 vereadores de Buriticupu/MA | A página 12FN de Maracaçumé lista os de Buriticupu (HTML e JSON); jan/2026 volta ao normal | **portal igual** |
| 6 | **Mirandiba/PE (Câmara)**, set/2026: 9 vereadores de Carnaubeira da Penha/PE | O portal mostra esses 9 em set/2026, carregados em 28/09/2026 | **portal igual** |
| 7 | **Joselândia/MA (Câmara)**, mai/2026: 9 vereadores de Santa Filomena do Maranhão | O token de Joselândia devolve em 05/2026 a folha da "Câmara Municipal de Santa Filomena do Maranhão" | **portal igual** |
| 8 | **Jaramataia/AL (Câmara)**, jan/2026: bruto R$ 1,51 e nome "… SUBSIDIOS" | O PDF diz bruto 5.000,00, descontos 501,51, líquido 4.498,49; "SUBSIDIOS VEREADORES" é a situação | **erro do robô** |
| 9 | **Cuiabá/MT (Câmara)**, jan/2026: 13 vereadores com R$ 85.284,80 (3,3× o teto) | Folha "MENSAL" com 85.284,80 / 70.216,65, sem detalhe das verbas; o normal é 38.339,04 (1,47× o teto); o 13º veio em folha separada em dez/2025 | **portal igual** |
| 10 | **Corumbá/MS (Prefeitura)**, dez/2025: prefeito com três linhas (35.000, 40.000, 200) | Três folhas: mensal 40.000, fechamento do 13º 35.000 e complementar 200 | **portal igual, mas o robô grava as três** |
| 11 | **Cacoal/RO (Prefeitura)**, fev/2026: vice com R$ 90.937,21 | Uma folha "MENSAL" com 90.937,21; mar/2026 82.699,10; em abr/2026 ele assume como prefeito | **portal igual** |
| 12 | **Nobres/MT (Câmara)**: vereadores com R$ 19.688 (1,9× o teto) | `salarioBruto` 19.688–20.488, `salarioBase` 10.430 (no teto); a API não diz o que é o resto | **portal igual**; o subsídio está no `salarioBase` |
| 13 | **Sertãozinho/SP (Câmara)**, jun/2026: bruto 3.978,25 e líquido 16.669,92 | Mês da rescisão; o portal dá esses valores e o líquido não fecha com o bruto | **portal igual** |
| 14 | **Anhembi/SP (Câmara)**, jan/2026: todos os vereadores com R$ 8,09 | "Folha Mensal - Janeiro" com proventos e líquido de 8,09 | **portal igual** (lançamento estranho do próprio portal) |
| 15 | **Palma/MG e outras Câmaras Fiorilli**: nome vazio | A coluna `NOME` existe mas vem oculta; só matrícula, cargo e valores | **portal igual** (o portal esconde) |
| 16 | **Alpinópolis/MG (Câmara)**, Portal Fácil: nomes de 9 letras | A API já devolve o nome cortado, na lista e no detalhe | **portal igual** |
| 17 | **Jurema/PE (Câmara)**: um vereador com R$ 20.864,78, os outros com 10.432,39 | Ele é o presidente ("Função do Cargo: 1 - PRESIDENTE"); salário-base igual ao dos colegas | **portal igual**; o robô grava só "VEREADOR" |
| 18 | **Barra dos Coqueiros e N. S. do Socorro/SE**: prefeitos que o TSE dava como não eleitos | Prefeitos admitidos em 01/01/2025; no TSE os votos deles estavam como `#NULO` (candidatura sub judice) | **portal igual**; a checagem agora trata `#NULO` como sub judice |
| 19 | **Santiago do Sul × Santa Terezinha do Progresso/SC**: Câmaras e Prefeituras "trocadas" | O Betha mostra a entidade certa | **alarme falso**: a tabela `data/raw/tse/municipios_brasileiros_tse.csv` troca os dois códigos IBGE (e mais 5 cidades da BA: Lagoa Real, Laje, Lajedão, Lajedinho, Lajedo do Tabocal). A checagem corrige pelo nome do Censo |

Também apontados e não conferidos na tela: Nova Campina/SP (prefeito é o eleito de Santa Cruz da Esperança/SP,
eTransparência), Magalhães de Almeida/MA (out/2026 com prefeito e vice de São Raimundo das Mangabeiras, mesmo padrão
do caso 7), Tabocão/TO (metade dos vereadores é de Axixá do Tocantins), Itajaí/SC (prefeito com R$ 51.455 todo mês,
acima do STF), Ipumirim/SC (vereadora com R$ 15.846 na folha da Prefeitura, 2,3× o teto).

Casos já conhecidos: **Cuiabá** (caso 9, portal igual); **Descalvado** (líquido vazio desde abr/2026 para prefeito e
vice: `liquido_some`, o portal mostra 0,00); **JP Sistemas/AL**: Passo de Camaragibe, Pindoba, Tanque d'Arca e São
Miguel dos Milagres só têm meses até 2024 ou antes, e Porto Real do Colégio para em jul/2025 com metade das linhas no
mandato anterior; **Núcleo Gov**: 60 Câmaras de GO acima do teto todo mês, quase todas entre 1,2× e 1,4× (o bruto
vem do campo `proventos` da Megasoft, somado por pessoa no mês; vale conferir se entra algo além do subsídio).

## Por robô

Órgãos de cada robô com pelo menos um caso alto, e com caso alto ou médio. Só robôs com 10 órgãos ou mais.

| robô (empresa) | órgãos | linhas | órgãos com caso alto | % | com alto ou médio | % | tipos mais comuns (alto + médio) |
|---|---:|---:|---:|---:|---:|---:|---|
| jp-sistemas | 14 | 599 | 4 | 29% | 5 | 36% | so_mandato_anterior 4; parou_antes 1 |
| seticons | 43 | 3.159 | 12 | 28% | 41 | 95% | linhas_sem_estado 16; acima_teto_todo_mes 14; so_mandato_anterior 12 |
| interlegis | 18 | 2.160 | 5 | 28% | 11 | 61% | bruto_abaixo_500 8; parou_antes 3; so_mandato_anterior 2 |
| outra:aossoftware.com.br | 15 | 1.050 | 3 | 20% | 8 | 53% | mes_faltando 3; acima_teto_todo_mes 2; fora_de_escala 2 |
| impublicacoes | 16 | 1.327 | 3 | 19% | 13 | 81% | linhas_sem_estado 12; acima_teto_mes_isolado 3; parou_antes 3 |
| gp | 57 | 4.297 | 8 | 14% | 50 | 88% | linhas_sem_estado 46; camara_acima_teto 11; liquido_zero_ou_negativo 4 |
| elmar | 90 | 5.027 | 12 | 13% | 49 | 54% | acima_teto_todo_mes 29; linhas_sem_estado 17; so_mandato_anterior 11 |
| betha | 508 | 40.386 | 64 | 13% | 222 | 44% | bruto_zero_ou_negativo 123; liquido_zero_ou_negativo 93; acima_teto_mes_isolado 83 |
| layout | 41 | 3.609 | 5 | 12% | 18 | 44% | bruto_zero_ou_negativo 14; so_mandato_anterior 2; vereadores_acima_do_maximo 2 |
| governo-transparente | 92 | 10.629 | 11 | 12% | 34 | 37% | fora_de_escala 12; parou_antes 11; acima_teto_todo_mes 9 |
| quality | 34 | 3.233 | 4 | 12% | 12 | 35% | bruto_zero_ou_negativo 6; nome_vazio 4; acima_teto_todo_mes 3 |
| cittaweb | 43 | 3.149 | 5 | 12% | 17 | 40% | bruto_abaixo_500 16; fora_de_escala 14; bruto_zero_ou_negativo 12 |
| sgpcloud | 44 | 3.015 | 5 | 11% | 10 | 23% | acima_teto_mes_isolado 10; fora_de_escala 6; liquido_zero_ou_negativo 6 |
| fiorilli | 360 | 22.363 | 36 | 10% | 94 | 26% | bruto_abaixo_500 33; fora_de_escala 25; liquido_zero_ou_negativo 21 |
| inforfolha | 31 | 2.358 | 3 | 10% | 9 | 29% | so_mandato_anterior 3; parou_antes 2; vereadores_acima_do_maximo 2 |
| administracaopublica | 75 | 6.858 | 6 | 8% | 29 | 39% | bruto_zero_ou_negativo 15; parou_antes 12; acima_teto_todo_mes 8 |
| smarapd | 40 | 3.616 | 3 | 8% | 7 | 18% | bruto_zero_ou_negativo 25; liquido_maior_que_bruto 19; bruto_abaixo_500 7 |
| outra:etransparencia.com.br | 43 | 3.201 | 3 | 7% | 25 | 58% | linhas_sem_estado 18; fora_de_escala 16; bruto_zero_ou_negativo 5 |
| abase | 60 | 3.768 | 4 | 7% | 33 | 55% | liquido_zero_ou_negativo 76; bruto_abaixo_500 11; bruto_zero_ou_negativo 9 |
| idata | 45 | 3.113 | 3 | 7% | 22 | 49% | acima_teto_todo_mes 9; camara_acima_teto 7; mes_faltando 2 |
| transparenciafacil | 16 | 1.178 | 1 | 6% | 9 | 56% | parou_antes 6; linhas_sem_estado 3; so_mandato_anterior 1 |
| municipio-online | 49 | 3.357 | 3 | 6% | 14 | 29% | acima_teto_todo_mes 22; fora_de_escala 3; so_mandato_anterior 2 |
| gpecloud | 18 | 1.738 | 1 | 6% | 2 | 11% | acima_teto_todo_mes 1; mes_faltando 1 |
| sevenfocus | 19 | 1.254 | 1 | 5% | 6 | 32% | linhas_sem_estado 5; so_mandato_anterior 1; mais_de_um_prefeito 1 |
| fassil | 20 | 1.956 | 1 | 5% | 3 | 15% | fora_de_escala 2; acima_teto_todo_mes 2; liquido_zero_ou_negativo 1 |
| transparenciaativa | 21 | 1.214 | 1 | 5% | 11 | 52% | acima_teto_todo_mes 6; parou_antes 3; linhas_sem_estado 2 |
| outra:redemunicipal.com.br | 42 | 2.836 | 2 | 5% | 5 | 12% | camara_acima_teto 2; fora_de_escala 2; bruto_abaixo_500 2 |
| cidade360 | 328 | 22.844 | 15 | 5% | 107 | 33% | liquido_zero_ou_negativo 70; acima_teto_mes_isolado 37; acima_teto_todo_mes 31 |
| publicsoft | 46 | 2.482 | 2 | 4% | 24 | 52% | acima_teto_todo_mes 16; mes_faltando 7; parou_antes 7 |
| agape | 69 | 5.703 | 3 | 4% | 20 | 29% | acima_teto_todo_mes 28; liquido_maior_que_bruto 18; acima_teto_mes_isolado 4 |
| cr2 | 164 | 14.201 | 7 | 4% | 29 | 18% | bruto_zero_ou_negativo 25; liquido_zero_ou_negativo 6; parou_antes 5 |
| assesi | 169 | 11.013 | 7 | 4% | 53 | 31% | bruto_zero_ou_negativo 24; mes_faltando 12; mais_de_um_prefeito 11 |
| equiplano | 145 | 9.633 | 6 | 4% | 31 | 21% | acima_teto_mes_isolado 30; bruto_abaixo_500 13; fora_de_escala 8 |
| outra:fenix.com.br | 27 | 2.240 | 1 | 4% | 5 | 19% | acima_teto_todo_mes 8; liquido_some 2; mes_faltando 2 |
| multi24h | 85 | 5.166 | 3 | 4% | 48 | 56% | linhas_sem_estado 34; liquido_zero_ou_negativo 18; bruto_abaixo_500 6 |
| e-publica | 64 | 4.554 | 2 | 3% | 35 | 55% | bruto_zero_ou_negativo 62; acima_teto_todo_mes 12; liquido_zero_ou_negativo 6 |
| outra:portaltransparencia.app.br | 33 | 2.566 | 1 | 3% | 17 | 52% | acima_teto_todo_mes 11; camara_acima_teto 2; prefeito_nao_eleito_2024 2 |
| contass | 35 | 2.383 | 1 | 3% | 6 | 17% | vereadores_acima_do_maximo 1; camara_acima_teto 1; linhas_sem_estado 1 |
| barco-digital | 35 | 2.511 | 1 | 3% | 4 | 11% | vereadores_nao_batem_tse 1; acima_teto_todo_mes 1; bruto_zero_ou_negativo 1 |
| portaltp | 284 | 19.932 | 7 | 2% | 95 | 33% | liquido_zero_ou_negativo 106; bruto_zero_ou_negativo 94; acima_teto_mes_isolado 64 |
| elotech | 301 | 21.065 | 7 | 2% | 84 | 28% | acima_teto_mes_isolado 35; liquido_zero_ou_negativo 34; linhas_sem_estado 27 |
| cidadesmg | 199 | 13.000 | 4 | 2% | 46 | 23% | parou_antes 23; linhas_sem_estado 9; mes_faltando 7 |
| sts | 57 | 5.416 | 1 | 2% | 30 | 53% | linhas_sem_estado 22; acima_teto_todo_mes 8; vereadores_acima_do_maximo 3 |
| tenosoft | 60 | 3.802 | 1 | 2% | 22 | 37% | acima_teto_todo_mes 17; camara_acima_teto 3; acima_teto_mes_isolado 2 |
| fator | 149 | 8.454 | 2 | 1% | 31 | 21% | linhas_sem_estado 16; mes_faltando 8; parou_antes 7 |
| agili | 77 | 5.380 | 1 | 1% | 22 | 29% | camara_acima_teto 7; acima_teto_todo_mes 6; mes_faltando 4 |
| nucleogov | 372 | 24.345 | 4 | 1% | 102 | 27% | camara_acima_teto 60; mes_faltando 16; acima_teto_todo_mes 14 |
| top-solutions-rn | 106 | 7.208 | 1 | 1% | 29 | 27% | acima_teto_todo_mes 11; liquido_zero_ou_negativo 9; camara_acima_teto 6 |
| megasoft | 120 | 8.376 | 1 | 1% | 53 | 44% | linhas_sem_estado 41; camara_acima_teto 5; acima_teto_todo_mes 3 |
| transparenciaam | 10 | 1.224 | 0 | 0% | 7 | 70% | parou_antes 5; mes_faltando 3; acima_teto_todo_mes 1 |
| grupofbrito | 17 | 1.260 | 0 | 0% | 11 | 65% | acima_teto_todo_mes 10; prefeitura_sem_prefeito 1 |
| digifred | 37 | 2.626 | 0 | 0% | 19 | 51% | bruto_zero_ou_negativo 35; prefeito_nao_eleito_2024 7; mais_de_um_prefeito 6 |
| outra:asp.srv.br | 47 | 3.368 | 0 | 0% | 18 | 38% | bruto_zero_ou_negativo 46; liquido_zero_ou_negativo 10; liquido_maior_que_bruto 4 |
| sigafi | 11 | 884 | 0 | 0% | 4 | 36% | acima_teto_mes_isolado 23; acima_teto_todo_mes 1 |
| tcidadao | 36 | 2.426 | 0 | 0% | 11 | 31% | liquido_zero_ou_negativo 4; bruto_zero_ou_negativo 3; linhas_sem_estado 3 |
| lemarq | 15 | 1.425 | 0 | 0% | 4 | 27% | acima_teto_todo_mes 1; camara_acima_teto 1; nome_nos_dois_orgaos 1 |
| 3tecnos | 59 | 4.150 | 0 | 0% | 15 | 25% | acima_teto_todo_mes 24; liquido_some 20; camara_acima_teto 4 |
| webrun | 32 | 1.667 | 0 | 0% | 8 | 25% | acima_teto_mes_isolado 12; parou_antes 3; linhas_sem_estado 2 |
| transparencianet | 12 | 1.096 | 0 | 0% | 3 | 25% | mes_faltando 1; parou_antes 1; vereadores_acima_do_maximo 1 |
| administracaotransparente | 12 | 356 | 0 | 0% | 3 | 25% | bruto_zero_ou_negativo 1; parou_antes 1; prefeitura_sem_prefeito 1 |
| gpmod | 18 | 2.095 | 0 | 0% | 4 | 22% | acima_teto_mes_isolado 13; liquido_zero_ou_negativo 2; acima_teto_todo_mes 1 |
| gwtransparencia | 17 | 1.758 | 0 | 0% | 3 | 18% | bruto_zero_ou_negativo 1; mais_de_um_prefeito 1; poucos_vereadores 1 |
| portal-facil | 46 | 3.114 | 0 | 0% | 8 | 17% | liquido_zero_ou_negativo 3; parou_antes 3; bruto_zero_ou_negativo 2 |
| outra:geosiap.net.br | 48 | 3.468 | 0 | 0% | 8 | 17% | liquido_maior_que_bruto 15; linhas_sem_estado 4; bruto_abaixo_500 1 |
| sinsoft | 44 | 2.979 | 0 | 0% | 7 | 16% | parou_antes 2; acima_teto_mes_isolado 1; bruto_abaixo_500 1 |
| siplan | 171 | 11.420 | 0 | 0% | 23 | 13% | liquido_zero_ou_negativo 11; linhas_sem_estado 9; prefeito_nao_eleito_2024 5 |
| memory | 166 | 10.880 | 0 | 0% | 16 | 10% | acima_teto_mes_isolado 17; acima_teto_todo_mes 5; camara_acima_teto 4 |
| habeasdata | 19 | 1.178 | 0 | 0% | 1 | 5% | mais_de_um_prefeito 1 |
| outra:rpmsolucoes.com.br | 22 | 2.069 | 0 | 0% | 1 | 5% | parou_antes 1; vereadores_acima_do_maximo 1 |

32 robôs com menos de 10 órgãos ficam fora da tabela (estão no qualidade.csv).

As taxas altas de robôs pequenos (JP Sistemas, Seticons, Elmar, Interlegis) vêm sobretudo de portais parados no
mandato anterior; as da GP, Impublicações, Multi24h e STS vêm de órgãos fora do `estado.csv`.

## O que corrigir em cada robô (sem corrigir aqui)

Defeitos sistemáticos, do mais grave para o menos grave:

1. **Betha** (`robos/betha.py`, `coletar`): a consulta da Prefeitura junta Prefeitura e Câmara. Ler os valores de
   `/busca-textual/{consulta}/filtro/nomeEntidade/MAX` e filtrar pela entidade do órgão (a Prefeitura pode vir com e
   sem acento: aceitar as duas). Na Câmara, o mesmo filtro tira prefeito e vice. Isso resolve as ~39 Prefeituras com
   vereadores e as ~13 Câmaras com prefeito/vice. Enquanto isso, o site deve ficar só com o mandato do órgão (Câmara
   = vereador, Prefeitura = prefeito e vice), como já faz o `megasoft.montar`.
2. **Interlegis** (`robos/interlegis.py:345`): o pdfplumber separa os números ("5 .000,00 5 01,51 4 .498,49") e a
   regra `_DINHEIRO` recusa número precedido de ponto, então só "01,51" é lido. Juntar os pedaços antes de ler (ou
   tirar o espaço entre dígito e ponto) e pôr "SUBSIDIOS" em `_NAO_NOME`. Revisar todos os PDFs do mesmo formato.
3. **Fiorilli** (`robos/fiorilli.py`, `_coletar`): grava toda folha do mês (13º, complementar) como linha a mais;
   ficar só com "Folha Mensal" ou marcar a folha numa coluna própria. Nome vazio em 18 Câmaras é do portal (coluna
   oculta): deixar como está, mas o site precisa mostrar "nome não publicado".
4. **Impublicações**: a Prefeitura de Candeal está gravada com o `id=ba_pm_sobradinho` e há uma "Câmara de
   Sobradinho/BA" com o `id=ba_cm_saude`. Conferir a tabela id → cidade do robô e tirar as linhas da Câmara de
   Sobradinho que sobraram no `politicos/impublicacoes.csv`.
5. **Equiplano** (`_eh_orgao`): conferir o município no nome da entidade, não só "PREFEITURA"/"CAMARA". Teria pegado
   Miraselva (link do mapa é o de Presidente Castelo Branco; corrigir em `correcoes.csv` com o link
   `miraselvapr.equiplano.com.br`).
6. **Todos os robôs, na leitura dos portais**: guardar o tipo da folha. Hoje 484 órgãos têm pessoa com 2+ linhas no
   mesmo mês e nada diz qual é a mensal; o site não sabe o que somar.
7. **Robôs que leem os 12 últimos meses publicados** (JP Sistemas, Seticons, Elmar, Governo Transparente, Inforfolha,
   CidadesMG): quando o último mês publicado é de antes de 2025, marcar o órgão como "parado" no estado em vez de
   "coletado", para o site não mostrar o mandato anterior como atual.
8. **Município Online / 3Tecnos** (`robos/tecnos3.py`): o presidente da Câmara vem só como "VEREADOR"; a função está
   no detalhe (`acao=detalhes`). Sem isso o site não explica por que um vereador ganha o dobro.
9. **Megasoft / Núcleo Gov**: Câmaras que mostram a folha de outra (Pirenópolis → Rianápolis) passam porque o robô
   só olha o cargo. Conferir os nomes contra o TSE ao coletar, ou ao menos o nome da Câmara na resposta.
10. **Publicar** (`publicar.juntar`): só juntar as linhas de órgãos que estão no `estado/<robô>.csv` juntado, ou
    juntar o estado junto com a folha. Hoje 354 órgãos (25.706 linhas) entram sem estado; os maiores grupos são GP
    (46), Megasoft (41), Multi24h (34), Elotech (27), cidade360 (24) e STS (22).

## O que o site deve tratar mesmo com os robôs certos

São valores do próprio portal, não erro de coleta:

- **Mês de outra Câmara** publicado pelo portal (Maracaçumé, Mirandiba, Joselândia, Pirenópolis): esconder o mês ou
  o órgão e avisar o portal.
- **Acima do teto**: 174 Câmaras e 441 pessoas (em 281 órgãos) todo mês. Cuiabá e Nobres pagam acima do teto no portal. Mostrar o
  valor com a nota "acima do limite da Constituição para a população", com as três vozes (a lei diz / o portal
  mostra), sem afirmar irregularidade.
- **13º, férias e rescisão** no mesmo mês: usar a mediana dos meses para "quanto ganha por mês" e mostrar o pico à
  parte.
- **Nomes ocultos ou cortados** (Fiorilli, Portal Fácil, Quality, SGP Cloud).
- **Valores irrisórios do portal** (Anhembi jan/2026 com R$ 8,09): não entram em média.
- **Licenciados** com bruto zero o ano todo (309 pessoas): não contar como vereador em exercício.

## Limites desta conferência

- O teto do vereador usa o maior subsídio possível de deputado estadual; nos estados que pagam menos, há mais casos
  acima do teto do que os apontados.
- O cruzamento com o TSE compara nomes; nome de registro diferente do da folha gera alarme falso (por isso
  `prefeito_nao_eleito_2024` é quase todo médio). Eleições suplementares de 2025–2026 não estão no arquivo de 2024.
- A tabela TSE → IBGE em `data/raw/tse/municipios_brasileiros_tse.csv` tem 7 códigos trocados (Lagoa Real, Laje,
  Lajedão, Lajedinho e Lajedo do Tabocal/BA; Santiago do Sul e Santa Terezinha do Progresso/SC). A checagem corrige
  pelo nome do Censo; a análise emendas × votos (`analise_emendas_votos.py`) usa a mesma tabela.
- A população é a do Censo 2022; o número de cadeiras vem dos eleitos de 2024.
