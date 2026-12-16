# Quem financia o Estado?

Estudo de 16/12/2026. De cada R$ 100 que União, estados e prefeituras arrecadaram em 2025
(R$ 4,22 trilhões), quanto saiu de cada faixa de renda das famílias, e quanto disso chega a cada
governo, que paga a saúde e a educação.

As contas estão provadas em Lean: [QuemFinancia.lean](QuemFinancia.lean).

## As respostas

As famílias estão em três grupos, pela renda da família em salários mínimos (POF 2017-2018):

| grupo | renda da família | de cada 100 famílias |
|---|---|---|
| base | até 6 salários mínimos | 73,8 |
| meio | de 6 a 25 | 23,8 |
| alto | mais de 25 | 2,5 |

**De cada R$ 100 arrecadado em 2025**, quanto saiu de cada grupo. O imposto das empresas (IRPJ, CSLL,
remessas ao exterior) vai em dois casos, porque nem a lei nem os dados dizem quem paga no fim:

| | base | meio | alto | royalties |
|---|---|---|---|---|
| imposto das empresas no dono | R$ 30,20 | R$ 40,00 | R$ 26,50 | R$ 3,30 |
| imposto das empresas no preço | R$ 35,50 | R$ 43,10 | R$ 18,10 | R$ 3,30 |

- **O grosso vem do meio:** um quarto das famílias entrega R$ 40 a R$ 43 de cada R$ 100.
- **A base, três quartos das famílias, entrega um terço:** R$ 30 a R$ 35.
- **Por família**, uma do alto entrega 26 vezes o que entrega uma da base (dono) ou 15 vezes (preço).
- Os royalties do petróleo e da mineração não saem do bolso das famílias.

**Depois do caminho entre os governos** (FPE, FPM, um quarto do ICMS, SUS, Fundeb…), a mistura
quase não muda. A saúde e a educação de cada governo são pagas com o dinheiro desse governo:

| quem gasta | dono: base / meio / alto | preço: base / meio / alto |
|---|---|---|
| União (R$ 1,88 tri) | 28,2 / 40,4 / 28,2 | 35,1 / 44,3 / 17,4 |
| estados (R$ 1,07 tri) | 33,9 / 40,3 / 23,0 | 37,0 / 42,1 / 18,0 |
| prefeituras (R$ 1,24 tri) | 30,4 / 39,3 / 26,3 | 35,0 / 42,0 / 19,1 |

## A conta

Cada imposto de 2025 é repartido entre as 7 faixas da POF por uma chave:

| imposto | chave | fonte da chave |
|---|---|---|
| ICMS, ISS, PIS/Cofins, IPI, importação, IOF, Cide | imposto no preço do que a família compra | POF |
| INSS, salário-educação | o INSS que a família paga | POF |
| imposto de renda das pessoas (declaração, salário, servidores) | imposto de renda de cada faixa | Receita |
| imposto de renda sobre aplicações | renda de aplicação | Receita |
| IRPJ, CSLL, remessas ao exterior | **dono:** lucro de empresa recebido; **preço:** consumo | Receita / POF |
| IPTU, IPVA, ITBI, herança, ITR, taxas, outras | a renda (suposição nossa) | POF |
| royalties | fora | |

Depois, o dinheiro passa pelo caminho dos impostos: cada repasse sai do imposto que a lei manda
(FPE e FPM do imposto de renda e do IPI, cota do ICMS do ICMS…) ou, quando não há regra, do caixa
geral de quem repassa, em proporção.

## Como refazer

Da raiz do repositório:

```bash
curl -O https://www.gov.br/receitafederal/dados/arrecadacao-estado.csv
python3 -I analises/quem-financia/gera_dados.py docs/analises-lean/Analises/Familias.lean arrecadacao-estado.csv
cd analises/quem-financia && lean QuemFinancia.lean   # Lean 4.37, sem Mathlib
```

`Familias.lean` é o estudo das famílias de `docs/analises-lean` (PR #287).

## Fontes

- Impostos de 2025 e o caminho entre os governos: `pipeline/referencia/caminho-impostos.json`
  (Tesouro, Resultado do Tesouro Nacional; SICONFI).
- Imposto de renda retido na fonte de 2025, por tipo: Receita, dados abertos `arrecadacao-estado.csv`.
- Faixas de quem declara: Receita, Grandes Números do IRPF 2025 (ano 2024), em
  `analises/imposto-topo/resultados.json`.
- Famílias: IBGE, POF 2017-2018 (tabelas 6715, 6974 e 6977), via `Familias.lean`.

## Cuidados

- **A POF quase não vê o topo**, e é de 2018: as faixas valem em salários mínimos, não em reais de
  hoje.
- **Pessoa e família.** A Receita conta pessoas; a POF, famílias. Uma pessoa com renda de 6 a 25
  salários mínimos pode morar numa família com mais de 25. Por isso a conta **subestima** a parte do
  alto.
- **O imposto no consumo** vai todo para as famílias, pela parte de cada uma no consumo, mesmo a
  parte paga por empresas, governo e investimento. A chave supõe nota fiscal em tudo, o que pesa mais
  na base.
- **O INSS** vai todo para quem trabalha, pelo INSS que a família paga, inclusive a parte do patrão.
  Os dados do caminho não separam a parte do patrão.
- **Patrimônio e taxas** vão pela renda: a POF não separa IPTU e IPVA do imposto de renda.
- Os valores são proporções: os reais por família que sairiam desta conta não são a carga de cada
  família, porque o total inclui imposto que não passa pela renda medida na POF.
