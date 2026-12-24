// O que as telas da cidade têm em comum: voltar para onde a pessoa estava, a passagem de uma tela para a outra e as peças pequenas.
import { deCidade, escapar as x } from "./texto.js";

const ponta = (d, classe) => `<svg class="${classe}" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${d}"/></svg>`;
export const SETA = ponta("M9 5l7 7-7 7", "seta"), VOLTA = ponta("M15 5l-7 7 7 7", "volta"), FORA = ponta("M7 17L17 7M9 7h8v8", "seta");
export const reais = (n) => `R$\u00a0${n}`;
export const milhar = (n) => new Intl.NumberFormat("pt-BR", Number.isInteger(n) ? {} : { minimumFractionDigits: n < 10 ? 2 : 0 }).format(n);

// ---- Voltar ----
// O caminho que a pessoa fez, com o nome de cada tela: "voltar" volta de verdade, em vez de abrir a tela de antes por cima. Cada endereço do histórico
// guarda a posição dele, e assim a lista daqui nunca se separa do histórico do aparelho, mesmo quando uma tela dá lugar a outra (desviar).
const trilha = [], lembrar = [];
let aqui = globalThis.history?.state?.i ?? 0, trocando = false, voltou = false, nomes = { "#/inicio": "Início" };
trilha[aqui] = location.hash;
if (globalThis.history) { history.replaceState({ i: aqui }, ""); history.scrollRestoration = "manual"; }
addEventListener("hashchange", () => {
  const i = history.state?.i, busca = document.querySelector("#tela .busca"), lista = document.querySelector("#tela #lista");
  // O que a pessoa tinha escrito na busca, até onde tinha ido: volta igual, se ela voltar.
  lembrar[aqui] = { tela: trilha[aqui], y: scrollY, busca: busca?.value ?? "", filtro: document.querySelector("#tela #filtro")?.value ?? "", vistos: lista?.children.length ?? 0 };
  voltou = i !== undefined && i < aqui;
  if (i !== undefined) aqui = i;
  else { if (!trocando) { aqui++; trilha.length = lembrar.length = aqui; } history.replaceState({ i: aqui }, ""); }
  trocando = false;
  trilha[aqui] = location.hash;
});
const anterior = () => (aqui > 0 ? trilha[aqui - 1] : undefined);
/** Vai para `tela` no lugar desta. Se ela é a de antes, volta: dois endereços iguais seguidos deixariam um "voltar" que não faz nada. */
export function desviar(tela) {
  if (tela === location.hash) return;
  if (tela === anterior()) return history.back();
  trocando = tela.startsWith("#");
  location.replace(tela);
}
/** Os nomes das telas são os da cidade de antes. */
export const esquecerNomes = () => { nomes = { "#/inicio": "Início" }; };
/** Depois de desenhar: se a pessoa voltou para cá, a busca, a escolha e o lugar na lista voltam também. */
export function repor(tela) {
  const antes = voltou ? lembrar[aqui] : null;
  if (antes?.tela !== location.hash) return;
  const busca = tela.querySelector(".busca"), filtro = tela.querySelector("#filtro"), lista = tela.querySelector("#lista"), mais = tela.querySelector("#mais");
  if (filtro && antes.filtro !== filtro.value) { filtro.value = antes.filtro; filtro.onchange?.(); }
  if (busca && antes.busca) { busca.value = antes.busca; busca.oninput?.(); }
  while (mais && !mais.hidden && lista.children.length < antes.vistos) mais.onclick();
  scrollTo(0, antes.y);
}
/** O botão de cima. Quem chegou de outro lugar (a busca, uma ligação no texto) volta para lá; senão, vai para a tela de cima. */
export function botaoVoltar(tela, nome) {
  const antes = anterior();
  return antes && nomes[antes] ? `<button type="button" class="voltar" data-voltar>${VOLTA}<span>${x(nomes[antes])}</span></button>` : `<button type="button" class="voltar" data-voltar="${tela}">${VOLTA}<span>${x(nome)}</span></button>`;
}
/** A próxima pergunta fica no lugar desta: um só "voltar" leva ao assunto. */
export function proxima(depois, assunto, volta) {
  return depois ? `<button type="button" class="proxima" data-ir="${depois.tela}"><span>Próxima: ${x(depois.nome)}</span>${SETA}</button>` : `<button type="button" class="proxima" data-voltar="${volta}"><span>${assunto ? `Voltar para ${x(assunto)}` : "Ver outras perguntas"}</span>${SETA}</button>`;
}

