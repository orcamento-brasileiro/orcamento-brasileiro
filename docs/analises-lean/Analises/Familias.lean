import Legislacao

/-!
# Quanto imposto cada família paga, por faixa de renda

Estudo 1 do caçador (16/12/2026). Juntamos o que as famílias compram (IBGE) com as regras da
reforma que já estão no Lean (`AnexosLc214`, `RegimesServicos`, `RegimesImoveis`, `Reforma`).

**Os dados.** Pesquisa de Orçamentos Familiares 2017-2018 do IBGE, a mais recente com gastos por
faixa de renda (API de agregados do IBGE):

- tabela 6715: gasto médio mensal da família por tipo, em 7 faixas de renda;
- tabela 6972: o gasto com comida em detalhe (arroz, carne, restaurante...);
- tabela 6974: a renda média de cada faixa; tabela 6977: quantas famílias há em cada uma.

Os valores são de 2018. Aqui só importam as proporções.

**A regra de 2033** (a reforma inteira valendo), por tipo de gasto, com a fonte na LC 214/2025:

- zero: a cesta básica (Anexo I) e as frutas, verduras e ovos (Anexo XV); livros (imunes);
- 40% da alíquota: saúde, educação, remédios e higiene básica (Anexos II, III, VIII; art. 128);
- 60%: comida de restaurante (art. 275), passagem intermunicipal (art. 286);
- 30%: profissões regulamentadas (art. 127); aluguel residencial de contribuinte (art. 261);
- ônibus urbano: isento, mas o imposto das compras da empresa fica na tarifa (art. 157); usamos
  30% da alíquota (ver `RegimesServicos.tarifa_de_5`);
- aluguel pago a pessoa física com até 3 imóveis: nada (art. 251); o "aluguel" de quem mora em
  casa própria não é compra;
- todo o resto: a alíquota cheia, que supomos de 28% (a lei não fixa; é a estimativa usada no
  protótipo).

**A conta de hoje (nossa estimativa, grosseira).** O sistema atual tem 27 leis de ICMS, PIS/Cofins
cumulativo e não cumulativo, IPI por produto e ISS por cidade. Para cada tipo de gasto usamos uma
carga média em % do preço, com as alíquotas mais comuns: 7% na cesta básica (ICMS reduzido,
PIS/Cofins zero), zero em frutas e verduras, 26% a 30% em mercadorias comuns (ICMS de 18% mais
PIS/Cofins de 9,25% sem o ICMS na base, mais IPI), cerca de 7% a 8% em serviços (ISS e PIS/Cofins
de 3,65%), 24% na conta de luz, 35% na gasolina, 70% no cigarro. Serve para comparar a ordem de
grandeza, não para dar o número exato.

**O que fica de fora** (e muda a conta): o Imposto Seletivo (cigarro, bebida, refrigerante,
carro); compras de quem não emite nota (feira, informal) e de empresas do Simples, que pagam menos;
o imposto escondido nos serviços públicos. Tudo isso faz o imposto real das famílias mais pobres
ser menor do que o calculado aqui, nos dois sistemas.
-/

namespace Familias

structure Gasto where
  nome : String
  /-- Quanto da alíquota cheia paga em 2033 (0, 3/10, 4/10, 6/10 ou 1). -/
  fator2033 : Rat
  /-- Nossa estimativa da carga de hoje, em fração do preço. -/
  hoje : Rat
  /-- Serviço básico do cashback (luz, água, gás, telefone): volta toda a CBS. -/
  basico : Bool
  origem : String
  /-- Gasto médio mensal da família, nas 7 faixas de renda. -/
  valores : List Rat

