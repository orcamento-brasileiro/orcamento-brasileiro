// "Mandar para alguém": o quadro que está na tela vira uma imagem, com o lugar (lugar.js) e o endereço do site embaixo, e vai para o WhatsApp ou para onde a pessoa
// quiser. A imagem é desenhada a partir da própria tela, medida por medida; nada sai do aparelho até a pessoa escolher para quem mandar.
import { figura as mandarFigura, mandarFoto } from "./avisos.js";
import { acertarTiras } from "./figuras.js";
import { abrirCartao } from "./telas.js";
import { escapar as x } from "./texto.js";

const LARGO = 390, ALTO = 430, MAIS_ALTO = 640, ESCALA = 1080 / LARGO;
const FORA = ".fora-da-imagem, .so-leitor, .pe-do-quadro, .botao, .contorno, .comparar-com, .perguntas, .tudo, .de-quem, .alto, .passe, .fora, .da-comparacao .seta, .da-comparacao .ir-para, details";

/** Uma cópia do quadro só com o que cabe na imagem: a pergunta, a resposta e as figuras, enquanto houver lugar. */
function copiar(tela, folha) {
  const de = tela.querySelector(".quadro.vez") ?? tela.querySelector("main"), copia = de.cloneNode(true), ano = de.querySelector(".ano select")?.value;
  copia.querySelectorAll(FORA).forEach((e) => e.remove());
  copia.querySelectorAll("[data-na-imagem]").forEach((e) => { e.textContent = e.dataset.naImagem; });   // "A sua sugestão" vira "A minha"
  copia.querySelectorAll(".vai").forEach((e) => e.classList.remove("vai"));
  copia.querySelectorAll("[id]").forEach((e) => { if (!e.closest("svg")) e.removeAttribute("id"); });   // o lápis é recortado por uma forma com id
  const assunto = tela.querySelector("main").dataset.assunto, titulo = copia.querySelector("h2");
  if (assunto && titulo) titulo.insertAdjacentHTML("beforebegin", `<small class="assunto-da-imagem">${x(assunto)}</small>`);
  copia.querySelectorAll(".ano").forEach((e) => { const junto = e.nextElementSibling?.textContent.includes(ano); e.outerHTML = junto ? "" : `<p class="rotulo">Em ${x(ano)}</p>`; });   // o ano, quando a resposta logo abaixo não o diz
  folha.append(copia);
  const corpo = copia.querySelector(".corpo-da-resposta") ?? copia.querySelector(".dentro, .da-comparacao") ?? copia;
  // O que não cabe sai do fim: das listas, linha por linha, até ficarem três.
  let cortou = false;
  while (folha.offsetHeight > MAIS_ALTO && corpo.children.length > 1) {
    const ultimo = corpo.lastElementChild, linhas = ultimo.matches(".lista, .barras") ? ultimo.children.length : 0;
    if (linhas > 3) { ultimo.lastElementChild.remove(); cortou = true; } else { ultimo.remove(); cortou = false; }
  }
  if (cortou) corpo.insertAdjacentHTML("beforeend", `<p class="nota">A lista inteira está no site.</p>`);
  while (corpo.lastElementChild?.matches("h1, h2, h3, h4, .rotulo")) corpo.lastElementChild.remove();   // o título do que não coube
  acertarTiras(folha);
}
const imagemDe = (svg, r) => new Promise((certo) => {
  const copia = svg.cloneNode(true), de = [svg, ...svg.querySelectorAll("*")], para = [copia, ...copia.querySelectorAll("*")];
  de.forEach((e, i) => { const c = getComputedStyle(e); for (const k of ["fill", "stroke", "stroke-width", "stroke-linecap", "stroke-linejoin"]) para[i].style.setProperty(k, c.getPropertyValue(k)); });
  copia.setAttribute("xmlns", "http://www.w3.org/2000/svg");
  copia.setAttribute("width", r.width * ESCALA);
  copia.setAttribute("height", r.height * ESCALA);
  const i = new Image();
  i.onload = () => certo(i);
  i.onerror = () => certo(null);
  i.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(new XMLSerializer().serializeToString(copia))}`;
});
/** Desenha um pedaço da tela: o fundo, as linhas, os desenhos e o texto, cada palavra onde ela está. */
async function pintar(g, e, base) {
  const c = getComputedStyle(e), r = e.getBoundingClientRect(), [l, t, w, h] = [r.left - base.left, r.top - base.top, r.width, r.height];
  if (c.display === "none" || c.visibility === "hidden" || !w) return;
  if (e.localName === "svg") { const i = await imagemDe(e, r); if (i) g.drawImage(i, l, t, w, h); return; }
  if (e.localName === "img") {   // só as que vêm dentro dos dados: uma imagem de outro endereço impediria de guardar o quadro
    if (!e.src.startsWith("data:")) return;
    await e.decode().catch(() => {});
    if (!e.naturalWidth) return;
    g.save();
    g.beginPath();
    g.roundRect(l, t, w, h, c.borderTopLeftRadius.endsWith("%") ? w / 2 : parseFloat(c.borderTopLeftRadius) || 0);
    g.clip();
    g.drawImage(e, l, t, w, h);
    return g.restore();
  }
  const raio = c.borderRadius.split(" ").map((v) => (v.endsWith("%") ? (parseFloat(v) * Math.min(w, h)) / 100 : Math.min(parseFloat(v), w / 2, h / 2)));
  const forma = (d = 0) => { g.beginPath(); g.roundRect(l + d, t + d, w - 2 * d, h - 2 * d, raio.map((v) => Math.max(0, v - d))); };
  g.save();
  if (!/^rgba\(.*, 0\)$/.test(c.backgroundColor)) { forma(); g.fillStyle = c.backgroundColor; g.fill(); }
  if (c.backgroundImage.startsWith("repeating")) {   // as listras do ano com problema na conta
    const [fundo, , risca] = c.backgroundImage.match(/rgba?\([^)]+\)/g);
    g.save();
    forma();
    g.fillStyle = fundo;
    g.fill();
    g.clip();
    g.strokeStyle = risca;
    g.lineWidth = 2.6;
    for (let d = 0; d < w + h; d += 9) { g.beginPath(); g.moveTo(l + d, t); g.lineTo(l + d - h, t + h); g.stroke(); }
    g.restore();
  }
  if (e.localName === "li" && /^(disc|decimal)$/.test(c.listStyleType)) {
    const alto = parseFloat(c.lineHeight) || 24, x0 = l + (parseFloat(c.paddingLeft) || 0);
    g.fillStyle = c.color;
    if (c.listStyleType === "disc") { g.beginPath(); g.arc(x0 - 12, t + alto / 2, 3, 0, 7); g.fill(); }
    else { g.font = `${c.fontWeight} ${c.fontSize} ${c.fontFamily}`; g.fillText(`${[...e.parentElement.children].indexOf(e) + 1}.`, x0 - 22, t + alto * 0.72); }
  }
  const branco = e.matches(".tira, .amostra:not(.sem), .caixas div") ? parseFloat(c.getPropertyValue("--branco")) || 0 : 0;
  if (branco) { forma(); g.fillStyle = `rgba(255, 255, 255, ${branco})`; g.fill(); }
  for (const [, cor, largo, dentro] of c.boxShadow.matchAll(/(rgba?\([^)]+\)) 0px 0px 0px ([\d.]+)px( inset)?/g)) { forma(dentro ? largo / 2 : -largo / 2); g.lineWidth = largo; g.strokeStyle = cor; g.stroke(); }
  const lados = ["Top", "Right", "Bottom", "Left"].map((k) => (c[`border${k}Style`] === "none" ? 0 : parseFloat(c[`border${k}Width`])));
  if (lados.some(Boolean)) {
    g.setLineDash(c.borderTopStyle === "dashed" ? [6, 5] : []);
    if (lados.every(Boolean)) { forma(lados[0] / 2); g.lineWidth = lados[0]; g.strokeStyle = c.borderTopColor; g.stroke(); }
    else {
      g.lineWidth = lados[0] || lados[2] || lados[3];
      g.strokeStyle = lados[0] ? c.borderTopColor : lados[2] ? c.borderBottomColor : c.borderLeftColor;
      g.beginPath();
      if (lados[0]) { g.moveTo(l, t + lados[0] / 2); g.lineTo(l + w, t + lados[0] / 2); }
      if (lados[2]) { g.moveTo(l, t + h - lados[2] / 2); g.lineTo(l + w, t + h - lados[2] / 2); }
      if (lados[3] && !lados[0]) { g.moveTo(l + lados[3] / 2, t); g.lineTo(l + lados[3] / 2, t + h); }
      g.stroke();
    }
    g.setLineDash([]);
  }
  if (c.overflowX === "hidden" && raio.some(Boolean)) { forma(); g.clip(); }
  for (const filho of e.childNodes) {
    if (filho.nodeType === 1) { await pintar(g, filho, base); continue; }
    if (filho.nodeType !== 3 || !filho.data.trim()) continue;
    g.fillStyle = c.color;
    if ("letterSpacing" in g) g.letterSpacing = c.letterSpacing === "normal" ? "0px" : c.letterSpacing;
    const faixa = document.createRange(), palavras = [];
    const onde = (de, ate) => { faixa.setStart(filho, de); faixa.setEnd(filho, ate); return faixa.getClientRects(); };
    for (const m of filho.data.matchAll(/[^\s\u00a0–-]+[–-]?|[–-]/g)) {   // "pré-natal" pode ocupar duas linhas
      const ps = onde(m.index, m.index + m[0].length);
      if (ps.length === 1) palavras.push([m[0], ps[0]]);
      else if (ps.length) [...m[0]].forEach((letra, i) => { const p = onde(m.index + i, m.index + i + 1)[0]; if (p) palavras.push([letra, p]); });
    }
    // Com a letra do aparelho aumentada, o tamanho escrito no estilo pode não ser o da tela: vale o que a palavra mais comprida mediu.
    const letra = (px) => { g.font = `${c.fontWeight} ${px}px ${c.fontFamily}`; }, px = parseFloat(c.fontSize), [maior, r] = palavras.reduce((a, b) => (b[1].width > a[1].width ? b : a), palavras[0] ?? ["", { width: 0 }]);
    letra(px);
    const medida = g.measureText(maior).width, razao = medida ? r.width / medida : 1;
    if (Math.abs(razao - 1) > 0.03) letra(px * razao);
    const { fontBoundingBoxAscent: sobe, fontBoundingBoxDescent: desce } = g.measureText("Ág");
    for (const [palavra, p] of palavras) g.fillText(palavra, p.left - base.left, p.top - base.top + (p.height - sobe - desce) / 2 + sobe);
  }
  g.restore();
}

/** A imagem do quadro e o texto que vai junto. */
export async function retrato(tela, c) {
  await document.fonts.ready;
  const folha = document.createElement("div"), main = tela.querySelector("main");
  folha.className = `retrato ${[...main.classList].filter((k) => k.startsWith("cor-")).join(" ")}`;
  folha.style.width = `${LARGO}px`;
  folha.inert = true;
  document.body.append(folha);
  try {
    copiar(tela, folha);
    const pe = document.createElement("p");
    pe.className = "assina";
    pe.innerHTML = `<b>${x(c.assina)}</b><span>orcamento.com.br</span>`;
    folha.append(pe);
    folha.style.minHeight = `${ALTO}px`;
    const base = folha.getBoundingClientRect(), quadro = document.createElement("canvas");
    quadro.width = Math.round(base.width * ESCALA);
    quadro.height = Math.round(base.height * ESCALA);
    const g = quadro.getContext("2d");
    g.scale(ESCALA, ESCALA);
    await pintar(g, folha, base);
    const titulo = folha.querySelector("h1, h2").textContent.trim(), resposta = folha.querySelector(".grande, .fala"), num = resposta?.querySelector(".num")?.textContent.trim();
    const fala = num === "?" ? "Qual é o seu palpite?" : num ? `${num} ${resposta.querySelector(".ao-lado")?.textContent.trim() ?? ""}` : resposta?.textContent.trim() ?? "";
    const doMapa = folha.querySelector(".cartao-do-mapa h2")?.textContent.trim(), sobre = folha.querySelector(".sub-do-mapa")?.textContent.trim() ?? "";   // no mapa, o estado tocado; sem número, de que é o mapa
    const assunto = main.dataset.assunto, pergunta = assunto ? `${assunto}: ${titulo.charAt(0).toLowerCase()}${titulo.slice(1)}` : titulo;
    return { quadro, texto: `${pergunta}${/[?!.]$/.test(titulo) ? "" : ":"} ${doMapa ? `${doMapa}: ` : ""}${fala || sobre}`.replace(/\s+/g, " ").trim() };
  } finally { folha.remove(); }
}

/** O toque no botão: faz a imagem e abre a janela de mandar do aparelho. Numa lista (data-mandar="endereco"), vão só o título e o endereço. */
export async function mandar(tela, c, botao) {
  if (botao.disabled) return;
  botao.disabled = true;
  try {
    const de = `\n${c.lugar === "cidade" ? c.nome : c.assina}: ${document.documentElement.dataset.site}`;   // o endereço é o do quadro que estava na tela no toque
    if (botao.dataset.mandar === "endereco") return await mandarFoto(null, `${tela.querySelector("h1").textContent.trim()}${de}`);
    const { quadro, texto } = await retrato(tela, c);
    await mandarFigura(quadro, `${c.texto ?? texto}${de}`);
  } catch {
    if (botao.dataset.mandar === "endereco") return;
    abrirCartao("Não deu para fazer a imagem", "<p>Tente de novo. Se continuar, veja se o celular tem espaço livre.</p>", botao);
  } finally { botao.disabled = false; }
}
