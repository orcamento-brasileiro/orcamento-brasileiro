# Regra fiscal federal (arcabouço, LC 200/2023): fontes

Levantamento para uma página sobre a regra fiscal do governo federal: limite de despesa, meta de
resultado primário, bloqueios e contingenciamentos. Tudo o que está marcado como conferido foi baixado
e lido em 30/11/2026. Os números da página `/regra-fiscal` estão em
`pipeline/referencia/regra-fiscal.json`, atualizado à mão a cada relatório bimestral (`uv run regra-fiscal`
confere as somas e copia para o site); o resto é o mapa das fontes e os números de conferência. Valores em R$ milhões, salvo quando dito.

Abreviações: RARDP = Relatório de Avaliação de Receitas e Despesas Primárias (bimestral, SOF e STN);
RTN = Resultado do Tesouro Nacional; "p. N" = página do PDF.

## O que foi usado

### Tesouro Nacional: RTN, série histórica (planilha)

- Endereço: API do CKAN, a mesma que o pipeline já usa (`CKAN_RTN` em
  `pipeline/src/orcamento_pipeline/contas_federal.py`):
  `https://www.tesourotransparente.gov.br/ckan/api/3/action/package_show?id=ab56485b-9c40-4efb-8563-9ce3e1973c4b`.
  O recurso "Série Histórica - Mensal" (XLSX, 4,3 MB) muda de nome todo mês (em 30/11/2026:
  `seriehistoricaout26.xlsx`, publicado em 27/11/2026, dados até outubro de 2026).
- Formato: XLSX, 27 abas. Mensal desde jan/1997, anual desde 1997. Dá para automatizar (já é).
- Abas que interessam à regra fiscal:

  | Aba | O que tem | Desde |
  |-----|-----------|-------|
  | 1.1 | resultado primário do governo central, mês a mês, R$ milhões correntes | jan/1997 |
  | 2.1 | o mesmo por ano; itens 5 (acima da linha, Tesouro), 6 e 7 (ajustes) e 8 (abaixo da linha, Banco Central) | 1997 |
  | 2.1-A | o mesmo em proporção do PIB, com o PIB nominal no rodapé | 1997 |
  | 1.6 | **Receita Líquida Ajustada da LC 200** (a receita que define o crescimento do limite), mês a mês, com a variação real em 12 meses nas duas últimas linhas | jul/2021 |

- **Não há aba com a apuração do limite de despesas nem com o resultado "para fins de meta".** O limite
  está em outro conjunto do CKAN (abaixo) e o resultado para a meta está no Relatório de Cumprimento
  de Metas (abaixo).
- Pegadinhas: a aba 2.1-A guarda fração (0,0036), não percentual. O item 8 ("abaixo da linha") do mês
  mais recente vem vazio, porque o Banco Central publica depois: a soma do ano nesse item vai só até
  o mês anterior. O item 4.3.07 (créditos extraordinários) e o 4.3.14 (sentenças e precatórios) servem
  para o que fica fora do limite, mas a 4.3.14 só tem precatórios de custeio e capital: os de
  previdência e pessoal estão dentro de 4.1 e 4.2.
- O boletim do mês (PDF), o sumário executivo e a apresentação estão em
  `https://www.tesourotransparente.gov.br/publicacoes/boletim-resultado-do-tesouro-nacional-rtn/<ano>/<mês>`.
  Os links `thot-arquivos.tesouro.gov.br/publicacao/<n>` e `publicacao-anexo/<n>` de PDF devolvem uma
  página HTML com o PDF num iframe (`cdn.tesouro.gov.br/...`): é preciso ler o endereço do iframe e
  baixar de lá. Os anexos XLSX vêm direto.

### Tesouro Nacional: despesas sujeitas ao limite da LC 200 (planilha e notas técnicas)

- Endereço: `https://www.tesourotransparente.gov.br/ckan/api/3/action/package_show?id=despesas-e-transferencias-totais`
  (conjunto "Despesas e Transferências Totais da União").
- Recursos: uma planilha por ano (`limite-gastos-lc200dez24.xlsx`, `...dez25.xlsx`, `...out26.xlsx`, cerca
  de 30 MB cada; de 2008 a 2023 são as planilhas do teto de gastos) e as **Notas Técnicas Conjuntas
  SOF/STN** em PDF que calculam o limite de cada ano (out/2023, mar/2024, ago/2024, ago/2025, nov/2025,
  dez/2025, mar/2026, ago/2026, out/2026).
- Abas da planilha: a base inteira do ano (133 mil linhas em 2026) e três resumos: "Resumo LC 200
  Sujeitas" (por Poder), "Resumo LC 200 Exceções" (o que fica fora, item a item) e "Resumo Pagamento
  Total". Dá para automatizar.
- Pegadinhas: os resumos são tabelas dinâmicas, com rótulos e números em colunas desalinhadas, e os
  valores estão em **reais**, embora o cabeçalho diga "R$ milhões". Abrir 30 MB com openpyxl leva perto
  de um minuto por arquivo. O limite em si não está na planilha: a coluna "dotação atualizada" das
  sujeitas coincide com o limite só no fim do ano (2024: 2.105.243,3).