def gastos : List Gasto := [
  ⟨"2.1.1 Arroz", 0, 7/100, false, "Anexo I",
    [324 / 25, 1309 / 100, 1359 / 100, 288 / 25, 1249 / 100, 599 / 50, 198 / 25]⟩,
  ⟨"2.1.2 Feijão", 0, 7/100, false, "Anexo I",
    [597 / 100, 301 / 50, 613 / 100, 279 / 50, 607 / 100, 523 / 100, 111 / 25]⟩,
  ⟨"2.1.3 Cereais, leguminosas e oleaginosas - orgânicos", 0, 7/100, false, "Anexo I",
    [1 / 20, 0, 1 / 50, 3 / 50, 1 / 20, 9 / 100, 2 / 25]⟩,
  ⟨"2.1.4 Outros", 0, 7/100, false, "Anexo I (milho, aveia)",
    [141 / 100, 223 / 100, 14 / 5, 111 / 25, 329 / 50, 1053 / 100, 903 / 50]⟩,
  ⟨"2.2.1 Macarrão", 0, 7/100, false, "Anexo I",
    [373 / 100, 407 / 100, 239 / 50, 24 / 5, 93 / 20, 621 / 100, 253 / 50]⟩,
  ⟨"2.2.2 Farinha de trigo", 0, 7/100, false, "Anexo I",
    [77 / 100, 21 / 20, 31 / 20, 81 / 50, 167 / 100, 191 / 100, 34 / 25]⟩,
  ⟨"2.2.3 Farinha de mandioca", 0, 7/100, false, "Anexo I",
    [333 / 100, 299 / 100, 21 / 10, 81 / 50, 71 / 50, 81 / 50, 49 / 50]⟩,
  ⟨"2.2.4 Outras", 0, 7/100, false, "Anexo I",
    [493 / 100, 154 / 25, 73 / 10, 39 / 4, 297 / 25, 741 / 50, 2103 / 100]⟩,
  ⟨"2.3.1 Batata inglesa", 0, 0/100, false, "Anexo XV",
    [171 / 100, 229 / 100, 289 / 100, 359 / 100, 361 / 100, 289 / 50, 419 / 100]⟩,
  ⟨"2.3.2 Cenoura", 0, 0/100, false, "Anexo XV",
    [67 / 100, 93 / 100, 119 / 100, 29 / 20, 181 / 100, 233 / 100, 279 / 100]⟩,
  ⟨"2.3.3 Mandioca", 0, 0/100, false, "Anexo XV",
    [67 / 100, 17 / 20, 117 / 100, 117 / 100, 111 / 100, 113 / 100, 59 / 50]⟩,
  ⟨"2.3.4 Outros", 0, 0/100, false, "Anexo XV",
    [29 / 25, 43 / 25, 58 / 25, 53 / 20, 94 / 25, 132 / 25, 541 / 100]⟩,
  ⟨"2.4.1 Açúcar refinado", 0, 18/100, false, "Anexo I",
    [189 / 100, 193 / 100, 231 / 100, 211 / 100, 23 / 10, 23 / 10, 43 / 20]⟩,
  ⟨"2.4.2 Açúcar cristal", 0, 18/100, false, "Anexo I",
    [143 / 50, 151 / 50, 16 / 5, 267 / 100, 41 / 20, 9 / 5, 139 / 100]⟩,
  ⟨"2.4.3 Açúcares e derivados - light e diet", 1, 26/100, false, "fora",
    [3 / 50, 3 / 100, 13 / 100, 9 / 50, 39 / 100, 93 / 100, 89 / 50]⟩,
  ⟨"2.4.4 Outros", 1, 26/100, false, "fora (doces, chocolate)",
    [263 / 50, 419 / 50, 1407 / 100, 2169 / 100, 3191 / 100, 3551 / 100, 533 / 10]⟩,
  ⟨"2.5.1 Tomate", 0, 0/100, false, "Anexo XV",
    [303 / 100, 98 / 25, 241 / 50, 6, 169 / 20, 1071 / 100, 1043 / 100]⟩,
  ⟨"2.5.2 Cebola", 0, 0/100, false, "Anexo XV",
    [29 / 20, 42 / 25, 209 / 100, 257 / 100, 161 / 50, 369 / 100, 383 / 100]⟩,
  ⟨"2.5.3 Alface", 0, 0/100, false, "Anexo XV",
    [77 / 100, 29 / 25, 47 / 25, 113 / 50, 31 / 10, 189 / 50, 25 / 4]⟩,
  ⟨"2.5.4 Outros", 0, 0/100, false, "Anexo XV",
    [71 / 20, 503 / 100, 27 / 4, 863 / 100, 1357 / 100, 447 / 25, 1253 / 50]⟩,
  ⟨"2.6.1 Banana", 0, 0/100, false, "Anexo XV",
    [171 / 50, 247 / 50, 57 / 10, 371 / 50, 258 / 25, 288 / 25, 679 / 50]⟩,
  ⟨"2.6.2 Laranja", 0, 0/100, false, "Anexo XV",
    [111 / 100, 163 / 100, 237 / 100, 307 / 100, 471 / 100, 259 / 50, 619 / 100]⟩,
  ⟨"2.6.3 Maçã", 0, 0/100, false, "Anexo XV",
    [113 / 100, 41 / 25, 239 / 100, 341 / 100, 423 / 100, 471 / 100, 499 / 100]⟩,
  ⟨"2.6.4 Outras frutas", 0, 0/100, false, "Anexo XV",
    [253 / 50, 36 / 5, 45 / 4, 419 / 25, 547 / 20, 3359 / 100, 4503 / 100]⟩,
  ⟨"2.7.1 Carne de boi de primeira", 0, 7/100, false, "Anexo I",
    [461 / 50, 1461 / 100, 1197 / 50, 871 / 25, 927 / 20, 3239 / 50, 4071 / 50]⟩,
  ⟨"2.7.2 Carne de boi de segunda", 0, 7/100, false, "Anexo I",
    [241 / 20, 1521 / 100, 909 / 50, 97 / 5, 409 / 20, 897 / 50, 1613 / 100]⟩,
  ⟨"2.7.3 Carne de suíno", 0, 7/100, false, "Anexo I",
    [237 / 50, 687 / 100, 167 / 20, 47 / 5, 247 / 25, 232 / 25, 1379 / 100]⟩,
  ⟨"2.7.4 Carnes e peixes industrializados", 1, 26/100, false, "fora (embutidos)",
    [1151 / 100, 1463 / 100, 1017 / 50, 2627 / 100, 2849 / 100, 3347 / 100, 1863 / 50]⟩,
  ⟨"2.7.5 Pescados frescos", 0, 7/100, false, "Anexo I",
    [363 / 50, 177 / 25, 154 / 25, 359 / 50, 169 / 20, 801 / 100, 1303 / 100]⟩,
  ⟨"2.7.7 Outros", 4/10, 20/100, false, "Anexo VII",
    [1171 / 100, 356 / 25, 368 / 25, 917 / 50, 1447 / 100, 436 / 25, 753 / 50]⟩,
  ⟨"2.8.1 Frango", 0, 7/100, false, "Anexo I",
    [2189 / 100, 1163 / 50, 2589 / 100, 251 / 10, 658 / 25, 3277 / 100, 3219 / 100]⟩,
  ⟨"2.8.2 Ovo de galinha", 0, 0/100, false, "Anexo XV",
    [531 / 100, 32 / 5, 711 / 100, 821 / 100, 211 / 20, 272 / 25, 317 / 25]⟩,
  ⟨"2.8.3 Aves e ovos - orgânicos", 0, 7/100, false, "Anexo I",
    [1 / 50, 1 / 25, 1 / 25, 13 / 100, 4 / 25, 31 / 50, 133 / 100]⟩,
  ⟨"2.8.4 Outros", 4/10, 20/100, false, "Anexo VII",
    [11 / 20, 17 / 20, 5 / 4, 117 / 50, 369 / 100, 201 / 50, 603 / 100]⟩,
  ⟨"2.9.1 Leite de vaca", 0, 7/100, false, "Anexo I",
    [17 / 2, 607 / 50, 1589 / 100, 369 / 20, 2079 / 100, 45 / 2, 1137 / 50]⟩,
  ⟨"2.9.2 Leite em pó", 0, 7/100, false, "Anexo I",
    [132 / 25, 573 / 100, 513 / 100, 111 / 20, 613 / 100, 163 / 20, 369 / 50]⟩,
  ⟨"2.9.3 Queijos", 0, 18/100, false, "Anexo I",
    [179 / 50, 31 / 5, 1067 / 100, 474 / 25, 3271 / 100, 2091 / 50, 2619 / 50]⟩,
  ⟨"2.9.4 Leites e derivados - light e diet", 4/10, 26/100, false, "Anexo VII",
    [1 / 10, 1 / 5, 23 / 50, 26 / 25, 181 / 100, 311 / 100, 188 / 25]⟩,
  ⟨"2.9.5. Leites e derivados - orgânicos", 0, 7/100, false, "Anexo I",
    [1 / 25, 3 / 100, 3 / 50, 4 / 25, 43 / 100, 7 / 100, 193 / 100]⟩,
  ⟨"2.9.6 Outros", 4/10, 26/100, false, "Anexo VII",
    [301 / 50, 819 / 100, 326 / 25, 937 / 50, 612 / 25, 1673 / 50, 3317 / 100]⟩,
  ⟨"2.10.1 Pão francês", 0, 7/100, false, "Anexo I",
    [663 / 50, 321 / 20, 41 / 2, 1183 / 50, 451 / 20, 1157 / 50, 573 / 25]⟩,
  ⟨"2.10.2 Biscoito", 1, 26/100, false, "fora",
    [209 / 25, 993 / 100, 25 / 2, 711 / 50, 303 / 20, 491 / 25, 419 / 20]⟩,
  ⟨"2.10.3 Panificados - light e diet", 1, 26/100, false, "fora",
    [1 / 25, 9 / 100, 1 / 10, 31 / 100, 27 / 50, 107 / 100, 129 / 100]⟩,
  ⟨"2.10.4 Outros panificados", 4/10, 26/100, false, "Anexo VII",
    [53 / 10, 226 / 25, 1427 / 100, 1001 / 50, 32, 936 / 25, 1109 / 25]⟩,
  ⟨"2.11.1 Óleo de soja", 4/10, 18/100, false, "Anexo VII",
    [393 / 100, 43 / 10, 493 / 100, 116 / 25, 407 / 100, 84 / 25, 169 / 50]⟩,
  ⟨"2.11.2 Azeite de oliva", 1, 26/100, false, "fora",
    [3 / 10, 39 / 50, 69 / 50, 281 / 100, 527 / 100, 186 / 25, 56 / 5]⟩,
  ⟨"2.11.3 Outros", 4/10, 26/100, false, "Anexo VII",
    [51 / 100, 3 / 5, 89 / 100, 147 / 100, 237 / 100, 339 / 100, 487 / 100]⟩,
  ⟨"2.12.1 Café moído", 0, 7/100, false, "Anexo I",
    [787 / 100, 459 / 50, 21 / 2, 45 / 4, 278 / 25, 1293 / 100, 669 / 50]⟩,
  ⟨"2.12.2 Refrigerantes", 1, 35/100, false, "fora (e Seletivo)",
    [132 / 25, 204 / 25, 25 / 2, 887 / 50, 2359 / 100, 483 / 20, 2333 / 100]⟩,
  ⟨"2.12.3 Bebidas não alocoólicas - light e diet", 1, 35/100, false, "fora",
    [7 / 100, 1 / 20, 19 / 100, 49 / 100, 26 / 25, 79 / 50, 381 / 100]⟩,
  ⟨"2.12.4 Cervejas e chopes", 1, 40/100, false, "fora (e Seletivo)",
    [253 / 100, 467 / 100, 967 / 100, 797 / 50, 1217 / 50, 593 / 25, 793 / 20]⟩,
  ⟨"2.12.5 Outras bebidas alcoólicas", 1, 45/100, false, "fora (e Seletivo)",
    [83 / 100, 31 / 25, 251 / 100, 351 / 100, 611 / 50, 1039 / 50, 2073 / 100]⟩,
  ⟨"2.12.7 Outras", 1, 26/100, false, "fora",
    [123 / 25, 657 / 100, 1019 / 100, 378 / 25, 2133 / 100, 2681 / 100, 379 / 10]⟩,
  ⟨"2.13 Enlatados e conservas", 1, 26/100, false, "fora",
    [33 / 20, 241 / 100, 169 / 50, 138 / 25, 201 / 25, 507 / 50, 1437 / 100]⟩,
  ⟨"2.14.1 Massa de tomate", 1, 26/100, false, "fora",
    [47 / 100, 63 / 100, 22 / 25, 19 / 20, 19 / 20, 117 / 100, 41 / 50]⟩,
  ⟨"2.14.2 Maionese", 1, 26/100, false, "fora",
    [17 / 50, 33 / 50, 21 / 20, 17 / 10, 99 / 50, 99 / 50, 59 / 25]⟩,
  ⟨"2.14.3 Sal refinado", 0, 7/100, false, "Anexo I",
    [43 / 100, 11 / 25, 53 / 100, 57 / 100, 47 / 100, 51 / 100, 16 / 25]⟩,
  ⟨"2.14.4 Outros", 1, 26/100, false, "fora",
    [427 / 100, 149 / 25, 202 / 25, 999 / 100, 669 / 50, 319 / 20, 189 / 10]⟩,
  ⟨"2.15 Alimentos preparados", 1, 26/100, false, "fora",
    [221 / 50, 401 / 50, 1379 / 100, 1143 / 50, 694 / 25, 4407 / 100, 3129 / 50]⟩,
  ⟨"2.16 Outros", 1, 26/100, false, "fora",
    [556 / 25, 1371 / 50, 1046 / 25, 4823 / 100, 3159 / 50, 6801 / 100, 11031 / 100]⟩,
  ⟨"3.1 Almoço e jantar", 6/10, 8/100, false, "art. 275",
    [789 / 20, 3369 / 50, 2387 / 20, 5217 / 25, 1543 / 5, 2443 / 5, 20984 / 25]⟩,
  ⟨"3.2 Café, leite, café/leite e chocolate", 6/10, 8/100, false, "art. 275",
    [4 / 5, 149 / 100, 221 / 100, 39 / 10, 521 / 100, 117 / 20, 1057 / 100]⟩,
  ⟨"3.3 Sanduíches e salgados", 6/10, 8/100, false, "art. 275",
    [153 / 25, 256 / 25, 179 / 10, 2889 / 100, 983 / 25, 207 / 5, 1418 / 25]⟩,
  ⟨"3.4 Refrigerantes e outras bebidas não alcoólicas", 1, 26/100, false, "fora (comprado pronto)",
    [7 / 2, 101 / 20, 149 / 20, 1159 / 100, 1219 / 100, 47 / 4, 1477 / 100]⟩,
  ⟨"3.5 Lanches", 6/10, 8/100, false, "art. 275",
    [323 / 50, 553 / 50, 787 / 50, 2089 / 100, 621 / 25, 872 / 25, 6509 / 100]⟩,
  ⟨"3.6 Cervejas, chopes e outras bebidas alcoólicas", 1, 26/100, false, "fora (alcoólica)",
    [487 / 100, 703 / 100, 513 / 50, 15, 969 / 50, 291 / 20, 227 / 10]⟩,
  ⟨"3.8 Alimentação fora do domicílio - light e diet", 6/10, 8/100, false, "art. 275",
    [1 / 50, 2 / 25, 9 / 100, 1 / 10, 21 / 50, 4 / 25, 51 / 50]⟩,
  ⟨"3.9 Outras", 6/10, 8/100, false, "art. 275",
    [687 / 100, 649 / 50, 1769 / 100, 2347 / 100, 517 / 25, 547 / 20, 187 / 5]⟩,
  ⟨"2.1.2.1.1 Aluguel monetário", 0, 0/100, false, "dono pessoa física (art. 251)",
    [639 / 10, 4001 / 50, 429 / 5, 11857 / 100, 14377 / 100, 21399 / 100, 8283 / 50]⟩,
  ⟨"2.1.2.1.2 Aluguel não-monetário", 0, 0/100, false, "não é compra",
    [24409 / 100, 37673 / 100, 27053 / 50, 3185 / 4, 112687 / 100, 80869 / 50, 70124 / 25]⟩,
  ⟨"2.1.2.2 Condomínio", 3/10, 5/100, false, "compras do condomínio",
    [3, 429 / 50, 1857 / 100, 6427 / 100, 14577 / 100, 5883 / 20, 66871 / 100]⟩,
  ⟨"2.1.2.3.1 Energia elétrica", 1, 24/100, true, "regra geral; cashback de serviço básico",
    [3281 / 50, 4407 / 50, 2941 / 25, 611 / 4, 9193 / 50, 10447 / 50, 13007 / 50]⟩,
  ⟨"2.1.2.3.2 Telefone fixo", 1, 25/100, true, "regra geral; básico",
    [151 / 50, 151 / 25, 219 / 25, 52 / 5, 64 / 5, 347 / 25, 1679 / 100]⟩,
  ⟨"2.1.2.3.3 Telefone celular", 1, 25/100, true, "regra geral; básico",
    [327 / 20, 2817 / 100, 4501 / 100, 1869 / 25, 97, 12423 / 100, 21603 / 100]⟩,
  ⟨"2.1.2.3.4 Pacote de telefone, TV e internet", 1, 25/100, true, "regra geral; básico",
    [196 / 25, 1811 / 100, 4047 / 100, 2089 / 25, 647 / 5, 4579 / 25, 25233 / 100]⟩,
  ⟨"2.1.2.3.5 Gás doméstico", 1, 15/100, true, "regra geral; básico",
    [3283 / 100, 743 / 20, 3921 / 100, 157 / 4, 1074 / 25, 877 / 20, 5819 / 100]⟩,
  ⟨"2.1.2.3.6 Água e esgoto", 1, 9/100, true, "regra geral; básico",
    [703 / 25, 978 / 25, 5081 / 100, 641 / 10, 6801 / 100, 3521 / 50, 7527 / 100]⟩,
  ⟨"2.1.2.3.7 Outros", 0, 0/100, false, "taxas públicas",
    [334 / 25, 584 / 25, 947 / 25, 5207 / 100, 6827 / 100, 4313 / 50, 2133 / 25]⟩,
  ⟨"2.1.2.4 Manutenção do lar", 1, 26/100, false, "regra geral",
    [1483 / 50, 1204 / 25, 1784 / 25, 12881 / 100, 14223 / 50, 10981 / 20, 28929 / 25]⟩,
  ⟨"2.1.2.5 Artigos de limpeza", 4/10, 28/100, false, "Anexo VIII",
    [557 / 50, 421 / 25, 2211 / 100, 1433 / 50, 3949 / 100, 2481 / 50, 5979 / 100]⟩,
  ⟨"2.1.2.6 Mobiliários e artigos do lar", 1, 28/100, false, "regra geral",
    [779 / 25, 1049 / 25, 6171 / 100, 2208 / 25, 11231 / 100, 8341 / 50, 7293 / 25]⟩,
  ⟨"2.1.2.7 Eletrodomésticos", 1, 30/100, false, "regra geral",
    [172 / 5, 4541 / 100, 297 / 5, 8529 / 100, 1001 / 10, 12731 / 100, 17413 / 100]⟩,
  ⟨"2.1.2.8 Consertos de artigos do lar", 1, 8/100, false, "regra geral",
    [143 / 100, 219 / 100, 84 / 25, 507 / 100, 371 / 50, 1209 / 100, 2581 / 100]⟩,
  ⟨"2.1.3.1 Roupa de homem", 1, 28/100, false, "regra geral",
    [759 / 50, 437 / 20, 911 / 25, 281 / 5, 3667 / 50, 2348 / 25, 1557 / 10]⟩,
  ⟨"2.1.3.2 Roupa de mulher", 1, 28/100, false, "regra geral",
    [1793 / 100, 1313 / 50, 4367 / 100, 7187 / 100, 1867 / 20, 6217 / 50, 22661 / 100]⟩,
  ⟨"2.1.3.3 Roupa de criança", 1, 28/100, false, "regra geral",
    [513 / 50, 1417 / 100, 2159 / 100, 152 / 5, 3417 / 100, 4429 / 100, 737 / 10]⟩,
  ⟨"2.1.3.4 Calçados e apetrechos", 1, 28/100, false, "regra geral",
    [1811 / 100, 2539 / 100, 2117 / 50, 316 / 5, 7857 / 100, 2493 / 25, 1389 / 10]⟩,
  ⟨"2.1.3.5 Jóias e bijuterias", 1, 30/100, false, "regra geral",
    [36 / 25, 259 / 100, 47 / 10, 901 / 100, 661 / 50, 2419 / 100, 5397 / 100]⟩,
  ⟨"2.1.3.6 Tecidos e armarinhos", 1, 28/100, false, "regra geral",
    [27 / 50, 67 / 50, 171 / 100, 47 / 20, 92 / 25, 509 / 100, 177 / 25]⟩,
  ⟨"2.1.4.1 Transporte urbano", 3/10, 5/100, false, "art. 157 (isento, sem crédito)",
    [317 / 10, 1193 / 25, 6671 / 100, 1683 / 20, 8803 / 100, 9867 / 100, 10351 / 100]⟩,
  ⟨"2.1.4.2 Gasolina - veículo próprio", 1, 35/100, false, "combustível, monofásico",
    [1797 / 50, 311 / 5, 12713 / 100, 11513 / 50, 31169 / 100, 8483 / 20, 15251 / 25]⟩,
  ⟨"2.1.4.3 Álcool - veículo próprio", 1, 20/100, false, "combustível, monofásico",
    [41 / 20, 53 / 10, 819 / 50, 3347 / 100, 2741 / 50, 2777 / 50, 1492 / 25]⟩,
  ⟨"2.1.4.4 Manutenção e acessórios", 1, 26/100, false, "regra geral",
    [207 / 10, 3847 / 100, 7503 / 100, 2603 / 20, 8333 / 50, 22607 / 100, 7347 / 25]⟩,
  ⟨"2.1.4.5 Aquisição de veículos", 1, 30/100, false, "regra geral (e Seletivo)",
    [3589 / 100, 7837 / 100, 4263 / 25, 41647 / 100, 14268 / 25, 52019 / 50, 50826 / 25]⟩,
  ⟨"2.1.4.6 Viagens esporádicas", 6/10, 12/100, false, "arts. 286 e 287",
    [246 / 25, 2027 / 100, 962 / 25, 9583 / 100, 3914 / 25, 7961 / 25, 16439 / 25]⟩,
  ⟨"2.1.4.7 Outras", 1, 20/100, false, "regra geral",
    [611 / 100, 1359 / 100, 657 / 20, 8449 / 100, 145, 23333 / 100, 18919 / 50]⟩,
  ⟨"2.1.5.1 Perfume", 1, 40/100, false, "regra geral",
    [532 / 25, 147 / 5, 3953 / 100, 2537 / 50, 229 / 4, 3343 / 50, 7013 / 100]⟩,
  ⟨"2.1.5.2 Produtos para cabelo", 1, 30/100, false, "regra geral",
    [959 / 100, 691 / 50, 1849 / 100, 1261 / 50, 2709 / 100, 2807 / 100, 834 / 25]⟩,
  ⟨"2.1.5.3 Sabonete", 4/10, 28/100, false, "Anexo VIII",
    [291 / 50, 733 / 100, 903 / 100, 273 / 25, 1207 / 100, 611 / 50, 1207 / 100]⟩,
  ⟨"2.1.5.4 Instrumentos e produtos de uso pessoal", 1, 28/100, false, "regra geral",
    [3871 / 100, 1019 / 20, 1868 / 25, 527 / 5, 11583 / 100, 13581 / 100, 17273 / 100]⟩,
  ⟨"2.1.6.1 Remédios", 4/10, 20/100, false, "art. 128, V",
    [312 / 5, 10287 / 100, 269 / 2, 18323 / 100, 22111 / 100, 14117 / 50, 3989 / 10]⟩,
  ⟨"2.1.6.2 Plano/Seguro saúde", 4/10, 8/100, false, "art. 128 (planos)",
    [301 / 50, 444 / 25, 4783 / 100, 14421 / 100, 14203 / 50, 11824 / 25, 83113 / 100]⟩,
  ⟨"2.1.6.3 Consulta e tratamento dentário", 4/10, 7/100, false, "Anexo III",
    [229 / 100, 641 / 100, 264 / 25, 1131 / 50, 927 / 20, 2463 / 50, 3533 / 50]⟩,
  ⟨"2.1.6.4 Consulta médica", 4/10, 7/100, false, "Anexo III",
    [146 / 25, 278 / 25, 1447 / 100, 1017 / 50, 1573 / 50, 841 / 20, 298 / 5]⟩,
  ⟨"2.1.6.5 Tratamento médico e ambulatorial", 4/10, 7/100, false, "Anexo III",
    [51 / 50, 171 / 100, 61 / 25, 51 / 10, 1039 / 100, 1171 / 50, 145 / 4]⟩,
  ⟨"2.1.6.6 Serviços de cirurgia", 4/10, 7/100, false, "Anexo III",
    [53 / 50, 631 / 100, 164 / 25, 723 / 50, 2581 / 100, 1021 / 25, 1503 / 20]⟩,
  ⟨"2.1.6.7 Hospitalização", 4/10, 7/100, false, "Anexo III",
    [6 / 25, 21 / 50, 4 / 5, 33 / 10, 67 / 20, 209 / 100, 21 / 5]⟩,
  ⟨"2.1.6.8 Exames diversos", 4/10, 7/100, false, "Anexo III",
    [451 / 100, 793 / 100, 961 / 100, 621 / 50, 1351 / 100, 997 / 100, 1001 / 50]⟩,
  ⟨"2.1.6.9 Material de tratamento", 4/10, 20/100, false, "Anexos IV e XII",
    [23 / 5, 833 / 100, 593 / 50, 889 / 50, 2549 / 100, 3829 / 100, 5583 / 100]⟩,
  ⟨"2.1.6.10 Outras", 4/10, 7/100, false, "Anexo III",
    [17 / 25, 213 / 100, 221 / 100, 69 / 20, 857 / 100, 171 / 25, 1167 / 100]⟩,
  ⟨"2.1.7.1 Cursos regulares", 4/10, 7/100, false, "Anexo II",
    [621 / 100, 356 / 25, 1317 / 50, 6289 / 100, 6683 / 50, 969 / 4, 67777 / 100]⟩,
  ⟨"2.1.7.2 Cursos superiores", 4/10, 7/100, false, "Anexo II",
    [11 / 2, 261 / 20, 827 / 25, 937 / 10, 13353 / 100, 3699 / 25, 28463 / 100]⟩,
  ⟨"2.1.7.3 Outros cursos e atividades", 1, 8/100, false, "regra geral (idiomas, academia)",
    [113 / 25, 929 / 100, 1299 / 50, 2773 / 50, 8977 / 100, 4979 / 25, 7598 / 25]⟩,
  ⟨"2.1.7.4 Livros didáticos e revistas técnicas", 0, 0/100, false, "livro imune",
    [148 / 25, 779 / 100, 127 / 10, 173 / 10, 491 / 25, 162 / 5, 1881 / 50]⟩,
  ⟨"2.1.7.5 Artigos escolares", 1, 28/100, false, "regra geral",
    [41 / 10, 109 / 20, 381 / 50, 241 / 20, 577 / 50, 443 / 25, 2667 / 100]⟩,
  ⟨"2.1.7.6 Outras", 1, 20/100, false, "regra geral",
    [277 / 100, 32 / 5, 1003 / 100, 98 / 5, 1263 / 50, 4319 / 100, 8781 / 100]⟩,
  ⟨"2.1.8.1 Brinquedos e jogos", 1, 30/100, false, "regra geral",
    [227 / 100, 69 / 20, 617 / 100, 631 / 50, 743 / 50, 2307 / 100, 2139 / 50]⟩,
  ⟨"2.1.8.2 Celular e acessórios", 1, 28/100, false, "regra geral",
    [1623 / 100, 2479 / 100, 937 / 25, 2827 / 50, 7973 / 100, 2504 / 25, 12549 / 100]⟩,
  ⟨"2.1.8.3 Periódicos, livros e revistas não-didáticas", 0, 0/100, false, "livro e periódico imunes",
    [81 / 100, 157 / 100, 387 / 100, 433 / 50, 299 / 20, 1273 / 50, 5071 / 100]⟩,
  ⟨"2.1.8.4 Recreações e esportes", 1, 10/100, false, "regra geral",
    [197 / 50, 643 / 100, 1441 / 100, 3411 / 100, 199 / 4, 2199 / 25, 623 / 4]⟩,
  ⟨"2.1.8.5 Outras", 1, 20/100, false, "regra geral",
    [127 / 50, 113 / 25, 254 / 25, 678 / 25, 238 / 5, 2196 / 25, 6687 / 25]⟩,
  ⟨"2.1.9 Fumo", 1, 70/100, false, "regra geral (e Seletivo)",
    [1037 / 100, 352 / 25, 1947 / 100, 223 / 10, 572 / 25, 761 / 25, 627 / 25]⟩,
  ⟨"2.1.10.1 Cabeleireiro", 1, 8/100, false, "regra geral",
    [541 / 50, 1693 / 100, 704 / 25, 4311 / 100, 2833 / 50, 72, 10271 / 100]⟩,
  ⟨"2.1.10.2 Manicuro e pedicuro", 1, 8/100, false, "regra geral",
    [173 / 100, 71 / 20, 731 / 100, 297 / 20, 114 / 5, 3153 / 100, 929 / 20]⟩,
  ⟨"2.1.10.3 Consertos de artigos pessoais", 1, 8/100, false, "regra geral",
    [17 / 25, 34 / 25, 97 / 50, 307 / 100, 259 / 100, 94 / 25, 503 / 100]⟩,
  ⟨"2.1.10.4 Outras", 1, 8/100, false, "regra geral",
    [119 / 100, 109 / 50, 509 / 100, 282 / 25, 2153 / 100, 889 / 25, 7701 / 100]⟩,
  ⟨"2.1.11.1 Jogos e apostas", 0, 0/100, false, "apostas: regime próprio, fora da conta",
    [213 / 50, 147 / 25, 49 / 5, 759 / 50, 84 / 5, 734 / 25, 2791 / 100]⟩,
  ⟨"2.1.11.2 Comunicação", 1, 15/100, false, "regra geral",
    [37 / 50, 113 / 100, 199 / 100, 179 / 50, 273 / 50, 211 / 25, 264 / 25]⟩,
  ⟨"2.1.11.3 Cerimônias e festas", 1, 10/100, false, "regra geral",
    [63 / 25, 419 / 100, 917 / 100, 568 / 25, 1208 / 25, 1522 / 25, 14431 / 100]⟩,
  ⟨"2.1.11.4 Serviços profissionais", 3/10, 9/100, false, "art. 127 (profissões)",
    [152 / 25, 667 / 50, 103 / 5, 2517 / 50, 3119 / 50, 439 / 4, 19261 / 50]⟩,
  ⟨"2.1.11.5 Imóveis de uso ocasional", 0, 0/100, false, "fora da conta",
    [289 / 100, 289 / 50, 1193 / 100, 1569 / 50, 1103 / 25, 3092 / 25, 15669 / 50]⟩,
  ⟨"2.1.11.6 Outras", 1, 20/100, false, "regra geral",
    [671 / 100, 51 / 4, 512 / 25, 898 / 25, 5151 / 100, 2027 / 25, 2618 / 25]⟩
]

