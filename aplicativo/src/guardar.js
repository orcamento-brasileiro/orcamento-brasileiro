// O botão "Guardar" das perguntas. O que se guarda fica só no aparelho, como a cidade e os assuntos, e aparece no Início (guardadas.js).
import { escapar as x } from "./texto.js";

const CHAVE = "guardadas";
export const guardadas = () => { try { const l = JSON.parse(localStorage.getItem(CHAVE)); return Array.isArray(l) ? l.filter((g) => typeof g?.rota === "string") : []; } catch { return []; } };
/** false quando o aparelho não deixa gravar, por falta de espaço. */
export const gravar = (todas) => { try { localStorage.setItem(CHAVE, JSON.stringify(todas)); return true; } catch { return false; } };

/** O endereço que continua valendo quando a pessoa troca de cidade: "#/p/divida" é o da cidade de agora; guardado, diz de qual ela é. O do estado diz o estado. */
export const fixa = (rota, l) => (l.outra || l.lugar === "brasil" ? rota : rota.replace(l.raiz, l.lugar === "estado" ? `#/uf/${l.uf}/` : `#/de/${l.ibge}/`));
/** O contrário: a da cidade escolhida, e a do estado dela, abrem nas telas de sempre, com as abas do Início na volta. `c`: a cidade escolhida, se há uma. */
export const daqui = (rota, c) => (c ? rota.replace(`#/de/${c.ibge}/`, "#/").replace(`#/uf/${c.uf}/`, "#/estado/") : rota);

/** A resposta que está no quadro, em uma linha. Antes do palpite, não há. */
function respostaDo(quadro) {
  const r = quadro.querySelector(".grande, .fala"), num = r?.querySelector(".num")?.textContent.trim();
  return num === "?" ? "" : (num ? `${num} ${r.querySelector(".ao-lado")?.textContent.trim() ?? ""}` : r?.textContent ?? "").replace(/\s+/g, " ").trim();
}
/** O botão "Guardar" da tela de perguntas. `daVez()`: a pergunta que está à vista; `lugar`: de quem ela é. A que aparece em dois lugares (na área e no assunto) tem um endereço só para
 *  guardar (`guarda`). Nas áreas as perguntas têm nomes gerais ("É muito ou pouco?"), e por isso o nome da área vai junto. */
export function ligarGuardar(tela, daVez, lugar) {
  const botao = tela.querySelector("[data-guardar]"), main = tela.querySelector("main");
  const item = () => { const q = daVez(); return { rota: fixa(q.guarda ?? q.rota, lugar), p: q.p, icone: q.icone, cor: [...main.classList].find((k) => k.startsWith("cor-")), onde: [main.dataset.assunto, lugar.assina].filter(Boolean).join(" · "), r: respostaDo(tela.querySelector(".quadro.vez")), quando: Date.now() }; };
  const mostrar = (sim) => { botao.setAttribute("aria-pressed", sim); botao.querySelector("span").textContent = sim ? "Guardada" : "Guardar"; };
  botao.onclick = () => {
    const novo = item(), todas = guardadas(), resto = todas.filter((g) => g.rota !== novo.rota), entra = resto.length === todas.length;
    if (!gravar(entra ? [novo, ...resto] : resto)) return recado("Não deu para guardar: o telefone está sem espaço.");
    mostrar(entra);
    recado(entra ? "Guardada. Fica no Início." : "Não está mais guardada.");
  };
  /** A cada pergunta que entra, e depois do palpite. A guardada ganha a resposta de agora, que pode ter mudado; antes do palpite não há resposta, e fica a que estava. */
  return () => {
    const novo = item(), todas = guardadas(), k = todas.findIndex((g) => g.rota === novo.rota);
    mostrar(k >= 0);
    if (k >= 0) gravar(todas.map((g, n) => (n !== k ? g : novo.r ? novo : { ...novo, r: g.r, quando: g.quando })));
  };
}
let apaga;
/** Um recado curto, por cima da tela. */
export function recado(texto) {
  document.querySelector(".recado-curto")?.remove();
  clearTimeout(apaga);
  document.body.insertAdjacentHTML("beforeend", `<p class="recado-curto" role="status">${x(texto)}</p>`);
  apaga = setTimeout(() => document.querySelector(".recado-curto")?.remove(), 2200);
}
