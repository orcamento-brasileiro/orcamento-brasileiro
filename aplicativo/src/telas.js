// O que as telas da cidade e do estado têm em comum: voltar para onde a pessoa estava, a passagem de uma tela para a outra e as peças pequenas.
import { acertarTiras } from "./figuras.js";
import { barraDeBaixo } from "./avisos.js";
import { ligarGuardar } from "./guardar.js";
import { ligarRelogio } from "./relogio.js";
import { escapar as x } from "./texto.js";

const ponta = (d, classe) => `<svg class="${classe}" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${d}"/></svg>`;
export const SETA = ponta("M9 5l7 7-7 7", "seta"), VOLTA = ponta("M15 5l-7 7 7 7", "volta"), FORA = ponta("M7 17L17 7M9 7h8v8", "seta"), LISTA = ponta("M9 6h11M9 12h11M9 18h11M4.5 6h.01M4.5 12h.01M4.5 18h.01", "seta");
export const DUVIDA = ponta("M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM9.6 9.4a2.5 2.5 0 1 1 3.4 2.4c-.7.3-1 .8-1 1.6M12 16.6h.01", ""), MANDAR = ponta("M12 15V3.5M7.5 7.5L12 3l4.5 4.5M5 12.5V20h14v-7.5", "");
const PAUSA = ponta("M9 5.5v13M15 5.5v13", "pausa"), TOCA = ponta("M8 5.5v13l10.5-6.5z", "toca");
export const GUARDA = ponta("M6.5 4h11v16L12 15.8 6.5 20z", "guarda"), LUPA = ponta("M17 10.5a6.5 6.5 0 1 1-13 0 6.5 6.5 0 0 1 13 0zM15.5 15.5L21 21", "lupinha");
export const reais = (n) => `R$\u00a0${n}`;
export const milhar = (n) => new Intl.NumberFormat("pt-BR", Number.isInteger(n) ? {} : { minimumFractionDigits: n < 10 ? 2 : 0 }).format(n);

// ---- Voltar ----
// O caminho que a pessoa fez, com o nome de cada tela: "voltar" volta de verdade, em vez de abrir a tela de antes por cima. Cada endereço do histórico
// guarda a posição dele, e assim a lista daqui nunca se separa do histórico do aparelho, mesmo quando uma tela dá lugar a outra (desviar).
const trilha = [], lembrar = [];
let aqui = globalThis.history?.state?.i ?? 0, trocando = false, voltou = false, depois = "", falta = null, nomes = { "#/inicio": "Início" };
trilha[aqui] = location.hash;
if (globalThis.history) { history.replaceState({ ...history.state, i: aqui }, ""); history.scrollRestoration = "manual"; }
addEventListener("hashchange", () => {
  const i = history.state?.i, busca = document.querySelector("#tela .busca"), lista = document.querySelector("#tela #lista");
  // O que a pessoa tinha escrito na busca, até onde tinha ido: volta igual, se ela voltar.
  lembrar[aqui] = { tela: trilha[aqui], y: rolo().scrollTop, busca: busca?.value ?? "", filtro: document.querySelector("#tela #filtro")?.value ?? "", vistos: lista?.children.length ?? 0, anos: [...document.querySelectorAll("#tela .ano select")].map((a) => a.value) };
  voltou = i !== undefined && i < aqui;
  if (i !== undefined) aqui = i;
  else { if (!trocando) { aqui++; trilha.length = lembrar.length = aqui; } history.replaceState({ i: aqui }, ""); }
  trocando = false;
  if (depois && voltou) history.replaceState({ i: aqui }, "", depois);   // voltarPara
  depois = "";
  trilha[aqui] = location.hash;
});
const anterior = () => (aqui > 0 ? trilha[aqui - 1] : undefined);
/** Vai para `tela` no lugar desta. Se ela é a de antes, volta: dois endereços iguais seguidos deixariam um "voltar" que não faz nada. `limpa`: a tela abre do começo, mesmo
 *  que a pessoa tenha deixado nela uma busca. */
