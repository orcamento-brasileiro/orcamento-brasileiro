// As regras de uso do mapa dos vizinhos, atrás do botão "Ler as regras": DESLIGADAS junto com ele (ligado.js). O texto é o que o dono do projeto aprovou em 01/01/2027, sem
// mudar nada. Antes de ligar, um advogado precisa ler, e o servidor tem de cumprir o que elas prometem (README.md, "O que está desligado").
import { escapar as x } from "./texto.js";

/** `data`: o dia em que o mapa for ligado ("2027-03-01"). `sim`: sobe só quando muda algo importante, e aí o aplicativo pede o sim de novo. */
export const REGRAS = { data: "", sim: 1 };
export const TEXTO = `Você mostra um problema da cidade, com o lugar e uma foto, e os vizinhos confirmam. Para funcionar bem para todo mundo, valem estas regras.

## O que você pode apontar

Problemas em coisas que são de todos:

- buraco na rua ou na calçada
- luz queimada na rua
- lixo acumulado
- vazamento de água ou de esgoto
- problema no posto de saúde, na escola ou no ônibus
- obra parada

Aponte só o que você viu, no lugar certo do mapa. Não se arrisque para tirar a foto.

## O que não pode

- Rosto, nome, telefone ou placa de carro de alguém.
- Foto de criança ou adolescente.
- Foto de gente sendo atendida no posto, no hospital ou na escola.
- Foto de dentro da casa de alguém.
- Ofensa, ameaça, preconceito, violência ou nudez.
- Acusação contra uma pessoa. Isso se leva à polícia, à ouvidoria ou ao Ministério Público.
- Problema inventado, foto de outro lugar ou foto feita por inteligência artificial.
- Foto que outra pessoa tirou, sem ela deixar.
- Propaganda de produto, de partido ou de candidato.

## A sua foto

A foto continua sendo sua. Ao mandar, você deixa o Orçamento Brasileiro mostrar a foto de graça no aplicativo e no site. Não vendemos e não usamos em propaganda.

Antes de mandar, o aplicativo apaga os dados escondidos na foto, como a hora e o modelo do telefone.

Você pode tirar do mapa o que mandou, a qualquer hora, pelo mesmo telefone.

## O que fica guardado

**Guardamos:** a foto, o lugar que você marcou, o tipo do problema e o dia. É isso que os outros veem.

**Não guardamos:** o seu nome, o seu e-mail, o número do seu telefone nem o lugar onde você está.

O aplicativo também cria um código para o seu telefone. Ele serve para contar cada pessoa uma vez só e para barrar quem abusa. O código não diz quem você é e não aparece para ninguém.

Quando um ponto sai do mapa, a foto é apagada em até 30 dias. Se a Justiça mandar, entregamos o que estiver guardado.

## Como a foto é conferida

Toda foto é conferida antes de aparecer para os outros. Isso pode levar alguns dias.

Conferimos se a foto segue estas regras. Se o problema existe e se já foi consertado, quem diz são os vizinhos.

## Quando um ponto sai do mapa

- Quando 3 pessoas dizem que já consertaram.
- Quando quem mandou decide tirar.
- Quando desrespeita estas regras.
- Quando fica 6 meses sem ninguém confirmar.

## Viu algo que não devia estar lá?

Toque em “Isto não devia estar aqui” e diga o motivo. Se a foto mostra uma pessoa ou uma placa, ela some na hora e é conferida de novo.

Foto de criança ou adolescente sai assim que recebemos o aviso.

Você também pode escrever para contato@orcamentobrasileiro.com.br e dizer qual é o ponto. Quando tiramos algo, o aplicativo mostra o motivo para quem mandou. Se você não concorda, toque em “Não concordo” ou escreva: olhamos de novo e respondemos.

Quem manda coisa proibida mais de uma vez pode perder o direito de mandar.

## O que o aplicativo não faz

- Não é da prefeitura nem de nenhum governo.
- Não avisa a prefeitura. Para ela ter de responder, mande o texto para a ouvidoria. O aplicativo deixa o texto pronto.
- Não garante o conserto, nem que todos os pontos estejam certos.
- Não atende emergência. Ligue 193 para os bombeiros, 192 para o SAMU ou 190 para a polícia.

## Quem pode mandar

Quem tem 18 anos ou mais. Se você é mais novo, peça a um adulto responsável para mandar.

Cada pessoa responde pelo que manda.

## Se as regras mudarem

A data no começo muda junto. Se a mudança for importante, o aplicativo pede o seu sim de novo.

Também valem os [termos de uso](https://orcamento.com.br/termos) e a [página de privacidade](https://orcamento.com.br/privacidade) do site.

O Orçamento Brasileiro é um projeto independente, gratuito e sem ligação com governo ou partido. Dúvidas: contato@orcamentobrasileiro.com.br.`;

const emLinha = (t) => x(t).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/\[(.+?)\]\((https:\/\/orcamento\.com\.br\/[a-z]+)\)/g, '<a href="$2">$1</a>');
/** O texto das regras na tela: "## " é título, "- " é item de lista, o resto é parágrafo. */
export const regrasNaTela = () => TEXTO.split(/\n{2,}/).map((p) => {
  if (p.startsWith("## ")) return `<h2>${emLinha(p.slice(3))}</h2>`;
  if (p.startsWith("- ")) return `<ul>${p.split("\n").map((l) => `<li>${emLinha(l.slice(2))}</li>`).join("")}</ul>`;
  return `<p>${emLinha(p)}</p>`;
}).join("");
