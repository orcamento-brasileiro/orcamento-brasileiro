# Com déficit nas contas, o Congresso ainda pode dar benefício de imposto?

Página: https://orcamento.com.br/analises/trava-beneficios

A Lei Complementar 211/2024 pôs na LC 200/2023 (o arcabouço fiscal) o art. 6º-A: depois de um déficit primário do
Governo Central apurado pelo Banco Central, de 2025 em diante, fica proibida "no exercício subsequente ao da apuração, e
até a constatação de superávit primário anual", a "promulgação de lei que conceda, amplie ou prorrogue incentivo ou
benefício de natureza tributária". A exceção é calamidade pública reconhecida pelo Congresso.

Todos os números da página saem de `uv run analise-trava-beneficios` e estão em [resultados.json](resultados.json).
A página não refaz conta nenhuma.

## As respostas

1. **Houve déficit em 2025.** O Banco Central apurou −R$ 58,7 bilhões (0,46% do PIB) e divulgou em 30/1/2026. O
   governo prevê −R$ 89,3 bilhões em 2026.
2. **A lei não diz desde quando a trava vale.** Leitura 1: no ano seguinte ao do resultado (trava em 2026). Leitura 2:
   no ano seguinte ao da divulgação (trava em 2027). Com a previsão de 2026, a trava está ligada em 2027 nas duas.
3. **Dezesseis leis de 2026 deram, aumentaram ou esticaram benefício depois da divulgação do déficit.** Duas estão na
   lista do próprio governo, que vai até abril: a Lei 15.348 (13/2, depreciação acelerada de navios, +R$ 800 milhões de
   2027 a 2031) e a LC 228 (19/3, PIS e Cofins da indústria química, até R$ 3,1 bilhões em 2026). As outras 14 são
   **leitura nossa** do texto das 321 leis do ano (abaixo). Pela leitura 1, as 16 saíram com a trava ligada; pela 2, nenhuma.
4. **Duas dessas leis dizem que a trava não vale para elas:** a LC 240 (Fust; o benefício e a frase sobre a trava foram
   vetados, o Congresso derrubou o veto e os dois saíram em 28/12) e a LC 243 (frete de navio, 30/12). As outras 14 das 16
   não falam do art. 6º-A. A lei de diretrizes de 2027 (Lei 15.623) trata a trava como ligada em 2027; a de 2026 não fala dela.
5. **Os benefícios previstos para 2027 somam R$ 434,3 bilhões,** R$ 13,22 de cada R$ 100 que a Receita arrecada. O
   freio da Emenda Constitucional 143 (art. 166, § 21, III) os limita a 80%, menos os que a Constituição prevê. Pela nossa lista
   (Simples, Zona Franca e filantrópicas, R$ 138,4 bilhões), o corte seria de R$ 59,2 bilhões.
6. **Um projeto espera a sanção:** o do incentivo à reciclagem (PL 1.361/2025, sem estimativa), na Presidência desde
   18/12/2026. Se virar lei em 2027, a trava pega nas duas leituras. O texto e os pareceres do Senado não citam o art. 6º-A.

## Como refazer

