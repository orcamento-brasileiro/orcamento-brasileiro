// O mapa das ruas na tela inteira, com uma folha embaixo: as telas de "Apontar um problema" até a foto. O mapa é um só: a cada passo muda a folha, e ele continua aberto, no
// mesmo lugar. Sem internet, a folha fica sobre o fundo liso, e a pessoa escreve o endereço.
import { posicao, sabeOnde } from "./avisos.js";
import { figura } from "./figura-do-caso.js";
import { simples } from "./texto.js";

const traco = (d, n = 26) => `<svg width="${n}" height="${n}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
const ALVO = '<circle cx="12" cy="12" r="6.500"/><path d="M12 2.500v3M12 18.500v3M2.500 12h3M18.500 12h3"/><circle cx="12" cy="12" r="1.500"/>';
export const CAMERA = traco('<path d="M4 8h3.500L9 5.500h6L16.500 8H20v11H4z"/><circle cx="12" cy="13" r="3.600"/>');
export const pino = (icone) => `<span class="pino" aria-hidden="true"><svg viewBox="0 0 42 50"><path d="M21 49C12 38 2 31 2 20.500a19 19 0 0 1 38 0C40 31 30 38 21 49z" fill="#fff" stroke="currentColor" stroke-width="1.800"/></svg>${figura(icone)}</span>`;
const CERTO = 100;   // metros: com a localização aproximada, o telefone erra por quarteirões ou por quilômetros, e quem marca o lugar é a pessoa

/** O mapa aberto agora: {ibge, el, ruas, caiu, marcou: a pessoa ou o telefone já disse o lugar, mexeu: foi a pessoa, lugar: o que o telefone respondeu, avisar: a tela da vez}. */
let vivo = null;
const PASSOS = /^#\/apontar(\/tipo|\/obra|\/\w+\/(caso|onde|endereco|fora|foto))?$/;
addEventListener("hashchange", () => {
  if (!vivo || PASSOS.test(location.hash)) return;
  // Fora destas telas o mapa fecha, para não gastar a memória do telefone. Um instante depois, para não apagar no meio da passagem.
  const antes = vivo;
  vivo = null;
  antes.fechado = true;
  setTimeout(() => antes.ruas?.mapa.remove(), 500);
});

/** Abre o mapa da cidade, ou devolve o que já está aberto. `deNovo`: tenta outra vez, se antes não deu. */
export function mapaDe(c, ponto, deNovo = false) {
  if (vivo && vivo.ibge === c.ibge && !(deNovo && vivo.caiu)) return vivo;
  vivo?.ruas?.mapa.remove();
  if (vivo) vivo.fechado = true;
  const v = vivo = { ibge: c.ibge, el: Object.assign(document.createElement("div"), { className: "as-ruas" }), ruas: null, caiu: false, marcou: !!ponto, mexeu: !!ponto, lugar: null, avisar: () => {} };
  v.el.append(document.createElement("div"));
  const mexeu = () => { const antes = v.marcou; v.marcou = v.mexeu = true; if (!antes) v.avisar(); };
  v.abriu = (navigator.onLine === false ? Promise.reject(new Error("sem internet")) : import("./ruas.js").then((m) => m.abrirRuas(v.el.firstChild, { cidade: c, ponto, mexeu, parou: () => v.avisar() }))).then((r) => {
    if (v.fechado) return void r.mapa.remove();
    v.ruas = r;
    v.el.classList.add("pronto");
    // Arrastar não pode ser o único jeito: tocar num lugar leva o ponto até lá.
    r.mapa.on("click", (e) => { if (!v.comPino) return; mexeu(); r.mapa.easeTo({ center: e.lngLat, duration: 260 }); });
    r.mapa.on("idle", () => v.avisar());   // o nome da rua só se sabe depois que o pedaço do mapa chega
    encaixar();
    v.avisar();
  }, () => { v.caiu = true; v.avisar(); });
  if (!ponto && sabeOnde) v.abriu.then(() => { if (!v.caiu && !v.fechado) return ondeEstou(v, true); });
  return v;
}
/** Leva o mapa até onde a pessoa está. `soSeDeixou`: sem pedir a permissão, ao abrir; e só se ela está na cidade escolhida e ainda não mexeu no mapa. */
async function ondeEstou(v, soSeDeixou = false) {
  const p = await posicao({ soSeDeixou });
  if (v.fechado || !v.ruas) return p;
  if (soSeDeixou && (p.lat === undefined || v.mexeu || v.ruas.fora([p.lng, p.lat]))) { v.lugar ??= p.semPermissao ? p : null; v.avisar(); return p; }
  v.lugar = p;
  if (p.lat !== undefined) {
    const certo = !(p.erro > CERTO);
    v.marcou = certo;
    v.mexeu ||= !soSeDeixou;
    v.ruas.ir([p.lng, p.lat], certo ? 17 : 15);
    v.voce?.remove();
    v.voce = v.ruas.marcar([p.lng, p.lat], '<span class="voce"></span>', "center");
  }
  v.avisar();
  return p;
}

let encaixando = false;
/** O ponto fica no meio do pedaço do mapa que a folha deixa ver. */
function encaixar() {
  const tela = vivo?.el.closest(".tela-do-mapa");
  if (!tela) return;
  const H = tela.clientHeight, folha = tela.querySelector(".folha").offsetHeight + (parseFloat(getComputedStyle(tela).getPropertyValue("--teclado")) || 0), alto = Math.min(70, Math.max(0, H - folha - 40)), meio = alto + (H - folha - alto) / 2 + 14;
  tela.style.setProperty("--meio", `${meio}px`);
  tela.style.setProperty("--folha", `${folha}px`);
  tela.classList.toggle("apertada", H - folha < 150);   // na tela baixa, a palavra "Onde estou" passaria por cima do botão de voltar
  if (!vivo.ruas || encaixando) return;
  encaixando = true;   // mudar o tamanho ou a margem do mapa também conta como "parou", e chamaria esta função de novo
  const mapa = vivo.ruas.mapa, de = mapa.getCanvas(), onde = mapa.getContainer();
  if (de.clientWidth !== onde.clientWidth || de.clientHeight !== onde.clientHeight) mapa.resize();
  const p = { top: Math.max(0, 2 * meio - H), bottom: Math.max(0, H - 2 * meio), left: 0, right: 0 }, q = mapa.getPadding();
  if (Math.abs(q.top - p.top) > 1 || Math.abs(q.bottom - p.bottom) > 1) mapa.jumpTo({ padding: p });
  encaixando = false;
}
addEventListener("resize", encaixar);

/** Uma tela do mapa com a folha. `icone`: o ponto aparece; `mudou(v)`: o mapa abriu, parou, não abriu ou o telefone disse o lugar; `onde`: o botão "Onde estou" aparece. */
export function naFolha({ nome, titulo = nome, voltar, html, c, ponto, icone, onde = true, deNovo = false, ligar, mudou = () => {} }) {
  return { nome, titulo, semBarra: true, html: `<main class="cheia tela-do-mapa cor-geral">
    <header class="por-cima">${voltar}</header>
    <section class="folha">${html}</section>
    <div class="o-mapa">${icone ? pino(icone) : ""}${onde && sabeOnde ? `<button type="button" class="onde-estou" aria-label="Usar onde estou" hidden>${traco(ALVO)}<i></i><span></span></button>` : ""}<small hidden>© OpenStreetMap</small></div>
  </main>`, ligar: (tela) => {
    const v = mapaDe(c, ponto, deNovo), main = tela.querySelector(".tela-do-mapa"), oMapa = tela.querySelector(".o-mapa"), botao = tela.querySelector(".onde-estou"), rota = location.hash;
    v.comPino = !!icone;
    oMapa.prepend(v.el);
    const avisar = () => {
      if (!main.isConnected || location.hash !== rota) return;
      main.classList.toggle("sem-ruas", !v.ruas);
      oMapa.querySelector("small").hidden = !v.ruas;
      if (botao) {
        botao.hidden = !v.ruas;
        botao.classList.toggle("negado", !!(v.lugar?.negado || v.lugar?.desligado));
        botao.querySelector("span").textContent = v.lugar?.semPermissao ? "Onde estou" : "";
      }
      mudou(v);
      encaixar();
    };
    v.avisar = avisar;
    if (botao) botao.onclick = async () => {
      botao.disabled = true;
      main.classList.add("procurando");
      await ondeEstou(v);
      botao.disabled = false;
      main.classList.remove("procurando");
    };
    ligar?.(tela, v);
    // No iPhone, o teclado passa por cima da tela sem diminuí-la: a folha sobe junto. A altura inteira é a do documento, porque innerHeight encolhe com o teclado aberto.
    const vv = globalThis.visualViewport, teclado = () => {
      if (!main.isConnected) return vv.removeEventListener("resize", teclado), vv.removeEventListener("scroll", teclado);
      main.style.setProperty("--teclado", `${Math.max(0, Math.round(document.documentElement.clientHeight - vv.height - vv.offsetTop))}px`);
      encaixar();
    };
    if (vv && main.querySelector("input[type=text], textarea")) { vv.addEventListener("resize", teclado); vv.addEventListener("scroll", teclado); }
    avisar();
  } };
}
/** Um pedaço pequeno do mapa, em volta do ponto, para a última tela. Se não der, fica sem. */
export const retratoDoMapa = (v) => new Promise((pronto) => {
  const mapa = v.ruas.mapa, relogio = setTimeout(() => pronto(""), 700);
  mapa.once("render", () => {
    try {
      const de = mapa.getCanvas(), k = de.width / de.clientWidth, { x, y } = mapa.project(mapa.getCenter()), q = Object.assign(document.createElement("canvas"), { width: 400, height: 180 });
      q.getContext("2d").drawImage(de, (x - 100) * k, (y - 65) * k, 200 * k, 90 * k, 0, 0, 400, 180);
      clearTimeout(relogio);
      pronto(q.toDataURL("image/jpeg", 0.85));
    } catch { pronto(""); }
  });
  mapa.triggerRepaint();
});
/** O que a pessoa escreveu, numa linha só e sem o ponto do fim: entra no meio do texto. */
export const numaLinha = (t) => t.replace(/\s+/g, " ").trim().replace(/[.\s]+$/, "");
export const vazio = (t) => !simples(t).replace(/[^a-z0-9]/g, "");
