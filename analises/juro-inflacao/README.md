# O juro alto segura a inflação?

05/12/2026. Página: https://orcamentobrasileiro.com.br/analises/juro-inflacao

Todos os números da página saem de `uv run analise-juro-inflacao` e estão em [resultados.json](resultados.json).
A página não refaz conta nenhuma.

## As respostas

1. **O crédito fica caro quase toda vez.** Para cada ponto que a Selic muda em 12 meses, o juro do crédito livre às
   famílias muda 1,9 ponto, e o do crédito com regra do governo (casa própria, rural, BNDES), 0,3. Quando a Selic
   andou 1 ponto ou mais em um ano, o juro médio dos empréstimos foi para o mesmo lado em 97 de cada 100 meses.
2. **Enquanto o juro sobe, a inflação ainda sobe.** Nas 7 altas da Selic desde 2001, a inflação estava maior no fim
   da alta do que no começo; um ano depois, estava menor nas 7.
3. **Juro alto vem seguido de inflação menor, mas o dólar cai junto.** Com o juro bem acima da inflação esperada, a
   inflação dois anos depois era de 4,5% e o dólar caiu 2,5% no período; com o juro perto da inflação, 6,7% e o
   dólar subiu 22,8%. Descontando o dólar e as commodities em reais do mesmo período, o efeito do juro na inflação
   geral cai de −0,34 para −0,06 ponto por ponto de juro, dentro da margem. Nos serviços fica −0,43 (±0,19).
4. **O teste das surpresas do Copom** (30 surpresas em 167 reuniões desde 2006, 14 para cima): preços livres e
   serviços mais baixos três anos depois nas três medidas, passando da margem em 2 delas; inflação geral sem
   direção; atividade menor em dois anos nas três medidas, passando da margem em 1; dólar sem padrão.
5. **O dólar e os preços de fora acompanham mais a inflação** (49 de cada 100 do sobe e desce) que o juro (1; 17
   sem 2003 e 2004).
6. **O custo aparece na dívida**: juros do setor público de 4,1% do PIB em 2020 (Selic média de 2,8%) a 7,9% em
   2025 (14,3%).

## Como refazer

