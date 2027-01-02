// O relógio das perguntas, como nos Stories: a barrinha do alto enche no tempo de ler o que está na tela, e a próxima pergunta entra sozinha.
// Quem está lendo manda nele. Segurar o dedo para, e soltar continua. Rolar, mexer no gráfico, dar o palpite ou mandar para alguém param nesta pergunta. O botão do alto
// para em todas, e o aparelho lembra. Com "reduzir movimento" ou com o leitor de tela ligado, nada passa sozinho. Na última pergunta, acaba.
import { leitorDeTela } from "./avisos.js";

/** Quanto tempo a pergunta fica, em milésimos: o de ler as palavras à vista, com um respiro. As que vêm depois da figura contam menos, porque quem quer lê-las segura o dedo ou rola. */
export const tempoDeLer = (palavras, depois = 0, comFigura = false) => Math.round(Math.min(comFigura ? 14000 : 25000, Math.max(6000, 3000 + 220 * palavras + 80 * depois)));

const FIGURA = ".colunas, .lista, .barras, .figura, .coluna", CALADAS = ".pe-do-quadro, .so-leitor, svg";
/** As palavras que se veem sem rolar, antes e depois da figura. */
function palavrasDe(secao) {
  const fim = secao.querySelector(".pe-do-quadro").getBoundingClientRect().top, figura = secao.querySelector(FIGURA), faixa = document.createRange(), textos = document.createTreeWalker(secao, NodeFilter.SHOW_TEXT);
  let antes = 0, depois = 0;
  while (textos.nextNode()) {
    const t = textos.currentNode;
    if (!t.data.trim() || t.parentElement.closest(CALADAS)) continue;
    faixa.selectNodeContents(t);
    const r = faixa.getBoundingClientRect();
    if (!r.height || r.top >= fim) continue;
    const quantas = t.data.trim().split(/\s+/).length * Math.min(1, (fim - r.top) / r.height);
    if (figura && !figura.contains(t) && figura.compareDocumentPosition(t) & Node.DOCUMENT_POSITION_FOLLOWING) depois += quantas; else antes += quantas;
  }
  return [antes, depois, !!figura];
}
const guardado = (valor) => { try { return valor === undefined ? localStorage.getItem("passa-sozinha") : localStorage.setItem("passa-sozinha", valor); } catch { return null; } };

/** `passar`: vai para a próxima; devolve o que a fileira de perguntas avisa: `comecar(i)`, a pergunta que entra; `parou()`, a fileira parou nela; `lendo()`, se a pessoa está lendo esta. */
export function ligarRelogio(tela, { parado, passar }) {
  const fileira = tela.querySelector(".fileira"), secoes = [...fileira.children], barra = tela.querySelector(".passos"), botao = tela.querySelector("[data-tempo]");
  if (!botao) return { comecar() {}, parou() {}, lendo: () => false };
  const passos = [...barra.children], presa = new Set();   // por que ele está parado agora
  let quer = !parado && guardado() !== "nao", atual = 0;
  botao.hidden = parado;
  const mostrar = () => {
    barra.classList.toggle("em-pausa", !quer || presa.size > 0);
    barra.classList.toggle("sem-relogio", !quer);
    const anda = quer && !presa.has("lendo");
    botao.dataset.tempo = anda ? "anda" : "para";
    botao.setAttribute("aria-label", anda ? "Parar de passar sozinha" : "Passar sozinha");
  };
  const prender = (motivo) => { presa.add(motivo); mostrar(); }, soltar = (motivo) => { if (presa.delete(motivo)) mostrar(); };
  const ler = () => { if (quer && !presa.has("lendo")) prender("lendo"); };
  /** A barrinha recomeça do zero, e quando acaba de encher entra a próxima. O navegador às vezes avisa que ela acabou logo ao continuar de uma parada, sem ter enchido: aí, de novo. */
  const encher = (i) => {
    const risco = document.createElement("b"), tempo = tempoDeLer(...palavrasDe(secoes[i]));
    passos[i].style.setProperty("--tempo", `${tempo}ms`);
    passos[i].replaceChildren(risco);
    risco.onanimationend = (e) => {
      if (!fileira.isConnected || i !== atual) return;
      if (e.elapsedTime * 1000 < tempo - 100) encher(i);
      else if (secoes[i + 1]) passar(i + 1);
      else botao.style.visibility = "hidden";   // na última não há mais o que parar
    };
  };
  const comecar = (i) => {
    atual = i;
    presa.clear();
    presa.add("passando");
    if (secoes[i].querySelector(".palpite")) presa.add("palpite");
    if (document.querySelector("dialog[open]")) presa.add("folha");
    encher(i);
    botao.style.visibility = "";
    mostrar();
    leitorDeTela().then((sim) => { if (sim && !parado) { parado = botao.hidden = true; quer = false; mostrar(); } });
  };
  botao.onclick = () => { quer = botao.dataset.tempo === "para"; guardado(quer ? "sim" : "nao"); presa.delete("lendo"); mostrar(); };

  secoes.forEach((s, i) => s.addEventListener("scroll", () => { if (i === atual && s.scrollTop > 16) ler(); }, { passive: true }));
  fileira.addEventListener("pointerdown", (e) => { if (e.target.closest(".colunas")) ler(); }, { passive: true });
  fileira.addEventListener("focusin", (e) => { if (e.target.matches(":focus-visible") && !e.target.matches("h2")) ler(); });   // quem anda pelo teclado
  fileira.addEventListener("fazendo", () => prender("imagem"));   // mandar.js: a imagem é a desta pergunta, e demora um instante
  fileira.addEventListener("feita", () => soltar("imagem"));
  fileira.addEventListener("mandando", ler);
  fileira.addEventListener("respondeu", () => { comecar(atual); soltar("passando"); });   // dinheiro.js: depois do palpite, há uma resposta para ler
  // O dedo segura também no alto e nas ações: senão a pergunta trocaria debaixo do toque. O clique, e o deslizar de quem passou com o dedo, só vêm um instante depois de ele sair.
  let saiu;
  for (const onde of [barra.parentElement, fileira, tela.querySelector(".acoes-do-pe")]) {
    onde.addEventListener("touchstart", () => { clearTimeout(saiu); prender("dedo"); }, { passive: true });
    for (const g of ["touchend", "touchcancel"]) onde.addEventListener(g, (e) => { if (!e.touches.length) { clearTimeout(saiu); saiu = setTimeout(() => soltar("dedo"), 300); } }, { passive: true });
  }
  // Uma folha aberta ou o aplicativo fora da tela também param.
  const folhas = new MutationObserver(() => { if (!fileira.isConnected) return folhas.disconnect(); document.querySelector("dialog") ? prender("folha") : soltar("folha"); });
  folhas.observe(document.body, { childList: true });
  const fora = () => { if (!fileira.isConnected) return document.removeEventListener("visibilitychange", fora); document.hidden ? prender("fora") : soltar("fora"); };
  document.addEventListener("visibilitychange", fora);
  // Ela só começa a encher quando a pergunta para, e aí o tempo é contado de novo, com a altura que a tela tem agora.
  return { comecar, parou: () => { if (presa.has("passando")) encher(atual); soltar("passando"); }, lendo: () => presa.has("lendo") };
}