/-- Rendimento médio mensal da família (tabela 6974). -/
def renda : List Rat := [125407 / 100, 238937 / 100, 405719 / 100, 723299 / 100, 1145881 / 100, 1806003 / 100, 1050078 / 25]

/-- Impostos pagos direto pela família (POF 2.2.1: IR, IPTU, IPVA e outros). -/
def diretos : List Rat := [997 / 50, 793 / 20, 4111 / 50, 2379 / 10, 27907 / 50, 27189 / 25, 143493 / 50]

/-- Contribuições trabalhistas (POF 2.2.2: INSS e outras). -/
def contribuicoes : List Rat := [87 / 5, 241 / 5, 588 / 5, 6256 / 25, 43393 / 100, 6073 / 10, 5696 / 5]

/-- Número de famílias em cada faixa (tabela 6977). -/
def familias : List Rat := [16737438, 13079821, 21099497, 9509008, 4256727, 2629450, 1705764]

def faixas : List String :=
  ["até R$ 1.908", "R$ 1.908 a 2.862", "R$ 2.862 a 5.724", "R$ 5.724 a 9.540",
   "R$ 9.540 a 14.310", "R$ 14.310 a 23.850", "mais de R$ 23.850"]

/-- A alíquota cheia de IBS + CBS suposta (a lei não fixa). -/
def t : Rat := 28 / 100