- As notas técnicas são o único lugar onde o cálculo do limite aparece por extenso (IPCA usado,
  crescimento real, base). As tabelas dentro delas são imagens: os números saem do texto corrido.

### Tesouro Nacional: Relatório de Avaliação do Cumprimento das Metas Fiscais (quadrimestral)

- Endereço: `https://www.tesourotransparente.gov.br/publicacoes/relatorio-de-avaliacao-do-cumprimento-das-metas-fiscais/<ano>/<código>`,
  código 27, 28 e 29 para o 1º, 2º e 3º quadrimestre. Há edições de 2001 a 2026. O 3º quadrimestre
  (fechamento do ano) sai no fim de fevereiro ou começo de março.
- Formato: PDF e um anexo **XLSX** ("Tabelas TT", conferido nas edições de 2024 a 2026). Dá para
  automatizar pela planilha, lendo antes a página para achar o número do anexo.
- Abas que interessam (3º quadrimestre): `Tab3` "Meta LDO x Resultado Realizado" (meta, limite inferior,
  deduções item a item, resultado apurado pelo Banco Central, folga) e `Tab9` "Despesas sujeitas à
  LC 200" (base, limite, dotação e pago, por Poder e órgão). **É a fonte oficial do "cumpriu ou não
  cumpriu".**
- Pegadinhas: a numeração das abas muda entre edições (no 2º quadrimestre de 2026 a tabela da meta é a
  `Tab2` e a do limite é a `Tab8`). O arquivo se chama pelo mês de publicação, não pelo período
  (`2026-02 Tabelas TT.xlsx` é o fechamento de 2025). A planilha não traz a linha "resultado para fins
  de meta": ela dá o realizado e as deduções, e a soma é nossa.

### SOF e Tesouro: Relatório de Avaliação de Receitas e Despesas Primárias (bimestral)

- Endereço: `https://www.tesourotransparente.gov.br/publicacoes/relatorio-de-avaliacao-de-receitas-e-despesas-primarias-rardp/<ano>/<código>`,
  código 13 a 17 para o 1º ao 5º bimestre e 19 para o relatório extemporâneo. Há edições de 2004 a 2026.
- Formato: **só PDF** (54 a 73 páginas), sem planilha anexa. O texto sai limpo com PyMuPDF
  (`uv run --with pymupdf`); não há `pdftotext` nesta máquina. Para automatizar é preciso ler PDF.
- Edições de 2024 a 2026 (15 arquivos, todos baixados): 2024 tem cinco bimestres e um extemporâneo
  (29/11/2024); **2025 não tem 1º bimestre** (a LOA só foi sancionada em 10/04/2025; 2025-5, p. 12);
  2026 tem cinco até agora (o 5º saiu em 25/11/2026).
- Onde estão os números dentro de cada PDF:
  - "Mensagem aos Ministros" (p. 3 a 6): o bloqueio, o contingenciamento e as deduções da meta, em prosa;
  - Tabela 1 "Resultado desta Avaliação" (p. 10 a 12): receita, despesa, resultado projetado, deduções,
    centro e limite inferior da meta;
  - seção "Histórico" (p. 12 a 14): o que cada relatório anterior do ano decidiu;
  - tabela "Demonstração da compatibilidade desta avaliação com o limite de despesas" (2024-ext p. 22;
    2025-5 p. 40; 2026-5 p. 46): total orçado, **o que fica fora do limite item a item**, o que fica
    dentro, o limite e a folga.
- Pegadinhas: o endereço só com o ano (`.../2025`) devolve uma página vazia, é preciso o código do
  período. Os nomes dos arquivos não seguem padrão. Os números do relatório são **projeções para o ano**
  na data da avaliação, não o realizado. O bloqueio é informado ora como acréscimo, ora como total
  acumulado: a tabela abaixo usa sempre o total em vigor depois de cada relatório. Em 2024 a tabela do
  limite ainda dizia "teto".

### Banco Central: SGS

API sem chave, mesmo formato de `docs/divida-federal.md`:
`https://api.bcb.gov.br/dados/serie/bcdata.sgs.<série>/dados?formato=json&dataInicial=01/01/2014&dataFinal=31/12/2099`.
Códigos achados em `https://dadosabertos.bcb.gov.br/api/3/action/package_search?q=NFSP primário governo central`.

| Série | O que é |
|-------|---------|
| 4639 | resultado primário do Governo Federal e Banco Central (o "governo central" da meta), fluxo do mês, **R$ milhões**; sinal de necessidade de financiamento: positivo é déficit |
| 5783 | o mesmo, acumulado em 12 meses, % do PIB (já usada em `contas_federal.py`) |
| 13762 | dívida bruta do governo geral, % do PIB |
| 4382 | PIB acumulado em 12 meses, R$ milhões |

A soma de 12 meses da 4639 bate ao centavo com o item 8 da aba 2.1 do RTN (2024: 45.364,3; 2025:
58.687,1). É o número que vale para a meta (LC 200, art. 2º, § 4º, e art. 5º, § 3º). Dá para automatizar.

### Leis (Planalto)

