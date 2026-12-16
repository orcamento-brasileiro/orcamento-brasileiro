# Quem financia o Estado?

Estudo de 16/12/2026. De cada R$ 100 que União, estados e prefeituras arrecadaram em 2025
(R$ 4,22 trilhões), quanto saiu de cada faixa de renda das famílias, e quanto disso chega a cada
governo, que paga a saúde e a educação.

As contas estão provadas em Lean: [QuemFinancia.lean](QuemFinancia.lean).

## As respostas

As famílias estão em três grupos, pela renda da família em salários mínimos (POF 2024-2025; o
salário mínimo era R$ 1.518):

| grupo | renda da família | de cada 100 famílias |
|---|---|---|
| base | até 6 salários mínimos (R$ 9.108) | 70,2 |
| meio | de 6 a 25 | 27,2 |
| alto | mais de 25 (R$ 37.950) | 2,6 |

**De cada R$ 100 arrecadado em 2025**, quanto saiu de cada grupo. O imposto das empresas (IRPJ, CSLL,
remessas ao exterior) vai em dois casos, porque nem a lei nem os dados dizem quem paga no fim:

| | base | meio | alto | royalties |
|---|---|---|---|---|
| imposto das empresas no dono | R$ 25,90 | R$ 42,90 | R$ 27,80 | R$ 3,30 |
| imposto das empresas no preço | R$ 31,20 | R$ 46,80 | R$ 18,70 | R$ 3,30 |

- **O grosso vem do meio:** um quarto das famílias entrega R$ 43 a R$ 47 de cada R$ 100.
- **A base, sete em cada dez famílias, entrega menos de um terço:** R$ 26 a R$ 31.
- **Por família**, uma do alto entrega 29 vezes o que entrega uma da base (dono) ou 16 vezes (preço).
- Os royalties do petróleo e da mineração não saem do bolso das famílias.

**Depois do caminho entre os governos** (FPE, FPM, um quarto do ICMS, SUS, Fundeb…), a mistura
quase não muda. A saúde e a educação de cada governo são pagas com o dinheiro desse governo:

| quem gasta | dono: base / meio / alto | preço: base / meio / alto |
|---|---|---|
| União (R$ 1,88 tri) | 23,7 / 44,0 / 29,2 | 30,4 / 49,0 / 17,4 |
| estados (R$ 1,07 tri) | 29,9 / 42,9 / 24,4 | 33,1 / 45,2 / 18,9 |
| prefeituras (R$ 1,24 tri) | 26,4 / 41,7 / 28,0 | 30,9 / 45,0 / 20,1 |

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
uv run --script analises/quem-financia/pof_2024_2025.py Despesas.zip Rendimentos.zip docs/analises-lean/Analises/Familias.lean
python3 -I analises/quem-financia/pof_moradia.py Dados_20261127.zip   # microdados, 144 MB
python3 -I analises/quem-financia/gera_dados.py arrecadacao-estado.csv
cd analises/quem-financia && lean QuemFinancia.lean   # Lean 4.37, sem Mathlib
```

Os dois zip são os Primeiros Resultados da POF 2024-2025 no servidor do IBGE
(`Orcamentos_Familiares/Pesquisa_de_Orcamentos_Familiares_2024_2025/Primeiros_Resultados/xlsx/`).
`Familias.lean` é o estudo das famílias de `docs/analises-lean` (PR #287): dele vem só a carga de
imposto de cada um dos 132 gastos.

## Fontes

- Impostos de 2025 e o caminho entre os governos: `pipeline/referencia/caminho-impostos.json`
  (Tesouro, Resultado do Tesouro Nacional; SICONFI).
- Imposto de renda retido na fonte de 2025, por tipo: Receita, dados abertos `arrecadacao-estado.csv`.
- Faixas de quem declara: Receita, Grandes Números do IRPF 2025 (ano 2024), em
  `analises/imposto-topo/resultados.json`.
- Famílias: IBGE, POF 2024-2025 (coleta de nov/2024 a nov/2025, publicada em 27/11/2026), tabelas
  1.1.1, 1.1.7 e 2.1.1, em `pof-2024-2025.json`. A carga de imposto de cada gasto vem de `Familias.lean`.

## Cuidados

- **A POF quase não vê o topo:** a renda média das famílias de cima é R$ 68 mil por mês; na Receita,
  quem ganha mais de R$ 452 mil por mês tem média de R$ 1,7 milhão. Por isso o imposto de renda e o
  lucro de empresa vêm da Receita, não da POF.
- **Pessoa e família.** A Receita conta pessoas; a POF, famílias. Uma pessoa que ganha 15 salários
  mínimos, casada com alguém que ganha outros 15, mora numa família do alto. Os microdados da POF
  dizem onde moram as pessoas de cada faixa de renda (`pof_moradia.py`); quem ganha de 10 a 15
  salários mínimos, por exemplo, mora em 18% dos casos numa família do alto. Com cada pessoa na
  própria faixa, o alto daria R$ 1,40 a R$ 2 a menos (teorema `sem_moradia`). Acima de 30 salários
  mínimos a POF tem poucas pessoas: vão todas para o alto, porque a família ganha pelo menos o que
  a pessoa ganha.
- **O imposto no consumo** vai todo para as famílias, pela parte de cada uma no consumo, mesmo a
  parte paga por empresas, governo e investimento. A chave supõe nota fiscal em tudo, o que pesa mais
  na base.
- **O INSS** vai todo para quem trabalha, pelo INSS que a família paga, inclusive a parte do patrão.
  Os dados do caminho não separam a parte do patrão.
- **Patrimônio e taxas** vão pela renda: a POF não separa IPTU e IPVA do imposto de renda.
- Os valores são proporções: os reais por família que sairiam desta conta não são a carga de cada
  família, porque o total inclui imposto que não passa pela renda medida na POF.
