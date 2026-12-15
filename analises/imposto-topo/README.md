# O sistema de impostos favorece alguma classe social?

16/12/2026. Página: https://orcamentobrasileiro.com.br/analises/imposto-topo

Todos os números da página saem de `uv run analise-imposto-topo` e estão em [resultados.json](resultados.json).
A página não refaz conta nenhuma: só troca o formato (de fração para "de cada R$ 100", de salários mínimos para reais).

## As respostas

1. **O imposto de renda sobe até uns R$ 28 mil por mês e depois cai.** De cada R$ 100 recebidos em 2024, quem ganhou
   de R$ 21 mil a R$ 28 mil por mês pagou R$ 11,40 de imposto de renda (1,4 milhão de declarações). Quem ganhou mais
   de R$ 452 mil por mês pagou R$ 4,51 (44.776 declarações, renda média de R$ 1,69 milhão por mês). Pela declaração
   sozinha, sem o imposto descontado direto nas aplicações, o topo pagou R$ 2,11.
2. **O motivo é a renda isenta.** Ela é R$ 15,71 de cada R$ 100 para quem ganha de R$ 4 mil a R$ 7 mil, R$ 31,76 para
   quem ganha de R$ 21 mil a R$ 28 mil e R$ 77,50 no topo, onde R$ 38,97 são lucro de empresa pago ao dono.
3. **Mesma renda, com e sem lucro de empresa.** Entre quem ganha de R$ 14 mil a R$ 21 mil por mês, quem recebeu lucro
   de empresa pagou R$ 5,29 de cada R$ 100; quem não recebeu, R$ 12,81. Quem recebeu paga menos em todas as faixas.
4. **Por tipo de trabalho.** Empregado de empresa privada: R$ 8,65 de cada R$ 100. Servidor federal: R$ 13,07. Dono
   de empresa: R$ 3,50. MEI: R$ 1,25. Homens R$ 7,14, mulheres R$ 7,26.
5. **Contando o imposto da empresa.** Se a empresa pagou 15% do lucro antes de distribuí-lo, o topo entrega R$ 10,68
   de cada R$ 100 (imposto de renda, INSS e o da empresa) e quem ganha de R$ 21 mil a R$ 28 mil, R$ 17,42. Se toda
   empresa tivesse pago 34%, R$ 20,50 e R$ 21,06.
6. **Somando o consumo.** Com no máximo R$ 6,70 de imposto no consumo (o das famílias mais ricas da POF), o topo
   entrega no máximo R$ 11,24 sem contar a empresa, R$ 17,38 se ela pagou 15% e R$ 27,20 se pagou 34%. A família mais
   pobre da POF entrega R$ 19,90.
7. **O mínimo de 2026**, sem a redução do art. 16-B, levaria o topo a no máximo R$ 7,62 de cada R$ 100.

## Como refazer