HTML em `https://www.planalto.gov.br/ccivil_03/...`, codificação cp1252. Trechos revogados vêm dentro
de `<strike>`: é preciso separá-los. Os anexos das LDOs são PDFs à parte (`Anexo/LEI15321-ANEXOS.pdf`,
de 8 a 34 MB).

| Norma | Endereço (depois de `ccivil_03/`) | O que tirar dela |
|-------|-----------------------------------|------------------|
| LC 101/2000 (LRF) | `leis/lcp/lcp101.htm` | art. 4º, § 1º (Anexo de Metas Fiscais), art. 4º, § 5º, IV (faixa de tolerância), art. 9º (contingenciamento), art. 65 (calamidade) |
| LC 200/2023 | `leis/lcp/Lcp200.htm` | art. 3º (limites e o que fica fora), art. 4º (IPCA), art. 5º (crescimento real), art. 14 (crédito de 2024) |
| EC 143/2026 | `constituicao/emendas/emc/emc143.htm` | art. 2º, § 2º (crescimento real de no máximo 1,80%), com o art. 166, § 21 e § 23, da Constituição (quando vale, e desde 2027) |
| LDO 2024, Lei 14.791/2023 | `_ato2023-2026/2023/lei/L14791.htm` | art. 2º: meta e faixa |
| LDO 2025, Lei 15.080/2024 | `_ato2023-2026/2024/lei/L15080.htm` | art. 2º |
| LDO 2026, Lei 15.321/2025 | `_ato2023-2026/2025/lei/L15321.htm` | art. 2º; Anexo IV.1 (p. 28 a 31 do PDF de anexos): metas até 2029 e trajetória da dívida |
| EC 95, 102, 109, 113, 114, 123, 126, 136 | `constituicao/emendas/emc/emc<n>.htm` | histórico do teto e dos precatórios |
| Decreto 12.477/2025 | `_ato2023-2026/2025/decreto/D12477.htm` | exemplo de decreto de programação: anexo com o corte por órgão |

### SOF (Ministério do Planejamento): projetos de 2027

- PLDO 2027: `https://www.gov.br/planejamento/pt-br/assuntos/orcamento/orcamentos-anuais/2027/pldo`.
  Um PDF por anexo; endereço de cada um termina em `/@@display-file/file`. Usados:
  `pl-ldo-2027-texto.pdf` (art. 2º), `anexo-iv-01-...ano-anterior.pdf` (como 2025 fechou),
  `anexo-iv-02-metas-fiscais.pdf` (metas 2027 a 2030, p. 16), `anexo-iv-03-trajetoria-da-divida.pdf`.
- PLOA 2027: `.../2027/ploa-2027`, `mensagem-presidencial.pdf` (158 páginas, 9,8 MB), p. 121 e 122: o
  limite de 2027.
- A mesma estrutura existe para 2026 (`.../2026`, com LDO, PLDO e LOA). Só PDF. Dá para baixar por
  endereço fixo, mas os números saem de texto de PDF.

## Os números

### a) Limite de despesa

**A regra (LC 200/2023).** O limite de cada ano é o do ano anterior corrigido pelo IPCA de 12 meses até
junho (art. 4º) mais um crescimento real (art. 5º). O crescimento real é 70% do crescimento real da
receita (a "receita líquida ajustada", 12 meses até junho) se a meta do ano anterior foi cumprida, ou
50% se não foi (art. 5º, I e II), e nunca fica abaixo de 0,6% nem acima de 2,5% ao ano (art. 5º, § 1º).
Se o IPCA do ano fechado ficar acima do IPCA até junho, a diferença pode ampliar o limite do Executivo
por crédito (art. 4º, § 1º). Os limites valem "para cada exercício a partir de 2024" (art. 3º, caput);
em 2023 ainda valeram os do teto (art. 12).

**O máximo menor (EC 143/2026), desde 2027.** Se a dívida bruta cresceu em % do PIB, pela conta do Banco Central, no
ano anterior ao da elaboração do projeto de orçamento (art. 166, § 21, da Constituição), o crescimento real fica em no
máximo 1,80% (EC 143, art. 2º, § 2º). A redução não entra na base do limite seguinte, e no primeiro ano sem o freio a base é o limite
reduzido do ano anterior (§ 3º). No arquivo é `regra.freio`; a página compara o fim de 2024 com o fim de 2025 para dizer se
ele vale em 2027.

O orçamento de 2027 aprovado em 17/12/2026 foi feito com 2,5%, não com 1,8%: o Relatório Geral (PAR 69/2026, item 1.3) diz
que o que passar de 1,8% tem de ser bloqueado durante 2027 (EC 143, art. 2º, § 5º). Fica em `regra.freio.orcamento`. Em
01/01/2027 ele ainda esperava a sanção; quando sair, trocar a situação de 2027 de "projeto" e tirar "ainda espera a sanção".