De dentro de `pipeline/`, com o [uv](https://docs.astral.sh/uv/):

```bash
uv run analise-juro-inflacao              # baixa tudo das fontes (uns 2 minutos) e roda
uv run analise-juro-inflacao --sem-baixar # roda com os insumos guardados aqui, sem rede
```

Os insumos são pequenos e ficam neste repositório, em [insumos.json](insumos.json) (183 KB): as séries mensais
inteiras e, das diárias, só os dias em volta de cada reunião do Copom. Não precisa do espelho.

## De onde vêm os números

Todas as fontes são públicas e não pedem chave. A lista das séries está no começo de
`pipeline/src/orcamento_pipeline/analise_juro_inflacao.py`.

- **Banco Central, SGS**: Selic média do mês (4189), IPCA e seus grupos (433, 13522, 11428 livres, 10844 serviços,
  4447 comercializáveis, 4449 administrados), juro médio do crédito (20714 total, 20740 famílias, 20718 empresas,
  20756 com recursos direcionados), dólar (3698 mensal, 1 diário), commodities em reais (27574), atividade (24364,
  IBC-Br com ajuste) e juros do setor público em 12 meses, % do PIB (5760). Swap DI × pré de 30 e 360 dias (7801 e
  7806, até setembro de 2019).
- **Banco Central, Focus** (Olinda): a inflação esperada para 12 meses (média do mês da mediana diária, série
  suavizada) e a Selic esperada para cada reunião (a mediana da última pesquisa antes dela; o Focus chama a k-ésima
  reunião ordinária do ano de `Rk/ano`).
- **Banco Central, histórico do Copom**: data e decisão de cada reunião.
- **BIS**: taxa básica de juros (WS_CBPOL, fim do mês, média do ano) e inflação anual (WS_LONG_CPI) de cada país.

O mês corrente sai de todas as séries: a Selic média do mês aparece antes de ele acabar.

## As contas, uma a uma

**Juro acima da inflação.** A Selic média do mês menos a inflação que o Focus esperava para os 12 meses seguintes.

**Repasse ao crédito.** Inclinação da mudança em 12 meses do juro do crédito contra a mudança em 12 meses da Selic,
de 2012 a 2026 (a série do crédito começa em março de 2011). "Mesmo lado": entre os meses em que a Selic mudou 1
ponto ou mais em 12 meses, em quantos o juro do crédito mudou no mesmo sentido.

**Subidas e descidas da Selic.** Uma virada conta quando a Selic média do mês anda pelo menos 2 pontos para o outro
lado; de um patamar, vale o primeiro mês nele. Assim, a pequena queda de 2002 (de 19% para 18%) fica dentro da alta
de 2001 a 2003. A tabela da inflação usa o IPCA de 12 meses no primeiro mês do piso, no primeiro mês do teto e 12 meses
depois.

**Três grupos de juro.** Os meses de janeiro de 2005 a outubro de 2024 (para ter dois anos depois) em terços do juro
acima da inflação. Cortes: 4,3 e 7,4 pontos. Em cada grupo, a média do IPCA de 12 meses no mês e 24 meses depois, e a
média da variação do dólar nos 24 meses.

**Descontando o dólar.** Mínimos quadrados, um mês por linha, de 2005 a 2024. A variável é a inflação de 12 meses de
cada tipo de preço 24 meses depois. Na primeira conta: o juro acima da inflação, a inflação do mesmo tipo de preço no
mês, e a variação em 12 meses, até o mês, da atividade, do dólar e das commodities em reais. Na segunda, também a
variação do dólar e das commodities nos 24 meses. Margem de 95%, com erro-padrão de Newey-West de 24 defasagens
(janelas que se sobrepõem). Nessa segunda conta, 10% de alta do dólar vêm com 0,55 ponto a menos nos serviços
(±0,34): é o que pode estar aumentando o efeito do juro nos serviços.

**Grandes altas do dólar.** Meses em que o dólar subiu 20% ou mais em 12 meses; meses a até 6 de distância formam um
só episódio (8 desde 2001). Compara a inflação de 12 meses dos comercializáveis e dos serviços no primeiro mês do
episódio e seis meses depois.

**Quanto cada coisa acompanha a inflação.** R² de regressões da inflação de 12 meses contra: a variação do dólar e das
commodities nos 12 meses que terminam seis meses antes; só o dólar; o juro acima da inflação de 18 meses antes.

**Surpresas do Copom.** Decisão menos a mediana do Focus para a reunião; conta como surpresa a diferença de 0,1 ponto
ou mais (todas foram de 0,25 ou 0,5). Três medidas, somadas por mês: a surpresa do Focus (2006 em diante) e o pulo,
do dia da reunião para o dia útil seguinte, do swap de 30 e de 360 dias (2003 a 2019; o Copom anuncia depois do
fechamento do mercado). Para cada medida, uma projeção local: a variação, em log, de um mês antes da surpresa até 12,
24 e 36 meses depois, contra a surpresa, com 12 variações mensais anteriores da própria variável, 6 mudanças
anteriores da Selic e a inflação de 12 meses, o dólar e a atividade dos 12 meses antes. A página mostra o efeito por
surpresa de 0,25 ponto. Preços aos 36 meses, atividade e dólar aos 24.

**Dólar no dia do Copom.** Variação do dólar (série diária) do dia da reunião para o dia útil seguinte, contra a
surpresa do Focus: −0,74% por ponto de surpresa, com margem de ±1,46. Depois das surpresas para cima, caiu em 50%
das vezes.

**Países.** Juro acima da inflação de 2010 a 2024: média da taxa básica de cada ano menos a inflação do ano, nos 37
países com todos os anos (a zona do euro fica de fora, por não ser um país). Japão e Croácia não têm todos os anos.

## Cuidados

- **O teste das surpresas muda com a forma da conta.** Com controles mais simples (só a variação dos 12 meses
  anteriores, a inflação e a Selic do mês anterior), a atividade passa da margem nas três medidas e os serviços em
  nenhuma. A página toma como certa só a direção e diz quantas medidas passam da margem na conta principal.
- **Poucas surpresas.** 14 para cima em vinte anos. Cinco foram em 2008 e em 2014, perto da crise mundial e da
  recessão que começou em 2014, e isso pesa na atividade.
- **Descontar o dólar pode tirar parte do efeito do juro**, se o juro alto for uma das razões de o dólar cair. No dia
  seguinte às surpresas, o dólar não reagiu de forma que dê para medir, mas a margem não exclui um efeito pequeno.
- **Associação não é causa.** O Banco Central sobe o juro quando a inflação sobe; nunca houve, no período, um Brasil
  sem essa reação para comparar.