/-- A parte da CBS na alíquota cheia (nossa suposição: um terço). -/
def parteCbs : Rat := 1 / 3

/-- O imposto dentro de um gasto `p` que já inclui o imposto "por fora" com alíquota `a`. -/
def dentro (a p : Rat) : Rat := p * a / (1 + a)

def valor (g : Gasto) (i : Nat) : Rat := g.valores.getD i 0

def soma (f : Gasto → Rat) : Rat := gastos.foldl (fun s g => s + f g) 0

def consumo (i : Nat) : Rat := soma (valor · i)

/-- IBS + CBS em 2033, na faixa `i`. -/
def reforma (i : Nat) : Rat := soma fun g => dentro (t * g.fator2033) (valor g i)

/-- O que volta pelo cashback (LC 214, art. 118), com alíquota cheia `a`, se a família tiver
direito (CadÚnico, renda de até meio salário mínimo por pessoa) e pedir nota no CPF. -/
def cashbackCom (a : Rat) (i : Nat) : Rat := soma fun g =>
  let imp := dentro (a * g.fator2033) (valor g i)
  Reforma.devolvido (if g.basico then .servicoBasico else .outra) (parteCbs * imp) ((1 - parteCbs) * imp)

/-- Nossa estimativa de hoje. -/
def atual (i : Nat) : Rat := soma fun g => g.hoje * valor g i