export function desviar(tela, limpa = false) {
  if (tela === location.hash) return;
  if (tela === anterior()) { if (limpa) lembrar[aqui - 1] = null; return history.back(); }
  trocando = tela.startsWith("#");
  location.replace(tela);
}
/** Volta à tela de antes com outra escolha nela: o estado tocado na lista aparece no mesmo mapa. Se a de antes não começa com `comeco`, vai para `rota` no lugar desta. */
export function voltarPara(comeco, rota) {
  if (!anterior()?.startsWith(comeco)) return desviar(rota);
  depois = rota + (anterior().match(/\?.*/)?.[0] ?? "");
  history.back();
}
/** Os nomes das telas são os da cidade de antes. */
export const esquecerNomes = () => { nomes = { "#/inicio": "Início" }; };
/** Depois de desenhar: se a pessoa voltou para cá, a busca, a escolha e o lugar na lista voltam também. */
export function repor(tela) {
  const antes = voltou ? lembrar[aqui] : null;
  falta = null;
  if (antes?.tela !== location.hash) return;
  const busca = tela.querySelector(".busca"), filtro = tela.querySelector("#filtro"), lista = tela.querySelector("#lista"), mais = tela.querySelector("#mais");
  if (filtro && antes.filtro !== filtro.value) { filtro.value = antes.filtro; filtro.onchange?.(); }
  if (busca && antes.busca) { busca.value = antes.busca; busca.oninput?.(); }
  tela.querySelectorAll(".ano select").forEach((a, i) => { if (antes.anos?.[i] && antes.anos[i] !== a.value) { a.value = antes.anos[i]; a.onchange?.(); } });
  while (mais && !mais.hidden && lista.children.length < antes.vistos) mais.onclick();
  const r = rolo();
  r.scrollTop = antes.y;
  if (r.scrollTop < antes.y - 1) falta = { tela: location.hash, y: antes.y, ate: r.scrollTop };
  busca?.addEventListener("input", () => { falta = null; }, { once: true });
}
/** O resto da tela chegou depois de desenhada: desce até onde a pessoa estava, se ela ainda não mexeu em nada. */
export function continuar() {
  if (!falta) return;
  const r = rolo();
  if (falta.tela !== location.hash || Math.abs(r.scrollTop - falta.ate) > 2) { falta = null; return; }
  r.scrollTop = falta.y;
  falta.ate = r.scrollTop;
}
/** Se `tela` é a de antes, "voltar" leva a ela. */
export const veioDe = (tela) => anterior() === tela;
/** O botão de cima. Quem chegou de outro lugar (a busca, uma ligação no texto) volta para lá; senão, vai para a tela de cima. */
export function botaoVoltar(tela, nome) {
  const antes = anterior(), deAntes = nome === "Início" && antes?.startsWith("#/inicio") ? nome : nomes[antes];
  return deAntes ? `<button type="button" class="voltar" data-voltar>${VOLTA}<span>${x(deAntes)}</span></button>` : `<button type="button" class="voltar" data-voltar="${tela}">${VOLTA}<span>${x(nome)}</span></button>`;
}
/** A escolha feita na própria tela (um estado no mapa) entra no endereço, e continua lá quando a pessoa volta. */
export const emLugar = (rota) => renomear(rota, nomes[location.hash], [location.hash]);
/** O endereço muda sem trocar de tela: é o que acontece quando a pessoa passa de um quadro para o outro. */
function renomear(rota, nome, daqui) {
  if (rota === location.hash || !daqui.includes(location.hash)) return;   // a pessoa pode já ter tocado em outra tela, que ainda está abrindo
  try { history.replaceState({ i: aqui }, "", rota); } catch { return; }   // o aparelho limita quantas vezes isso pode acontecer em meio minuto
  trilha[aqui] = rota;
  nomes[rota] = nome;
}
/** O toque nos botões de voltar. */
export const ligarVoltar = (tela) => tela.querySelectorAll("[data-voltar]").forEach((b) => { b.onclick = () => (b.dataset.voltar ? desviar(b.dataset.voltar) : history.back()); });
/** A barra do alto: voltar e, à direita, de onde vem o número e mandar para alguém. */
export const barraDoAlto = (voltar, acoes = "") => `<header class="alto"><div class="linha-do-alto">${voltar}${acoes ? `<span class="acoes">${acoes}</span>` : ""}</div></header>`;
export const BOTAO_FONTE = `<button type="button" class="acao" data-fonte aria-label="De onde vem este número">${DUVIDA}</button>`, BOTAO_MANDAR = `<button type="button" class="acao" data-mandar aria-label="Mandar para alguém">${MANDAR}</button>`;
/** Nas telas que são uma lista, o que se manda é o endereço delas no site, sem imagem. */
export const BOTAO_ENDERECO = BOTAO_MANDAR.replace("data-mandar", 'data-mandar="endereco"');

