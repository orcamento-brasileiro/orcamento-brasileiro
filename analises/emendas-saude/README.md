# O dinheiro das emendas de saúde constrói posto novo ou mantém o que já existe?

30/11/2026. Página: https://orcamentobrasileiro.com.br/analises/emendas-saude

## A resposta

Mantém o que já existe. Em 2024, de cada R$ 100 de emenda de saúde, R$ 94 foram "incremento": reforço do dinheiro que
paga o funcionamento de postos e hospitais. Em 2016 eram R$ 37. Em reais, o equipamento ficou no mesmo lugar (perto de
R$ 1,2 bilhão por ano), a obra caiu (de R$ 520 milhões para R$ 90 milhões) e todo o crescimento, de R$ 2,8 bilhões para
R$ 20 bilhões, foi para o funcionamento.

Os números exatos estão em [resultados.json](resultados.json); a página não refaz conta nenhuma.

## Dados

- **Propostas do Fundo Nacional de Saúde (FNS)**, https://consultafns.saude.gov.br/. Um POST para
  `recursos/proposta/planilha` com `{"sgUf", "ano", "tpEmenda"}` devolve a planilha de uma UF e um ano: cada proposta
  com o fundo que recebeu, o município, o objeto, o parlamentar e o valor pago. Usamos as individuais de 2016 a 2024
  e as de comissão de 2024 (as únicas que existem). São 270 planilhas, R$ 59 bilhões.
- **O que a prefeitura gastou com saúde em 2024**: despesa liquidada na função 10, do SICONFI, o mesmo número da
  página de cada cidade.
- **População**: a do site (IBGE).

## Como as contas são feitas

- **O valor de cada linha** é a parte paga da indicação de cada parlamentar: valor indicado × (valor pago ÷ valor da
  proposta).
- **Para quê.** O objeto da proposta em quatro grupos: *manter o que já funciona* (os objetos "INCREMENTO MAC", "PAP" e
  "PAB", que aumentam por um tempo o repasse federal de custeio), *equipamento*, *obra* (UBS, reforma, ampliação, CAPS,
  academia da saúde) e *outros* (quase só o "COVID-19" de 2020 e 2021).
- **Quem recebe.** O nome do fundo diz se é da prefeitura ou do governo do estado.
- **Quanto pesa.** A emenda paga ao fundo **municipal** em 2024, dividida pelo que a prefeitura gastou com saúde no
  ano. O fundo estadual fica fora: tem sede na capital, mas não é dinheiro da prefeitura da capital (com ele, Rio
  Branco apareceria com R$ 39 de cada R$ 100; sem ele, com R$ 4). "Cidade do meio" é a mediana.

- **A emenda soma ou substitui.** Para cada cidade, o gasto em saúde por morador e a emenda ao fundo municipal por
  morador, em média de 2015–17 e de 2022–24, em reais de 2024 (IPCA, média do ano). A inclinação da variação do gasto
  sobre a variação da emenda, comparando só cidades do mesmo estado e porte, é de 0,73 (erro-padrão 0,07): de cada
  R$ 100 a mais de emenda, R$ 73 a mais de gasto em saúde. Só pelo porte, 0,64. Saem os 1% de cada ponta da variação
  do gasto, que são erro de lançamento.
- **Mortalidade infantil.** Óbitos de menores de 1 ano por mil nascidos vivos (DATASUS, SIM e SINASC), em 2015–17 e
  2022–24, em cinco grupos de cidades pela emenda acumulada de 2016 a 2024 por morador. Os grupos são cortados dentro
  de cada porte, e os nascimentos e óbitos do grupo são somados. A queda fica entre 4% e 6% nos cinco grupos.

## Limites

- A mortalidade infantil é um indicador só, lento e que depende de muito mais do que o gasto. A comparação entre
  grupos não é causa: mostra que não há queda maior onde houve mais emenda, não que a emenda não serviu. A pandemia
  cai no meio dos dois períodos.
- Medimos o gasto total da prefeitura, não o repasse regular do SUS. Saber se o repasse sem emenda encolheu pede o
  fundo a fundo de cada município, que esta análise não baixa.

- O ano da planilha é o da proposta, não o do pagamento. A prefeitura pode gastar a emenda no ano seguinte: a fatia
  compara dois tamanhos, não prova que a emenda pagou aquela despesa.
- As emendas de bancada e as de relator não estão nas planilhas.
- Em 2024 entram as emendas de comissão (R$ 7,7 bilhões), que não existiam nos anos anteriores. Só com as individuais,
  a parte do funcionamento em 2024 é de R$ 91 de cada R$ 100, não R$ 94.
- R$ 28 milhões ficaram sem cidade reconhecida.
- Não medimos o que a prefeitura fez com o dinheiro nem se o atendimento mudou.

## Como refazer

De dentro de `pipeline/`, com o [uv](https://docs.astral.sh/uv/):

```bash
uv run fns                     # baixa as 270 planilhas do FNS para data/raw/fns (cerca de 2 horas)
uv run cidades                 # o gasto das prefeituras, se ainda não estiver gerado
uv run analise-emendas-saude   # segundos
```

O código: [fns.py](../../pipeline/src/orcamento_pipeline/fns.py) e
[analise_emendas_saude.py](../../pipeline/src/orcamento_pipeline/analise_emendas_saude.py).
