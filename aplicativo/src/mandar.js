// "Mandar para alguém": o quadro que está na tela vira uma imagem, com o lugar (lugar.js) e o endereço do site embaixo, e vai para o WhatsApp ou para onde a pessoa
// quiser. A imagem é desenhada a partir da própria tela, medida por medida; nada sai do aparelho até a pessoa escolher para quem mandar.
import { figura as mandarFigura, mandarFoto } from "./avisos.js";
import { BANDEIRAS } from "./dados.js";
import { MARCA } from "./desenhos.js";
import { acertarTiras } from "./figuras.js";
import { abrirCartao } from "./telas.js";
import { escapar as x } from "./texto.js";

const LARGO = 390, ALTO = 430, MAIS_ALTO = 640, ESCALA = 1080 / LARGO;
const FORA = ".fora-da-imagem, .so-leitor, .pe-do-quadro, .botao, .contorno, .comparar-com, .perguntas, .tudo, .de-quem, .alto, .passe, .fora, .da-comparacao .seta, .da-comparacao .ir-para, details";

/** O ano escolhido, quando o que ficou na imagem não o diz: um número antigo não pode parecer o de hoje. */
const dizerAno = (corpo, ano) => { if (ano && !corpo.textContent.includes(ano)) corpo.insertAdjacentHTML("afterbegin", `<p class="rotulo">Em ${x(ano)}</p>`); };
const naTela = (tela) => tela.querySelector(".quadro.vez") ?? tela.querySelector("main");
/** Uma cópia do quadro `de` só com o que cabe na imagem: a pergunta, a resposta e as figuras, enquanto houver lugar. */
function copiar(de, assunto, folha, maximo = MAIS_ALTO) {
  const copia = de.cloneNode(true), ano = de.querySelector(".ano select")?.value;
  copia.querySelectorAll(FORA).forEach((e) => e.remove());
  copia.querySelectorAll("[data-na-imagem]").forEach((e) => { e.textContent = e.dataset.naImagem; });   // "A sua sugestão" vira "A minha"
  copia.querySelectorAll(".aviso a").forEach((e) => { if (/^Veja /.test(e.textContent)) e.remove(); });   // numa imagem não há onde tocar
  copia.querySelectorAll(".vai").forEach((e) => e.classList.remove("vai"));
  copia.querySelectorAll("[id]").forEach((e) => { if (!e.closest("svg")) e.removeAttribute("id"); });   // o lápis é recortado por uma forma com id
  const titulo = copia.querySelector("h2");
  if (assunto && titulo) titulo.insertAdjacentHTML("beforebegin", `<small class="assunto-da-imagem">${x(assunto)}</small>`);
  copia.querySelectorAll(".ano").forEach((e) => e.remove());
  folha.append(copia);
  const corpo = copia.querySelector(".corpo-da-resposta") ?? copia.querySelector(".dentro, .da-comparacao") ?? copia;
  // O que não cabe sai do fim: das listas, linha por linha, até ficarem três. Os avisos ficam: o número pode estar errado.
  let falta = "";
  while (folha.offsetHeight > maximo) {
    const ultimo = [...corpo.children].slice(1).filter((e) => !e.matches(".aviso")).at(-1), linhas = ultimo?.matches(".lista, .barras") ? ultimo.children.length : 0;
    if (!ultimo) break;
    if (linhas > 3) { [...ultimo.children].filter((e) => !e.matches(".aqui")).at(-1).remove(); falta = "A lista inteira está no site."; } else { ultimo.remove(); falta = "O resto está no site."; }
  }
  while (corpo.lastElementChild?.matches("h1, h2, h3, h4, .rotulo")) corpo.lastElementChild.remove();   // o título do que não coube
  if (falta) corpo.insertAdjacentHTML("beforeend", `<p class="nota">${falta}</p>`);
  dizerAno(corpo, ano);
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
  if (c.display === "none" || c.visibility === "hidden" || !w || e.matches(".vaga > .papel:not(.a-parte)")) return;   // o cartão da imagem em pé é desenhado depois, em outro tamanho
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

/** A imagem do quadro e o texto que vai junto. `de`: o quadro que estava na tela no toque. */
export async function retrato(tela, c, de = naTela(tela)) {
  await document.fonts.ready;
  const folha = document.createElement("div"), main = tela.querySelector("main");
  folha.className = `retrato ${[...main.classList].filter((k) => k.startsWith("cor-")).join(" ")}`;
  folha.style.width = `${LARGO}px`;
  folha.inert = true;
  document.body.append(folha);
  try {
    copiar(de, main.dataset.assunto, folha);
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

// ---- Em pé, para o Stories e o Status ----
// 1080 por 1920. Em cima e embaixo ficam livres os pedaços que o Instagram cobre com o nome de quem publicou e com a resposta.
const EM_PE = 1920 / ESCALA, MIOLO = 424, MAIOR = 1.22, MENOR = .76;
const RESPOSTA = ".grande, .fala, .resposta", DA_FIGURA = '.vale, [class*="legenda"]', TEXTO = "p, h3, .nota, .texto, .aviso, ul.pontos, ol:not(.conta-em-quadrados)", LINHAS = ".lista, .barras, .fichas, .destaques, .numeros, tbody";
/** O que fica quando não cabe tudo: a resposta, os avisos (o número pode estar errado) e a primeira figura, com o título e a legenda dela. Os textos de explicar e as outras figuras saem
 *  primeiro, e por último as notas, que dizem de que é a conta; depois, as linhas que sobram, e numa lista de anos ficam os últimos; se nem assim couber, fica só a resposta. Diminuir vem
 *  antes de cortar: numa conta de R$ 100, uma linha a menos já não fecha. O que saiu, a imagem diz. `cabe(vezes)`: nesse tamanho, cabe? */
function enxugar(copia, cabe) {
  const corpo = copia.querySelector(".corpo-da-resposta") ?? copia.querySelector(".dentro") ?? copia, filhos = [...corpo.children], eFigura = (e) => !e.matches(`${RESPOSTA}, ${DA_FIGURA}, ${TEXTO}`);
  const figura = filhos.find(eFigura), titulo = figura?.previousElementSibling?.matches("h3, .rotulo") ? figura.previousElementSibling : null;   // "A dívida em quatro números" não tem frase: a figura é a resposta
  const daFigura = titulo ? [titulo, figura] : figura ? [figura] : [];
  for (let e = figura?.nextElementSibling; e?.matches(DA_FIGURA); e = e.nextElementSibling) daFigura.push(e);
  const fica = new Set([filhos[0], ...daFigura, ...filhos.filter((e) => e.matches(`${RESPOSTA}, .aviso`))]), soltos = filhos.filter((e) => !fica.has(e)).reverse();
  let nota;
  const avisar = (texto) => { if (!nota) { corpo.insertAdjacentHTML("beforeend", `<p class="nota"></p>`); nota = corpo.lastElementChild; } nota.textContent = texto; };
  const tirar = (quais) => { for (const e of quais) if (e.isConnected && !cabe(1)) { while (e.matches(DA_FIGURA) && e.previousElementSibling?.matches(`:not(${RESPOSTA}, ${TEXTO})`)) e.previousElementSibling.remove(); e.remove(); if (eFigura(e) || e.matches(DA_FIGURA)) avisar("O resto está no site."); else if (!nota && !e.matches("h3, .rotulo")) avisar("A explicação está no site."); } };
  tirar(soltos.filter((e) => !e.matches(".nota")));
  tirar(soltos.filter((e) => e.matches(".nota")));
  for (const e of [...corpo.querySelectorAll(":scope > :is(h3, .rotulo)")].reverse()) if (!e.nextElementSibling || e.nextElementSibling === nota || e.nextElementSibling.matches("h3")) e.remove();   // o título do que saiu
  if (!figura || cabe(.82)) return;
  const linhas = figura.matches(LINHAS) ? figura : figura.querySelector(`:scope > :is(${LINHAS})`), anos = /^(19|20)\d\d/.test(linhas?.firstElementChild.textContent.trim() ?? "");
  const cortar = (ate, vezes) => { while (linhas?.children.length > ate && !cabe(vezes)) { const l = [...linhas.children].filter((e) => !e.matches(".aqui")); if (!l.length) break; l.at(anos ? 0 : -1).remove(); avisar(anos ? "Os outros anos estão no site." : linhas.matches(".lista, .barras") ? "A lista inteira está no site." : "O resto está no site."); } };   // a linha de quem é a pergunta fica
  cortar(3, .82);
  if (!cabe(.82) && figura.matches(".coluna")) figura.classList.add("sem-miudos");   // só na pilha dos R$ 100: nas listas, a letra miúda pode ser a resposta ("quem apoiou")
  cortar(2, MENOR);
  if (!cabe(MENOR) && figura !== corpo.firstElementChild) { avisar("A conta inteira está no site."); daFigura.forEach((e) => e.remove()); }
}
/** A bandeira em texto. A da cidade vem da internet: se ela demora, a imagem sai sem bandeira. */
const emDados = async (src) => { const r = await Promise.race([fetch(src), new Promise((_, erro) => setTimeout(erro, 2500))]); if (!r.ok) throw 0; const b = new Blob([await r.arrayBuffer()], { type: "image/webp" }); return new Promise((certo) => { const l = new FileReader(); l.onload = () => certo(l.result); l.readAsDataURL(b); }); };
async function emPe(tela, c, de) {
  await document.fonts.ready;
  const folha = document.createElement("div"), main = tela.querySelector("main");
  folha.className = `retrato em-pe ${[...main.classList].filter((k) => k.startsWith("cor-")).join(" ")}`;
  folha.style.cssText = `width:${LARGO}px;height:${EM_PE}px`;
  folha.inert = true;
  const b = await emDados(c.lugar === "brasil" ? "./bandeiras/br.webp" : c.lugar === "estado" ? `./bandeiras/${c.uf.toLowerCase()}.webp` : `${BANDEIRAS}/${c.ibge}.webp`).catch(() => "");
  folha.innerHTML = `<p class="de-onde">${b ? `<img src="${b}" alt="">` : ""}<b>${x(c.assina)}</b></p><div class="vaga"><div class="papel"></div></div><p class="marca-em-pe">${MARCA}<b>orcamento.com.br</b></p>`;
  document.body.append(folha);
  try {
    await folha.querySelector(".de-onde img")?.decode().catch(() => {});   // antes disso ela não tem largura
    const papel = folha.querySelector(".papel");
    copiar(de, main.dataset.assunto, papel, 9999);
    // A resposta curta cresce, e a lista comprida diminui: o maior tamanho em que tudo cabe. Quem aumenta é o desenho, e não o estilo `zoom`, que no iPhone muda as medidas.
    const vaga = folha.querySelector(".vaga"), largo = vaga.clientWidth, cabe = (vezes) => { papel.style.width = `${largo / vezes}px`; return papel.offsetHeight * vezes <= MIOLO; };
    const copia = papel.firstElementChild;
    enxugar(copia, cabe);
    dizerAno(copia.querySelector(".corpo-da-resposta") ?? copia, de.querySelector(".ano select")?.value);
    let vezes = MAIOR;
    while (!cabe(vezes) && vezes > .5) vezes -= .04;
    vaga.style.height = `${papel.offsetHeight * vezes}px`;
    acertarTiras(folha);
    const base = folha.getBoundingClientRect(), quadro = document.createElement("canvas");
    quadro.width = 1080;
    quadro.height = 1920;
    const g = quadro.getContext("2d");
    g.scale(ESCALA, ESCALA);
    await pintar(g, folha, base);
    const v = vaga.getBoundingClientRect();
    g.translate(v.left - base.left, v.top - base.top);
    g.scale(vezes, vezes);
    papel.classList.add("a-parte");
    await pintar(g, papel, papel.getBoundingClientRect());
    return quadro;
  } finally { folha.remove(); }
}
const copiarTexto = (t, perto) => { const a = Object.assign(document.createElement("textarea"), { value: t, readOnly: true }); a.style.cssText = "position:fixed;opacity:0"; perto.append(a); a.select(); a.setSelectionRange(0, t.length); let foi = false; try { foi = document.execCommand("copy"); } catch { /* fica sem copiar */ } a.remove(); return foi; };
/** A folha de mandar: a imagem como vai ficar e os dois caminhos. */
async function folhaDeMandar(tela, c, botao) {
  const site = document.documentElement.dataset.site, de = naTela(tela), dizer = (oque) => tela.querySelector(".fileira")?.dispatchEvent(new Event(oque));   // relogio.js
  let alto, quadro, texto;
  dizer("fazendo");
  try { alto = await emPe(tela, c, de); ({ quadro, texto } = await retrato(tela, c, de)); } finally { dizer("feita"); }
  const f = abrirCartao("Mandar", `<img class="previa" alt="A imagem que vai" src="${alto.toDataURL("image/jpeg", .92)}"><button type="button" class="contorno cheio" data-h>Pôr no Stories ou no Status</button><p class="nota" role="status">O endereço vai copiado para a figurinha de link.</p><button type="button" class="contorno" data-c>Mandar numa conversa</button>`, botao);
  if (!f) return;
  f.classList.add("de-mandar");
  const nota = f.querySelector(".nota");
  const comAJanela = async (figura, t, fica) => { dizer("mandando"); try { await mandarFigura(figura, t); if (!fica) f.close(); } catch { nota.textContent = "Não deu para fazer a imagem. Veja se o celular tem espaço livre."; } };
  f.querySelector("[data-h]").onclick = async () => { const copiou = copiarTexto(site, f); if (!copiou) nota.textContent = `O endereço não foi copiado. Ele é ${site}`; await comAJanela(alto, "", !copiou); };
  f.querySelector("[data-c]").onclick = async () => { await comAJanela(quadro, `${c.texto ?? texto}\n${c.lugar === "cidade" ? c.nome : c.assina}: ${site}`); };
}

/** O toque no botão: faz a imagem e abre a janela de mandar do aparelho. Numa lista (data-mandar="endereco"), vão só o título e o endereço. */
export async function mandar(tela, c, botao) {
  if (botao.disabled) return;
  botao.disabled = true;
  try {
    const de = `\n${c.lugar === "cidade" ? c.nome : c.assina}: ${document.documentElement.dataset.site}`;   // o endereço é o do quadro que estava na tela no toque
    if (botao.dataset.mandar === "endereco") return await mandarFoto(null, `${tela.querySelector("h1").textContent.trim()}${de}`);
    if (botao.dataset.mandar === "historia") return await folhaDeMandar(tela, c, botao);
    const { quadro, texto } = await retrato(tela, c);
    await mandarFigura(quadro, `${c.texto ?? texto}${de}`);
  } catch {
    if (botao.dataset.mandar === "endereco") return;
    abrirCartao("Não deu para fazer a imagem", "<p>Tente de novo. Se continuar, veja se o celular tem espaço livre.</p>", botao);
  } finally { botao.disabled = false; }
}