De dentro de `pipeline/`, com o [uv](https://docs.astral.sh/uv/):

```bash
uv run analise-trava-beneficios
```

Roda em menos de um segundo e não usa a rede. Para refazer a busca nas leis de 2026 (baixa todas do Planalto, menos de um
minuto), da raiz do repositório:

```bash
python3 analises/trava-beneficios/procurar_leis.py
```

O primeiro comando lê:

| Arquivo | O que tem | De onde vem |
|---|---|---|
| [insumos.json](insumos.json) | O texto do art. 6º-A; a data da divulgação do Banco Central; a frase das consultorias; as leis de 2026 com benefício, as da lista do governo e as nossas; o que as leis de diretrizes dizem da trava; o projeto que espera a sanção; o freio da Emenda 143 e a nossa lista dos benefícios da Constituição | Planalto; Banco Central (nota de 30/1/2026); Informativo do PLOA 2027; Anexos IV.16 e IV.15.1 do projeto de diretrizes de 2027; Câmara e Senado (exposição de motivos e pareceres) |
| `pipeline/referencia/regra-fiscal.json` | Resultado primário do Governo Central por ano | Banco Central e relatórios bimestrais (o mesmo de /regra-fiscal) |
| `pipeline/referencia/impostos-renuncias.json` | Benefícios previstos para 2027 e quanto são da arrecadação | Anexo IV.15.1 do projeto de diretrizes de 2027 (o mesmo de /impostos/carga-e-renuncias) |

A regra também está escrita e provada em Lean, no repositório
[legislacao-tributaria-em-lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean):
`RegraFiscal.podeBeneficioTributario`. O projeto da reciclagem, a Lei 15.621 e a LC 242 têm um pull request lá, com as
contas em reais, feitas com o texto dos projetos.

## Como achamos as leis

1. `procurar_leis.py` baixa as 302 leis comuns (15.322 a 15.623) e as 19 complementares (225 a 243) de 2026 e mostra as
   que têm palavras de imposto ou de benefício, e as que citam o art. 6º-A.
2. Lemos o texto dessas leis. Entra a que dá, aumenta ou estica benefício de imposto **federal** e saiu depois de 30/1/2026,
   dia em que o Banco Central divulgou o déficit. A data é a da promulgação do trecho do benefício.
3. As 14 que entraram estão em `leis_2026_nossa.lista` do [insumos.json](insumos.json), com o artigo, o endereço e se
   citam a trava.

Ficaram de fora:

| Lei | Por quê |
|---|---|
| Lei 15.588 | Tira mais benefício do que dá; está em projetos.ao_contrario |
| Lei 15.616 | Cria uma contribuição nova, do streaming, já com desconto |
| Lei 15.574 | Só esclarece de que ano é a calamidade que conta no imposto rural (ITR) |
| Lei 15.371 | Aumenta a licença-paternidade; o incentivo às empresas já existia |
| Lei 15.427 | Diz com outras palavras que a venda de jogador não entra na conta do imposto dos clubes-empresa nos cinco primeiros anos; já era assim desde 2021 |
| Lei 15.486 | Diz como ler uma regra sobre dívidas de entidades filantrópicas |
| Lei 15.496 | O programa dos fertilizantes (Profert), sem o benefício de imposto, que está na LC 235 |
| Lei 15.577 | Deixa manter, na dívida renegociada, um crédito de imposto que já existia |
| LC 232 | Trata do ISS, que é dos municípios |
| LC 229 e LC 237 | Livram projetos de outras regras fiscais; não dão benefício por conta própria |
| LC 225, LC 226 e LC 227 | Saíram em janeiro, antes de o Banco Central divulgar o déficit |
| Medidas provisórias e decretos | A trava fala de lei |

## As contas

- **Anos com a trava**: um déficit no ano A liga a trava em A+1 (leitura 1) ou A+2 (leitura 2); uma sobra desliga no
  mesmo passo. Só contam os resultados de 2025 em diante. É uma conta por ano: na leitura 1, a trava de verdade
  desligaria no dia em que o Banco Central divulgar uma sobra, e não no 1º de janeiro.
- **Exemplo da LC 228**: PIS + Cofins sobre R$ 100. Cheios: 1,65% + 7,6% = R$ 9,25. Antes (Lei 11.196, art. 56, IX):
  1,52% + 7% = R$ 8,52. Depois (inciso X, março a dezembro de 2026): 0,62% + 2,83% = R$ 3,45.
- **Freio**: (total − benefícios da Constituição) × 20%. Os da Constituição são o Simples Nacional (art. 146, III, d),
  a Zona Franca de Manaus (ADCT, arts. 40 e 92-A) e as entidades filantrópicas (art. 195, § 7º), somados em todas as
  funções do quadro III do Anexo IV.15.1. Essa lista é leitura nossa.

## O que não dá para dizer

- **Qual leitura vale.** A lei não diz, e nenhum órgão publicou a sua.
- **Se as leis de 2026 descumpriram a trava.** Depende da leitura. E uma lei complementar (como a LC 228) pode mudar
  outra lei complementar; se ela pode fazer isso sem dizer, quem decide é a Justiça.
- **Se o governo concorda com a nossa lista.** A dele vai até abril. Há casos discutíveis: o que é benefício, e não regra
  geral do imposto, às vezes é opinião.
- **Quanto custam as 14 leis juntas.** Só duas têm estimativa oficial para 2027 no nosso arquivo (Lei 15.621, R$ 72,45
  milhões; LC 242, R$ 1,54 bilhão em parte dela), feitas para os projetos.
- **O custo do incentivo à reciclagem.** Nenhum órgão estimou.

## O que conferir daqui para a frente

1. O PL 1.361/2025 é sancionado? A lei fala do art. 6º-A?
2. As próximas leis de benefício também afastam o art. 6º-A?
3. O Anexo IV.16 do projeto de diretrizes de 2028 traz as leis da nossa lista?
4. O resultado de 2026, divulgado no começo de 2027, é déficit?
