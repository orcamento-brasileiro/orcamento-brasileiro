// "O que você guardou": as perguntas em que a pessoa tocou em "Guardar" (guardar.js), da mais nova para a mais antiga. A entrada é pelo Início.
import { daqui, gravar, guardadas, recado } from "./guardar.js";
import { barraDoAlto, botaoVoltar, GUARDA, pintar, veioDe } from "./telas.js";
import { escapar as x } from "./texto.js";

const VALE = 90 * 864e5;
/** Uma linha da lista, com o botão que tira a pergunta dela. O número guardado há muito tempo pode não ser mais o de hoje: aí fica só de quem é a pergunta, e ela abre com o número de agora. */
export const linha = (g, c, agora = Date.now()) => `<li class="guardada ${x(g.cor ?? "")}"><a href="${x(daqui(g.rota, c))}">${g.icone ?? ""}<span><b>${x(g.p)}</b><small>${x(g.onde)}${g.r && agora - g.quando < VALE ? `: ${x(g.r)}` : ""}</small></span></a><button type="button" aria-pressed="true" aria-label="Guardar: ${x(g.p)}">${GUARDA}</button></li>`;
export async function abrir(_, c, mostrar) {
  const todas = guardadas();
  await pintar({ nome: "O que você guardou", titulo: "O que você guardou", html: `<main class="cheia assunto cor-geral">
    ${barraDoAlto(botaoVoltar("#/inicio", "Início"))}
    <div class="cabeca"><h1 tabindex="-1">O que você guardou</h1></div>
    ${todas.length ? `<ul class="perguntas com-desenho">${todas.map((g) => linha(g, c)).join("")}</ul>` : `<div class="miolo"><p class="texto">Nada guardado ainda. Numa pergunta, toque em “Guardar”, embaixo.</p></div>`}
  </main>`, ligar: (tela) => {
    // A linha tirada continua à vista até a pessoa sair daqui: quem tocou sem querer toca de novo.
    const botoes = [...tela.querySelectorAll(".guardada button")];
    botoes.forEach((b) => { b.onclick = () => {
      const fica = b.getAttribute("aria-pressed") !== "true";
      b.setAttribute("aria-pressed", fica);
      gravar(todas.filter((_, i) => botoes[i].getAttribute("aria-pressed") === "true"));
      recado(fica ? "Guardada de novo." : "Não está mais guardada.");
    }; });
  } }, mostrar);
}
/** A pergunta guardada pode sair dos dados: a cidade deixa de ter aquele número. Quem tocou nela fica sabendo, em vez de só cair em outra tela. */
export const sumiu = () => { if (veioDe("#/guardadas")) recado("Essa pergunta não existe mais aqui."); };