def rendaDe (i : Nat) : Rat := renda.getD i 0

/-- Em % da renda, com uma casa decimal. -/
def pct (x : Rat) (i : Nat) : Rat := ((1000 * x / rendaDe i).floor : Rat) / 10

/-- Imposto de todas as famílias do país, dada uma conta por faixa. -/
def total (f : Nat → Rat) : Rat := (List.range 7).foldl (fun s i => s + familias.getD i 0 * f i) 0

/-- IBS + CBS em 2033 com alíquota cheia `a`. -/
def reformaCom (a : Rat) (i : Nat) : Rat := soma fun g => dentro (a * g.fator2033) (valor g i)

/-- A alíquota cheia que arrecada o mesmo que a nossa estimativa de hoje (a regra do ADCT,
art. 130: a reforma não pode mudar o total arrecadado), achada por bisseção entre 0 e 100%. -/
def calibrada : Rat :=
  let alvo := total atual
  (List.range 30).foldl (fun (lh : Rat × Rat) _ =>
    let m := (lh.1 + lh.2) / 2
    if total (reformaCom m) < alvo then (m, lh.2) else (lh.1, m)) (0, 1) |>.1

/-- Imposto sobre consumo em % do gasto de consumo (uma casa decimal). -/
def pctGasto (x : Rat) (i : Nat) : Rat := ((1000 * x / consumo i).floor : Rat) / 10

