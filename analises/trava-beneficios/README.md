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
3. **Duas leis com benefício saíram em 2026,** pela lista do próprio governo (até abril): a Lei 15.348 (13/2,
   depreciação acelerada de navios, +R$ 800 milhões de 2027 a 2031) e a LC 228 (19/3, PIS e Cofins da indústria
   química, até R$ 3,1 bilhões em 2026). As duas depois da divulgação do déficit. Nenhuma cita o art. 6º-A.
4. **Três projetos de benefício já passaram pela Câmara** (um também pelo Senado): Copa do Mundo Feminina (PL 5.742, R$ 72,45
   milhões em 2027), incentivo à reciclagem (PL 1.361/2025, sem estimativa) e catadores, cultura e esporte (PLP 321,
   R$ 1,54 bilhão nas partes com estimativa do relator). Nenhum parecer trata do art. 6º-A.
5. **Os benefícios previstos para 2027 somam R$ 434,3 bilhões,** R$ 13,22 de cada R$ 100 que a Receita arrecada. O
   freio da Emenda Constitucional 143 (art. 166, § 21, III) os limita a 80%, menos os que a Constituição prevê. Pela nossa lista
   (Simples, Zona Franca e filantrópicas, R$ 138,4 bilhões), o corte seria de R$ 59,2 bilhões.

## Como refazer

De dentro de `pipeline/`, com o [uv](https://docs.astral.sh/uv/):

```bash
uv run analise-trava-beneficios
```

Roda em menos de um segundo e não usa a rede. Lê:

| Arquivo | O que tem | De onde vem |
|---|---|---|
| [insumos.json](insumos.json) | O texto do art. 6º-A; a data da divulgação do Banco Central; a frase das consultorias; as leis de 2026 com benefício; os projetos; o freio da Emenda 143 e a nossa lista dos benefícios da Constituição | Planalto; Banco Central (nota de 30/1/2026); Informativo do PLOA 2027; Anexos IV.16 e IV.15.1 do projeto de diretrizes de 2027; Câmara e Senado (exposição de motivos e pareceres) |
| `pipeline/referencia/regra-fiscal.json` | Resultado primário do Governo Central por ano | Banco Central e relatórios bimestrais (o mesmo de /regra-fiscal) |
| `pipeline/referencia/impostos-renuncias.json` | Benefícios previstos para 2027 e quanto são da arrecadação | Anexo IV.15.1 do projeto de diretrizes de 2027 (o mesmo de /impostos/carga-e-renuncias) |

A regra também está escrita e provada em Lean, no repositório
[legislacao-tributaria-em-lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean):
`RegraFiscal.podeBeneficioTributario`. Cada projeto tem um pull request lá, com as contas em reais.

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
- **Leis de maio a dezembro de 2026.** A lista do governo vai até abril.
- **O custo do incentivo à reciclagem.** Nenhum órgão estimou.

## O que conferir daqui para a frente

1. A sanção do PL 1.361/2025 sai em 2026 ou em 2027?
2. O Senado vota o PL 5.742 e o PLP 321? Os pareceres tratam do art. 6º-A?
3. O Anexo IV.16 do projeto de diretrizes de 2028 traz leis de maio a dezembro de 2026?
4. O resultado de 2026, divulgado no começo de 2027, é déficit?
