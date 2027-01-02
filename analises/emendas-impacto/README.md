# As emendas parlamentares deram certo?

Página: https://orcamento.com.br/analises/emendas-impacto

Desde 2014, o governo federal é obrigado a pagar boa parte das emendas. Contamos como elas nasceram, conferimos o que se
prometeu e comparamos cidades parecidas, antes e depois do dinheiro. Todos os números da página saem de
`uv run analise-emendas-impacto` e estão em [resultados.json](resultados.json). A página não refaz conta nenhuma.

## A resposta

1. **O dinheiro passou a sair.** De cada R$ 100 reservados para as emendas individuais, R$ 2,4 foram pagos no mesmo ano em
   2014 e R$ 82,1 em 2025. E chegou a quase todas as cidades.
2. **A rua pavimentada é o único ganho que resistiu**, e só nas cidades de até 20 mil moradores: de 4 a 5 moradores a mais
   em cada 100 (margem de 3,0 a 6,3).
3. **No resto, não achamos melhora que dê para ligar às emendas.** Ou não há diferença, ou ela já existia antes do dinheiro.
4. **Veio junto não é causou.** Prefeitura organizada pode conseguir mais emenda e também fazer mais obra.

## Como refazer

De dentro de `pipeline/`, com o [uv](https://docs.astral.sh/uv/):

```bash
uv run analise-emendas-impacto
```

Roda em segundos e não usa a rede. Lê:

| Arquivo | O que tem |
|---|---|
| [emendas.parquet](emendas.parquet) | O que cada prefeitura recebeu de emenda, por ano e área, em reais de 2024 |
| [cidades.parquet](cidades.parquet) | As medidas de cada cidade antes e depois, o tamanho, o IDHM, o PIB e as outras receitas da prefeitura |
| [pais.json](pais.json) | O orçamento federal por ano, as médias do país e quantas cidades receberam emenda |

São só somas por cidade: nenhum nome, CPF ou CNPJ. Para baixar tudo de novo das fontes e refazer os três arquivos (de 5 a
15 minutos, conforme o IBGE e o DATASUS respondem):

```bash
uv run analise-emendas-impacto --baixar
```

Esse caminho usa também dados que outros comandos do projeto já baixam (`orcamento`, `internacoes`, `cidades` e
`receitas`); a lista está no alto de
[analise_emendas_impacto_dados.py](../../pipeline/src/orcamento_pipeline/analise_emendas_impacto_dados.py). O teste
`pipeline/tests/test_analise_emendas_impacto.py` refaz o quadro das ruas por outro caminho e falha se o resultado deixar
de sustentar o que a página diz.

## A conta

Para cada medida, perguntamos: entre cidades parecidas, quanto ela mudou a mais para cada **R$ 100 de emenda a mais por
morador por ano**? A cidade do meio da fila recebeu R$ 140 por morador por ano.

- **Parecidas** quer dizer do mesmo estado e da mesma faixa de tamanho (até 5, 10, 20, 50, 100, 500 mil moradores e mais),
  descontando o ponto de partida, o ritmo que a cidade já tinha, a população, o IDHM de 2010 e o PIB por morador. É uma
  regressão linear com efeito fixo de grupo.
- **O dinheiro** é o que o Portal da Transparência registra como pago à prefeitura, de 2016 a 2023. Para rua, água, esgoto
  e ocupação, até 2021: o Censo foi em agosto de 2022.
- **Antes e depois:** mortalidade e consultas, 2011–2014 e 2022–2025; internações, 2015–2016 e 2023–2025; Ideb, 2011–2013
  e 2023–2025; PIB, 2013–2014 e 2022–2023; ocupados, 2013–2014 e 2020–2021; rua, água e esgoto, Censos de 2010 e 2022.
- **A margem**, entre parênteses, é um erro-padrão, calculado por região imediata do IBGE: cidades vizinhas não contam
  como informação independente. Uma diferença menor que duas margens não se distingue de zero.
- O 1% mais alto e o 1% mais baixo de cada medida são trazidos para o limite, para que um erro de registro não mande na conta.

| Medida | Diferença | Antes do dinheiro | Na mesma região | Cidades |
|---|---|---|---|---|
| Moradores em rua pavimentada, de cada 100 | +2,41 (0,27) | · | +2,14 (0,25) | 5.564 |
| Mortalidade infantil, por mil nascidos | +0,14 (0,17) | −0,16 (0,17) | +0,23 (0,16) | 5.563 |
| Internações que o posto evita, de cada 100 | +0,06 (0,12) | · | +0,07 (0,10) | 5.569 |
| Grávidas com 7 consultas ou mais, de cada 100 | +0,45 (0,16) | +0,64 (0,21) | +0,29 (0,12) | 5.563 |
| Ideb municipal, 1º ao 5º ano | +0,081 (0,015) | +0,019 (0,012) | +0,046 (0,012) | 4.103 |
| Ideb municipal, 6º ao 9º ano | +0,070 (0,022) | +0,057 (0,014) | +0,043 (0,018) | 2.019 |
| PIB, em % | +0,90 (0,57) | +0,03 (0,15) | −0,01 (0,50) | 5.563 |
| Pessoas ocupadas, em % | +1,33 (0,47) | +1,50 (0,65) | +0,82 (0,49) | 5.559 |
| Casas com água da rede, de cada 100 | +0,07 (0,22) | +0,74 (0,24) | −0,03 (0,22) | 5.506 |
| Casas com esgoto na rede, de cada 100 | +1,21 (0,48) | −0,43 (0,40) | +0,05 (0,46) | 5.506 |

**Antes do dinheiro** é a mesma conta com a mudança dos anos anteriores: se já dá diferença ali, a emenda não explica. Para o
Ideb do 1º ao 5º ano, o sinal aparece de 2013 a 2015, quando o dinheiro obrigatório mal tinha saído: +0,045 (0,011).
As internações não têm medida de bem antes. O Censo de 2000 não perguntou sobre a rua.

## A rua pavimentada

De cada 100 moradores, quantos a mais em rua pavimentada, para cada R$ 100 a mais por morador por ano:

| Teste | Diferença |
|---|---|
| Emenda de obra e Pix, 2016 a 2021 | +5,80 (0,70) |
| Emenda de saúde, 2016 a 2021 | +0,55 (0,44) |
| Emenda de obra de 2023 em diante, depois do Censo | −0,17 (0,16) |
| Descontando os outros dinheiros e o crescimento da cidade | +5,15 (0,66) |
| O mesmo, só entre cidades da mesma região | +4,19 (0,65) |
| Só cidades de até 20 mil moradores | +5,24 (0,68) |
| De 20 a 100 mil | +3,53 (2,51) |
| Mais de 100 mil | +2,10 (4,61) |

**Os outros dinheiros** são o FPM, o ICMS, os royalties, os empréstimos, os impostos da cidade, os convênios do estado, os
convênios da União de 2013 a 2015 e a receita de capital desses anos (Siconfi).

**Os cinco grupos da página** são as cidades de até 20 mil moradores. Em cada estado, juntamos as que partiram do mesmo
ponto em 2010 (dez faixas) e cortamos em cinco, da que menos à que mais recebeu emenda de obra:

| Grupo | Emenda de obra, R$ por morador por ano | Em rua pavimentada em 2010, de cada 100 | A mais em 2022 | Cidades |
|---|---|---|---|---|
| 1 | 3,9 | 72,9 | 10,2 | 807 |
| 2 | 12,1 | 73,2 | 10,8 | 707 |
| 3 | 20,8 | 72,9 | 12,1 | 714 |
| 4 | 32,5 | 73,4 | 12,1 | 707 |
| 5 | 66,9 | 72,9 | 14,9 | 773 |

Do menor ao maior grupo são 4,68 a mais, e sorteando as regiões de novo mil vezes dá de 3,0 a 6,3. Com 5, 8, 12, 15 ou 20
faixas de partida em vez de dez, dá de 4,4 a 4,9.

**A regra do IBGE mudou.** Em 2010 bastava um trecho pavimentado; em 2022, mais da metade da via. O IBGE
[não indica comparar os dois anos](https://biblioteca.ibge.gov.br/visualizacao/livros/liv102168.pdf) (p. 50).
Por isso não dizemos quanto o país avançou, só a diferença entre cidades.

**O custo** de R$ 14,5 a R$ 24,4 mil por morador a mais é o total de emenda de obra de 2016 a 2021 dividido pelos moradores a mais
que a conta aponta, nos dois lados da margem. Esse dinheiro também comprou praça, máquina e prédio.

## O peso das emendas no orçamento

| Ano | Emendas, R$ bi de 2024 | De cada R$ 100 que dava para escolher | Só as individuais | Pagas no mesmo ano, de cada R$ 100 reservados | Em obra e equipamento, de cada R$ 100 |
|---|---|---|---|---|---|
| 2014 | 10,8 | 4,0 | 4,0 | 2,4 | 90,3 |
| 2015 | 5,5 | 2,5 | 2,5 | 1,3 | 85,0 |
| 2016 | 10,8 | 5,3 | 5,3 | 27,3 | 76,8 |
| 2017 | 15,4 | 7,8 | 5,2 | 20,8 | 71,7 |
| 2018 | 15,6 | 7,5 | 5,6 | 47,7 | 60,6 |
| 2019 | 17,3 | 8,8 | 5,8 | 49,2 | 51,0 |
| 2020 | 45,7 | 28,2 | 7,3 | 58,6 | 44,8 |
| 2021 | 39,8 | 22,7 | 6,4 | 66,5 | 49,3 |
| 2022 | 27,8 | 15,9 | 6,7 | 63,7 | 47,4 |
| 2023 | 36,9 | 16,7 | 9,8 | 84,5 | 45,8 |
| 2024 | 44,9 | 19,4 | 10,7 | 80,5 | 39,2 |
| 2025 | 44,8 | 21,0 | 10,8 | 82,1 | 36,9 |

- **O que dava para escolher** é o gasto marcado no orçamento como emenda (RP 6 a 9) mais o que o governo decide (RP 2 e
  3). Conta o valor reservado (empenhado).
- **Só as individuais têm marca própria desde 2014.** A de bancada ganhou a sua em 2017; as de comissão e de relator, em
  2020. Antes disso elas existiam, misturadas ao resto. Por isso a comparação de ponta a ponta é a das individuais.
- **Ficou fora** o gasto que aconteceu uma vez só: Petrobras em 2019; auxílio emergencial, socorro aos estados, pandemia e
  crédito em 2020 e 2021; Campo de Marte em 2022. A lista está em `UMA_VEZ`.
- **Prefeituras:** do que a União reservou por escolha para elas, as emendas eram R$ 30,7 de cada R$ 100 em 2017 e R$ 69,1 em 2025.
  Sem contar o PAC como escolha do governo, 36,6 e 81,9.

## O que mais tentamos, e não está no comando

Estas contas foram feitas no estudo que deu origem à página, e nenhuma muda a resposta:

- comparar cidades vizinhas dos dois lados da divisa de estados;
- comparar cidades em que um deputado foi eleito por pouco com as que ficaram sem ele por pouco;
- usar só a parte da emenda que vem do tamanho da bancada de cada estado.

As três têm margem larga demais para achar um efeito pequeno.

## O que não dá para dizer

- **Que emenda não serve para nada.** Um ganho pequeno, ou de poucas pessoas, não aparece na média de uma cidade.
- **Que o mesmo dinheiro faria mais em outro lugar.** Não conseguimos responder, nem achamos quem tenha respondido.
- **Que a emenda causou a rua.** As duas coisas vieram juntas.
- **O efeito no país.** As notas, a saúde e a renda do Brasil mudaram por muitos motivos no mesmo período.
- **Nada sobre antes de 2014**, nem sobre o dinheiro que foi para estados e entidades.
- **Se houve desvio.** Aqui só medimos resultado.

## Fontes

- [SIOP](https://www1.siop.planejamento.gov.br/), orçamento federal por marcador de resultado primário e modalidade, 2014 a 2025.
- Portal da Transparência: as emendas pagas, por cidade, ano e área, como estão no explorador do site.
- IBGE, pelo [SIDRA](https://sidra.ibge.gov.br/): Censos de 2000, 2010 e 2022 (tabelas 1436, 1437, 3218, 3357, 6591, 6803 e
  6805), PIB dos municípios (5938), Cadastro Central de Empresas (6449) e população (1378, 4709 e 6579).
- DATASUS, pelo [Tabnet](http://tabnet.datasus.gov.br/): nascidos vivos (Sinasc) e mortes de menores de um ano (SIM), por
  cidade onde a mãe mora; internações (SIH).
- Inep: Ideb das redes municipais. Ipeadata: IDHM de 2010.
- Siconfi, Tesouro Nacional: as receitas das prefeituras.
- As leis e os relatórios citados na página estão ligados nela.