// ---- Trocar de tela ----
/** A faixa tocada cresce até virar a tela (e encolhe na volta), onde o aparelho sabe fazer isso. Ali a tela só muda um instante depois: o que se devolve espera por ela. */
function animar(jeito, desenhar) {
  if (!document.startViewTransition || matchMedia("(prefers-reduced-motion: reduce)").matches || !document.getElementById("tela").firstElementChild) return desenhar();
  document.documentElement.dataset.jeito = jeito;
  const troca = document.startViewTransition(desenhar);
  troca.finished.finally(() => delete document.documentElement.dataset.jeito);
  return troca.updateCallbackDone;
}
/** Desenha a tela {html, titulo, nome, site, ligar}. `nome` é como o botão de voltar a chama; `site`, o endereço dela no site, para enviar; `tituloDaFonte`, o da folha do "?"; `assina`, o que
 *  muda no que vai em "mandar": {assina: o pé da imagem, lugar, texto: a mensagem}; `semBarra`: a barra do aplicativo some. Quem ainda vai mexer na tela espera (await) ela estar desenhada. */
export function pintar(t, mostrar) {
  const desenhar = () => animar("entra", () => {
    if (mostrar(t.html, t.titulo) === false) return;   // a pessoa já foi para outra tela
    nomes[location.hash] = t.nome;
    site = t.site ?? "";
    document.documentElement.dataset.site = site;
    quadroDaVez = t;
    const tela = document.getElementById("tela");
    ligarVoltar(tela);
    tela.querySelectorAll("[data-fonte]").forEach((b) => { b.onclick = async () => abrirCartao(daVez()?.tituloDaFonte ?? "De onde vem este número", (await daVez()?.fonte?.()) || "<p>Não deu para abrir. Confira a internet e tente de novo.</p>", b); });
    acertarTiras(tela);
    ligarColunas(tela);
    t.ligar?.(tela);
    repor(tela);
  });
  // A barra muda antes: no meio da passagem, a tela que muda de altura corta o movimento, e na volta a lista parava fora do lugar.
  return barraDeBaixo(!t.semBarra)?.then(desenhar) ?? desenhar();
}
/** Uma folha que sobe do pé da tela: a explicação de uma palavra ou de onde vem o número. `texto` já vem em HTML; `pe`, os botões do fim. */
export function abrirCartao(titulo, texto, botao, pe = `<button type="button" class="botao">Fechar</button>`) {
  if (document.querySelector(".cartao") || !botao.isConnected) return null;
  const cartao = document.createElement("dialog");
  cartao.className = "cartao";
  cartao.setAttribute("aria-labelledby", "do-cartao");
  cartao.innerHTML = `<h2 id="do-cartao" tabindex="-1">${x(titulo)}</h2><div class="do-cartao">${texto}</div>${pe}`;
  document.body.append(cartao);
  const comTeclado = botao.matches(":focus-visible");   // só quem usa teclado precisa ver o contorno na volta
  const sair = () => cartao.close();
  cartao.onclick = (e) => { if (e.target === cartao || e.target.closest("button.botao, [data-fechar]") || e.target.closest('a[href^="#"]')) sair(); };
  cartao.onclose = () => { removeEventListener("hashchange", sair); cartao.remove(); botao.focus({ preventScroll: true, focusVisible: comTeclado }); };
  addEventListener("hashchange", sair);
  cartao.showModal();
  cartao.scrollTop = 0;
  return cartao;
}
/** Com a internet lenta, a tela diz que está abrindo, e dá para voltar. */
export function abrindo(mostrar) {
  if (mostrar(`<main class="cheia assunto">${barraDoAlto(`<button type="button" class="voltar">${VOLTA}<span>Voltar</span></button>`)}<div class="miolo"><p class="texto" role="status">Abrindo…</p></div></main>`, "Abrindo") !== false) document.querySelector("#tela .voltar").onclick = () => history.back();
}