def faixasN : List Nat := List.range 7

/-! ## Os resultados, provados -/

/-- **A família mais pobre gasta mais do que ganha**: 110,7% da renda vai para consumo (parte é o
"aluguel" de quem mora em casa própria, que o IBGE conta dos dois lados). A mais rica gasta 43,7%.
É daí que vem quase toda a diferença: imposto sobre consumo pesa mais em quem consome tudo o que
ganha. -/
theorem consumo_em_pct_da_renda :
    faixasN.map (fun i => pct (consumo i) i) = [1107/10, 883/10, 794/10, 725/10, 641/10, 599/10, 437/10] := by
  native_decide

/-- **Hoje (nossa estimativa):** o imposto sobre consumo leva 16,9% da renda da família mais pobre
e 6,7% da mais rica. Em % do que cada uma gasta, é quase igual para todas (15,3% a 16,3%). -/
theorem hoje_em_pct :
    faixasN.map (fun i => pct (atual i) i) = [169/10, 136/10, 127/10, 118/10, 102/10, 94/10, 67/10] ∧
    faixasN.map (fun i => pctGasto (atual i) i) = [153/10, 154/10, 160/10, 163/10, 159/10, 157/10, 154/10] := by
  native_decide

/-- Para arrecadar o mesmo que a nossa estimativa de hoje, a alíquota cheia teria de ser 35,1%.
É mais que os 28% oficiais porque a nossa conta de hoje supõe que tudo é comprado com nota e no
regime normal; o número que importa abaixo é a **divisão** entre as faixas, não o nível. -/
theorem aliquota_calibrada : (1000 * calibrada).floor = 351 := by native_decide

