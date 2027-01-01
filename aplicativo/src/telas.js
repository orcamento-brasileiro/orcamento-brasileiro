// O que as telas da cidade e do estado têm em comum: voltar para onde a pessoa estava, a passagem de uma tela para a outra e as peças pequenas.
import { acertarTiras } from "./figuras.js";
import { escapar as x } from "./texto.js";

const ponta = (d, classe) => `<svg class="${classe}" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${d}"/></svg>`;
export const SETA = ponta("M9 5l7 7-7 7", "seta"), VOLTA = ponta("M15 5l-7 7 7 7", "volta"), FORA = ponta("M7 17L17 7M9 7h8v8", "seta"), SOBE = ponta("M5 15l7-7 7 7", "sobe");
const DUVIDA = ponta("M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM9.6 9.4a2.5 2.5 0 1 1 3.4 2.4c-.7.3-1 .8-1 1.6M12 16.6h.01", ""), MANDAR = ponta("M12 15V3.5M7.5 7.5L12 3l4.500 4.500M5 12.5V20h14v-7.5", "");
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
  lembrar[aqui] = { tela: trilha[aqui], y: scrollY, busca: busca?.value ?? "", filtro: document.querySelector("#tela #filtro")?.value ?? "", vistos: lista?.children.length ?? 0, anos: [...document.querySelectorAll("#tela .ano select")].map((a) => a.value) };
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
  soltar();
  scrollTo(0, antes.y);
  if (scrollY < antes.y - 1) falta = { tela: location.hash, y: antes.y, ate: scrollY };
  busca?.addEventListener("input", () => { falta = null; }, { once: true });
}
/** O resto da tela chegou depois de desenhada: desce até onde a pessoa estava, se ela ainda não mexeu em nada. */
export function continuar() {
  if (!falta) return;
  if (falta.tela !== location.hash || Math.abs(scrollY - falta.ate) > 2) { falta = null; return; }
  scrollTo(0, falta.y);
  falta.ate = scrollY;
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
 *  muda no que vai em "mandar": {assina: o pé da imagem, lugar, texto: a mensagem}. Quem ainda vai mexer na tela espera (await) ela estar desenhada. */
export function pintar(t, mostrar) {
  return animar("entra", () => {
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
}
/** Uma folha que sobe do pé da tela: a explicação de uma palavra ou de onde vem o número. `texto` já vem em HTML. */
export function abrirCartao(titulo, texto, botao) {
  if (document.querySelector(".cartao") || !botao.isConnected) return null;
  const cartao = document.createElement("dialog");
  cartao.className = "cartao";
  cartao.setAttribute("aria-labelledby", "do-cartao");
  cartao.innerHTML = `<h2 id="do-cartao" tabindex="-1">${x(titulo)}</h2><div class="do-cartao">${texto}</div><button type="button" class="botao">Fechar</button>`;
  document.body.append(cartao);
  const sair = () => cartao.close();
  cartao.onclick = (e) => { if (e.target === cartao || e.target.closest(".botao") || e.target.closest('a[href^="#"]')) sair(); };
  cartao.onclose = () => { removeEventListener("hashchange", sair); cartao.remove(); botao.focus({ preventScroll: true }); };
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

// ---- Um quadro depois do outro ----
// As perguntas de um assunto ficam numa tela só, uma embaixo da outra, cada uma do tamanho da tela. No pé aparece o nome da próxima: a pessoa toca nele ou
// arrasta para cima. O endereço acompanha, e "voltar" leva sempre ao assunto. `quadros`: {rota, p (a pergunta), icone, html, site, fonte, ligar(quadro)}.
export function leitura({ cor, volta, nomeDaVolta, quadros, rota, fim }) {
  const qual = Math.max(0, quadros.findIndex((q) => q.rota === rota)), so = quadros.length === 1;
  return { nome: quadros[qual].p, html: `<main class="cheia leitura cor-${cor}">
    <header class="alto"><div class="linha-do-alto">${botaoVoltar(volta, nomeDaVolta)}<span class="acoes">${BOTAO_FONTE}${BOTAO_MANDAR}</span></div>${so ? "" : `<div class="passos" role="img">${quadros.map(() => "<i></i>").join("")}</div>`}</header>
    ${quadros.map((q, i) => `<section class="quadro${so ? " so" : ""}" data-lado="${q.lado ?? ""}">
      <div class="cab">${q.icone}<span><h2 tabindex="-1"${q.p.length > 55 ? ' class="longa mais"' : q.p.length > 32 ? ' class="longa"' : ""}>${x(q.p)}</h2>${i === qual + 1 && !jaArrastou() ? `<small class="dica">toque ou arraste para cima</small>` : ""}</span><button type="button" class="ir" aria-label="Ir para: ${x(q.p)}">${SOBE}</button></div>
      <div class="dentro">${q.html}</div>
      <span class="so-leitor"><button type="button" data-fonte tabindex="-1">De onde vem este número</button><button type="button" data-mandar tabindex="-1">Mandar para alguém</button></span>
    </section>`).join("")}
    <button type="button" class="fim-da-leitura" data-voltar="${volta}">${VOLTA}<span>${x(fim)}</span></button>
  </main>`, ligar: (tela) => ligarLeitura(tela, quadros, qual) };
}
const jaArrastou = () => { try { return localStorage.getItem("arrastou") === "1"; } catch { return false; } };
let site = "", quadroDaVez = null, soltar = () => {};
/** O quadro que a pessoa está vendo (ou a tela inteira), para "de onde vem" e "mandar". */
export const daVez = () => quadroDaVez;
function ligarLeitura(tela, quadros, qual) {
  const secoes = [...tela.querySelectorAll(".quadro")], alto = tela.querySelector(".alto"), passos = [...tela.querySelectorAll(".passos i")], barra = tela.querySelector(".passos"), raiz = document.documentElement;
  const titulo = document.title;
  let atual = -1, relogio;
  // Cada quadro deixa no pé exatamente o lugar da próxima pergunta, que pode ter uma ou duas linhas.
  const medir = () => { raiz.style.setProperty("--topo", `${alto.offsetHeight}px`); secoes.forEach((s, i) => { const proxima = secoes[i + 1]?.querySelector(".cab"); s.style.setProperty("--pe", `${proxima?.offsetHeight ?? 63}px`); }); };
  medir();
  const olho = new ResizeObserver(medir);
  [alto, ...secoes.map((s) => s.querySelector(".cab"))].forEach((e) => olho.observe(e));
  const marcar = (i) => {
    if (i === atual) return;
    if (atual >= 0 && i > atual) { try { localStorage.setItem("arrastou", "1"); } catch { /* só não guarda */ } tela.querySelector(".dica")?.remove(); }
    atual = i;
    quadroDaVez = quadros[i];
    secoes.forEach((s, k) => s.classList.toggle("vez", k === i));
    passos.forEach((p, k) => { p.className = k <= i ? "foi" : ""; });
    barra?.setAttribute("aria-label", `Pergunta ${i + 1} de ${quadros.length}`);
    raiz.dataset.site = quadros[i].site ? new URL(quadros[i].site, site).href : site;
    document.title = titulo.replace(quadros[qual].p, () => quadros[i].p);   // é o que vai na mensagem, junto com o endereço
    clearTimeout(relogio);
    relogio = setTimeout(() => { if (alto.isConnected) renomear(quadros[i].rota, quadros[i].p, quadros.map((q) => q.rota)); }, 220);
  };
  const olhar = () => {
    if (!alto.isConnected) return removeEventListener("scroll", olhar);
    const linha = alto.offsetHeight + (innerHeight - alto.offsetHeight) * 0.4, fundo = scrollY + innerHeight >= raiz.scrollHeight - 4;
    marcar(fundo ? secoes.length - 1 : Math.max(0, secoes.findLastIndex((s) => s.getBoundingClientRect().top <= linha)));
  };
  const parado = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const irPara = (i, jeito) => scrollTo({ top: i === 0 ? 0 : secoes[i].getBoundingClientRect().top + scrollY - alto.offsetHeight, behavior: jeito });
  secoes.forEach((s, i) => { s.querySelector(".ir").onclick = () => { irPara(i, parado ? "auto" : "smooth"); s.querySelector("h2").focus({ preventScroll: true }); }; quadros[i].ligar?.(s); });
  irPara(qual, "auto");
  marcar(qual);
  // Enquanto a letra e as figuras terminam de carregar, os quadros de cima mudam de altura: a pergunta continua no alto, até a pessoa mexer na tela.
  const altura = new ResizeObserver(() => { if (alto.isConnected) irPara(qual, "auto"); }), gestos = ["pointerdown", "wheel", "keydown", "click"];
  const solta = () => { altura.disconnect(); gestos.forEach((g) => removeEventListener(g, solta, true)); };
  soltar();
  soltar = solta;
  if (qual > 0) { gestos.forEach((g) => addEventListener(g, solta, { capture: true, passive: true })); setTimeout(solta, 2000); altura.observe(tela.querySelector("main")); }
  secoes[qual].querySelector("h2").focus({ preventScroll: true });
  addEventListener("scroll", olhar, { passive: true });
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
    // Passar o dedo por cima vale como tocar em cada uma.
    c.querySelector(".fila").addEventListener("pointermove", (e) => { const b = document.elementFromPoint(e.clientX, e.clientY)?.closest?.(".fila button"); if (b && c.contains(b)) mostrar(b); });
    mostrar(bs.find((b) => b.dataset.nome === c.dataset.abre) ?? bs.findLast((b) => !/falta|riscada/.test(b.querySelector("i").className)) ?? bs.at(-1));
  });
}