| Ano | IPCA usado | Receita real | Crescimento real aplicado | Limite (R$ milhões) | Fonte |
|-----|-----------|--------------|---------------------------|---------------------|-------|
| 2024 | 3,16% | 2,43% | 1,70% (70% da receita) | 2.060.604,0 na LOA; **2.105.243,3** no fim do ano | RARDP 2024-1, p. 30 e 31; RARDP 2024-ext, p. 21 e 22; Tab9 do 3º quad. 2024 |
| 2025 | 4,23% | 5,78% | 2,50% (o máximo) | 2.248.990,0 na LOA; **2.261.433,9** com a diferença de IPCA | RARDP 2025-3, p. 35; RARDP 2025-5, p. 38 e 40; Tab9 do 3º quad. 2025 |
| 2026 | 5,35% | não encontrado | 2,50% (o máximo) | **2.392.697,8** | NT 1698/2025, p. 3 e 4; RARDP 2026-5, p. 44 e 46; Tab8 do 2º quad. 2026 |
| 2027 (projeto) | 4,64% | 5,36% | 2,50% (o máximo) | 2.566.179,1, mais 10.365,5 condicionados = **2.576.544,6** | NT 1301/2026, p. 4 e 6; Mensagem do PLOA 2027, p. 121 e 122 |

No arquivo de referência, a coluna "Receita real" é o campo `receita` de cada ano (2026 fica sem, porque nenhum
documento lido traz o número oficial). `uv run regra-fiscal` confere se o crescimento aplicado sai dela: 70% (ou
50%) da receita, entre o piso e o teto.

Como o limite de 2024 mudou durante o ano: 2.060.604,0 (LOA) → 2.061.431,0 (revisão dos filtros, NT
223/2024) → 2.089.438,0 (mais 28.007,1 pela diferença de IPCA, Portaria MPO 63, de 08/03/2024) →
2.105.243,3 (mais 15.805,3 do art. 14 da LC 200, Portaria MPO 153, de 27/05/2024). Em 2025 o acréscimo
de 12.443,9 veio da Portaria MPO 140, de 28/05/2025. Em 2026 não houve acréscimo: o IPCA de 2025
fechou em 4,26%, abaixo dos 5,35% (RARDP 2026-5, p. 46).

O limite de 2026 não é só o de 2025 corrigido. A EC 136/2025 tirou os precatórios e RPVs do limite do
Executivo a partir de 2026 (CF, art. 165, § 18) e mandou recalcular: incorpora os 12.443,9 de 2025,
corrige por 5,35% e 2,5% e desconta 48.950,58 (o sublimite de precatórios de 2025 corrigido). Efeito
líquido: 35.513,19 a menos que os 2.428,2 bilhões do PLOA 2026 (NT 1698/2025, p. 2 a 4).

**Dentro e fora do limite** (orçamento, última avaliação de cada ano):

| Ano | Total orçado | Repasses constitucionais (fora) | Outras despesas primárias fora | Dentro do limite | Fonte |
|-----|-------------|--------------------------------|-------------------------------|------------------|-------|
| 2024 | 2.773.457,3 | 520.968,8 | 129.656,5 | 2.122.832,1 | RARDP 2024-ext, p. 22 |
| 2025 | 2.976.500,4 | 565.121,2 | 145.569,6 | 2.265.809,5 | RARDP 2025-5, p. 40 |
| 2026 | 3.316.787,9 | 623.928,5 | 299.857,2 | 2.393.002,1 | RARDP 2026-5, p. 46 |
| 2027 (projeto) | 3.418.500 | 592.400 | 249.600 | 2.576.500 | Mensagem do PLOA 2027, p. 122 (em R$ bilhões no original) |

Contas nossas a partir da tabela: das despesas primárias (sem os repasses), ficam dentro do limite
94,2% em 2024, 94,0% em 2025 e 88,9% em 2026. A queda de 2026 é dos precatórios, que saíram, e dos
créditos extraordinários.

Pelo que foi pago (planilha LC 200, resumos, "Total Geral"): 2024, 2.078.185,2 dentro e 644.703,5
fora; 2025, 2.232.539,8 dentro e 729.807,7 fora; 2026 até outubro, 1.940.605,0 dentro e 731.126,9 fora.

### b) Meta de resultado primário

| Ano | Meta (R$) | % do PIB | Faixa de tolerância (R$) | Situação | Fonte |
|-----|-----------|----------|--------------------------|----------|-------|
| 2024 | 0,00 | 0 | de −28.756.172.359 a +28.756.172.359 | lei | LDO 2024, art. 2º |
| 2025 | 0,00 | 0 | de −30.970.024.726 a +30.970.024.726 | lei | LDO 2025, art. 2º |
| 2026 | +34.264.603.518 | 0,25% | de 0,00 a +68.529.207.037 | lei | LDO 2026, art. 2º; Anexo IV.1, p. 30 |
| 2027 | +73.216.092.959 | 0,50% | de +36.608.046.480 a +109.824.139.439 | **projeto** (PLDO 2027) | PLDO 2027, art. 2º; anexo IV.2, p. 16 |
| 2028 | +157,26 bilhões | 1,00% | não fixada | indicativa | PLDO 2027, anexo IV.2, p. 16 |
| 2029 | +211,09 bilhões | 1,25% | não fixada | indicativa | idem |
| 2030 | +272,18 bilhões | 1,50% | não fixada | indicativa | idem |