De dentro de `pipeline/`, com o [uv](https://docs.astral.sh/uv/):

```bash
uv run analise-imposto-topo              # baixa a planilha da Receita (19 MB) e roda
uv run analise-imposto-topo --sem-baixar # roda com os insumos guardados aqui, sem rede
```

Os insumos são pequenos e ficam neste repositório, em [insumos.json](insumos.json) (78 KB): as tabelas da Receita já
somadas por faixa, tipo de trabalho, profissão e sexo. A planilha original fica em
`data/raw/receita-federal/grandes-numeros-irpf-2025-ac2024.xlsx` depois do primeiro download. O site da Receita às
vezes entrega o arquivo cortado; o comando baixa de novo até ele abrir.

## De onde vêm os números

- **Receita Federal, Grandes Números do IRPF 2025, ano-calendário 2024, Tabelas**:
  https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/estudos/imposto-de-renda/estudos-por-ano/grandes-numeros-do-IRPF-2008-a-2025
  Usamos as tabelas 8 (por faixa de renda total), 9 (a mesma, só quem recebeu lucros e dividendos ou retiradas de
  sócio de microempresa), 15 (por natureza da ocupação), 16 (por ocupação principal) e 3 (por sexo), somando
  formulário e estado. A metodologia da Receita está no arquivo "Metadados" da mesma página.
- **IBGE, POF 2017–2018, microdados**: dois números, guardados em `POF` no comando. O imposto no consumo das famílias
  com mais de R$ 23.850 por mês (6,7% da renda) e o total de impostos da família com até R$ 1.908 por mês (19,9%).
  Vêm do estudo 4 da formalização das leis em Lean (`docs/analises-lean`, `Analises/Grupos.lean`), que lê os
  microdados e confere com as tabelas do IBGE.

## As contas, uma a uma

**Renda.** Tributável + tributação exclusiva + isenta, como a Receita define a faixa da Tabela 8. "Por mês" = o ano
dividido por 12. As faixas são em salários mínimos de 2024 (R$ 1.412); o comando confere que a renda média de cada
faixa cai dentro dos limites dela.

**Imposto de renda.** O imposto devido na declaração mais uma estimativa do imposto retido na fonte sobre a tributação
exclusiva, que a tabela não traz: o 13º com a alíquota média dos rendimentos tributáveis do grupo; o resto
(aplicações, ganho de capital, participação nos lucros, juros sobre capital próprio) com 15%, a menor alíquota das
aplicações. A coluna `ir_declaracao` traz só o da declaração.

**Lucro de empresa.** Lucros e dividendos + rendimentos de sócio ou titular de microempresa ou empresa de pequeno
porte (as duas linhas isentas da declaração).

**Mesma faixa, com e sem.** "Com" é a Tabela 9; "sem" é a Tabela 8 menos a 9, faixa por faixa, a partir de 10
salários mínimos por mês.

**Imposto da empresa.** Se a empresa pagou a fração `e` do lucro, para cada R$ 1 de dividendo ela pagou `e / (1 − e)`.
Somamos isso ao imposto e à renda (a renda passa a ser contada antes do imposto da empresa). Dois casos: 15% e 34%
(IRPJ com adicional + CSLL no lucro real). A Receita não publica quanto as empresas de cada faixa pagaram.

**Somando o consumo.** Soma simples do imposto no consumo da faixa mais alta da POF à conta de cima. É um teto: quem
ganha mais gasta uma parte menor da renda.

**O mínimo de 2026.** Lei 9.250, art. 16-A: alíquota de 0 a 10% (10% a partir de R$ 1,2 milhão no ano) sobre a renda
sem poupança, herança e ganho de capital, menos o que a pessoa já pagou. Usamos a alíquota do começo da faixa e não
aplicamos a redução do art. 16-B (que desconta o que a empresa pagou acima de 34%), por isso é o máximo.

**Profissões.** As 15 com maior renda média entre as que têm pelo menos 5.000 declarações (Tabela 16). Tipos de
trabalho: todos com pelo menos 100 mil declarações (Tabela 15).

## A mesma conta em Lean

O estudo 5 da formalização das leis em Lean (`docs/analises-lean/Analises/Topo.lean`, PR #287) refaz as contas da
Tabela 8 e prova cada número da página por faixa, o caso da empresa e a soma com o consumo. As leis estão no pacote
público [legislacao-tributaria-em-lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean).

## Cuidados

- **Declarante não é família.** A Receita conta declarações; a POF conta famílias. Por isso a comparação com o mais
  pobre usa a POF dos dois lados do consumo e só o imposto de renda da Receita.
- **Quem não declara não aparece.** A maioria dos mais pobres não entrega declaração. A faixa "até meio salário"
  junta quem declara por ter bens, com renda quase zero.
- **Cor ou raça não dá.** A declaração não pergunta, e a Receita não publica microdados, só tabelas por faixa, sexo,
  idade, estado, cidade, ocupação e natureza da ocupação.
- **Sigilo.** Em 3 linhas da Tabela 8 (Simplificado, Acre e Amapá, faixas de 240 a 320 e acima de 320) a Receita
  troca o número de declarantes por "x". Os valores em reais entram; as contagens ficam um pouco menores.
- **Estimativas.** O imposto retido na fonte e o imposto da empresa não estão na tabela.