/-- **A reforma, arrecadando o mesmo:** a família mais pobre passa de 16,9% para 15,8% da renda; a
mais rica, de 6,7% para 7,2%. Em % do gasto, a carga passa a subir com a renda: 14,3% na faixa
mais pobre e 16,5% na mais rica. A cesta básica zerada é o que mais pesa nessa troca. -/
theorem reforma_mesmo_total :
    faixasN.map (fun i => pct (reformaCom calibrada i) i) = [158/10, 129/10, 124/10, 118/10, 105/10, 98/10, 72/10] ∧
    faixasN.map (fun i => pctGasto (reformaCom calibrada i) i) = [143/10, 147/10, 156/10, 163/10, 163/10, 164/10, 165/10] := by
  native_decide

/-- **O cashback é o que mais mexe:** se a família da faixa mais pobre tiver direito e pedir nota,
o imposto cai de 15,8% para 11,8% da renda. -/
theorem cashback_faixa_mais_pobre :
    pct (reformaCom calibrada 0 - cashbackCom calibrada 0) 0 = 118/10 := by
  native_decide

/-- **Impostos diretos medidos pelo IBGE em 2018** (IR, IPTU, IPVA, INSS e outros): 2,9% da renda
da família mais pobre, 9,5% da mais rica. Somando com o consumo (nossa estimativa de hoje), a mais
pobre entrega 19,8% e a mais rica 16,2%. -/
theorem diretos_em_pct :
    faixasN.map (fun i => pct (diretos.getD i 0 + contribuicoes.getD i 0) i) = [29/10, 36/10, 49/10, 67/10, 86/10, 93/10, 95/10] := by
  native_decide

end Familias
