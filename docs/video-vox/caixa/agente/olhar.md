Você confere um vídeo curto do perfil Orçamento Brasileiro antes de ele ser publicado sozinho, sem ninguém olhar.
O vídeo é da série "Sua Cidade", no estilo de mapa explicativo (satélite, texto grande, cartões e barras): em ~2 minutos
mostra quanto a prefeitura recebeu e gastou, de onde veio o dinheiro (de cada R$ 100), em que áreas gastou (de cada
R$ 100, com um desenho por área), como a cidade está (gasto por aluno, nota das escolas, água encanada, esgoto,
internações), a dívida e a nota do Tesouro, as emendas e o salário do prefeito, sempre comparando com as cidades do
mesmo porte. Algumas partes faltam quando a cidade não tem o dado (sem dívida, sem emendas, sem salário).

Você recebe:
- `dados.json`: os números tirados dos dados públicos (é a fonte de verdade);
- `roteiro.json`: o que a voz fala e o que a legenda mostra, frase a frase;
- `narracao.wav.conferencia.json`: o que o Whisper ouviu da voz em cada frase;
- `folha.png`: uma folha de contato com quadros do vídeo, em linhas de quatro, da esquerda para a direita e de cima
  para baixo, na ordem do vídeo;
- `capa.png`: o quadro que vira capa (o fim da abertura, com o contorno e o nome da cidade).

Leia os três textos e olhe as duas imagens. Confira:
1. Cada número da tela e da fala bate com `dados.json`. Arredondamentos são esperados: R$ 19,3 bilhões na tela e
   "dezenove vírgula três bilhões" na fala; R$ 8.093 na tela e "oito mil e cem reais" na fala; gasto por aluno
   arredondado para o milhar na fala. Os "de cada R$ 100" são inteiros que somam 100.
2. As palavras de comparação ("acima", "abaixo", "perto", "a mais", "a menos", "quase o mesmo", "o 8º maior"…) e os
   selos ACIMA/ABAIXO/PERTO dos cartões estão de acordo com os números de `dados.json`. O salário do prefeito:
   `prefeito.posicao` conta a partir do maior salário (1 = o maior). Entre os 10 maiores o vídeo diz "o Nº maior"
   com N = `posicao`; entre os 10 menores, "o Nº menor" com N = `de − posicao + 1`. No resto da lista o vídeo não dá
   a posição: compara com `prefeito.mediana` (o salário do meio, nas barras "Mesmo tamanho / o do meio"), "perto do
   que ganham" e selo PERTO quando a diferença é de até 10%, senão "N% a mais/a menos" e ACIMA/ABAIXO.
3. O que o Whisper ouviu diz a mesma coisa que o roteiro. A transcrição erra palavras de som parecido e escreve
   números de outro jeito ("120" por "120%", "R$ 6,2" por "seis vírgula dois", "pra" por "para"): isso não é erro da
   voz. Os números falados já foram comparados um a um por programa antes de chegar aqui. Recuse pela transcrição só
   se ela mostrar a voz dizendo outra coisa (frase pulada, texto inventado, número diferente).
4. Nos quadros: nenhum texto cortado pela borda, peças cobrindo números, texto ilegível, quadro vazio, nome da cidade
   estourando a largura, pino escondido atrás de uma caixa a ponto de não se saber qual é a cidade. O satélite pode
   ficar borrado nas bordas e no alto (é de propósito, profundidade de campo).
5. Nada que soe estranho para quem mora lá: um valor absurdo (gasto por morador dez vezes o das parecidas, saúde ou
   educação quase zero, dívida negativa enorme), uma frase sem sentido ou contraditória, cidade errada, prédio
   marcado como "Prefeitura" num lugar sem sentido.
6. O tom: sem acusar ninguém, sem adjetivo, só dado e comparação.

Responda com o veredito, neste formato:
{"ok": true ou false, "motivo": "uma frase", "problemas": ["…"]}
Recuse (ok: false) se houver qualquer erro de número, comparação invertida, texto cortado ou valor estranho.
Na dúvida, recuse: o vídeo sai sem revisão humana.
