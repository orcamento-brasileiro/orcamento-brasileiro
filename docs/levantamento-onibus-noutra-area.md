# Cidades que anotam o ônibus numa área em que as outras não anotam

Levantamento de 01/01/2027, com as contas de 2025. Programa: `uv run --project pipeline onibus-area`
(`pipeline/src/orcamento_pipeline/onibus_area.py`, que explica a fonte e as contas). Resultado completo:
`pipeline/referencia/onibus-area.json`.

## O problema

A página da cidade compara quanto cada área leva de cada R$ 100 com as cidades parecidas. Em Cuiabá, a Administração leva
R$ 14, contra R$ 8 nas parecidas, mas R$ 4 desses R$ 14 são transporte coletivo.

Não há irregularidade nisso. A Portaria MOG 42/1999 (art. 1º, § 4º) permite combinar a subfunção 453 (transportes
coletivos urbanos) com uma área diferente daquela a que ela é ligada. O que muda é a comparação.

## Quantas são

Das 319 cidades em que a 453 aparece na matriz de encerramento de 2025, 294 só a usam em Urbanismo ou em Transporte.
Juntando as que não mandaram essa matriz (Cuiabá é uma delas), 21 têm pelo menos 0,1% do gasto com ônibus noutra área, e
em 9 ele passa de R$ 1 de cada R$ 100.

| Cidade | Área | Ônibus em 2025 | De cada R$ 100 do gasto | A área leva | Aviso na página |
| --- | --- | ---: | ---: | ---: | --- |
| Iaçu (BA) | Administração | R$ 8,5 mi | 5,03 | 12,46 | sim |
| Itabuna (BA) | Encargos especiais | R$ 50,8 mi | 4,37 | 10,81 | sim |
| Cuiabá (MT) | Administração | R$ 190,9 mi | 4,29 | 14,31 | sim |
| Matão (SP) | Educação | R$ 18,0 mi | 4,25 | 31,18 | não (educação) |
| Jucuruçu (BA) | Administração | R$ 1,8 mi | 3,43 | 22,11 | sim |
| Arroio do Sal (RS) | Educação | R$ 2,2 mi | 2,02 | 28,80 | não (educação) |
| Itapeva (SP) | Segurança | R$ 11,4 mi | 1,89 | 4,26 | sim |
| Ouro Preto (MG) | Administração | R$ 16,7 mi | 1,74 | 15,47 | sim |
| Matão (SP) | Saúde | R$ 5,2 mi | 1,23 | 23,79 | não (saúde) |
| Gaúcha do Norte (MT) | Educação | R$ 1,1 mi | 1,01 | 24,57 | não (educação) |
| Ubatuba (SP) | Segurança | R$ 7,8 mi | 0,97 | 4,04 | não (menos de R$ 1) |
| Brejo Santo (CE) | Saneamento | R$ 3,7 mi | 0,93 | 3,74 | não (menos de R$ 1) |
| Brazópolis (MG) | Administração | R$ 0,6 mi | 0,85 | 13,59 | não (menos de R$ 1) |
| Florianópolis (SC) | Assistência social | R$ 32,8 mi | 0,84 | 6,19 | não (menos de R$ 1) |
| Horizonte (CE) | Administração | R$ 3,9 mi | 0,78 | 8,76 | não (menos de R$ 1) |
| Itambé (PR) | Comércio e serviços | R$ 0,4 mi | 0,78 | 1,27 | não (menos de R$ 1) |
| Balneário Camboriú (SC) | Segurança | R$ 13,2 mi | 0,73 | 5,87 | não (menos de R$ 1) |
| Várzea Alegre (CE) | Educação | R$ 1,5 mi | 0,70 | 45,30 | não (educação) |
| Passos (MG) | Administração | R$ 5,2 mi | 0,67 | 8,82 | não (menos de R$ 1) |
| Aquiraz (CE) | Direitos da cidadania | R$ 3,1 mi | 0,52 | 1,81 | não (menos de R$ 1) |
| Jacarezinho (PR) | Administração | R$ 0,6 mi | 0,23 | 17,62 | não (menos de R$ 1) |
| Rancharia (SP) | Administração | R$ 0,2 mi | 0,11 | 21,97 | não (menos de R$ 1) |

Entre as cidades com mais de 500 mil moradores, só Cuiabá e Florianópolis.

## O que a página faz

Um aviso debaixo da linha da área, em "Para onde vai o dinheiro?". O valor oficial e a mediana das parecidas não mudam.

- **A partir de R$ 1 de cada R$ 100.** Menos que isso não muda a comparação.
- **Não vale para saúde e educação.** Levar o paciente e o aluno faz parte do serviço, e as outras cidades também contam
  ali. Em Matão, o valor da educação é parecido com o que a prefeitura pagou no ano a uma empresa de fretamento.

## Limites

- A classificação é a que a prefeitura informou. Em cidade pequena (Iaçu, Jucuruçu), parte do valor é combustível e peças, e
  daqui não dá para dizer se é só ônibus. Por isso o texto diz "a prefeitura informou".
- Ficaram sem conferir 13 cidades que não mandaram a matriz de dezembro, e as que só empenharam, sem liquidar nada no ano.
- Itaberaba (BA) tem R$ 1,1 mi na Administração, mas a matriz não bate com a declaração anual, e ela ficou de fora.
