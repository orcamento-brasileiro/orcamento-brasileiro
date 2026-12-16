# O sistema de impostos favorece alguma classe social?

16/12/2026. Página: https://orcamentobrasileiro.com.br/analises/imposto-topo

Todos os números da página saem de `uv run analise-imposto-topo` e estão em [resultados.json](resultados.json).
A página não refaz conta nenhuma: só troca o formato (de fração para "de cada R$ 100", de salários mínimos para reais).
A parte "de onde vem o dinheiro público" também está provada em Lean: [QuemFinancia.lean](QuemFinancia.lean).

Todos os dados usados, os brutos incluídos, estão no espelho do projeto, numa pasta por versão: o endereço está em
[espelho.json](espelho.json).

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
6. **Somando o consumo.** Com no máximo R$ 5,60 de imposto no consumo (o das famílias da faixa de cima da POF
   2024-2025, mais de R$ 37.950 por mês), o topo entrega no máximo R$ 10,14 sem contar a empresa, R$ 16,28 se ela pagou
   15% e R$ 26,10 se pagou 34%. A família mais pobre da POF (até R$ 3.036 por mês) entrega R$ 18,80.
7. **O mínimo de 2026**, sem a redução do art. 16-B, levaria o topo a no máximo R$ 7,62 de cada R$ 100.
8. **De onde vem o dinheiro público.** Dos R$ 4,22 trilhões que União, estados e prefeituras arrecadaram em 2025, o meio
   (famílias de R$ 9.108 a R$ 37.950 por mês, 27,2 de cada 100) entrega R$ 42,90 a R$ 46,80 de cada R$ 100. Detalhes
   abaixo.

## De onde vem o dinheiro público

É só a ida: o dinheiro volta para as famílias como saúde, escola, aposentadoria e Bolsa Família. Quanto volta para cada
grupo está logo abaixo, em "E o que volta?".

As famílias estão em três grupos, pela renda da família em salários mínimos (POF 2024-2025; o salário mínimo era
R$ 1.518):

| grupo | renda da família por mês | de cada 100 famílias |
|---|---|---|
| base | até 6 salários mínimos (R$ 9.108) | 70,2 |
| meio | de 6 a 25 | 27,2 |
| alto | mais de 25 (R$ 37.950) | 2,6 |

**De cada R$ 100 arrecadados em 2025**, quanto saiu de cada grupo. O imposto das empresas (IRPJ, CSLL, remessas ao
exterior) vai em dois casos, porque nem a lei nem os dados dizem quem paga no fim:

| | base | meio | alto | royalties |
|---|---|---|---|---|
| imposto das empresas no dono | R$ 25,90 | R$ 42,90 | R$ 27,80 | R$ 3,30 |
| imposto das empresas no preço | R$ 31,20 | R$ 46,80 | R$ 18,70 | R$ 3,30 |

- **O grosso vem do meio:** um quarto das famílias entrega R$ 43 a R$ 47 de cada R$ 100.
- **A base, sete em cada dez famílias, entrega menos de um terço:** R$ 26 a R$ 31.
- **Por família**, uma do alto entrega 29 vezes o que entrega uma da base (dono) ou 16 vezes (preço).
- Os royalties do petróleo e da mineração não saem do bolso das famílias.

**Depois do caminho entre os governos** (FPE, FPM, um quarto do ICMS, SUS, Fundeb…), a mistura quase não muda. A
saúde e a educação de cada governo são pagas com o dinheiro desse governo:

| quem gasta | dono: base / meio / alto | preço: base / meio / alto |
|---|---|---|
| União (R$ 1,88 tri) | 23,7 / 44,0 / 29,2 | 30,4 / 49,0 / 17,4 |
| estados (R$ 1,07 tri) | 29,9 / 42,9 / 24,4 | 33,1 / 45,2 / 18,9 |
| prefeituras (R$ 1,24 tri) | 26,4 / 41,7 / 28,0 | 30,9 / 45,0 / 20,1 |

### A conta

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

As chaves da Receita estão em faixas de renda da pessoa; a POF, em faixas de renda da família. Os microdados da POF
dizem em que família moram as pessoas de cada faixa (`pof_moradia.py`), e a chave da Receita é passada às famílias
por essa tabela. Depois, o dinheiro passa pelo caminho dos impostos: cada repasse sai do imposto que a lei manda (FPE e
FPM do imposto de renda e do IPI, cota do ICMS do ICMS…) ou, quando não há regra, do caixa geral de quem repassa, em
proporção.

