# Roteiro novo para o vídeo de São Paulo (proposta, 10/12/2026)

O roteiro atual sai do `gera_cidade.py` (frases a–h). Aqui ficam duas mudanças: um trecho novo, **de onde vem o dinheiro**,
logo depois de "gastou quase tudo", e algumas frases reescritas para soar mais naturais. Aprovado e gravado em 10/12
(`roteiro-sp-v2.json`); a frase c passou a começar com "E para onde foi? De cada R$ 100 gastos…", para não repetir
o "De cada R$ 100" do trecho novo.
A voz nova sai do `voz.py` (Schedar), como no vídeo atual. Os tempos saem do Whisper, como sempre.

## O trecho novo: de onde vem o dinheiro (~17 s)

> De onde veio esse dinheiro? De cada R$ 100, R$ 61 são impostos que a própria prefeitura cobra, como o ISS e o IPTU.
> R$ 11 vieram do governo do estado: a parte da cidade no ICMS e no IPVA. R$ 7 vieram do Fundeb, o fundo da educação.
> E só R$ 4 vieram do governo federal.

Na tela, a ida é o contrário da abertura: a câmera começa na cidade (ISS e IPTU), sobe até o estado (ICMS e IPVA, com o
contorno do estado aceso) e depois até o Brasil, com Brasília (governo federal). Embaixo, a barra de R$ 100 vai se
enchendo com as cores da página da cidade: impostos da prefeitura, estado, Fundeb, governo federal, empréstimos e outras.

Números (2025; receita líquida de R$ 112,3 bi, a mesma do vídeo; Tesouro Nacional, Siconfi, DCA Anexo I-C):

| de onde | R$ bi | de cada R$ 100 |
|---|---:|---:|
| impostos da prefeitura | 68,0 | 61 |
| · ISS (serviços) | 39,5 | 35 |
| · IPTU (casas e terrenos) | 18,1 | 16 |
| · ITBI (venda de imóveis) | 4,7 | 4 |
| · imposto de renda retido dos servidores e taxas | 5,8 | 5 |
| governo do estado | 12,5 | 11 |
| · parte do ICMS | 8,1 | 7 |
| · parte do IPVA | 3,7 | 3 |
| Fundeb (fundo da educação) | 8,1 | 7 |
| governo federal | 4,9 | 4 |
| · SUS | 3,5 | 3 |
| · FPM | 0,6 | 0,5 |
| empréstimos | 2,8 | 3 |
| outras (rendimento do caixa, contribuição dos servidores à previdência, venda de bens) | 16,0 | 14 |

Notas:
- O Fundeb junta dinheiro do estado e das cidades e divide pelo número de alunos. São Paulo pôs R$ 3,1 bi e recebeu
  R$ 8,1 bi; no vídeo ele aparece separado, como na página da cidade.
- O FPM, que pesa muito nas cidades pequenas, aqui é menos de R$ 1 de cada R$ 100. Dá para dizer isso numa frase, se quiser.
- Falta: comparar com as outras cidades grandes (quanto vem dos próprios impostos na do meio). Dá para fazer com as
  mesmas 44 consultas ao Siconfi.

## Frases reescritas

| onde | hoje | proposta | por quê |
|---|---|---|---|
| b | Foram R$ 9.200 por morador. | Dá R$ 9.200 por morador. | "foram" solto |
| b | É R$ 150 para cada R$ 100 que gastam as cidades grandes parecidas. | É uma vez e meia o que gastam, por morador, as outras cidades grandes. | a conta de R$ 150 para R$ 100 é difícil de ouvir |
| c | R$ 14 pagaram aposentadorias dos servidores | R$ 14 foram para a aposentadoria dos servidores | igual às outras áreas |
| c | O resto se dividiu entre todas as outras áreas. | Os outros R$ 22 se dividiram entre todas as outras áreas. | diz quanto é o resto |
| d | A nota das escolas da prefeitura é 5,8, perto das cidades parecidas. | As escolas da prefeitura tiraram 5,8 na nota do MEC, quase igual às outras cidades grandes. | a nota é das escolas, e "perto das cidades" não fecha |
| d | Morrem menos bebês, mais casas têm esgoto ligado à rede e há menos internações pelo SUS do que no Brasil. | Morrem menos bebês e mais casas têm esgoto do que nas outras cidades grandes. E há menos internações pelo SUS do que no Brasil. | hoje parece que tudo é comparado com o Brasil; bebês e esgoto são com as cidades grandes |
| e | A prefeitura deve R$ 19,8 bilhões. É 20% da receita, e o limite é 120%. | A prefeitura deve R$ 19,8 bilhões, já descontado o que tem em caixa. É 20% do que ela arrecada num ano; o limite do Senado é 120%. | "20% da receita" e o limite sem dizer de quem |
| e | O Tesouro deu nota B às contas. | O Tesouro dá nota B: ela pode pegar empréstimo com garantia da União. | diz o que a nota quer dizer |
| f | …menos da metade do que chega às cidades parecidas. | …menos da metade do que chega às outras cidades grandes. | "parecidas" sem dizer com quê |
| g | E o prefeito recebe R$ 40.824 brutos por mês, o 2º maior salário entre as cidades grandes parecidas. | E o prefeito recebe R$ 40.824 por mês, antes dos descontos: o segundo maior entre 36 cidades grandes. | "brutos" e "parecidas" |

"Cidades grandes parecidas" aparece seis vezes hoje. A proposta diz uma vez quem são ("as outras 43 cidades com mais de
500 mil moradores", na frase b) e depois só "as outras cidades grandes".

Com o trecho novo, o vídeo passou de 79,8 s para 121 s (a voz nova saiu um pouco mais pausada que a do publicado).
