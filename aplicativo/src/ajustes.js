// Ajustes: a cidade, o que vem primeiro no Início, os avisos e o que só existe no site.
import * as avisos from "./avisos.js";
import { ASSUNTOS } from "./assuntos.js";
import { gosta, guardarGosto } from "./dados.js";
import { bandeira } from "./desenhos.js";
import { emUf } from "./lugar.js";
import { barraDoAlto, botaoVoltar, FORA, pintar, SETA } from "./telas.js";
import { escapar as x } from "./texto.js";

const SITE = import.meta.env?.VITE_SITE || "https://orcamento.com.br";
const linha = (onde, nome, sub = "") => `<li><a href="${onde}"><span><b>${nome}</b>${sub ? `<small>${x(sub)}</small>` : ""}</span>${onde.startsWith("#") ? SETA : FORA}</a></li>`;
/** "Saúde, emendas e obras". */
const juntar = (l) => (l.length > 1 ? `${l.slice(0, -1).join(", ")} e ${l.at(-1)}` : l[0] ?? "");

export function telaDosAjustes(c, { assuntos, notas }, ligado) {
  const nomes = ASSUNTOS.filter(([cod]) => assuntos.includes(cod)).map(([, nome], i) => (i ? nome.charAt(0).toLowerCase() + nome.slice(1) : nome));
  return `<main class="cheia assunto ajustes">
    ${avisos.comConversar ? "" : barraDoAlto(botaoVoltar("#/inicio", "Início"))}
    <div class="miolo">
      <h1 tabindex="-1">Ajustes</h1>
      ${c ? `<a class="trocar" href="#/cidade">${bandeira("cidade", c)}<span><b${/\S{14}/.test(c.nome) ? ' class="comprido"' : ""}>${x(c.nome)}</b><small>${c.uf === "DF" ? "sua cidade e seu estado" : `sua cidade, ${emUf(c.uf)}`}</small></span><em>Trocar</em></a>` : `<a class="contorno" href="#/cidade">Escolher a minha cidade</a>`}
      <label class="chave"><span><b>Mostrar as notas</b><small>A nota da cidade e a de cada assunto</small></span><input type="checkbox" role="switch" id="notas"${notas === false ? "" : " checked"}></label>
      <ul class="perguntas menores">
        ${linha("#/assuntos", "O que vem primeiro no Início", juntar(nomes))}
        ${c ? linha("#/avisos", "Avisos", ligado ? "Ligados" : "Desligados") : ""}
        ${linha(`${SITE}/#menu`, "Mais no site")}
        ${linha(`${SITE}/privacidade/`, "Política de privacidade")}
      </ul>
    </div>
  </main>`;
}
export async function abrir(partes, c, mostrar) {
  const ligado = await avisos.ligados().catch(() => false);
  pintar({ nome: "Ajustes", titulo: "Ajustes", html: telaDosAjustes(c, gosta(), ligado), ligar: (tela) => { tela.querySelector("#notas").onchange = (e) => guardarGosto({ ...gosta(), notas: e.target.checked }); } }, mostrar);
}