/** Espera a tela ficar pronta; se demorar, avisa que está abrindo. */
export async function esperar(tela, mostrar) {
  const relogio = setTimeout(() => abrindo(mostrar), 300);
  try { return await tela; } finally { clearTimeout(relogio); }
}

/** Os números não vieram: o mesmo endereço, com o botão de tentar de novo. */
export function semDados(c, mostrar, titulo = `Não deu para abrir os números ${c.de}`) {
  pintar({ nome: "Sem internet", titulo: "Sem internet", html: `<main class="cheia assunto">
    ${barraDoAlto(botaoVoltar("#/inicio", "Início"))}
    <div class="miolo">
      <h1 tabindex="-1">${x(titulo)}</h1>
      <p class="texto">Confira a internet e tente de novo.</p>
      <button type="button" class="botao" id="de-novo">Tentar de novo</button>
    </div>
  </main>`, ligar: (tela) => { tela.querySelector("#de-novo").onclick = () => dispatchEvent(new Event("tentar")); } }, mostrar);
}

// ---- Uma pergunta por tela ----
// As perguntas de um assunto ficam lado a lado, cada uma do tamanho da tela, e passam como nos Stories: sozinhas (relogio.js), com o dedo, num toque do lado da tela ou
// no nome da próxima, que fica no pé. A que é maior do que a tela rola para baixo, dentro dela. O endereço acompanha, e "voltar" leva sempre ao assunto. Embaixo, no
// lugar da barra do aplicativo, ficam as três ações. `quadros`: {rota, p (a pergunta), icone, html, site, fonte, guarda (guardar.js), ligar(quadro)}; `lugar`: de quem elas são (lugar.js).
export function leitura({ cor, volta, nomeDaVolta, quadros, rota, fim, lugar }) {
  const qual = Math.max(0, quadros.findIndex((q) => q.rota === rota)), so = quadros.length === 1;
  const passar = (i, classe, dentro) => `<button type="button" class="${classe}" data-para="${i}" aria-label="${classe === "passa" ? "Próxima" : "Anterior"}: ${x(quadros[i].p)}">${dentro}</button>`;
  const pe = (i) => `<div class="pe-do-quadro">${i ? passar(i - 1, "repassa", VOLTA) : ""}${i < quadros.length - 1
    ? passar(i + 1, "passa", `<span><b>${x(quadros[i + 1].p)}</b>${i === qual && !jaPassou() ? `<small class="dica">toque ou arraste</small>` : ""}</span>${SETA}`)
    : `<button type="button" class="fim-da-leitura" data-voltar="${volta}">${so ? VOLTA : LISTA}<span>${x(fim)}</span></button>`}<i class="desce" aria-hidden="true">${SETA}</i></div>`;
  return { nome: quadros[qual].p, semBarra: true, html: `<main class="cheia leitura cor-${cor}">
    <header class="alto"><div class="linha-do-alto">${botaoVoltar(volta, nomeDaVolta)}${so ? "" : `<span class="acoes"><button type="button" class="acao" data-tempo>${PAUSA}${TOCA}</button></span>`}</div>${so ? "" : `<div class="passos" role="img">${quadros.map(() => "<i><b></b></i>").join("")}</div>`}</header>
    <div class="fileira">${quadros.map((q, i) => `<section class="quadro" data-lado="${q.lado ?? ""}">
      <div class="cab">${q.icone}<div><h2 tabindex="-1"${q.p.length > 55 ? ' class="longa mais"' : q.p.length > 32 ? ' class="longa"' : ""}>${x(q.p)}</h2></div></div>
      <div class="dentro">${q.html}</div>
      ${pe(i)}
    </section>`).join("")}</div>
    <div class="acoes-do-pe" role="group" aria-label="Esta pergunta"><button type="button" data-guardar aria-pressed="false">${GUARDA}<span>Guardar</span></button><button type="button" data-fonte>${DUVIDA}<span>De onde vem</span></button><button type="button" data-mandar="historia">${MANDAR}<span>Mandar</span></button></div>
  </main>`, ligar: (tela) => ligarLeitura(tela, quadros, qual, lugar) };
}
const jaPassou = () => { try { return localStorage.getItem("de-lado") === "1"; } catch { return false; } };
let site = "", quadroDaVez = null;
/** O quadro que a pessoa está vendo (ou a tela inteira), para "de onde vem" e "mandar". */
/** No iPhone, o teclado passa por cima da tela sem diminuí-la, e o telefone a empurra para mostrar o campo: o alto e o pé da conversa andam junto, para o X e o campo nunca saírem da vista. */
export function seguirTeclado(main) {
  const vv = globalThis.visualViewport;
  if (!vv) return;
  const seguir = () => {
    if (!main.isConnected) return vv.removeEventListener("resize", seguir), vv.removeEventListener("scroll", seguir);
    const de = vv.scale > 1.01 ? 0 : Math.max(0, Math.round(vv.offsetTop));   // com a tela ampliada pelos dedos, cada coisa fica no lugar dela
    main.style.setProperty("--subiu", `${de}px`);
    main.style.setProperty("--teclado", `${vv.scale > 1.01 ? 0 : Math.max(0, Math.round(document.documentElement.clientHeight - vv.height - de))}px`);
  };
  vv.addEventListener("resize", seguir);
  vv.addEventListener("scroll", seguir);
}
export const daVez = () => quadroDaVez;
/** Onde esta tela rola para baixo: a página ou, numa leitura, a pergunta da vez. */
const rolo = () => document.querySelector("#tela .quadro.vez") ?? document.documentElement;
/** No iPhone, arrastar da beirada esquerda volta de tela. Da segunda pergunta em diante, esse mesmo gesto volta uma pergunta, e o da beirada direita é sempre a próxima (Tela.swift). */
const beirada = (volta) => globalThis.webkit?.messageHandlers?.telas?.postMessage(volta ? "beirada:volta" : "beirada:passa");
function ligarLeitura(tela, quadros, qual, lugar) {
  const fileira = tela.querySelector(".fileira"), secoes = [...fileira.children], passos = [...tela.querySelectorAll(".passos i")], barra = tela.querySelector(".passos"), raiz = document.documentElement;
  const titulo = document.title, parado = matchMedia("(prefers-reduced-motion: reduce)").matches;
  let atual = -1, parada = qual, indo = -1, virando = -1, largura = 0, comDedo = false, relogio;
  /** A pergunta parou na tela: o endereço é o dela, o leitor de tela também, e as outras voltam ao começo. */
  const assentar = () => {
    if (comDedo) return;
    passa.parou();
    if (!fileira.isConnected || !quadros.some((q) => q.rota === location.hash)) return;   // a pessoa pode já ter tocado em outra tela, que ainda está abrindo
    if (virando >= 0 && Math.round(fileira.scrollLeft / largura) !== virando) { irPara(virando, "auto"); return esperar(); }   // virou no meio do gesto: o aparelho ainda levava a fileira para o lugar de antes
    virando = -1;
    secoes.forEach((s, k) => { if (k !== atual) s.scrollTop = 0; });
    const foco = document.activeElement;
    if (atual !== parada && !secoes[atual].contains(foco) && !foco?.closest("dialog")) secoes[atual].querySelector("h2").focus({ preventScroll: true });
    parada = atual;
    renomear(quadros[atual].rota, quadros[atual].p, quadros.map((q) => q.rota));
    beirada(atual === 0);
  };
  /** Só quando a fileira para e o dedo sai: antes disso, a pergunta de antes ainda está à vista, e a pessoa pode desistir. */
  const esperar = () => { clearTimeout(relogio); relogio = setTimeout(assentar, 180); };
  const marcar = (i) => {
    if (i === atual) return;
    if (atual >= 0) { try { localStorage.setItem("de-lado", "1"); } catch { /* só não guarda */ } tela.querySelector(".dica")?.remove(); }
    atual = i;
    quadroDaVez = quadros[i];
    secoes.forEach((s, k) => { s.classList.toggle("vez", k === i); s.inert = k !== i; });
    passos.forEach((p, k) => { p.className = k < i ? "foi" : k === i ? "vez" : ""; });
    passa.comecar(i);
    marcarGuardada();
    barra?.setAttribute("aria-label", `Pergunta ${i + 1} de ${quadros.length}`);
    raiz.dataset.site = quadros[i].site ? new URL(quadros[i].site, site).href : site;
    document.title = titulo.replace(quadros[qual].p, () => quadros[i].p);   // é o que vai na mensagem, junto com o endereço
    esperar();
  };
  // Tocar num lado da tela, onde não há nada para tocar, passa ou volta, como nos Stories. Quem rolou para ler não perde o lugar com um toque. Vale o caminho do toque, e não onde
  // ele caiu: a dica some da tela no primeiro. Enquanto a pergunta desliza, o toque na altura do pé é de quem queria o botão.
  const TEM_TOQUE = "a, button, input, select, label, summary, .termo, .colunas, .palpite, .pe-do-quadro", noPe = (e) => e.target === fileira && e.clientY > secoes[atual].querySelector(".pe-do-quadro").getBoundingClientRect().top;
  const noToque = (e) => e.composedPath().some((n) => n.matches?.(TEM_TOQUE));
  let desde = 0, nele = false;   // conta o que havia debaixo do dedo quando ele desceu: o palpite se abre ao soltar, e no clique as bolinhas já não são para tocar
  fileira.addEventListener("pointerdown", (e) => { desde = performance.now(); nele = noToque(e); }, { passive: true });
  fileira.addEventListener("click", (e) => {
    if (e.defaultPrevented || performance.now() - desde > 350 || nele || passa.lendo() || noPe(e) || noToque(e)) return;
    passar(atual + (e.clientX < innerWidth * 0.3 ? -1 : 1));
  });
  const irPara = (i, jeito) => fileira.scrollTo({ left: i * largura, behavior: jeito });
  // Com o dedo, a pergunta da vez é a que ocupa mais da metade da tela. Pelo botão já é a nova, desde o toque.
  fileira.addEventListener("scroll", () => {
    esperar();
    if (fileira.getBoundingClientRect().width !== largura || virando >= 0) return;   // o telefone virou: quem acerta o lugar é `medir`
    const i = Math.max(0, Math.min(secoes.length - 1, Math.round(fileira.scrollLeft / largura)));
    if (indo >= 0 && i !== indo) return;
    indo = -1;
    marcar(i);
  }, { passive: true });
  for (const g of ["pointerdown", "touchstart", "wheel"]) fileira.addEventListener(g, () => { indo = virando = -1; }, { passive: true });
  fileira.addEventListener("touchstart", () => { comDedo = true; }, { passive: true });
  for (const g of ["touchend", "touchcancel"]) fileira.addEventListener(g, (e) => { comDedo = e.touches.length > 0; esperar(); }, { passive: true });
  const passar = (i, sozinha) => {
    if (!secoes[i]) return;
    const perto = Math.abs(i - atual) === 1;
    marcar(i);
    if (!sozinha) secoes[i].querySelector("h2").focus({ preventScroll: true });
    indo = i;
    virando = -1;
    irPara(i, parado || !perto ? "auto" : "smooth");
  };
  const passa = ligarRelogio(tela, { parado, passar: (i) => passar(i, true) }), marcarGuardada = ligarGuardar(tela, daVez, lugar);
  fileira.addEventListener("respondeu", marcarGuardada);   // dinheiro.js: agora há uma resposta para guardar
  tela.querySelectorAll("[data-para]").forEach((b) => { b.onclick = () => passar(Number(b.dataset.para)); });
  // Em toques seguidos, o botão que vem parar debaixo do dedo (a anterior, a próxima ou "Voltar para…") não é o que a pessoa quis tocar.
  let tocado = "", quando = 0, onde = 0;
  fileira.addEventListener("click", (e) => {
    const b = e.target.closest(".pe-do-quadro button"), agora = performance.now();
    if (!b) return;
    if (tocado && tocado !== b.className && agora - quando < 600 && e.detail && Math.abs(e.clientX - onde) < 60) e.stopPropagation(); else tocado = b.className;
    quando = agora;
    onde = e.clientX;
  }, true);
  // Uma ligação para outra pergunta deste assunto só passa até ela: abrir de novo a mesma tela deixaria um "voltar" que não faz nada.
  fileira.addEventListener("click", (e) => {
    const i = quadros.findIndex((q) => q.rota === e.target.closest("a[href]")?.getAttribute("href"));
    if (i < 0 || i === atual || e.defaultPrevented) return;
    e.preventDefault();
    passar(i);
  });
  // O dedo que passa por cima da barra do alto também troca de pergunta.
  const alto = tela.querySelector(".alto");
  let de = null;
  alto.addEventListener("touchstart", (e) => { de = e.touches.length === 1 ? e.touches[0] : null; }, { passive: true });
  alto.addEventListener("touchend", (e) => { const ate = e.changedTouches[0], dx = de ? ate.clientX - de.clientX : 0; if (Math.abs(dx) > 48 && Math.abs(dx) > 2 * Math.abs(ate.clientY - de.clientY)) passar(atual - Math.sign(dx)); de = null; }, { passive: true });
  // A pergunta que continua para baixo mostra uma seta em cima do pé, até a pessoa chegar ao fim dela.
  const continua = (s) => s.classList.toggle("continua", s.scrollHeight - s.clientHeight - s.scrollTop > 24), altura = new ResizeObserver(() => (fileira.isConnected ? secoes.forEach(continua) : altura.disconnect()));
  secoes.forEach((s) => { s.addEventListener("scroll", () => continua(s), { passive: true }); altura.observe(s); altura.observe(s.querySelector(".dentro")); });
  secoes.forEach((s, i) => quadros[i].ligar?.(s));
  if (!quadros.some((q) => q.rota === location.hash)) renomear(quadros[qual].rota, quadros[qual].p, [location.hash]);   // uma pergunta que este lugar não tem
  marcar(qual);
  beirada(qual === 0);
  // Ao virar o telefone, a largura muda, e a pergunta continua a mesma.
  const medir = () => { const l = fileira.getBoundingClientRect().width; if (l && l !== largura) { if (largura) virando = atual; largura = l; irPara(atual, "auto"); esperar(); } }, olho = new ResizeObserver(() => (fileira.isConnected ? medir() : olho.disconnect()));
  medir();
  olho.observe(fileira);
  secoes[qual].querySelector("h2").focus({ preventScroll: true });
}