A conta está em `pipeline/src/orcamento_pipeline/quem_financia.py`, com frações exatas, e de novo em Lean, em
[QuemFinancia.lean](QuemFinancia.lean). Os dados do Lean são gerados por [gera_lean.py](gera_lean.py) a partir de
`insumos.json`, e o script confere que os números dos teoremas são os de `resultados.json`.

## E o que volta?

Em 2025, União, estados e prefeituras gastaram R$ 3,08 trilhões com coisas que dá para saber que família recebe:
aposentadorias e pensões (INSS, servidores e militares), BPC, Bolsa Família, seguro-desemprego e abono, SUS e escola
pública de cada nível. De cada R$ 100 disso, R$ 60,20 foram para a base, R$ 34,30 para o meio e R$ 5,50 para o alto.

| Por família, por mês | Entrega em impostos | Recebe de volta |
|---|---|---|
| Base (até R$ 9.108) | R$ 1.634 a R$ 1.966 | R$ 2.766 |
| Meio (R$ 9.108 a R$ 37.950) | R$ 6.975 a R$ 7.605 | R$ 4.057 |
| Alto (mais de R$ 37.950) | R$ 32.262 a R$ 48.069 | R$ 6.952 |

O que entra na ida e não volta aqui (R$ 4,22 trilhões menos R$ 3,08 trilhões, sem contar o que o governo pega
emprestado) são juros da dívida, polícia, Justiça, estradas, administração e o salário de quem está na ativa: serve a
todos, ou a quem não dá para saber.

### A conta

1. **Quanto foi gasto.** As contas anuais de 2025 entregues ao Tesouro (SICONFI, DCA, Anexo I-E, despesa empenhada
   por função e subfunção) da União, dos 27 estados e de 5.510 prefeituras, e os inativos e pensões militares
   (Portal da Transparência, `pipeline/referencia/defesa.json`). Para não contar o SUS duas vezes, o dinheiro que a
   União passou a estados e prefeituras para a saúde (R$ 164 bi) e os estados às prefeituras (R$ 23 bi), lido nas
   receitas de quem recebe (Anexo I-C), sai da conta. Da educação básica sem nível sai o FNDE repassado (R$ 8 bi), que
   também aparece em quem recebe.
2. **Como se divide.** Os microdados da POF 2024-2025 ([pof_volta.py](pof_volta.py)): os benefícios, pelo valor que as
   pessoas de cada faixa dizem receber; a escola pública e o SUS, por quantas pessoas de cada faixa os usaram sem pagar
   (forma de aquisição 7, "doado ou fornecido pelo governo"; os códigos de saúde estão em
   [pof_saude_codigos.json](pof_saude_codigos.json)). A POF só dá a divisão; o total é o das contas.
3. **A educação sem nível** (merenda, transporte, administração: R$ 119 bi) vai para creche, fundamental e médio, na
   proporção do gasto de cada um. Os R$ 149 bi de educação em outras subfunções ficam fora.

A conta está em `pipeline/src/orcamento_pipeline/volta.py` e de novo em [QuemFinancia.lean](QuemFinancia.lean), na
parte "E o que volta?" (teoremas `volta_total`, `volta_grupos`, `volta_itens` e `por_familia_mes`).

## E se o imposto de renda continuasse subindo?

A Constituição diz que o imposto de renda segue o critério da progressividade (art. 153, § 2º, I). Nos dados, de 3
salários mínimos até o pico (R$ 21 mil a R$ 28 mil por mês), cada vez que a renda dobra o imposto de renda sobe uns
R$ 3,90 de cada R$ 100; depois cai até R$ 4,50 no topo. Com a renda de 2024 (a última que a Receita publicou) e o gasto de 2025:

| Se… | Pagam mais | Entraria por ano | Perto do SUS (R$ 594 bi) | Perto da segurança (R$ 171 bi) |
|---|---|---|---|---|
| A regra de 2026 (já é lei) | 295.489 | R$ 42 bi | 7% | 25% |
| O topo paga como o pico, R$ 11,40 | 44.776 | R$ 62 bi | 11% | 37% |
| Ninguém acima do pico paga menos que R$ 11,40 | 2,6 milhões | R$ 110 bi | 19% | 65% |
| Continua subindo, na metade do ritmo | 2,6 milhões | R$ 280 bi | 47% | 1,6 vezes |
| Continua subindo, no mesmo ritmo (até 27,5%) | 2,6 milhões | R$ 382 bi | 64% | 2,2 vezes |