A faixa é de 0,25 ponto percentual do PIB para cada lado, com o PIB previsto no projeto da LDO (LRF,
art. 4º, § 5º, IV, incluído pela LC 200). A meta é cumprida se o resultado apurado pelo Banco Central
ficar acima do limite inferior (LC 200, art. 5º, § 3º). **O último ano com meta em lei é 2026**: a LDO
2027 não tinha sido sancionada até 30/11/2026 (a lista de leis de 2026 do Planalto vai até a Lei
15.558, de 27/11/2026, sem ela). A LDO 2026 já indicava 0,50%, 1,00% e 1,25% do PIB para 2027 a 2029
(R$ 73,41, 157,25 e 210,68 bilhões; Anexo IV.1, p. 30). O PLDO 2027 acrescenta que, a partir de 2027,
39,4% dos precatórios entram na conta da meta (art. 2º, § 3º; CF, art. 165, § 21).

### c) Resultado que ocorreu

| | 2024 | 2025 | Fonte |
|--|------|------|-------|
| Primário "cheio", Tesouro (acima da linha) | −42.923,7 (−0,36% do PIB) | −61.694,3 (−0,48%) | RTN, abas 2.1 e 2.1-A, item 5 |
| Primário "cheio", Banco Central (abaixo da linha) | −45.364,3 (−0,39%) | −58.687,1 (−0,46%) | RTN, aba 2.1, item 8; SGS 4639 e 5783 |
| Deduções permitidas (governo central) | 31.884,6 | 48.683,4 | Tab3 do 3º quadrimestre |
| **Para fins de meta** (Banco Central mais deduções; soma nossa) | **−13.479,7** (−0,11%) | **−10.003,7** (−0,08%) | Tab3: colunas E e C |
| Limite inferior da meta | −28.756,2 | −30.970,0 | Tab3, coluna B |
| Folga sobre o limite inferior | 15.276,5 | 20.966,3 | Tab3, coluna F |
| PIB nominal | 11.779.250,6 | 12.738.565,6 | RTN, aba 2.1-A, rodapé |

Nos dois anos o relatório do Tesouro conclui: "considera-se cumprida a meta" (3º quad. 2024, p. 10; 3º
quad. 2025, p. 9). Os percentuais do resultado para fins de meta são conta nossa (valor ÷ PIB).

**2026 até agora:**

| | Valor | Fonte |
|--|-------|-------|
| Acumulado jan a out, Tesouro (acima da linha) | −37.886,6 (jan a out de 2025: −63.650,9) | RTN, aba 1.1, item 5 |
| Acumulado jan a out, Banco Central | −43.996,4 | SGS 4639 |
| Acumulado em 12 meses até out/2026 | −0,29% do PIB | SGS 5783 |
| Deduções realizadas jan a ago | 59.880,3 | Tab2 do 2º quad. 2026 |
| Projeção para o ano, "cheia" | −89.306,5 (0,66% do PIB de 13.627,77 bilhões; conta nossa) | RARDP 2026-5 (25/11/2026), p. 12 |
| Deduções previstas no ano | 76.984,7 | idem |
| Projeção depois das deduções | −12.321,8, contra limite inferior de 0,0 e centro de +34.264,6 | idem |

### d) Bloqueios e contingenciamentos

Total em vigor depois de cada relatório. Bloqueio = para caber no limite de despesa (LDO, com base na
LC 200). Contingenciamento = limitação de empenho para cumprir a meta (LRF, art. 9º), calculada contra
o **limite inferior** da faixa. Data = publicação no Tesouro Transparente.

| Relatório | Data | Bloqueio | Contingenciamento | Página |
|-----------|------|----------|-------------------|--------|
| 2024, 1º bim. | 22/03/2024 | 2.907,7 | 0 | p. 5 |
| 2024, 2º bim. | 22/05/2024 | 0 (o excesso de 13.326,8 coube no crédito de 15.805,3 do art. 14) | 0 | p. 4 e 5 |
| 2024, 3º bim. | 23/07/2024 | 11.171,2 | 3.844,0 | p. 5 |
| 2024, 4º bim. | 23/09/2024 | 13.256,8 | 0 | p. 5 |
| 2024, 5º bim. | 25/11/2024 | 19.299,2 | 0 | p. 5 |
| 2024, extemporâneo | 29/11/2024 | 17.588,8 | 0 | p. 4 e 5 |
| 2025, 1º bim. | não houve | | | 2025-5, p. 12 |
| 2025, 2º bim. | 27/05/2025 | 10.639,9 | 20.734,5 | p. 4 e 5 |
| 2025, 3º bim. | 23/07/2025 | 10.747,6 | 0 | p. 5 |
| 2025, 4º bim. | 23/09/2025 | 12.148,6 | 0 | p. 5 |
| 2025, 5º bim. | 21/11/2025 | 4.375,6 (outros 3.840,5 já cancelados) | 3.288,6 | p. 5 |
| 2026, 1º bim. | 25/03/2026 | 1.594,9 | 0 | p. 4 e 5 |
| 2026, 2º bim. | 25/05/2026 | 23.678,6 | 0 | p. 4 e 5 |
| 2026, 3º bim. | 27/07/2026 | 17.937,5 | 0 | p. 4 e 5 |
| 2026, 4º bim. | 24/09/2026 | 2.410,7 | 13.645,4 | p. 4 e 5 |
| 2026, 5º bim. | 25/11/2026 | 304,3 | 12.321,8 | p. 5 e 47 |

