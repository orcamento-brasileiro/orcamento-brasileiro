// A barra de baixo da conversa (ajudante.js) enquanto a pessoa usa a voz. A conversa continua na tela: só o lugar de escrever muda. São dois jeitos:
// - ditar (o microfone): a fala vira texto, e volta para o campo, para a pessoa arrumar, ou vai direto, com a seta;
// - conversar (a onda, e o botão "Conversar" do iPhone): a pergunta vai sozinha quando a pessoa se cala, a resposta é lida em voz alta, e o telefone volta a ouvir, até ela encerrar ou ninguém falar.
// O telefone nunca ouve enquanto fala: assim não responde à própria voz.
import { calar, ouvir, parar } from "./avisos.js";
import { calarVoz, dizer } from "./fala.js";
import { escutar } from "./ouvir.js";
import { escapar as x } from "./texto.js";

const TRACOS = 44;
const figura = (d) => `<svg width="23" height="23" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
export const MICROFONE = figura(`<rect x="9" y="3.500" width="6" height="10.500" rx="3"/><path d="M5.500 11.500a6.500 6.500 0 0 0 13 0M12 18v3"/>`), ONDA = figura(`<path d="M4 10.500v3M8 7.500v9M12 4v16M16 7.500v9M20 10.500v3"/>`);
const PARAR = `<svg width="18" height="18" viewBox="0 0 26 26" aria-hidden="true"><rect x="1" y="1" width="24" height="24" rx="5" fill="currentColor"/></svg>`, SETA = figura(`<path d="M12 19V5M6 11l6-6 6 6"/>`), FECHAR = figura(`<path d="M6.500 6.500l11 11M17.500 6.500l-11 11"/>`);
const NEGADO = "O telefone não deixou usar o microfone. Para mudar, abra os ajustes do telefone e procure Orçamento.", SEM = "Este telefone não passa a fala para texto sozinho. Use o microfone do teclado.";

export const barraDaVoz = () => `<section class="escuta" aria-label="Voz" hidden>
    <p class="dito" tabindex="-1"></p>
    <div class="linha"><div class="onda" aria-hidden="true">${`<i></i>`.repeat(TRACOS)}</div><button type="button" class="segundo"></button><button type="button" class="primeiro"></button></div>
  </section>`;
/** O que se lê em cada momento. A última palavra ainda pode mudar: por isso fica mais clara. */
export function dito(estado, texto = "") {
  if (estado === "falando") { const palavras = texto.trim().split(/\s+/), ultima = palavras.pop(); return `<i>${x(palavras.join(" "))} <span>${x(ultima)}…</span></i>`; }
  return { pronta: "Pode falar", pensando: "Só um momento…", dizendo: "Respondendo…", nada: "Não ouvi nada. Toque no microfone para falar." }[estado];
}
/** O botão escuro da direita, em cada momento. */
export const principal = (estado) => ({ dizendo: [PARAR, "Interromper e falar"], nada: [MICROFONE, "Falar"] }[estado] ?? [SETA, "Perguntar"]);
/** A onda anda: o som de agora entra pela direita, e o de antes sai pela esquerda. */
export const andar = (niveis, nivel) => [...niveis.slice(1), Math.min(1, Math.max(0, nivel))];

/** `escrito(texto)`: o que foi ditado volta para o campo; `perguntou(texto)`: a pergunta vai, e a promessa traz o que ler em voz alta; `aberta(sim)`: esta barra está no lugar do campo; `semVoz(recado)`: não dá para
 *  ouvir, e por quê. Devolve {abrir(modo), responder(pergunta), conversando(), fechar()}. */
export function ligarEscuta(painel, { escrito, perguntou, aberta, semVoz }) {
  const lugar = painel.querySelector(".dito"), tracos = [...painel.querySelectorAll(".onda i")], primeiro = painel.querySelector(".primeiro"), segundo = painel.querySelector(".segundo");
  let estado = "", modo = "", vez = 0, maior = 0, mandar = false, niveis = tracos.map(() => 0);
  const onda = (nivel) => { maior = Math.max(maior * 0.97, nivel, 0.3); niveis = andar(niveis, nivel / maior); niveis.forEach((n, i) => { tracos[i].style.height = `${Math.round(4 + n * 26)}px`; }); };
  const quieta = () => { maior = 0; niveis = tracos.map(() => 0); tracos.forEach((t) => { t.style.height = ""; }); };
  const ficar = (novo, texto) => {
    painel.dataset.estado = estado = novo;
    lugar.innerHTML = dito(novo, texto);
    lugar.scrollTop = lugar.scrollHeight;   // numa pergunta comprida, o que se vê é o fim
    const [desenho, nome] = principal(novo);
    if (primeiro.ariaLabel !== nome) { primeiro.innerHTML = desenho; primeiro.ariaLabel = nome; }
    primeiro.disabled = novo === "pensando";
    if (novo !== "falando") quieta();
  };
  const mostrar = (qual) => {
    modo = qual;
    segundo.innerHTML = qual === "ditar" ? PARAR : FECHAR;
    segundo.ariaLabel = qual === "ditar" ? "Parar de ditar" : "Encerrar a voz";
    if (painel.hidden) { painel.hidden = false; aberta(true); }
  };
  const fechar = () => { vez += 1; if (painel.hidden) return; painel.hidden = true; calarVoz(); calar(); aberta(false); };
  const comecar = async () => {
    const minha = ++vez;
    mandar = false;
    calarVoz();
    ficar("pronta");
    lugar.focus({ preventScroll: true });
    const o = await ouvir(modo === "ditar");
    if (minha !== vez || !painel.isConnected || (o !== "negado" && o !== "sem")) return;
    fechar();
    semVoz(o === "negado" ? NEGADO : SEM);
  };
  /** A pergunta está indo; a resposta é lida, e depois o telefone volta a ouvir. */
  const responder = async (pergunta) => {
    const minha = ++vez;
    calarVoz();
    calar();
    mostrar("conversar");
    ficar("pensando");
    const resposta = await pergunta();
    if (minha !== vez || !painel.isConnected) return;
    if (!resposta) return fechar();
    ficar("dizendo");
    dizer(resposta);
  };
  const largar = escutar(({ o, texto, nivel }) => {
    if (painel.hidden || !painel.isConnected) return;
    const ouvindo = estado === "pronta" || estado === "falando";
    if (o === "nivel" && ouvindo) onda(nivel);
    else if (o === "texto" && texto && ouvindo) ficar("falando", texto);
    else if (o === "falou" && estado === "dizendo") comecar();
    else if (o === "fim" && modo === "ditar") { const vai = mandar; fechar(); if (texto) (vai ? perguntou : escrito)(texto); }
    else if (o === "fim" && texto && ouvindo) responder(() => perguntou(texto));
    else if (o === "fim" && estado !== "pensando") { calarVoz(); ficar("nada"); lugar.focus({ preventScroll: true }); }
  });
  addEventListener("hashchange", () => { largar(); fechar(); }, { once: true });
  primeiro.onclick = () => { if (estado === "nada" || estado === "dizendo") return comecar(); mandar = true; parar(); };
  segundo.onclick = () => (modo === "ditar" ? parar() : fechar());
  return { abrir(qual) { mostrar(qual); comecar(); }, responder, conversando: () => !painel.hidden && modo === "conversar", fechar };
}