// ---- As peças ----
/** Uma coluna por ano (ou por mês). Tocar numa, ou passar o dedo por cima, mostra o valor dela no alto; começa pela última sem ressalva. `l`: [nome, valor escrito,
 *  altura, ressalva]; a ressalva 1 risca a coluna, e a 2 deixa só o lugar dela, porque o dado não existe. Com `fala` ({junto: "para a saúde"}), o
 *  valor de cada R$ 100 vira o número grande do quadro. */
const NA_PONTA = (nome) => String(nome).replace(/^(\p{L}{3})\p{L}* de (\d{4})/u, "$1/$2");   // "dezembro de 2025" → "dez/2025"
export function colunas(l, titulo, fala = "", abre = "") {
  // Um valor abaixo de zero (o ano em que faltou) desce da linha do zero; sem nenhum, a linha é o chão.
  const alturas = l.map(([, , a]) => a), fundo = Math.max(0, ...alturas.map((a) => -a)), tudo = Math.max(0.0001, Math.max(0, ...alturas) + fundo), zero = (100 * fundo) / tudo, alta = (a) => Math.max(1.5, (100 * Math.abs(a)) / tudo);
  const aEscrever = !fala && !fundo && l.length * Math.max(...l.map(([, v]) => String(v).length)) <= 36;   // os valores cabem lado a lado
  return `<div class="colunas${aEscrever ? " escritas" : ""}" role="group" aria-label="${x(titulo)}"${abre ? ` data-abre="${x(abre)}"` : ""}${fala ? ` data-fala="${x(fala.junto)}"` : ""}><p class="${fala ? "grande" : "lida"}" aria-live="polite"></p>
    <div class="fila${fundo ? " com-zero" : ""}"${fundo ? ` style="--zero:${zero}%"` : ""}>${l.map(([nome, valor, altura, riscada]) => `<button type="button" data-nome="${x(nome)}" data-valor="${x(valor)}" aria-label="${x(nome)}: ${x(valor)}${riscada === 1 ? ", conta com problema" : ""}">${aEscrever ? `<small>${x(valor)}</small>` : ""}<i${riscada || altura < 0 ? ` class="${riscada === 2 ? "falta" : riscada ? "riscada" : "desce"}"` : ""} style="height:${riscada === 2 ? 0 : alta(altura)}%${fundo ? `;bottom:${altura < 0 ? zero - alta(altura) : zero}%` : ""}"></i></button>`).join("")}</div>
    <p class="pontas"><span>${x(NA_PONTA(l[0][0]))}</span>${l.length > 3 ? `<span class="passe">passe o dedo</span>` : ""}<span>${x(NA_PONTA(l.at(-1)[0]))}</span></p></div>`;
}
/** O valor de um ano da parte de cada R$ 100, com a frase dele: [número, frase]. O ano sem valor diz por quê. */
export function noAno(valor, junto, ano) {
  if (valor === "nada declarado" || valor === "nada") return [valor.charAt(0).toUpperCase() + valor.slice(1), `${junto} em ${ano}`];
  if (valor === "sem as contas") return ["Sem as contas", `as de ${ano} não foram entregues`];
  if (valor === "não separou") return ["Não separou", `nas contas de ${ano}, este gasto está junto com outros`];
  return [valor, `de cada ${reais(100)} ${/^menos|^R\$\s1$/.test(valor) ? "foi" : "foram"} ${junto} em ${ano}`];
}
/** "R$ 31,4 bi · R$ 10,6 bi por causa do limite · …": o valor do ano e, menores embaixo, as partes dele. O que cabe numa linha fica inteiro. */
export const lido = (valor) => { const [todo, ...partes] = valor.length > 30 ? valor.split(" · ") : [valor]; return [todo, partes.join(" · ")]; };
export function ligarColunas(tela) {
  tela.querySelectorAll(".colunas").forEach((c) => {
    const bs = [...c.querySelectorAll("button")], lida = c.querySelector("p"), fala = c.dataset.fala, emPartes = !fala && bs.some((b) => lido(b.dataset.valor)[1]);
    const mostrar = (b) => {
      if (b.getAttribute("aria-pressed") === "true") return;
      bs.forEach((o) => o.setAttribute("aria-pressed", o === b));
      const v = b.dataset.valor;
      const [n, t] = fala ? noAno(v, fala, b.dataset.nome) : lido(v);
      lida.innerHTML = fala ? `<span class="num${n.length > 9 ? " m" : ""}">${x(n)}</span><span class="ao-lado">${x(t)}</span>` : `<span>${x(b.dataset.nome)}</span><b${n.length > 14 ? ' class="comprido"' : ""}>${x(n)}</b>${emPartes ? `<small>${x(t)}</small>` : ""}`;
    };
    bs.forEach((b) => { b.onclick = () => mostrar(b); });
    // Passar o dedo por cima vale como tocar em cada uma, e por cima de "passe o dedo", logo embaixo, também. O dedo que desce está só rolando a tela.
    let de = null, lendo = false;
    const ler = (e) => {
      if (e.pointerType !== "mouse") { lendo ||= !!de && Math.abs(e.clientX - de.clientX) > Math.max(6, Math.abs(e.clientY - de.clientY)); if (!lendo) return; }
      const b = bs.find((o) => { const r = o.getBoundingClientRect(); return e.clientX >= r.left && e.clientX < r.right; });
      if (b) mostrar(b);
    };
    for (const f of c.querySelectorAll(".fila, .pontas")) { f.addEventListener("pointerdown", (e) => { de = e; lendo = false; }); f.addEventListener("pointermove", ler); }
    mostrar(bs.find((b) => b.dataset.nome === c.dataset.abre) ?? bs.findLast((b) => !/falta|riscada/.test(b.querySelector("i").className)) ?? bs.at(-1));
  });
}