**Por ministério.** O relatório não traz. O corte por órgão sai no decreto de programação orçamentária
e financeira publicado dias depois, no anexo "Contenção de despesas: indisponibilização de dotações".
Conferido no Decreto 12.477, de 30/05/2025 (o do corte de 31,4 bilhões): tabela por órgão, em reais,
separando emendas (RP 6, 7 e 8) do resto (RP 2 e 3), sem separar bloqueio de contingenciamento
("contenção conjugada"). É HTML de 3 MB no Planalto, dá para ler por programa. Os decretos seguintes
citados nos relatórios (12.566, 12.637 e 12.763, de 2025; 13.085, de 2026) não foram abertos.

### e) O que fica fora

**Fora da meta** (deduções):

| Ano | Item | Valor | Fonte |
|-----|------|-------|-------|
| 2024, realizado | calamidade no Rio Grande do Sul (Decreto Legislativo 36/2024; LRF, art. 65) | 29.020,3 | Tab3 do 3º quad. 2024 |
| | emergência climática (ADPF 743) | 1.430,2 | idem |
| | crédito ao Judiciário e CNMP (Acórdão TCU 1103/2024) | 1.310,1 | idem |
| | renúncia de receita pela calamidade | 124,0 | idem |
| | **total** | **31.884,6** | idem |
| 2025, realizado | precatórios acima do sublimite da EC 114 (ADIs 7047 e 7064) | 41.148,8 | Tab3 do 3º quad. 2025 |
| | ressarcimento de descontos indevidos do INSS (ADPF 1236) | 2.834,6 | idem |
| | projetos estratégicos de defesa (LC 221/2025) | 2.500,0 | idem |
| | saúde e educação com o Fundo Social (LC 223/2025) | 2.200,0 | idem |
| | **total** | **48.683,4** | idem |
| 2026, projeção de 25/11 | precatórios (CF, art. 165, § 22, da EC 136/2025) | 53.531,4 | RARDP 2026-5, p. 4 |
| | subvenção ao diesel, MP 1.391/2026 (LC 239/2026, art. 13) | 10.500,0 | idem, p. 4 e 11 |
| | saúde com o Fundo Social (LC 223/2025 e LC 235/2026) | 6.928,0 | idem, p. 4 |
| | projetos estratégicos de defesa (LC 221/2025 e LC 235/2026) | 5.000,0 | idem |
| | ressarcimento do INSS (ADPF 1236) | 1.025,2 | idem |
| | **total** | **76.984,7** | idem, p. 11 e 12 |

As projeções de dedução mudam ao longo do ano: em 2024 o relatório extemporâneo previa 36.678,7
(calamidade 33.758,9) e o realizado foi 31.884,6; em 2025 o 5º bimestre previa 44.453,1 e o realizado
foi 48.683,4.

**Fora do limite** (orçamento, última avaliação de cada ano; mesma tabela do item a):

| Item | 2024 | 2025 | 2026 |
|------|------|------|------|
| Repasses constitucionais a estados e municípios | 520.968,8 | 565.121,2 | 623.928,5 |
| Complementação ao Fundeb | 49.383,3 | 60.152,5 | 70.096,7 |
| Créditos extraordinários | 38.715,3 | 5.108,2 | 72.866,1 |
| Sentenças e precatórios fora do limite | 14.735,2 | 49.386,3 | 107.064,5 |
| Fundo Constitucional do DF (pessoal e custeio) | 23.137,7 | 24.908,3 | 28.302,0 |
| Eleições (Justiça Eleitoral) | 1.448,4 | 221,6 | 1.884,0 |
| Receitas próprias de universidades, institutos e ICTs | 1.937,1 | 3.034,3 | 3.847,2 |
| Projetos estratégicos de defesa | | 500,0 | 5.000,0 |
| Saúde e educação com o Fundo Social | | | 6.928,0 |
| Judiciário e MPU com receitas próprias (ADIs 7641 e 7922) | | 1.651,3 | 3.042,6 |
| Doações e acordos de reparação de desastre | 218,2 | 510,7 | 739,8 |
| Obras pagas por outros entes | 81,3 | 96,4 | 86,5 |

Créditos extraordinários efetivamente pagos (RTN, abas 2.1 e 1.1, item 4.3.07): 25.676,1 em 2024,
6.362,4 em 2025 e 28.433,8 de janeiro a outubro de 2026. O boletim de dez/2024 (p. 9, nota 13) atribui
o grosso de 2024 à calamidade no Rio Grande do Sul: R$ 21,8 bilhões, em valores corrigidos pelo IPCA.

### f) Histórico das regras

