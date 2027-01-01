# Pacote fiscal aprovado: o que entrou, o que saiu e quem fica com o dinheiro?

**Atualizada em 11/12/2026 com o texto aprovado; conferida em 01/01/2027 com o texto promulgado.** Página: https://orcamento.com.br/analises/pec-ajuste-fiscal

Em 07/12/2026 o governo anunciou uma PEC (limite de 1,8% para o gasto quando a dívida sobe, com cortes em emendas,
custeio, fundos, INSS e BPC, precatórios e FUNDEB) e um projeto de lei de receitas. A primeira versão desta análise
(08/12) conferia o anúncio, porque os textos não estavam publicados. Em 10 e 11/12 o Congresso aprovou os dois:

- **PEC 26/2026:** Senado 68 a 7 e 66 a 8 (10/12); Câmara 356 a 116 e 362 a 121 (10 e 11/12). Promulgada em 11/12:
  [Emenda Constitucional 143](https://www.planalto.gov.br/ccivil_03/constituicao/emendas/emc/emc143.htm).
- **PL 6.155/2026 (impostos):** sancionado sem veto em 15/12:
  [Lei 15.588](https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2026/lei/L15588.htm).

Em 11/12 a redação final da Câmara ainda não estava publicada. O texto usado foi o que o Senado enviou à Câmara
([Ofício 1.840/2026](https://www.camara.leg.br/proposicoesWeb/prop_mostrarintegra?codteor=3214544)), menos os três
trechos que a Câmara tirou, conforme a [tramitação](https://www.camara.leg.br/proposicoesWeb/fichadetramitacao?idProposicao=2664325):

| Destaque | O que saiu | Votos para manter (precisava de 308) |
|---|---|---|
| DTQ 14 (União, PP, PSD, Republicanos, MDB, PSDB-Cidadania e Podemos) | O teto das doações de empresas (30% do fundo eleitoral de 2026) e a regra que só as permitia com o freio ligado (art. 17, § 10) | 212 a 174 |
| DTQ 10 (PSB) | O art. 5º: até 2030, repasses de FPE, FPM e complementação do Fundeb limitados ao orçamento | 10 a 446 |
| DTQ 23 (PT), 2º turno | O inciso VIII do § 5º-E do art. 100 (precatórios) | 14 a 418 |

**Conferência com o texto promulgado (01/01/2027).** Comparamos os dois textos palavra por palavra. Fora os três trechos
acima, só mudaram a redação e a numeração (por exemplo, o § 17 do art. 37 virou § 19, e, sem o antigo
art. 5º, os artigos seguintes da emenda têm um número a menos). Nenhuma regra usada nas contas mudou.

**O orçamento de 2027 ainda é projeto.** O Congresso aprovou o PLN 24/2026 em 17/12 e o mandou à sanção em 22/12; em
01/01/2027 a sanção não tinha saído ([tramitação](https://www.congressonacional.leg.br/web/orcamento/acompanhe/orcamento-anual/-/loa/2027)).
As contas continuam com o projeto. O orçamento aprovado também usa 2,5% de crescimento real (limite de R$ 2.566,2 bi, fora
R$ 14,6 bi condicionados à inflação do fim do ano), e o relatório geral, item 1.3, manda bloquear em 2027 o que passar de 1,8%.

Todos os números da página saem de `uv run analise-pec-ajuste-fiscal` e estão em [resultados.json](resultados.json).
A página não refaz conta nenhuma.

## As respostas

1. **O freio já começa ligado.** A dívida bruta foi de 76,3% do PIB (dez/2024) para 78,6% (dez/2025).
2. **O limite de 2027 cai R$ 17,6 bi**: de R$ 2.576,5 bi para R$ 2.558,9 bi. Se a economia não vier, o corte cai no
   gasto livre (R$ 266,9 bi no projeto, contando as emendas obrigatórias): 6,6% a menos.
3. **Emendas:** o corte caiu de 30% para 10% das emendas (R$ 57,5 bi no projeto): de R$ 17,25 bi para R$ 5,75 bi. Os
   parlamentares mantêm R$ 11,5 bi, dos quais R$ 4,5 bi ficam na saúde.
4. **A conta final:** pelo cálculo preliminar do governo (Agência O Globo, 11/12), que a economia de despesa de 2027 caiu de R$ 78,4 bi para uns R$ 70 bi (−R$ 8,4
   bi). Com os números do anúncio, só o que saiu do texto somava R$ 18,8 bi: emendas (R$ 11,33 bi = R$ 17 bi × 20/30),
   merenda (R$ 7 bi) e fundo partidário (R$ 0,5 bi).
5. **Saúde:** está exatamente no mínimo no projeto de 2027 (R$ 272,2 bi). O corte de 10% nas emendas tira até R$ 2,2 bi
   dela; repondo, a economia das emendas cai para R$ 3,5 bi.
6. **Fundo eleitoral:** 70% do de 2026 (R$ 4,96 bi), corrigido. Como só há fundo em ano de eleição, o corte (uns R$ 1,5
   bi) vale a partir de 2028, se o freio estiver ligado.

## Como refazer

De dentro de `pipeline/`, com o [uv](https://docs.astral.sh/uv/):

```bash
uv run analise-pec-ajuste-fiscal
```

Roda em menos de um segundo e não usa a rede. Lê:

| Arquivo | O que tem | De onde vem |
|---|---|---|
| [insumos.json](insumos.json) | O texto aprovado (cada medida, votos, o que a Câmara tirou); o que o governo disse; os números do projeto de orçamento de 2027; os mínimos de saúde e educação de 2025; o PNAE; o fundo eleitoral de 2026; as revisões anteriores do INSS | Texto da PEC e tramitação na Câmara; coletiva de 07/12/2026; cálculo preliminar do governo em 11/12 (Agência O Globo); Informativo das consultorias de orçamento sobre o PLN 24/2026; RREO em Foco e Ministério da Saúde; FNDE; TSE; reportagens com o link de cada uma |
| `pipeline/referencia/gasto-obrigatorio.json` | BPC e complementação do FUNDEB por ano; benefícios assistenciais por mês | Resultado do Tesouro Nacional; Boletim Estatístico da Previdência (o mesmo de /gastos-obrigatorios) |
| `pipeline/referencia/divida-federal.json` | Dívida bruta do governo geral em % do PIB | Banco Central (o mesmo de /divida) |
| `pipeline/referencia/regra-fiscal.json` | Limite de gasto de 2027 | Projeto de orçamento (o mesmo de /regra-fiscal). O comando para se ele divergir do Informativo |

## As contas

- **Limite com 1,8%**: limite de 2027 do projeto × 1,018 / 1,025. O projeto é de antes da emenda e usa o máximo que valia (2,5%).
- **Gasto livre**: despesas discricionárias do Executivo (R$ 222,1 bi) + emendas obrigatórias (R$ 44,8 bi). O
  Informativo diz que as discricionárias são 8,3% do gasto primário.
- **Emendas**: individuais (R$ 28,5 bi) + de bancada (R$ 16,3 bi) + o teto das de comissão (R$ 12,7 bi) = R$ 57,5 bi.
  O texto aprovado limita a 90% as individuais, as de bancada e as demais não impositivas (art. 166, § 21, II).
- **Emendas na saúde**: a diferença entre os cortes (20 pontos) sobre os R$ 22,4 bi de emendas que o projeto conta no
  mínimo da saúde. Supõe que o corte seja igual em todas as emendas.
- **O que saiu, com os números do anúncio**: emendas (R$ 17 bi do anúncio × 20/30), merenda (R$ 7 bi) e fundo
  partidário (R$ 0,5 bi). O número do governo depois das mudanças (R$ 70 bi) inclui o que o Congresso pôs de novo, como o
  limite ao gasto com pessoal; o governo não disse quanto rende cada item.

## As contas que entraram em 16/12/2026

- **Salários** (art. 166, § 21, VI): o gasto com pessoal de cada Poder no projeto de 2027 comparado com o de 2026
  corrigido pelo IPCA de 2026 que o governo projetava (5,08%), sem sentenças judiciais (Informativo, item 8.1). Quatro
  Poderes e órgãos passam, somando R$ 2,23 bilhões, antes de descontar a reposição e o que lei anterior mandava pagar.
- **Benefícios de imposto** (art. 166, § 21, III): a conta está na análise
  [trava-beneficios](../trava-beneficios/) (R$ 59,2 bilhões, pela nossa lista dos benefícios da Constituição).
- **Custeio administrativo**: não é linha do orçamento. A lei de diretrizes de 2027 (Lei 15.623, de 31/12/2026, art. 74)
  diz que é a manutenção da estrutura administrativa e as atividades de apoio, e cada Poder diz, por ato próprio, o que entra.
  O número oficial mais perto é o do boletim do Ministério do Planejamento: R$ 60,7 bilhões liquidados em 2025 pelo
  Executivo, contando saúde e educação. Por isso não há conta.

## O que não dá para dizer

- **Quanto rende cada corte.** Custeio, benefícios de imposto, pessoal, INSS e BPC, Justiça e precatórios: o governo
  não publicou a conta.
- **O que entra no "custeio administrativo".** A lei de diretrizes deixa a lista para um ato de cada Poder.
- **Como vão ser as doações de empresas.** O texto diz "nos termos da lei".
- **Os números de saúde e educação de 2025** vêm do RREO em Foco e do relatório do Ministério da Saúde, porque os
  anexos 8 e 12 do RREO da União não estão na API do SICONFI.

## O que conferir daqui para a frente

1. O orçamento de 2027 é sancionado com quais números? Aí, refazer as contas (limite, emendas, saúde, pessoal).
2. O que cada Poder põe na lista do custeio administrativo?
3. O governo publica o demonstrativo da redução de despesa de 2027 (art. 2º da emenda)? Quanto vem de cada corte?
4. O relatório bimestral (a partir de março) mostra a redução acontecendo?
5. A lei das doações de empresas põe algum limite?
6. As metas do programa de revisão de benefícios (art. 164-C) aparecem no orçamento, e em reais?
