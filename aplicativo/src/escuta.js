// A tela que o botão "Conversar" abre, já ouvindo (ios/Orcamento/Tela.swift e Voz.swift): a pergunta aparece em letra grande enquanto a pessoa fala, e a resposta vem sozinha quando ela se
// cala ou toca em "Pronto". Fica por cima da conversa (ajudante.js), e assim "Prefiro escrever" abre o teclado no mesmo toque, como o iPhone exige.
import { calar, ouvir, parar } from "./avisos.js";
import { escutar } from "./ouvir.js";
import { escapar as x } from "./texto.js";

const TRACOS = 16, FECHAR = `<svg width="23" height="23" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" aria-hidden="true"><path d="M6.500 6.500l11 11M17.500 6.500l-11 11"/></svg>`;
export const MICROFONE = `<svg class="mic" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="9" y="3.500" width="6" height="10.500" rx="3"/><path d="M5.500 11.500a6.500 6.500 0 0 0 13 0M12 18v3"/></svg>`;
const PARAR = `<svg class="quadrado" width="26" height="26" viewBox="0 0 26 26" aria-hidden="true"><rect x="1" y="1" width="24" height="24" rx="6" fill="currentColor"/></svg>`;
const NEGADO = "O telefone não deixou usar o microfone. Para mudar, abra os ajustes do telefone e procure Orçamento.", SEM = "Este telefone não passa a fala para texto sozinho. Use o microfone do teclado.";

export const telaDeEscuta = () => `<section class="escuta" aria-labelledby="o-que-saber" hidden>
    <button type="button" class="fechar" data-sair aria-label="Fechar">${FECHAR}</button>
    <div class="dito"></div>
    <div class="onda" aria-hidden="true">${`<i></i>`.repeat(TRACOS)}</div>
    <p class="quando">Quando você parar de falar, a resposta aparece.</p>
    <button type="button" class="pronto-ou-falar"><span class="bola"></span><b></b></button>
    <button type="button" class="simples" data-escrever>Prefiro escrever</button>
  </section>`;
/** O que se lê em cada momento. A última palavra ainda pode mudar: por isso fica mais clara. */
export function dito(estado, texto = "", quem = "o próprio aplicativo") {
  if (estado === "nada") return `<h2 id="o-que-saber" tabindex="-1">Não ouvi nada.</h2><p role="status">Toque para falar de novo.</p>`;
  if (estado !== "falando") return `<h2 id="o-que-saber" tabindex="-1">O que você quer saber?</h2><p>Pode falar. Quem responde é ${quem}.</p><p class="por-exemplo">Por exemplo:<br>“Quanto vai para a saúde?”</p>`;
  const palavras = texto.trim().split(/\s+/), ultima = palavras.pop();
  return `<p id="o-que-saber">Estou ouvindo</p><p class="falado">${x(palavras.join(" "))} <span>${x(ultima)}…</span></p>`;
}
/** A altura de cada traço, de 0 a 1, para a força da voz: alta no meio e baixa nas pontas. */
export const alturas = (nivel) => Array.from({ length: TRACOS }, (_, i) => nivel * (0.35 + 0.65 * Math.sin((Math.PI * (i + 0.5)) / TRACOS)) * (i % 2 ? 0.62 : 1));

/** `ouviu(texto)`: a pergunta; `escrever()`: a pessoa prefere o teclado; `sair()`: o X; `semVoz(recado)`: não dá para ouvir, e por quê; `quem()`: quem vai responder. Devolve {abrir, fechar}. */
export function ligarEscuta(painel, { ouviu, escrever, sair, semVoz, quem }) {
  const lugar = painel.querySelector(".dito"), tracos = [...painel.querySelectorAll(".onda i")], botao = painel.querySelector(".pronto-ou-falar");
  let estado = "", maior = 0;
  const onda = (nivel) => { maior = Math.max(maior * 0.97, nivel, 0.3); alturas(nivel / maior).forEach((h, i) => { tracos[i].style.height = `${Math.max(7, Math.round(h * 100))}px`; }); };
  const ficar = (novo, texto) => {
    const mudou = novo !== estado;
    painel.dataset.estado = estado = novo;
    lugar.innerHTML = dito(novo, texto, quem?.());
    lugar.scrollTop = novo === "falando" ? lugar.scrollHeight : 0;   // numa pergunta comprida, o que se vê é o fim
    if (!mudou) return;
    botao.querySelector(".bola").innerHTML = novo === "nada" ? MICROFONE : PARAR;
    botao.querySelector("b").textContent = novo === "nada" ? "Falar" : "Pronto";
    if (novo !== "falando") onda(0);
    // Na tela baixa com letra grande não cabe tudo: primeiro falta o exemplo; depois, o aviso de que a resposta vem sozinha.
    const quando = painel.querySelector(".quando");
    quando.hidden = false;
    if (novo === "pronta") for (const e of [lugar.querySelector(".por-exemplo"), quando]) if (lugar.scrollHeight > lugar.clientHeight + 1) e.hidden = true;
  };
  const fechar = () => { if (!painel.hidden) { painel.hidden = true; calar(); } };
  const comecar = async () => {
    globalThis.speechSynthesis?.cancel();   // a resposta que estava sendo lida em voz alta
    maior = 0;
    ficar("pronta");
    lugar.querySelector("h2").focus({ preventScroll: true });
    const o = await ouvir();
    if (painel.hidden || !painel.isConnected || (o !== "negado" && o !== "sem")) return;
    fechar();
    semVoz(o === "negado" ? NEGADO : SEM);
  };
  const largar = escutar(({ o, texto, nivel }) => {
    if (painel.hidden || !painel.isConnected) return;
    if (o === "nivel" && estado !== "nada") onda(nivel);
    else if (o === "texto" && texto) ficar("falando", texto);
    else if (o === "fim" && !texto) { ficar("nada"); lugar.querySelector("h2").focus({ preventScroll: true }); }
    else if (o === "fim") { painel.hidden = true; ouviu(texto); }
  });
  addEventListener("hashchange", () => { largar(); fechar(); }, { once: true });
  botao.onclick = () => (estado === "nada" ? comecar() : parar());
  painel.querySelector("[data-sair]").onclick = () => { fechar(); sair(); };
  painel.querySelector("[data-escrever]").onclick = () => { fechar(); escrever(); };
  return { abrir() { painel.hidden = false; comecar(); }, fechar };
}