| Data | Norma | O que fez |
|------|-------|-----------|
| 04/05/2000 | LC 101 (LRF) | A LDO passa a trazer o Anexo de Metas Fiscais, com metas de resultado primário e nominal e de dívida (art. 4º, § 1º); se a receita não comportar a meta, corta-se empenho a cada bimestre (art. 9º) |
| 15/12/2016 | EC 95 | Teto de gastos por 20 anos: limite por Poder igual à despesa paga em 2016 mais 7,2% e, daí em diante, corrigido só pelo IPCA de 12 meses até junho (ADCT, arts. 106 e 107) |
| 26/09/2019 | EC 102 | Tira do teto os repasses a estados e municípios dos leilões da cessão onerosa e a despesa com a revisão do contrato (ADCT, art. 107, § 6º, V) |
| 15/03/2021 | EC 109 | Deixa fora do teto e da meta até R$ 44 bilhões de auxílio emergencial em 2021 (art. 3º); cria gatilho quando a despesa obrigatória passa de 95% da despesa sujeita ao teto (ADCT, art. 109) |
| 08/12/2021 | EC 113 | Muda a correção do teto: IPCA de janeiro a dezembro do ano anterior, em vez de 12 meses até junho (ADCT, art. 107, § 1º, II) |
| 16/12/2021 | EC 114 | Cria até 2026 um limite anual para o pagamento de precatórios (ADCT, art. 107-A) |
| 14/07/2022 | EC 123 | Reconhece estado de emergência em 2022; as despesas previstas vão por crédito extraordinário, fora do teto e da meta (ADCT, art. 120) |
| 21/12/2022 | EC 126 | Aumenta o teto de 2023 em R$ 145 bilhões, fora da meta (art. 3º); manda o Executivo propor novo regime fiscal por lei complementar até 31/08/2023 (art. 6º); revoga o teto quando essa lei for sancionada (art. 9º) |
| 30/08/2023 | LC 200 | Regime Fiscal Sustentável (o arcabouço): limite de despesa que cresce entre 0,6% e 2,5% reais, atrelado à receita, e meta com faixa de 0,25 ponto do PIB; limites a partir de 2024 |
| 09/09/2025 | EC 136 | Tira precatórios e RPVs do limite do Executivo a partir de 2026 e recalcula o limite (CF, art. 165, §§ 18 e 19); a partir de 2027 os precatórios voltam à meta aos poucos, no mínimo 10% ao ano (§ 21) |

A decisão do STF nas ADIs 7047 e 7064 (pagamento dos precatórios acima do sublimite, fora do limite e
da meta) aparece nos relatórios, mas o acórdão não foi baixado. As leis complementares que mexeram no
arcabouço depois (207/2024, 211/2024, 221/2025, 223/2025, 235/2026 e 239/2026) foram lidas só pelo que
o texto consolidado da LC 200 e os relatórios dizem delas.

### g) Trajetória da dívida bruta (DBGG, % do PIB)

| Ano | LDO 2026 (lei) | PLDO 2027 (projeto) |
|-----|----------------|---------------------|
| 2025 | 78,5 | realizado: 78,64 (SGS 13762) |
| 2026 | 81,8 | 83,6 |
| 2027 | 83,6 | 86,0 |
| 2028 | 84,2 (pico) | 87,3 |
| 2029 | 84,0 | 87,8 (pico) |
| 2030 | 83,7 | 87,5 |
| 2031 | 83,3 | 87,0 |
| 2032 | 83,0 | 86,4 |
| 2033 | 82,6 | 85,7 |
| 2034 | 82,0 | 84,9 |
| 2035 | 81,6 | 84,1 |
| 2036 | | 83,4 |

Fontes: LDO 2026, Anexo IV.1, p. 28 e 31 do PDF de anexos; PLDO 2027, anexo IV.3, p. 1 e 2. Último dado
observado: 83,7% em outubro de 2026 (SGS 13762).

## Conferência entre fontes

| Número | Fonte A | Fonte B | Bate? |
|--------|---------|---------|-------|
| Primário 2024, Banco Central | RTN 2.1, item 8: −45.364,3 | SGS 4639, soma do ano: 45.364,3 | sim |
| Primário 2025, Banco Central | RTN 2.1, item 8: −58.687,1 | SGS 4639: 58.687,1; Tab3: −58.687,1; PLDO 2027, anexo IV.1: −58.687 | sim |
| Primário jan a ago de 2026 | SGS 4639: 97.086,7 | Tab2 do 2º quad. 2026: −97.086,7 | sim |
| Limite de 2024 | RARDP 2024-ext: 2.105.243,3 | Tab9 do 3º quad. 2024: 2.105.243,3 | sim |
| Limite de 2025 | RARDP 2025-5: 2.261.433,9 | Tab9 do 3º quad. 2025: 2.261.433,9; PLDO 2027, anexo IV.1: 2.261,4 bilhões | sim |
| Limite de 2026 | RARDP 2026-5: 2.392.697,8 | Tab8 do 2º quad. 2026: 2.392.697,8 | sim |
| Precatórios fora da meta, 2025 | Tab3: 41.148,8 | planilha LC 200 de 2025, "Precatórios excedentes ao sublimite", pago: 41.148,8 | sim |
| Folga de 2024 | Tab3: 15.276,5 | 28.756,2 − 13.479,7 | sim |
| Soma das deduções de 2026 | RARDP 2026-5, Tabela 1: 76.984,7 | soma dos cinco itens da p. 4: 76.984,6 | sim (arredondamento) |

Divergências registradas:

- **Tesouro × Banco Central.** 2024: −42.923,7 contra −45.364,3 (diferença de 2.440,6: ajuste
  caixa-competência de −428,4 e discrepância estatística de −2.012,2). 2025: −61.694,3 contra
  −58.687,1 (diferença de 3.007,3, no sentido contrário). Os boletins e as apresentações do Tesouro
  usam o primeiro; a meta usa o segundo.