Só o topo no pico dá uns R$ 116 mil por mês de cada uma das 44.776 pessoas (renda média de R$ 1,7 milhão): o que as
famílias da base (até 6 salários mínimos) pagam de imposto em 2,6 a 3,2 milhões de famílias, ou 59 a 71 famílias por
pessoa do topo.

### A conta

`pipeline/src/orcamento_pipeline/progressivo.py`. O ritmo é uma reta de mínimos quadrados da alíquota de imposto de renda
de cada faixa da Receita contra log2 da renda média, de 3 salários mínimos até o pico. Em cada cenário, a alíquota de
cada faixa acima do pico vira max(hoje, alvo), com teto de 27,5%; o extra é (alvo − hoje) × renda da faixa. A regra de
2026 é o imposto mínimo sem a redução pelo que a empresa pagou. Segurança pública é a função 06 da DCA de 2025 da União,
dos estados e das prefeituras (a parte que a União repassa pode contar duas vezes). As famílias da base e quanto cada
uma paga vêm de "De onde vem o dinheiro público".

E em obras: o dinheiro a mais de cada cenário dividido pelo que falta pagar nas 4.215 obras federais paradas (TCU,
abril de 2026: R$ 8,2 bi), pelo gasto de 2025 com saneamento (função 17, R$ 34,2 bi) e com estradas (subfunção 782,
R$ 67,2 bi). No cenário do topo, quantas UBS de porte I (Ministério da Saúde, média das cinco regiões: R$ 1,92 milhão)
ou creches tipo 2 do FNDE (R$ 3,5 milhões, 188 crianças) dá para construir. O investimento das empresas estaduais de
água e esgoto não está na DCA.

## Como refazer

