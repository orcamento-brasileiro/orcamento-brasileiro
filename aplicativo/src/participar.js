// Participar: o que a pessoa pode fazer pela cidade dela, um toque em cada coisa. Nada aqui manda dado nenhum: cada tela diz o que sai do aparelho.
import { desenho } from "./desenhos.js";
import { LIGADO } from "./ligado.js";
import { pintar, reais, SETA } from "./telas.js";
import { deCidade, escapar as x } from "./texto.js";

/** [o que faz, a explicação, desenho, cor, endereço, para quem: Brasília não tem prefeitura]. */
const FAZER = [
  ["Sugerir o orçamento", `Divida os ${reais(100)} da prefeitura do seu jeito e mande para quem quiser`, "moedas", "servidores", "#/sugerir", (c) => c.uf !== "DF"],
  ["Apontar um problema", "Buraco, lixo ou luz apagada: o texto sai pronto para a ouvidoria", "cone", "15", "#/apontar", () => true],
  ["Perguntar", "Escreva a pergunta do seu jeito", "balao", "20", LIGADO.ajudante ? "#/ajudante" : "#/perguntar", () => LIGADO.ajudante || LIGADO.conversa],
];
export const telaDeParticipar = (c) => `<main class="pagina participar">
    <h1 tabindex="-1">Participar</h1>
    ${c ? `<p class="linha">Faça a sua parte pelo dinheiro ${x(deCidade(c.nome))}.</p>
    <ul class="fazer">${FAZER.filter(([, , , , , para]) => para(c)).map(([nome, sub, figura, cor, onde]) => `<li><a href="${onde}">${desenho(figura, `cor-${cor}`)}<span><b>${nome}</b><small>${sub}</small></span>${SETA}</a></li>`).join("")}</ul>`
    : `<p class="linha">Escolha a sua cidade para sugerir o orçamento dela ou apontar um problema.</p>
    <a class="botao" href="#/cidade">Escolher a minha cidade</a>`}
  </main>`;
export async function abrir(partes, c, mostrar) { pintar({ nome: "Participar", titulo: "Participar", html: telaDeParticipar(c) }, mostrar); }