- **Receita real que define o limite.** Os documentos da época dizem 2,43% (para 2024) e 5,78% (para
  2025). A aba 1.6 do RTN de hoje dá 2,51% e 5,80% para os mesmos períodos, porque a série é revista.
  Para 2027 as duas dão 5,36%. Para 2026 a aba 1.6 dá 6,37% e nenhum documento lido traz o número
  oficial: as notas técnicas só dizem que foi aplicado o máximo de 2,5%.
- **Limites recalculados.** As notas técnicas de 2025 e 2026 refazem os limites antigos com filtros
  novos (2024: 2.104.802,8 e 2.104.695,5; 2025: 2.248.681,9 e 2.248.567,2; 2026: 2.392.574,0) e avisam
  que são "apenas valores de referência" (NT 1301/2026, p. 4). Vale o que os relatórios do ano usaram.
- **3º bimestre de 2026.** O próprio relatório diz folga de 10.765,1 sobre o limite inferior (p. 5); o
  histórico do 5º bimestre repete 10.675,1 no parágrafo 28 (p. 14). Parece erro de digitação num deles.
- **Trajetória da dívida.** O PLDO 2027 piorou a da LDO 2026 em cerca de 2 a 4 pontos do PIB em todos
  os anos e adiou o pico de 2028 para 2029.

## Cuidados

- **Dois números de primário e um terceiro para a meta.** Para dizer "o governo cumpriu a meta", o
  número é o do Banco Central mais as deduções. Para mostrar o caixa do ano, o do Tesouro. Mostrar só o
  número "para fins de meta" esconde de 32 a 77 bilhões por ano.
- **A meta é cumprida no limite inferior.** A LDO manda calcular o contingenciamento contra o piso da
  faixa, não contra o centro. Em 2026 o centro é +34,3 bilhões e o piso é zero.
- **Bloqueio é total em vigor, não soma.** Os valores sobem e descem de um relatório para o outro; somar
  as linhas da tabela conta o mesmo dinheiro várias vezes. O mesmo vale para o contingenciamento.
- **Relatório bimestral é projeção.** O realizado do ano está no RTN e no relatório de cumprimento de
  metas. Em 2024 a dedução prevista em novembro (36,7 bilhões) ficou 4,8 bilhões acima da realizada.
- **O limite muda dentro do ano** (diferença de IPCA, crédito do art. 14 em 2024, revisão de filtros,
  decisões do STF). Sempre dizer de que data é o número.
- **O que fica fora cresceu.** Além da lista original do art. 3º, § 2º, entraram depois: precatórios
  (EC 136), defesa (LC 221), Fundo Social (LC 223), receitas próprias do Judiciário, do MPU e da DPU
  (ADIs 7641, 7922 e 8010). A lista de 2024 não serve para 2026.
- **2027 é projeto.** PLDO e PLOA de 2027 ainda tramitam; a LC 239/2026 incluiu na LC 200 um teto de 2%
  de crescimento real em anos com contingenciamento, a partir de 2027 (art. 5º, § 5º), que pode mudar a
  conta.
- **Limite é de dotação, não de pagamento.** A LC 200 limita o orçamento autorizado (art. 3º, caput);
  o teto da EC 95 limitava o pago. Por isso o pago dentro do limite fica abaixo dele (2025: 2.232.539,8
  pagos contra limite de 2.261.433,9).

## Não usado (e por quê)

- **SIOP, dados abertos** (`https://www1.siop.planejamento.gov.br/downloads/rdf/loa<ano>.csv.gz`,
  atualizado de segunda a sábado): traz projeto, dotação inicial, dotação atual, empenhado, liquidado e
  pago por ação, mas **não tem coluna de bloqueado nem de contingenciado** (conferido no cabeçalho de
  `loa2026.csv.gz`).
- **Painel do Orçamento do SIOP** (`www1.siop.planejamento.gov.br/QvAJAXZfc/opendoc.htm?...`): é
  QlikView, sem endereço de download; não foi explorado.
- **Busca do site do Planejamento** por detalhamento do bloqueio por órgão: a página de busca depende
  de JavaScript e a API de busca respondeu "Estamos em manutenção" em 30/11/2026. Não achei planilha.
- **Boletim, sumário e apresentação do RTN** (PDF): não trazem o resultado para fins de meta em texto.
  A apresentação de dezembro tem um gráfico "acumulado no ano e programação" cujos números saem soltos
  na extração (em dez/2024 aparece −11,0, que é −42,9 mais 31,9, mas sem rótulo): não usar.
- **API de séries temporais do Tesouro** (`apiapex.tesouro.gov.br/aria/v1/series-temporais`): listada
  no CKAN do RTN, não testada; a planilha já resolve.
- **Planilhas do teto de 2008 a 2023** no mesmo conjunto do CKAN: servem a uma série histórica do teto,
  fora do escopo desta página.
- **Anexos das LDOs de 2024 e 2025** (PDFs de 8 e 34 MB): baixados, não lidos; a meta e a faixa estão no
  art. 2º do texto da lei.