De dentro de `pipeline/`, com o [uv](https://docs.astral.sh/uv/):

```bash
uv run analise-imposto-topo              # baixa a planilha da Receita (19 MB) e a arrecadação de 2025, e roda
uv run analise-imposto-topo --sem-baixar # roda com os insumos guardados aqui, sem rede
uv run analise-imposto-topo --publicar   # envia fontes, insumos e resultados ao espelho (pasta nova por versão)
```

Os insumos ficam neste repositório, em [insumos.json](insumos.json): as tabelas da Receita já somadas por faixa, tipo
de trabalho, profissão e sexo, o imposto retido na fonte de 2025, a POF e o caminho dos impostos. A planilha original
fica em `data/raw/receita-federal/grandes-numeros-irpf-2025-ac2024.xlsx` depois do primeiro download. O site da
Receita às vezes entrega o arquivo cortado; o comando baixa de novo até ele abrir.

A POF entra já resumida, em [pof-2024-2025.json](pof-2024-2025.json). Para refazê-la, baixe do servidor do IBGE
(`https://ftp.ibge.gov.br/Orcamentos_Familiares/Pesquisa_de_Orcamentos_Familiares_2024_2025/`) os dois zip dos
Primeiros Resultados (`Despesas_Brasil_e_situacao_do_domicilio_XLSX.zip` e
`Rendimentos_Brasil_e_situacao_do_domicilio_XLSX.zip`) e os microdados (`Microdados/Dados_20261127.zip`, 144 MB), ou
pegue tudo no espelho, e rode da raiz do repositório:

```bash
uv run --script analises/imposto-topo/pof_2024_2025.py Despesas.zip Rendimentos.zip Familias.lean
python3 -I analises/imposto-topo/pof_moradia.py Dados_20261127.zip
python3 -I analises/imposto-topo/pof_volta.py Dados_20261127.zip
python3 -I analises/imposto-topo/gera_lean.py
cd analises/imposto-topo && lean QuemFinancia.lean   # Lean 4.37, sem Mathlib
```

`Familias.lean` é o estudo das famílias de `docs/analises-lean` (PR #287): dele vem só a carga de imposto de cada um
dos 132 gastos.

## De onde vêm os números

- **Receita Federal, Grandes Números do IRPF 2025, ano-calendário 2024, Tabelas**:
  https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/estudos/imposto-de-renda/estudos-por-ano/grandes-numeros-do-IRPF-2008-a-2025
  Usamos as tabelas 8 (por faixa de renda total), 9 (a mesma, só quem recebeu lucros e dividendos ou retiradas de
  sócio de microempresa), 15 (por natureza da ocupação), 16 (por ocupação principal) e 3 (por sexo), somando
  formulário e estado. A metodologia da Receita está no arquivo "Metadados" da mesma página.
- **Receita Federal, arrecadação por estado** (dados abertos, `arrecadacao-estado.csv`): o imposto de renda retido na
  fonte de 2025, separado em salários, aplicações e remessas ao exterior.
- **IBGE, POF 2024–2025** (coleta de nov/2024 a nov/2025, publicada em 27/11/2026): tabelas 1.1.1, 1.1.7 e 2.1.1 e
  os microdados, em `pof-2024-2025.json`. Dela vêm o imposto no consumo das famílias com mais de R$ 37.950 por mês
  (5,6% da renda), o total de impostos da família com até R$ 3.036 por mês (18,8%) e, para "de onde vem o dinheiro público",
  o número de famílias, a renda, o INSS e o imposto no preço do que cada faixa compra. A carga de imposto de cada um
  dos 132 gastos é a do estudo das famílias (`Analises/Familias.lean` em `docs/analises-lean`).
- **Tesouro Nacional e SICONFI**: quanto entrou de cada imposto em 2025 e o caminho entre os governos, em
  `pipeline/referencia/caminho-impostos.json` (o mesmo da página /impostos).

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
Tabela 8 e prova cada número da página por faixa e o caso da empresa. A soma com o consumo, lá, ainda usa a POF
2017–2018 (19,9% e 6,7%); aqui, a POF 2024–2025. As leis estão no pacote público
[legislacao-tributaria-em-lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean).

"De onde vem o dinheiro público" está provado aqui mesmo, em [QuemFinancia.lean](QuemFinancia.lean) (Lean 4.37, sem Mathlib,
nenhum `sorry`).

## Cuidados

- **A volta não é toda a volta.** Aposentadoria e pensão contam como volta, mas são em parte o que a pessoa pagou de
  INSS. A POF deixa de ver parte dos benefícios e quase não vê o topo; o valor que ela imputa à escola e ao SUS sobe
  com a renda, por isso a divisão usa quantas pessoas usaram, não esse valor. A DCA de 2025 falta para 60 de 5.597
  entes. O gasto é o empenhado.

- **Declarante não é família.** A Receita conta declarações; a POF conta famílias. Por isso a comparação com o mais
  pobre usa a POF dos dois lados do consumo e só o imposto de renda da Receita.
- **Quem não declara não aparece.** A maioria dos mais pobres não entrega declaração. A faixa "até meio salário"
  junta quem declara por ter bens, com renda quase zero.
- **Cor ou raça não dá.** A declaração não pergunta, e a Receita não publica microdados, só tabelas por faixa, sexo,
  idade, estado, cidade, ocupação e natureza da ocupação.
- **Sigilo.** Em 3 linhas da Tabela 8 (Simplificado, Acre e Amapá, faixas de 240 a 320 e acima de 320) a Receita
  troca o número de declarantes por "x". Os valores em reais entram; as contagens ficam um pouco menores.
- **Estimativas.** O imposto retido na fonte e o imposto da empresa não estão na tabela.
- **A POF quase não vê o topo:** a renda média das famílias de cima é R$ 68 mil por mês; na Receita, quem ganha mais
  de R$ 452 mil por mês tem média de R$ 1,7 milhão. Por isso, em "de onde vem o dinheiro público", o imposto de renda e o
  lucro de empresa vêm da Receita, não da POF.
- **Pessoa e família.** Uma pessoa que ganha 15 salários mínimos, casada com alguém que ganha outros 15, mora numa
  família do alto. Quem ganha de 10 a 15 salários mínimos mora em 18% dos casos numa família do alto. Com cada pessoa
  na própria faixa, o alto daria R$ 1,40 a R$ 2 a menos (teorema `sem_moradia`). Acima de 30 salários mínimos a POF
  tem poucas pessoas: vão todas para o alto, porque a família ganha pelo menos o que a pessoa ganha.
- **O imposto no consumo** vai todo para as famílias, pela parte de cada uma no consumo, mesmo a parte paga por
  empresas, governo e investimento. A chave supõe nota fiscal em tudo, o que pesa mais na base.
- **O INSS** vai todo para quem trabalha, pelo INSS que a família paga, inclusive a parte do patrão: os dados do
  caminho não separam a parte do patrão.
- **Patrimônio e taxas** vão pela renda: a POF não separa IPTU e IPVA do imposto de renda.
- Os valores de "de onde vem" são proporções: os reais por família que sairiam desta conta não são a carga de cada
  família, porque o total inclui imposto que não passa pela renda medida na POF.