// ---- Trocar de tela ----
/** A faixa tocada cresce até virar a tela (e encolhe na volta), onde o aparelho sabe fazer isso. */
function animar(jeito, desenhar) {
  if (!document.startViewTransition || matchMedia("(prefers-reduced-motion: reduce)").matches || !document.getElementById("tela").firstElementChild) return desenhar();
  document.documentElement.dataset.jeito = jeito;
  document.startViewTransition(desenhar).finished.finally(() => delete document.documentElement.dataset.jeito);
}
/** Desenha a tela {html, titulo, nome, site, ligar}. `nome` é como o botão de voltar a chama; `site`, o endereço dela no site, para enviar. */
export function pintar(t, mostrar) {
  const lado = document.querySelector(".resposta") && t.html.includes('class="cheia assunto resposta');
  animar(lado ? "lado" : "entra", () => {
    if (mostrar(t.html, t.titulo) === false) return;   // a pessoa já foi para outra tela
    nomes[location.hash] = t.nome;
    document.documentElement.dataset.site = t.site ?? "";
    const tela = document.getElementById("tela");
    tela.querySelectorAll("[data-voltar]").forEach((b) => { b.onclick = () => (b.dataset.voltar ? desviar(b.dataset.voltar) : history.back()); });
    tela.querySelectorAll("[data-ir]").forEach((b) => { b.onclick = () => desviar(b.dataset.ir); });
    ligarColunas(tela);
    t.ligar?.(tela);
    repor(tela);
  });
}
/** Com a internet lenta, a tela diz que está abrindo, e dá para voltar. */
export function abrindo(mostrar) {
  if (mostrar(`<main class="cheia assunto"><div class="topo-assunto fino"><button type="button" class="voltar">${VOLTA}<span>Voltar</span></button></div><div class="miolo"><p class="texto" role="status">Abrindo…</p></div></main>`, "Abrindo") !== false) document.querySelector("#tela .voltar").onclick = () => history.back();
}

/** Espera a tela ficar pronta; se demorar, avisa que está abrindo. */
export async function esperar(tela, mostrar) {
  const relogio = setTimeout(() => abrindo(mostrar), 300);
  try { return await tela; } finally { clearTimeout(relogio); }
}

/** Os números não vieram: o mesmo endereço, com o botão de tentar de novo. */
export function semDados(c, mostrar, titulo = `Não deu para abrir os números ${deCidade(c.nome)}`) {
  pintar({ nome: "Sem internet", titulo: "Sem internet", html: `<main class="cheia assunto">
    <div class="topo-assunto fino">${botaoVoltar("#/inicio", "Início")}</div>
    <div class="miolo">
      <h1 tabindex="-1">${x(titulo)}</h1>
      <p class="texto">Confira a internet e tente de novo.</p>
      <button type="button" class="botao" id="de-novo">Tentar de novo</button>
    </div>
  </main>`, ligar: (tela) => { tela.querySelector("#de-novo").onclick = () => dispatchEvent(new Event("tentar")); } }, mostrar);
}

// ---- As peças ----
/** Uma coluna por ano (ou por mês). Tocar numa mostra o valor dela no alto; começa pela última sem ressalva. `l`: [nome, valor escrito, altura, ressalva]; a
 *  ressalva 1 risca a coluna, e a 2 deixa só o lugar dela, porque o dado não existe. */
export function colunas(l, titulo) {
  const maior = Math.max(...l.map(([, , a]) => a), 0.0001);
  return `<div class="colunas" role="group" aria-label="${x(titulo)}"><p class="lida" aria-live="polite"></p>
    <div class="fila">${l.map(([nome, valor, altura, riscada]) => `<button type="button" data-nome="${x(nome)}" data-valor="${x(valor)}" aria-label="${x(nome)}: ${x(valor)}"><i${riscada ? ` class="${riscada === 2 ? "falta" : "riscada"}"` : ""} style="height:${riscada === 2 ? 0 : Math.max(1.5, (100 * altura) / maior)}%"></i></button>`).join("")}</div>
    <p class="pontas"><span>${x(l[0][0])}</span><span>${x(l.at(-1)[0])}</span></p></div>`;
}
export function ligarColunas(tela) {
  tela.querySelectorAll(".colunas").forEach((c) => {
    const bs = [...c.querySelectorAll("button")], lida = c.querySelector(".lida");
    const mostrar = (b) => { bs.forEach((o) => o.setAttribute("aria-pressed", o === b)); lida.innerHTML = `<span>${x(b.dataset.nome)}</span><b>${x(b.dataset.valor)}</b>`; };
    bs.forEach((b) => { b.onclick = () => mostrar(b); });
    // Passar o dedo por cima vale como tocar em cada uma.
    c.querySelector(".fila").addEventListener("pointermove", (e) => { const b = document.elementFromPoint(e.clientX, e.clientY)?.closest?.(".fila button"); if (b && c.contains(b)) mostrar(b); });
    mostrar(bs.findLast((b) => !b.firstChild.className) ?? bs.at(-1));
  });
}
