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
| imposto das empresas no dono | R$ 27,40 | R$ 43,50 | R$ 25,80 | R$ 3,30 |
| imposto das empresas no preço | R$ 32,30 | R$ 47,10 | R$ 17,30 | R$ 3,30 |

- **O grosso vem do meio:** um quarto das famílias entrega R$ 43 a R$ 47 de cada R$ 100.
- **A base, sete em cada dez famílias, entrega menos de um terço:** R$ 27 a R$ 32.
- **Por família**, uma do alto entrega 26 vezes o que entrega uma da base (dono) ou 15 vezes (preço).
- Os royalties do petróleo e da mineração não saem do bolso das famílias.

**Depois do caminho entre os governos** (FPE, FPM, um quarto do ICMS, SUS, Fundeb…), a mistura
quase não muda. A saúde e a educação de cada governo são pagas com o dinheiro desse governo:

| quem gasta | dono: base / meio / alto | preço: base / meio / alto |
|---|---|---|
| União (R$ 1,88 tri) | 25,0 / 44,5 / 27,3 | 31,3 / 49,1 / 16,4 |
| estados (R$ 1,07 tri) | 31,4 / 43,4 / 22,4 | 34,3 / 45,6 / 17,3 |
| prefeituras (R$ 1,24 tri) | 28,0 / 42,3 / 25,8 | 32,3 / 45,4 / 18,4 |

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
