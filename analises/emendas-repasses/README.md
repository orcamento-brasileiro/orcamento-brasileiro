# As emendas chegam às cidades pobres? E o dinheiro que o governo escolhe mandar?

Página: https://orcamento.com.br/analises/emendas-repasses

Seguimos o dinheiro federal que chegou às prefeituras de janeiro de 2022 a novembro de 2026 e comparamos pela renda de
cada cidade. Todos os números da página saem de `uv run analise-emendas-repasses` e estão em
[resultados.json](resultados.json). A página não refaz conta nenhuma.

## A resposta

As cidades foram postas em ordem de renda por pessoa e cortadas em cinco grupos com a mesma população. Se o dinheiro
fosse dividido igualmente por morador, cada grupo ficaria com R$ 20 de cada R$ 100.

| De cada R$ 100 | 1 (mais pobre) | 2 | 3 | 4 | 5 (mais rico) | Total, R$ bi |
|---|---|---|---|---|---|---|
| **Emendas** | **43,0** | 23,5 | 17,3 | 11,9 | 4,3 | 137,9 |
| **Escolha do governo** (convênios e obras) | **42,7** | 19,7 | 18,3 | 13,9 | 5,4 | 32,8 |
| Segue regra, sem o FPM | 50,5 | 20,3 | 12,0 | 9,7 | 7,6 | 458,4 |
| FPM, só 2025 | 31,7 | 23,3 | 22,1 | 16,7 | 6,3 | 171,3 |
| À parte: hospitais e especialistas do SUS | 10,1 | 16,1 | 20,9 | 23,6 | 29,2 | 212,1 |

1. **Dá empate.** A diferença entre os dois fica entre −1,3 e +2,4 reais (95% dos sorteios): não se distingue de zero.
2. **Entre cidades do mesmo estado e do mesmo tamanho, a vantagem quase some.** Para cada R$ 100 por morador da metade
   mais rica, a mais pobre recebeu R$ 113 das emendas e R$ 116 da escolha do governo.
3. **O empate vale para o período somado, não para cada ano.** As emendas ficam entre 42 e 45; a escolha do governo vai
   de 34 (2022, com pouco dinheiro) a 48 (2026).

## Como refazer

