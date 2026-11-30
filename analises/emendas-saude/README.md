# O dinheiro das emendas de saúde constrói posto novo ou mantém o que já existe?

30/11/2026. Página: https://orcamentobrasileiro.com.br/analises/emendas-saude

Todos os números deste texto saem de `uv run analise-emendas-saude` e estão em [resultados.json](resultados.json). A
página não refaz conta nenhuma.

## As respostas

1. **Mantém o que já existe.** De cada R$ 100 de emenda de saúde, R$ 38 foram "incremento"
   (reforço do dinheiro que paga o funcionamento de postos e hospitais) em 2016 e R$ 95 em
   2024. Em reais, o equipamento ficou no mesmo lugar (R$ 1,3 bi em 2016,
   R$ 1,2 bi em 2024), a obra caiu (de R$ 524 mi para
   R$ 97 mi) e quase todo o crescimento, de R$ 2,9 bi para R$ 23,6 bi, foi para
   o funcionamento. Ao todo, R$ 97,6 bi de 2016 a 2024, para 5.566 cidades; R$ 84 de
   cada R$ 100 foram para o fundo de saúde da prefeitura.
2. **A emenda vem por cima do repasse normal do SUS.** De cada R$ 100 que as prefeituras receberam do SUS federal,
   R$ 5 vinham de emenda em 2016 e R$ 17 em 2024. Entre 2016–17 e
   2022–24, nas cidades que menos ganharam emenda o repasse normal subiu R$ 131 por morador; nas que
   mais ganharam, R$ 125. Em regressão (mesmo estado e porte), cada R$ 1 a mais de emenda vem com
   R$ -0,07 de repasse normal (ep 0,03) e R$ 0,93 de SUS federal no total.
3. **A prefeitura gasta mais com saúde.** Cada R$ 1 a mais de emenda vem com R$ 0,73 a mais de gasto em
   saúde (mesmo estado e porte; ep 0,06). Nos grupos: emenda -7 e gasto +576 por morador nas que
   menos ganharam; emenda +173 e gasto +721 nas que mais ganharam.
4. **A saúde não melhorou mais onde chegou mais emenda.** Entre cidades do mesmo porte que partiam do mesmo nível:

| Indicador | metade com menos emenda | metade com mais emenda | por R$ 100 de emenda por morador | antes da pandemia (menos contra mais) |
|---|---|---|---|---|
| internações sensíveis à atenção primária (por mil moradores) | 10,1 → 9,4 | 10,8 → 10,5 | 0,09 (ep 0,03) | 10,1 → 9,8 contra 10,9 → 10,8 |
| grávidas com 7 consultas de pré-natal ou mais (%) | 69,9 → 78,5 | 67,4 → 76,8 | -0,01 (ep 0,05) | 69,1 → 73,5 contra 66,9 → 71,3 |
| pré-natal começado no 1º trimestre (%) | 81,1 → 85,9 | 79,8 → 85,0 | -0,01 (ep 0,05) | 80,2 → 82,7 contra 80,0 → 82,1 |
| mortalidade infantil (por mil nascidos) | 12,3 → 11,4 | 12,6 → 12,3 | 0,05 (ep 0,03) | 12,5 → 12,1 contra 12,5 → 12,4 |

   O pré-natal melhorou igual. As internações evitáveis e a mortalidade infantil caíram menos onde chegou mais emenda.
   Uma explicação possível, não testada: boa parte da emenda é "incremento MAC", que paga hospital, e hospital com mais
   dinheiro costuma internar mais.

## Dados

- **Propostas do Fundo Nacional de Saúde (FNS)**, https://consultafns.saude.gov.br/: POST em `recursos/proposta/planilha`
  com `{"sgUf", "ano", "tpEmenda"}`; os tipos de cada ano vêm de `recursos/proposta/tipos-emenda-por-ano`
  (INDIVIDUAL, BANCADA, BANCADA OBRIGATÓRIA, COMISSAO, RELATORIA). 945 planilhas de 2016 a 2024 (`uv run fns`).
- **Gasto da prefeitura com saúde** (despesa liquidada, função 10) e **repasse do SUS federal** (receita, DCA Anexo I-C)
  do SICONFI. A conta do repasse mudou duas vezes: 1.7.2.1.33 até 2017; 1.7.1.8.03/04 e 2.4.1.8.03/04 de 2018 a 2021;
  1.7.1.3 e 2.4.1.1 depois. Convênios ficam fora. O cache da DCA vem do release `dados-siconfi` (`uv run semente aplicar dca-ic`).
- **Internações** (SIH/SUS, arquivos RD do DATASUS, por cidade onde o paciente mora; só a primeira AIH de cada internação).
  Sensíveis à atenção primária: a lista da Portaria SAS/MS 221/2008, pelo diagnóstico principal.
- **Nascimentos** (SINASC: consultas de pré-natal e mês de início) e **óbitos de menores de 1 ano** (SIM), do DATASUS.
- **Inflação**: IPCA, média de cada ano, para pôr tudo em reais de 2024.

## Como as contas são feitas

- **O valor de cada linha do FNS** é a parte paga da indicação de cada parlamentar: valor indicado × (valor pago ÷ valor
  da proposta).
- **Quanto pesa** (2024): a emenda paga ao fundo **municipal** dividida pelo que a prefeitura gastou com saúde. O fundo
  estadual fica fora (tem sede na capital, mas não é da prefeitura). Na cidade do meio, R$ 9,1 de cada R$ 100.
- **Grupos**: quintos das cidades pela variação (ou pelo total) da emenda por morador, cortados dentro de cada estado e
  porte (ou só porte, nos indicadores). Saem os 1% de cada ponta da variação, que são erro de lançamento.
- **Mesmo ponto de partida**: dentro de cada porte, as cidades em dez faixas pelo nível do indicador em 2015–17; cada faixa
  dividida ao meio pela emenda acumulada de 2016 a 2024. Os nascimentos, óbitos e internações de cada metade são somados.
  A regressão da mesma pergunta (variação do indicador sobre a emenda, controlando o nível inicial, com efeito de estado e
  porte, pesada pelo denominador) dá a coluna "por R$ 100".
- **Antes da pandemia**: a mesma conta de 2015–16 para 2018–19, com a emenda de 2016 a 2019.

## Limites

- Nada disso é causa. A comparação mostra que onde chegou mais emenda os números não melhoraram mais, não o que teria
  acontecido sem ela. E não medimos fila, exame ou remédio.
- O ano da planilha do FNS é o da proposta; o do Portal e o da prefeitura, o do pagamento.
- Na cidade, a emenda vem por cima do repasse normal. No orçamento federal o dinheiro da saúde é um só: o que vai por
  emenda pode ter deixado de ir por outro caminho, para outro lugar.
- R$ 39 milhões ficaram sem cidade reconhecida.

## Como refazer

De dentro de `pipeline/`, com o [uv](https://docs.astral.sh/uv/):

```bash
uv run fns                        # as planilhas do FNS (horas, na primeira vez)
uv run semente aplicar dca-ic     # a receita das prefeituras (repasse do SUS)
uv run cidades                    # o gasto das prefeituras, se ainda não estiver gerado
uv run analise-emendas-saude      # baixa SINASC e SIH na primeira vez; depois, minutos
```

O código: [fns.py](../../pipeline/src/orcamento_pipeline/fns.py) e
[analise_emendas_saude.py](../../pipeline/src/orcamento_pipeline/analise_emendas_saude.py).