De dentro de `pipeline/`, com o [uv](https://docs.astral.sh/uv/):

```bash
uv run analise-emendas-repasses
```

Roda em segundos e não usa a rede. Lê:

| Arquivo | O que tem |
|---|---|
| [repasses.parquet](repasses.parquet) | Quanto cada cidade recebeu, por tipo de dinheiro, tipo de emenda, ano e quem recebeu (prefeitura ou entidade) |
| [cidades.parquet](cidades.parquet) | Moradores, renda, as outras seis medidas de pobreza e o FPM de 2025 de cada cidade |
| [carga.json](carga.json) | A data dos dados e o que ficou fora da conta |

São só somas por cidade: nenhum nome, CPF ou CNPJ. Para baixar tudo de novo das fontes e refazer os três arquivos (uns
2 minutos, um pedido por vez ao painel do TCU):

```bash
uv run analise-emendas-repasses --baixar
```

O painel do TCU é corrigido para trás: uma carga nova pode mudar um pouco os números. O teste
`pipeline/tests/test_analise_emendas_repasses.py` refaz as contas principais por outro caminho e falha se o resultado
deixar de sustentar o que a página diz.

## Os três dinheiros

O painel do TCU diz se o repasse é de emenda, de que ação do orçamento veio e por que forma foi pago. **A separação do
resto entre "o governo escolhe" e "segue regra" é nossa**, ação por ação. A lista inteira está em `ACOES`, em
[analise_emendas_repasses.py](../../pipeline/src/orcamento_pipeline/analise_emendas_repasses.py).

**Emendas.** Tudo o que o painel liga a uma emenda.

**O governo escolhe.**

- *Convênios.* A Lei de Responsabilidade Fiscal ([art. 25](https://www2.camara.leg.br/legin/fed/leicom/2000/leicomplementar-101-4-maio-2000-351480-normaatualizada-pl.html))
  chama de transferência voluntária a que não decorre de determinação constitucional ou legal, nem é destinada ao SUS.
- *Obras, ônibus e equipamentos*: PAC, creches, ônibus escolares, postos. A lei do PAC
  ([11.578/2007](https://www2.camara.leg.br/legin/fed/lei/2007/lei-11578-26-novembro-2007-564416-normaatualizada-pl.html))
  chama isso de transferência **obrigatória**. Mas o repasse depende de um termo de compromisso aprovado pela União, e é
  um comitê do próprio governo que trata das ações do programa
  ([Decreto 11.855/2023](https://www2.camara.leg.br/legin/fed/decret/2023/decreto-11855-26-dezembro-2023-795154-publicacaooriginal-170613-pe.html)).
  Por isso entra aqui. É leitura nossa.

**Segue regra.** A norma diz como dividir:

| Dinheiro | Como é dividido | Norma |
|---|---|---|
| Fundeb, a parte da União | valor por aluno | [Lei 14.113/2020](https://www2.camara.leg.br/legin/fed/lei/2020/lei-14113-25-dezembro-2020-790952-normaatualizada-pl.html), arts. 5º, 12 e 13 |
| Merenda e Dinheiro Direto na Escola | por aluno | [Lei 11.947/2009](https://www2.camara.leg.br/legin/fed/lei/2009/lei-11947-16-junho-2009-588910-normaatualizada-pl.html) |
| Transporte escolar | por aluno da área rural | [Lei 10.880/2004](https://www2.camara.leg.br/legin/fed/lei/2004/lei-10880-9-junho-2004-532613-normaatualizada-pl.html), art. 2º |
| Educação infantil | por criança matriculada | [Lei 12.722/2012](https://www2.camara.leg.br/legin/fed/lei/2012/lei-12722-3-outubro-2012-774306-publicacaooriginal-137757-pl.html) |
| Escola em Tempo Integral | por matrícula nova | [Lei 14.640/2023](https://www2.camara.leg.br/legin/fed/lei/2023/lei-14640-31-julho-2023-794485-publicacaooriginal-168598-pl.html) |
| Atenção primária (postos de saúde) | por equipe e por morador | Portarias GM/MS [2.979/2019](https://bvsms.saude.gov.br/bvs/saudelegis/gm/2019/prt2979_13_11_2019.html) e [3.493/2024](https://bvsms.saude.gov.br/bvs/saudelegis/gm/2024/prt3493_11_04_2024.html) |
| Agentes de saúde e de combate a endemias | dois salários mínimos por agente | [EC 120/2022](https://www2.camara.leg.br/legin/fed/emecon/2022/emendaconstitucional-120-5-maio-2022-792600-publicacaooriginal-165225-pl.html) |
| Piso da enfermagem | para completar o piso | [EC 127/2022](https://www2.camara.leg.br/legin/fed/emecon/2022/emendaconstitucional-127-22-dezembro-2022-793538-publicacaooriginal-166617-pl.html) |
| Remédios básicos e vigilância em saúde | por habitante, conforme o IDHM; pisos fixos | [Portaria de Consolidação GM/MS 6/2017](https://bvsms.saude.gov.br/bvs/saudelegis/gm/2017/prc0006_03_10_2017.html) |
| Leis Aldir Blanc e Paulo Gustavo | 20% pelo FPM, 80% pela população | [Lei 14.399/2022](https://www2.camara.leg.br/legin/fed/lei/2022/lei-14399-8-julho-2022-792967-normaatualizada-pl.html), art. 8º; [LC 195/2022](https://www2.camara.leg.br/legin/fed/leicom/2022/leicomplementar-195-8-julho-2022-792962-normaatualizada-pl.html) |
| Transporte de idosos (2022) | por morador com mais de 65 anos | [EC 123/2022](https://www2.camara.leg.br/legin/fed/emecon/2022/emendaconstitucional-123-14-julho-2022-792985-publicacaooriginal-165734-pl.html) |

A assistência social e alguns programas pequenos de saúde entram como regra pela descrição do programa, sem a norma de
divisão citada: são uns R$ 15 bilhões, 3% do que segue regra. Não mexem na comparação entre emendas e escolha do governo.

## O que ficou à parte

- **Hospitais e especialistas do SUS (R$ 212 bi, ação 8585).** O valor de cada cidade mistura o histórico de
  atendimentos, os serviços habilitados e aumentos por portaria do ministério (Portaria de Consolidação 6/2017, arts.
  174, 175 e 245). A base não diz quanto é cada um. **Quem contar esse dinheiro, inteiro, como escolha do governo chega à
  conclusão contrária**: a parte das cidades mais pobres cai de R$ 43 para R$ 14 de cada R$ 100.
- **Reforço temporário da saúde (R$ 6,4 bi, ações 2E89 e 2E90, sem código de emenda).** Somado à escolha do governo, não
  muda o resultado (43,0 × 42,9).
- **Defesa civil (R$ 4,6 bi)**, que segue o desastre ([Lei 12.340/2010](https://www2.camara.leg.br/legin/fed/lei/2010/lei-12340-1-dezembro-2010-609599-normaatualizada-pl.html)),
  e ações sem regra clara (R$ 2,0 bi).
- **Convênios em que o Transferegov registra um parlamentar** e o painel do TCU não (R$ 0,7 bi). Contados como
  emenda, não mudam o resultado (43,1 × 42,7).
- **O que não foi para prefeitura.** Governos estaduais receberam R$ 22,3 bi de emendas e R$ 12,8 bi da escolha do
  governo; entidades, empresas e consórcios, R$ 7,4 bi e R$ 36,0 bi. Somando as entidades e os consórcios à cidade onde
  ficam, dá 41,3 × 23,3: boa parte desse dinheiro do governo é pesquisa, que fica onde está o instituto.
- **Brasília e Fernando de Noronha**, que não têm prefeitura comum. E R$ 5,5 milhões num código de cidade que não está no
  Censo.

## As contas

- **Os cinco grupos.** Renda domiciliar média por pessoa do Censo 2022; as 5.568 cidades em ordem, cortadas onde a
  população acumulada passa de cada quinto.
- **Por morador por ano.** O total dividido pela população do Censo e por 4 anos e 11 meses.
- **A margem.** Sorteamos as cidades com reposição, mil vezes, e refizemos os grupos em cada sorteio.
- **Cidades parecidas.** Em cada estado e faixa de população (até 5, 10, 20, 50, 100, 500 mil e mais), as cidades são
  cortadas em metade mais pobre e metade mais rica, com a mesma população. Cada estado e faixa pesa a sua população.
- **De onde vem a vantagem.** Refizemos a divisão como se cada estado recebesse o mesmo por morador, e depois cada estado
  e faixa de tamanho.
- **De cada R$ 100 em 2025.** O que o painel do TCU traz mais o FPM do Portal da Transparência: R$ 377,9 bilhões. Não
  entram os royalties nem outros repasses que o painel não traz.

## Os testes

A parte do grupo mais pobre no país e, depois, os reais da metade mais pobre entre cidades parecidas (emendas × escolha):

| Teste | No país | Cidades parecidas |
|---|---|---|
| Renda média (a conta da página) | 43,0 × 42,7 | 113 × 116 |
| Renda mediana | 42,2 × 42,1 | 109 × 109 |
| Moradores com até meio salário mínimo (Censo) | 42,4 × 42,3 | 108 × 108 |
| Moradores no Cadastro Único com até meio salário mínimo | 43,0 × 42,3 | 107 × 107 |
| Renda declarada no imposto de renda, por morador | 43,1 × 43,5 | 116 × 117 |
| IDHM de 2010 | 44,6 × 44,0 | 115 × 119 |
| Nosso índice das cidades | 43,0 × 41,8 | 114 × 108 |
| Sem as capitais | 38,0 × 38,6 | 107 × 111 |
| Sem as cidades com mais de 500 mil moradores | 35,6 × 36,8 | 108 × 111 |
| Sem o Rio Grande do Sul (enchente de 2024) | 43,8 × 44,0 | 114 × 115 |
| **Só convênios como escolha do governo** | 43,0 × 47,9 | 113 × 99 |
| **Com o dinheiro que vai para entidades** | 41,3 × 23,3 | 111 × 106 |
| **Com hospitais e especialistas do SUS na escolha do governo** | 43,0 × 14,5 | 113 × 81 |

Os três últimos mudam a resposta, e a página diz isso. Fizemos também um corte sem o dinheiro da saúde dos dois lados
(43,8 × 46,4), que não está no comando porque os dados guardados não separam a saúde.

## O que não dá para dizer

- **Se o dinheiro foi bem usado, nem por que foi para cada cidade.** Aqui só se vê para onde foi.
- **Quem foi atendido.** Renda média da cidade não é a renda de quem usou o serviço: há pobre em cidade rica.
- **Quem pediu.** O painel só marca a emenda formal. Se um parlamentar indicou a cidade sem código de emenda, o dinheiro
  aparece aqui como escolha do governo.
- **Que um governo distribui melhor que outro.** O período pega dois, e um convênio pago num ano pode ter sido assinado
  bem antes.
- Os valores são da época, sem corrigir a inflação. A margem vem de sortear cidades: não cobre um erro nosso de
  classificação.

## Fontes

- [Painel de transferências e emendas do TCU](https://ir.tcu.gov.br/dji), carga de 31/12/2026: os repasses.
- IBGE, Censo 2022: população (tabela 4709) e renda (tabelas 10295 e 10296).
- [Transferegov](https://api-publica.transferegov.gestao.gov.br/downloads/dadosgov/siconv_emenda.zip), dados abertos: os
  convênios em que aparece uma emenda.
- Portal da Transparência: FPM de 2025, já somado por cidade em `federal-2025.json` do mapa.
- Para os testes: Cadastro Único de dezembro de 2024 (MDS), IDHM de 2010 (Ipeadata), Grandes Números do IRPF (Receita
  Federal) e o índice das cidades do projeto.
