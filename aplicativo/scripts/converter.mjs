// A página da cidade (ou do estado) no site, em dados: cada pergunta com a resposta, os números, as listas e "como lemos este número", para o aplicativo
// desenhar do jeito dele (src/perguntas.js). Assim o aplicativo mostra tudo o que o site mostra, com os mesmos números, sem abrir o site.
//
// Nada some calado: um pedaço de página que este arquivo não conhece vai para `estranhos`, e scripts/dados.mjs para quando acha um.
//
// O texto sai puro, com só quatro marcas: <b>, <a href="https://…"> (portais e notas, fora do site), <g dívida-ativa> (palavra do glossário) e
// <r #/p/…> (outra tela do aplicativo). Quem mostra (rico, em src/texto.js) escapa o resto.
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import { semMarcas } from "../src/texto.js";

const { parseFragment } = createRequire(fileURLToPath(new URL("../../site/package.json", import.meta.url)))("parse5");

// ---- Andar pela página ----
export const atr = (n, nome) => n.attrs?.find((a) => a.name === nome)?.value;
export const classes = (n) => (atr(n, "class") ?? "").split(/\s+/).filter(Boolean);
export const tem = (n, c) => classes(n).includes(c);
export const tags = (n) => (n.childNodes ?? []).filter((x) => x.tagName);
export const e = (n, onde) => { const [tag, ...cs] = onde.split("."); return (!tag || n.tagName === tag) && cs.every((c) => tem(n, c)); };
/** Os de dentro, em qualquer profundidade; o primeiro de cada ramo. */
export const todos = (n, onde) => tags(n).flatMap((x) => (e(x, onde) ? [x] : todos(x, onde)));
export const um = (n, onde) => todos(n, onde)[0];
export const cru = (n) => (n.nodeName === "#text" ? n.value : (n.childNodes ?? []).map(cru).join(""));
export const limpo = (s) => s.replace(/[\s\u00a0]+/g, " ").replace(/\u00ad/g, "").trim();
/** "R$ 25" e "R$ 7,5 bi" não se separam no fim da linha. */
const DUAS_FRASES = /([a-zà-ú]{3}\.)(?=[A-ZÀ-Ú][a-zà-ú]* )/g;   // que a página põe sem espaço no meio
export const colar = (s) => s.replace(DUAS_FRASES, "$1 ").replace(/R\$ (?=\d)/g, "R$\u00a0").replace(/(\d) (trilhões|trilhão|bilhões|bilhão|milhões|milhão|tri|bi|mi|mil)\b/g, "$1\u00a0$2");
export const texto = (n) => colar(limpo(cru(n)));
export const largura = (n) => { const m = /(?:width|--v|left):\s*(?:calc\()?([\d.]+)%/.exec(atr(n, "style") ?? ""); return m ? Math.round(10 * Number(m[1])) / 10 : null; };

// ---- O texto com as quatro marcas ----
/** Quem lê o texto de uma página, com as marcas. `rota(endereço)`: para onde vai, no aplicativo, uma ligação de dentro do site, ou null; `fora` junta as
 *  frases que saem por só apontarem para lá; `glossario`, as palavras explicadas; `estranho(elemento, porquê)` avisa do que não conhece. */
export function leitorDoTexto({ rota, fora, glossario, estranho }) {
  function rico(n, pular = () => false) {
    const parte = (x) => {
      if (x.nodeName === "#text") return x.value;
      if (!x.tagName || ["script", "svg", "style"].includes(x.tagName) || pular(x)) return "";
      const dentro = (x.childNodes ?? []).map(parte).join("");
      if (tem(x, "termo")) return termo(x);
      if (["strong", "b"].includes(x.tagName)) return limpo(dentro) ? `<b>${dentro}</b>` : "";
      if (x.tagName === "a") {
        const h = atr(x, "href") ?? "";
        if (/^https?:/.test(h)) return `<a href="${h.replace(/"/g, "%22")}">${dentro}</a>`;
        if (h.startsWith("/glossario#")) return dentro;
        const r = rota(h), chamada = /→\s*$|^\s*(veja|ver)\b/i.test(limpo(dentro)) || /^(As outras|Quanto isso custa|As prefeituras da|Quem mandou|Como é feito)/.test(limpo(dentro));
        if (r) return `<r ${r}>${dentro.replace(/\s*[→↓↑]\s*$/, "")}</r>`;
        if (chamada) { fora.push(limpo(dentro)); return "\u0000"; }
        return dentro;
      }
      if (x.tagName === "br") return " ";
      if (["span", "em", "i", "small", "p", "div", "sup"].includes(x.tagName)) return x.tagName === "small" ? ` ${dentro}` : dentro;
      estranho(x, "no meio do texto");
      return dentro;
    };
    let t = colar(limpo((n.childNodes ?? []).map(parte).join("")));
    // Uma ligação sem tela no aplicativo leva embora a frase que só existia para ela ("Para onde vai cada imposto: veja em Impostos.").
    if (t.includes("\u0000")) t = limpo(t.split(/(?<=[.!?])\s+(?=[^a-z])/).filter((f) => { if (!f.includes("\u0000")) return true; fora.push(f.replace(/\u0000/g, "…")); return false; }).join(" "));
    // O espaço da ponta do negrito sai para fora dele: sem ele, uma frase colava na outra.
    return colar(limpo(t.replace(/<b>(\s*)(.*?)(\s*)<\/b>/g, "$1<b>$2</b>$3").replace(/<\/b>\s+(?=[.,;:!?)])/g, "</b>")));
  }
  function termo(x) {
    const balao = um(x, "span.balao"), slug = /#(.+)$/.exec(todos(balao ?? x, "a").map((a) => atr(a, "href")).find((h) => h?.startsWith("/glossario#")) ?? "")?.[1];
    const nome = limpo((x.childNodes ?? []).filter((k) => k !== balao).map(cru).join(""));
    if (!balao || !slug) { estranho(x, "palavra do glossário sem explicação"); return nome; }
    glossario[slug] ??= (() => { const t = um(balao, "strong") ?? um(balao, "b"), corpo = limpo((balao.childNodes ?? []).filter((k) => k !== t && !(k.tagName === "a")).map(cru).join("")); return { t: t ? limpo(cru(t)).replace(/\.$/, "") : nome, x: colar(corpo) }; })();
    return `<g ${slug}>${nome}</g>`;
  }
  return rico;
}

/** A página inteira da cidade; com `pedaco`, só as "listas" de uma peça, as linhas dos "repasses" ou a página do estado e a de Brasília, que são feitas
 *  de "cartoes" (site/src/components/Bloco.astro). */
export function converter(html, pedaco) {
  const raiz = parseFragment(html), estranhos = [], fora = [], glossario = {};
  const perguntas = {}, capitulos = [];
  let aqui = "";
  const estranho = (n, porque) => estranhos.push(`${aqui}: ${porque} <${n.tagName}${classes(n).length ? ` class="${classes(n).join(" ")}"` : ""}> ${limpo(cru(n)).slice(0, 70)}`);

  // Para onde vai, no aplicativo, uma ligação de dentro do site; null quando não há tela.
  const rota = (h) => (h.startsWith("#") ? `#/p/${h.slice(1)}` : h.startsWith("/emendas/buscar") ? "#/emendas" : h.startsWith("/contratos?ente=") ? "#/p/contratos" : null);
  const rico = leitorDoTexto({ rota, fora, glossario, estranho });
  const p = (n) => ({ t: "p", x: rico(n) });
  const cheio = (b) => (Array.isArray(b) ? b : [b]).filter((x) => x && (x.t !== "p" || x.x) && (x.t !== "lista" || x.l.length));

  // ---- As peças ----
  /** Uma medida: o nome, a etiqueta (Melhor, Pior, Cumpriu…) e uma linha para cada lugar comparado. */
  function medida(n) {
    const cab = um(n, "div.cab"), titulo = um(cab, "h4") ?? um(cab, "h3"), etiqueta = um(cab, "span.ch-etiqueta"), so = tags(cab).find((x) => x.tagName === "strong");
    const m = { t: "medida", ...(titulo ? { n: texto(titulo) } : {}) };   // sem nome, a medida é a da própria pergunta
    const sub = um(cab, "p.ch-miudo"), ir = titulo && um(titulo, "a");
    if (sub) m.s = rico(sub);
    if (ir) m.ir = rota(atr(ir, "href") ?? "");
    if (etiqueta) { m.e = texto(etiqueta); m.lado = ["m", "i", "p"].find((c) => tem(etiqueta, c)) ?? ""; }
    if (so) m.so = texto(so);
    const linhas = todos(n, "div.ch-comp");
    if (linhas.length) m.l = linhas.map(comparada);
    if (todos(n, "i.trilho").length) m.tr = 1;   // a barra vai de 0 até o fim da régua (100, ou nota 10)
    for (const x of tags(n)) if (x !== cab && !tem(x, "ch-comp")) {
      if (e(x, "p.dt-fato")) m.fato = rico(x);
      else if (x.tagName === "p") m.nota = rico(x);
      else estranho(x, "dentro da medida");
    }
    return m;
  }
  /** [lugar, valor, largura da barra, 1 se é esta cidade] */
  const comparada = (c) => { const v = um(c, "strong"), b = um(c, "b"); return [texto(um(c, "span")), texto(v), b ? largura(b) : null, tem(c, "aqui") ? 1 : 0]; };

  /** Uma linha de lista: nome, valor, o texto pequeno e a largura da barra. */
  function linha(li) {
    const v = tags(li).find((x) => x.tagName === "strong") ?? todos(li, "strong").find((x) => x.parentNode.tagName !== "small"), r = {};
    const vs = v && um(v, "small"), nome = tags(li).find((x) => x !== v && ["div", "span"].includes(x.tagName));
    const subs = todos(li, "small").filter((s) => s !== vs), primeiro = nome && tags(nome).find((x) => ["span", "a", "b", "h5"].includes(x.tagName));
    const quem = primeiro && !tem(primeiro, "termo") ? primeiro : nome;   // a palavra do glossário leva a explicação junto: quem sabe separar é rico(nome)
    if (!nome || (!v && quem === nome)) return { solto: rico(li) };
    if (!v) {   // uma unidade de saúde: o nome, o tipo com o bairro e o que ela fez no ano
      const [s, ...x] = subs.map((k) => rico(k));
      return { n: rico(quem), ...(s ? { s } : {}), ...(x.length ? { x } : {}) };
    }
    // No "cc-sub", o nome e o valor estão no mesmo <span>.
    const semValor = (x) => x === v || x.tagName === "small";
    r.n = rico(quem === nome || !limpo(cru(quem)) ? nome : semIrmaos(nome, quem, v) ? quem : nome, semValor).replace(/<\/?b>/g, "");
    r.v = rico(v, (x) => x === vs).replace(/<\/?b>/g, "");
    if (vs) r.vs = texto(vs);
    const s = subs.map((x) => rico(x)).filter(Boolean);
    if (s.length) r.s = s.join(" · ");
    const barra = largura(li) ?? (() => { const i = tags(li).find((x) => x.tagName === "i"); return i ? largura(i) : null; })();
    if (barra !== null) r.p = barra;
    if (tem(li, "outros")) r.o = 1;
    return r;
  }
  /** O nome está sozinho no primeiro filho? (fora o valor, o texto pequeno e a corzinha) */
  const semIrmaos = (nome, quem, v) => (nome.childNodes ?? []).every((x) => x === quem || x === v || x.tagName === "small" || (x.tagName === "i" && !cru(x)) || (x.nodeName === "#text" && !limpo(x.value)) || x.nodeName === "#comment");
  function lista(n) {
    const linhas = tags(n).filter((x) => x.tagName === "li").map(linha);
    if (linhas.length && linhas.every((l) => l.solto !== undefined)) return { t: "pontos", l: linhas.map((l) => l.solto) };
    linhas.filter((l) => l.solto !== undefined).forEach((l) => estranhos.push(`${aqui}: linha sem valor ${l.solto.slice(0, 60)}`));
    return { t: "lista", l: linhas };
  }
  const numeros = (n) => ({ t: "numeros", l: tags(n).map((d) => { const s = um(d, "small"), v = tags(d).find((x) => x.tagName === "strong") ?? um(d, "strong"); return { n: rico(um(d, "span")), v: texto(v), ...(s ? { s: rico(s) } : {}) }; }) });

  /** "2015, 8,6; 2016, 11,0" → [[2015, "8,6"], …]. O ano com ressalva ("19†", explicada embaixo) leva a marca: [2019, "11,1", "†"]. */
  const anosDe = (rotulo) => [...rotulo.matchAll(/(\d{4})(?: \(preliminar\))?, ([\d.,]+)/g)].map(([, a, v]) => [Number(a), v]);
  function serie(n, titulo, sub) {
    const l = anosDe(atr(n, "aria-label") ?? ""), marcas = tags(n).map((d) => /[†*]/.exec(tags(d).filter((x) => x.tagName === "span").map(cru).join(""))?.[0]);
    if (!l.length || (marcas.some(Boolean) && marcas.length !== l.length)) estranho(n, "anos sem números");
    l.forEach((x, i) => { if (marcas[i]) x.push(marcas[i]); });
    return { t: "anos", ...(titulo ? { n: titulo } : {}), ...(sub ? { s: sub } : {}), l };
  }

  function portal(n) {
    const tab = um(n, "table"), selo = um(n, "span.tq-grande"), nota = um(n, "p.tq-nota"), mais = um(n, "div.tq-mais");
    /** "O que mais conferimos": a pergunta, de quem é, a resposta e o que achamos. */
    const item = (d) => { const a = um(um(d, "p"), "a"), quem = um(d, "span.tq-quem"), r = um(d, "span.tq-resp"), selo = r && um(d, "span.tq-selo"); return { p: texto(um(d, "strong")), q: quem ? texto(quem) : "", ...celula(um(d, "div.tq-item-resp")), v: texto(r ?? um(d, "div.tq-item-resp")), ...(selo ? { l: texto(selo) } : {}), x: rico(um(d, "p"), (y) => y === a), ...(a ? { u: atr(a, "href") } : {}) }; };
    const celula = (td) => {
      const a = um(td, "a"), f = um(td, "span.tq-fato"), r = tags(td).find((x) => x !== f && x.tagName === "span");
      if (a) return { u: atr(a, "href") };
      const tipo = r ? ["sim", "parte", "nao", "nada", "barreira"].find((k) => tem(r, `tq-${k}`)) : "nada";
      return { v: r ? texto(r) : texto(td), t: tipo, ...(f ? { f: texto(f) } : {}) };
    };
    const [cabeca, ...linhas] = todos(tab, "tr");
    return {
      t: "portal", letra: selo ? texto(selo) : "", x: rico(um(n, "div.tq-texto")),
      quem: todos(cabeca, "th").map((h) => ({ n: texto(um(h, "span.tq-orgao") ?? h), l: um(h, "span.tq-selo") ? texto(um(h, "span.tq-selo")) : "", ...(atr(h, "title") ? { s: atr(h, "title") } : {}) })),
      l: linhas.map((tr) => ({ n: texto(um(tr, "th")), c: todos(tr, "td").map(celula) })), ...(nota ? { nota: rico(nota) } : {}),
      ...(mais ? { mais: { n: texto(um(mais, "strong.tq-mais-titulo")), l: todos(mais, "div.tq-item").map(item) } } : {}),
    };
  }
  /** As notas das emendas Pix: cada repasse com quem mandou, quanto já tem pagamento e as empresas pagas. */
  function repasse(li) {
    const conhecidos = ["pn-cab", "pn-quem", "pn-barra", "pn-parte", "pn-empresas", "pn-ver"], r = { n: texto(um(li, "h5")), v: texto(um(um(li, "div.pn-cab"), "strong")) };
    for (const x of tags(li)) if (!conhecidos.some((c) => tem(x, c))) estranho(x, "no repasse");
    const quem = um(li, "p.pn-quem"), barra = um(li, "div.pn-barra"), parte = um(li, "p.pn-parte"), empresas = um(li, "ul.pn-empresas"), ver = um(li, "p.pn-ver");
    if (quem) r.q = texto(quem);
    if (barra) r.p = largura(tags(barra)[0]);
    if (parte) r.s = texto(parte);
    if (empresas) {
      r.l = tags(empresas).filter((x) => !tem(x, "pn-mais")).map((x) => { const s = um(x, "small"), v = um(x, "strong"); return [limpo(cru(um(x, "span"))).slice(0, s ? -limpo(cru(s)).length || undefined : undefined).trim(), texto(v), s ? texto(s) : ""]; });
      const mais = um(empresas, "li.pn-mais");
      if (mais) r.mais = texto(mais);
    }
    if (ver) { r.u = atr(um(ver, "a"), "href"); r.ut = texto(um(ver, "a")); }
    return r;
  }
  function notas(n) {
    return tags(n).flatMap((b) => {
      if (b.tagName === "script") return [];
      if (e(b, "p.pn-pe")) return [p(b)];
      if (!e(b, "div.pn-bloco")) { estranho(b, "nas notas"); return []; }
      return tags(b).flatMap((x) => {
        if (x.tagName === "h4") return [{ t: "h", x: texto(x) }];
        if (e(x, "ul.pn-situacao")) return [lista(x)];
        if (e(x, "ul.pn-lista")) return [{ t: "repasses", l: tags(x).map(repasse), quais: atr(x, "data-lista") }];
        if (e(x, "button.ver-todas")) { fora.push(limpo(cru(x))); return []; }
        if (x.tagName === "p") return [p(x)];
        if (x.tagName !== "script") estranho(x, "nas notas");
        return [];
      });
    });
  }
  /** "Quem apoiou as emendas de comissão?": uma emenda paga no ano, com quem pediu. Com muita gente, `g` tem os nomes todos, que abrem num toque. */
  function apoio(d) {
    const cab = um(d, "div.ea-cab"), quem = um(d, "div.ea-quem"), nome = um(cab, "div"), selo = um(quem, "span.ea-selo"), corpo = um(quem, "div"), mais = um(corpo, "details.ea-todos");
    for (const x of tags(d)) if (x !== cab && x !== quem) estranho(x, "no apoio");
    const obs = tags(corpo).filter((x) => x.tagName === "small"), nomes = rico(corpo, (x) => x === mais || obs.includes(x)).replace(/<\/?b>/g, ""), sem = tem(selo, "vazio");
    if (sem) fora.push(texto(selo));   // "Sem nome": a frase ao lado já diz
    const r = { n: rico(um(nome, "span")), v: texto(um(cab, "strong")), s: rico(um(nome, "small")), x: [sem ? nomes : `<b>${texto(selo)}:</b> ${nomes}`, ...obs.map((x) => rico(x))] };
    if (mais) { const [abrir, ...fechar] = tags(um(mais, "summary")).map(texto); r.g = [abrir, todos(mais, "li").map((li) => rico(li)).join(", ")]; fora.push(...fechar); }
    return r;
  }
  function notaDaCidade(n) {
    return tags(n).flatMap((x) => {
      if (e(x, "div.ibdm-oque")) return [{ t: "passos", l: tags(x).map((d) => [texto(um(d, "strong")), rico(um(d, "p"))]) }];
      if (e(x, "p.cc-mi") || e(x, "p.aviso")) return [p(x)];
      if (e(x, "p.cc-resp")) return [{ t: "resp", x: rico(x) }];
      if (e(x, "table.cc-qd")) return tabela(x);
      if (e(x, "p.ibdm-links")) { fora.push(limpo(cru(x))); return []; }
      if (e(x, "figure.fig")) return [janelas(x)];
      if (e(x, "details.ibdm-mais")) return [indicadores(x)];
      if (x.tagName === "div") return e(x, "div.ch-medida") ? [medida(x)] : notaDaCidade(x);
      estranho(x, "na nota da cidade");
      return [];
    });
  }
  function janelas(f) {
    const pontos = todos(f, "circle").map((c) => [/^(\d{4}).(\d{4}): ([\d,]+)$/.exec(texto(c)), Number(atr(c, "cy"))]).filter(([m]) => m);
    if (!pontos.length) estranho(f, "figura sem números");
    // Só os pontos da cidade têm o número escrito. As outras duas linhas usam a mesma régua: dois pontos da cidade bastam para ler a altura delas.
    const valor = (m) => Number(m[3].replace(",", ".")), [a, b] = [pontos.reduce((x, y) => (valor(y[0]) < valor(x[0]) ? y : x)), pontos.reduce((x, y) => (valor(y[0]) > valor(x[0]) ? y : x))];
    const alturas = (c) => (atr(um(f, `polyline.${c}`) ?? {}, "points") ?? "").trim().split(/\s+/).map((q) => Number(q.split(",")[1]));
    const [par, br] = ["linha-par", "linha-br"].map(alturas), ler = (y) => (a[1] === b[1] || !Number.isFinite(y) ? null : (valor(a[0]) + ((y - a[1]) * (valor(b[0]) - valor(a[0]))) / (b[1] - a[1])).toFixed(1).replace(".", ","));
    const legenda = texto(um(f, "figcaption") ?? f), nota = /Os anos de .+$/.exec(legenda)?.[0];   // depois das cores, o que mudou na conta no meio dos anos
    fora.push(legenda, "covid", "Brasil", "Parecidas", "A cidade", ...todos(f, "text").map((t) => limpo(cru(t))));
    return { t: "janelas", n: texto(um(f, "span.fig-t")), l: pontos.map(([m], i) => [`${m[1]}–${m[2]}`, m[3], ler(par[i]), ler(br[i])]), ...(nota ? { nota } : {}) };
  }
  function indicadores(d) {
    const [resumo, ...resto] = tags(d);
    const r = { t: "indicadores", n: texto(um(resumo, "span") ?? resumo), l: [] };
    for (const x of resto) {
      if (e(x, "div.f-dims")) r.l = todos(x, "details.fd").map((f) => {
        const cabeca = um(f, "summary"), nota = um(f, "p.nota-fd");
        const meio = um(cabeca, "span.ref"), b = um(cabeca, "span.b");
        return { n: texto(um(cabeca, "span.no")), v: texto(um(cabeca, "strong.num")), p: b ? largura(b) : null, r: meio ? largura(meio) : null, l: todos(f, "li").map((li) => ({ n: texto(um(li, "span.no")), v: texto(um(li, "span.va")), s: texto(um(li, "span.pm")), p: um(li, "span.b") ? largura(um(li, "span.b")) : null })), ...(nota ? { nota: rico(nota) } : {}) };
      });
      else if (x.tagName === "p") r.s = rico(x);
      else estranho(x, "nos indicadores");
    }
    return r;
  }

  // ---- Os pedaços de uma pergunta, na ordem ----
  const EMBRULHO = ["div", "section"], SOLTOS = new Set(["cc", "corpo", "cc-duas", "cc-dupla", "ch-medidas", "ch-dois", "cc-lista", "cc-x-unidades", ...(pedaco === "cartoes" ? ["ficha", "cidades"] : [])]);
  function pedacos(n, filhos = tags(n)) {
    const r = [];
    for (let i = 0; i < filhos.length; i++) {
      const x = filhos[i], prox = filhos[i + 1];
      if (["script", "svg", "style"].includes(x.tagName)) continue;
      if (e(x, "div.ch-medida")) r.push(medida(x));
      else if (e(x, "ul.cc-ls") || e(x, "ol.cc-ls") || e(x, "ul.cc-sub")) r.push(pedaco === "cartoes" ? comLarguras(lista(x), x, filhos[i - 1]) : lista(x));
      else if (e(x, "ul.ch-barras")) r.push(barras(x));
      else if (e(x, "div.cc-areas")) r.push(areas(x));
      else if (e(x, "p.cc-resp")) r.push({ t: "resp", x: rico(x) });   // a resposta do cartão (cartao)
      else if (e(x, "div.cc-arq")) r.push(seis(x));
      else if (e(x, "table.cc-qd")) r.push(...tabela(x));
      else if (e(x, "div.cc-hb")) { const m = { t: "medida", l: tags(x).map((d) => { const [n, b] = tags(d); return [texto(n), texto(um(d, "strong")), largura(um(b, "i")), texto(n) === "Aqui" ? 1 : 0]; }) }; r.push(m); }
      else if (e(x, "div.cc-big5")) r.push(comLarguras({ t: "lista", l: numeros(x).l }, x, filhos[i - 1]));
      else if (e(x, "ol.anos")) r.push({ t: "anos", l: tags(x).map((li) => [Number(texto(um(li, "span.ano"))), texto(um(li, "strong"))]) });
      else if (e(x, "div.cc-x-serie")) {   // "–": o ano sem dívida líquida
        const l = [...(atr(x, "aria-label") ?? "").matchAll(/(\d{4}): (-?[\d.,]+%|sem dívida líquida)/g)].map(([, a, v]) => [Number(a), v.startsWith("sem") ? "–" : v]);
        if (l.length !== tags(x).length) estranho(x, "anos sem números");
        r.push({ t: "anos", l });
      }
      else if (e(x, "div.tabela")) r.push(dasCidades(x));
      else if (e(x, "ol.obras")) r.push({ t: "lista", l: tags(x).map(obra) });
      else if (e(x, "details.mais") && r.at(-1)?.t === "lista") { const [abrir, ol] = tags(x); fora.push(limpo(cru(abrir))); r.at(-1).l.push(...tags(ol).map(obra)); }   // "Ver as outras 5 obras"
      else if (e(x, "div.cc-seg") && pedaco === "cartoes") continue;   // só as cores: o valor de cada uma vai para a lista que vem depois (comLarguras)
      else if (e(x, "p.pe-lista")) fora.push(limpo(cru(x)));
      else if (e(x, "div.cc-big")) r.push(numeros(x));
      else if (e(x, "p.cc-cols-t")) {
        if (prox && e(prox, "div.cc-cols")) { r.push(serie(prox, texto(x))); i++; }
        else if (prox && e(prox, "div.cc-rank")) { r.push({ t: "h", x: texto(x) }); }
        else r.push({ t: "h", x: texto(x) });
      } else if (e(x, "div.cc-cols")) r.push(serie(x));
      else if (e(x, "div.cc-rank")) { const l = tags(x), k = l.findIndex((q) => tem(q, "aqui")), rot = prox && e(prox, "div.cc-rank-rot") ? tags(prox).map(texto) : []; if (rot.length) i++; r.push({ t: "rank", n: l.length, i: k, r: rot }); }
      else if (e(x, "div.cc-meses")) { if (prox && e(prox, "div.cc-meses-rot")) i++; r.push({ t: "meses", n: atr(x, "aria-label") ?? "", l: tags(x).map((s) => { const m = /^(\S+) de (\d{4}): (.+)$/.exec(limpo(atr(s, "title") ?? "")); if (!m) estranho(s, "mês sem valor"); return m ? [m[1], Number(m[2]), colar(m[3]), Math.round(Number(/height:([\d.]+)%/.exec(atr(s, "style") ?? "")?.[1] ?? 0))] : ["", 0, "", 0]; }) }); }
      else if (e(x, "div.cc-x-capag")) { const l = um(x, "span.cc-x-nota-letra"); r.push({ t: "letra", l: texto(l), lado: ["boa", "ruim", "sem"].find((c) => tem(l, c)) }, ...pedacos(x, tags(x).filter((q) => q !== l))); }
      else if (e(x, "p.dt-letra")) r.push({ t: "letra", l: texto(x) });
      else if (e(x, "div.tv")) { r.push(portal(x)); fora.push(...todos(x, "p.mais").map((q) => limpo(cru(q)))); }
      else if (e(x, "section.cc.pn")) r.push(...notas(x));
      else if (e(x, "section.cc.ea")) r.push(...pedacos(x, tags(x).flatMap((q) => (q.tagName === "div" ? tags(q) : [q])).filter((q) => !e(q, "p.fonte"))));   // a fonte: metodo
      else if (e(x, "p.ea-ordem")) r.push({ t: "rotulo", x: texto(x) });
      else if (e(x, "ol.ea-lista")) r.push({ t: "lista", l: tags(x).map(apoio) });
      else if (e(x, "div.ea-bancada")) r.push({ t: "lista", l: [apoio(x)] });
      else if (e(x, "section.cc.ibdm")) r.push(...notaDaCidade(x));
      else if (e(x, "span.qp-fora")) r.push({ t: "rotulo", x: texto(x) });
      else if (e(x, "div.cc-leg")) r.push({ t: "legenda", l: tags(x).map(texto) });
      else if (e(x, "div.qp-vozes")) r.push({ t: "vozes", l: tags(x).map((q) => { const b = um(q, "b"); return [texto(b), rico(q, (y) => y === b)]; }) });
      else if (e(x, "div.ch-conta")) r.push({ t: "conta", l: tags(x).map((d) => ({ n: texto(um(d, "span")), v: texto(um(d, "strong")), p: largura(um(d, "b")), s: rico(um(d, "small")), cor: classes(d)[0] })) });
      else if (e(x, "div.ch-serie")) { const [sub, ...depois] = todos(x, "p"); r.push(serie(um(x, "div.anos"), texto(um(x, "h3")), rico(sub)), ...depois.map(p)); }
      else if (e(x, "div.ch-tres")) r.push({ t: "destaques", l: tags(x).map((d) => [texto(um(d, "h4")), rico(um(d, "p"))]) });
      else if (e(x, "section.lista")) { const h = tags(x).find((q) => tem(q, "pergunta")); r.push({ t: "h", x: texto(h), lista: 1 }, ...pedacos(um(x, "div.corpo"))); }
      else if (e(x, "div.cc-todas")) { r.push({ t: "resto", x: texto(um(x, "p")), url: atr(x, "data-url") }); fora.push(limpo(cru(um(x, "button")))); }
      else if (e(x, "details.metodo")) continue;   // vai à parte
      else if (e(x, "details.cc-x-unidades")) { r.push({ t: "h", x: texto(um(x, "summary")).replace(/^Ver as? /, "As "), lista: 1 }, ...pedacos(x, tags(x).filter((q) => q.tagName !== "summary"))); }
      else if (e(x, "label.cc-x-busca") || e(x, "p.ch-legenda") || e(x, "div.dt-ano")) fora.push(limpo(cru(x)));
      else if (e(x, "p.ch-ver") || e(x, "p.cc-link")) fora.push(limpo(cru(x)));
      else if (["p.cc-aviso", "p.pn-aviso", "p.ch-aviso", "p.aviso"].some((k) => e(x, k))) r.push({ t: "aviso", x: rico(x) });
      else if (e(x, "p.ch-rotulo")) {   // "Gasto por morador no ano", com as linhas soltas embaixo
        const l = [], m = { t: "medida", n: texto(x), l };
        while (filhos[i + 1] && e(filhos[i + 1], "div.ch-comp")) l.push(comparada(filhos[++i]));
        if (filhos[i + 1] && e(filhos[i + 1], "p.ch-miudo")) m.nota = rico(filhos[++i]);
        r.push(m);
      } else if (x.tagName === "p" && /^o traço (é a mediana|na barra é o comum)/.test(texto(x))) fora.push(limpo(cru(x)));   // a legenda das barras: o aplicativo tem a dele
      else if (x.tagName === "p") r.push(p(x));
      else if (["h3", "h4"].includes(x.tagName)) r.push({ t: "h", x: texto(x) });
      else if ((EMBRULHO.includes(x.tagName) || x.tagName === "details") && classes(x).every((c) => SOLTOS.has(c) || c === "qp")) r.push(...pedacos(x));
      else estranho(x, "não conheço");
    }
    return r.flatMap(cheio);
  }
  /** De onde vem e para onde vai: a barra, com o risco das parecidas. */
  const barras = (n) => ({ t: "riscos", l: tags(n).map((li) => { const s = um(um(li, "div.n"), "small"), v = um(li, "div.v"), par = um(v, "small"), risco = um(li, "span.r"); return { n: texto(um(li, "b")), ...(s ? { s: texto(s) } : {}), v: texto(um(v, "strong")), p: largura(um(li, "span.b")), ...(risco ? { r: largura(risco) } : {}), ...(par ? { par: texto(par) } : {}) }; }) });
  const areas = (n) => ({ t: "riscos", s: "Por morador, no ano", l: todos(n, "li").map((li) => { const [nome, trilho] = tags(li), s = um(li, "small"), i = um(trilho, "i"), par = /mediana (R\$.+)$/.exec(limpo(atr(trilho, "aria-label") ?? ""))?.[1]; return { n: rico(nome).replace(/<\/?b>/g, ""), v: texto(um(li, "strong")), ...(s ? { s: `${texto(s)} no ano` } : {}), p: largura(tags(trilho)[0]), ...(i ? { r: largura(i) } : {}), ...(par ? { par: `parecidas ${colar(par)}` } : {}) }; }) });

  // ---- As peças que só a página do estado e a de Brasília têm ----
  /** "Em que o governo gasta": as áreas, com o risco do estado do meio. */
  const seis = (n) => ({ t: "riscos", s: texto(um(n, "span.h")), l: tags(n).filter((x) => tem(x, "l")).map((d) => { const [nome, trilho] = tags(d), s = um(d, "small"), i = um(trilho, "i"); return { n: texto(nome), v: texto(um(d, "strong")), p: largura(tags(trilho)[0]), ...(i ? { r: largura(i) } : {}), ...(s && /\d/.test(cru(s)) ? { par: `estados ${texto(s)}` } : {}) }; }) });
  /** Uma linha de números para cada lugar comparado (Aqui, Estados, Brasil, Limite) vira uma medida; as outras tabelas, uma lista. */
  function tabela(n) {
    const [cab, ...linhas] = todos(n, "tr"), [de, ...todas] = todos(cab, "th").map(texto), colunas = todas.filter(Boolean), celulas = (tr) => todos(tr, "td").map(texto).filter((_, i) => todas[i]), valor = (t) => Number((/-?[\d.]+(?:,\d+)?/.exec(t)?.[0] ?? "0").replace(/\./g, "").replace(",", "."));
    const nomeDe = (tr) => { const th = um(tr, "th"), s = um(th, "small"); return [rico(th, (x) => x === s), s ? rico(s) : ""]; };
    if (colunas.every((c) => ["Aqui", "Estados", "Brasil", "Limite"].includes(c))) return linhas.map((tr) => {
      const [nome, s] = nomeDe(tr), vs = celulas(tr), ns = vs.map(valor), maior = Math.max(...ns.map(Math.abs), 0.0001);
      return { t: "medida", n: semMarcas(nome), s: [de, s].filter(Boolean).join(" · "), l: vs.map((v, i) => [colunas[i], v, /\d/.test(v) ? Math.max(0, (100 * ns[i]) / maior) : null, colunas[i] === "Aqui" ? 1 : 0]) };
    });
    return [{ t: "lista", l: linhas.map((tr) => {
      const [nome, s] = nomeDe(tr), vs = celulas(tr), miuda = (t) => t.charAt(0).toLowerCase() + t.slice(1);
      return colunas.length === 1 ? { n: `${de} ${miuda(nome)}`, v: vs[0], ...(/%$/.test(vs[0]) ? { p: valor(vs[0]) } : {}) }
        : { n: nome, v: vs.at(-1), vs: miuda(colunas.at(-1)), s: [de, ...colunas.slice(0, -1).map((c, i) => `${miuda(c)}: ${vs[i]}`), s].filter(Boolean).join(" · ") };
    }) }];
  }
  /** A barra de cores que vem antes de uma lista diz quanto cada linha vale. */
  function comLarguras(l, x, antes) {
    const cores = antes && e(antes, "div.cc-seg") ? tags(antes).filter((s) => s.tagName === "span") : [];
    if (l.t === "lista" && cores.length === l.l.length) l.l.forEach((i, k) => { i.p ??= largura(cores[k]); });
    return l;
  }
  /** Uma obra parada: o que é, quanto custaria e quanto já foi liberado; embaixo, onde fica, quem paga e por que parou. */
  const obra = (li) => { const [quando, ...mais] = todos(um(li, "div.obra"), "small").map((x) => rico(x)), v = um(li, "div.valores"); return { n: texto(um(li, "strong.nome")), v: texto(um(v, "span.num")), vs: texto(um(v, "small")), s: quando, ...(mais.length ? { x: mais } : {}) }; };
  /** As cidades do estado: o gasto por morador e, embaixo, o resto da linha. */
  function dasCidades(n) {
    const [cab, ...resto] = tags(n), linhas = resto.filter((x) => e(x, "a.linha")), nomes = tags(cab).map(texto).slice(3).map((t) => t.toLowerCase());
    for (const x of resto) if (e(x, "button.mais")) fora.push(limpo(cru(x))); else if (!linhas.includes(x)) estranho(x, "não é uma cidade");
    return { t: "lista", l: linhas.map((a) => { const [nome, pop, v, ...mais] = tags(a).map(texto); return { n: nome, v, s: [`${pop} moradores`, ...mais.map((m, i) => (/\d/.test(m) ? `${nomes[i]} ${m}` : "")).filter(Boolean)].join(" · ") }; }) };
  }

  /** "Como lemos este número": as frases, a fonte e o que a conta não diz. */
  function metodo(n) {
    const d = um(n, "details.metodo"), corpo = d && um(d, "div.metodo-corpo"), r = {}, solta = um(n, "section.ea") && um(um(n, "section.ea"), "p.fonte");
    if (solta) r.f = rico(solta);
    if (!corpo) return r;
    for (const x of tags(corpo)) {
      if (e(x, "p.fonte")) r.f = rico(x);
      else if (x.tagName === "p") (r.m ??= []).push(rico(x));
      else if (e(x, "div.nao-diz")) r.nd = tags(x).filter((q) => q.tagName !== "h3").flatMap((q) => (q.tagName === "ul" ? tags(q).map((li) => rico(li)) : [rico(q)]));
      else if (["ul", "ol"].includes(x.tagName)) (r.m ??= []).push(...tags(x).map((li) => rico(li)));
      else estranho(x, "no método");
    }
    if (r.m) r.m = r.m.filter(Boolean);
    return r;
  }

  function secao(s) {
    const id = atr(s, "id");
    aqui = id;
    const lado = um(s, "div.ch-lado"), topo = e(s, "section.ch-topo") || e(s, "section.ch-solta"), q = { id };
    if (topo) {
      const [h, ...resto] = tags(s), primeiro = resto[0]?.tagName === "p" ? resto.shift() : null;
      q.p = texto(h);
      q.r = primeiro ? [rico(primeiro)] : [];
      q.b = pedacos(s, resto);
    } else {
      if (!lado) { estranho(s, "pergunta sem resposta"); return; }
      const itens = tags(lado), h = itens.shift();
      q.p = texto(h);
      q.r = []; q.b = [];
      const responder = (xs) => {
        for (let i = 0; i < xs.length; i++) {
          const x = xs[i];
          if (e(x, "div.dt-ano")) { q.anos = todos(x, "option").map((o) => Number(atr(o, "value"))); fora.push(limpo(cru(x))); }
          else if (atr(x, "data-resposta") !== undefined || e(x, "div.cc-resp")) responder(tags(x));
          else if (["p.cc-aviso", "p.pn-aviso", "p.ch-aviso"].some((k) => e(x, k))) q.b.push({ t: "aviso", x: rico(x) });
          else if (e(x, "p.ch-ver")) fora.push(limpo(cru(x)));
          else if (e(x, "p.ch-miudo") && /^Toque numa/.test(texto(x))) fora.push(texto(x));
          else if (x.tagName === "p") q.r.push(rico(x));
          else q.b.push(...pedacos(lado, [x]));
        }
      };
      responder(itens);
      const depois = tags(s).filter((x) => x !== lado && x.tagName !== "script");
      q.b.push(...pedacos(s, depois.flatMap((x) => (e(x, "div.corpo") ? tags(x) : [x]))));
    }
    q.r = q.r.filter(Boolean);
    q.b = q.b.map((b) => {
      if (b.t !== "legenda") return b;
      // "Quem trabalha na prefeitura?": a barra do site só tem as cores. Os números estão na resposta, na mesma ordem.
      const ns = [...q.r.join(" ").matchAll(/(\d+) (?:é|são|está|estão|foi|foram|tem|têm) /g)].map((m) => Number(m[1]));
      if (ns.length !== b.l.length) { estranhos.push(`${aqui}: ${b.l.length} cores e ${ns.length} números`); return b; }
      return { t: "lista", l: b.l.map((n, i) => ({ n: n.charAt(0).toUpperCase() + n.slice(1), v: String(ns[i]), p: ns[i] })) };
    });
    Object.assign(q, metodo(s));
    perguntas[id] = q;
    return id;
  }
  function avisos(s) {
    aqui = "avisos";
    const intro = um(s, "div.intro"), [h, ...ps] = tags(intro);
    perguntas.avisos = { id: "avisos", p: texto(h), r: ps.map((x) => rico(x)), b: tags(um(s, "ol.lista")).map((li) => {
      const r = { t: "alerta", tipo: texto(um(li, "span.rotulo")), n: texto(um(li, "h3")), x: [], d: [] };
      for (const x of tags(li)) {
        if (e(x, "span.rotulo") || x.tagName === "h3") continue;
        if (x.tagName === "p") r.x.push(rico(x));
        else if (e(x, "div.medida")) r.barra = { v: largura(um(x, "span.barra")), limite: largura(um(x, "span.limite")), s: texto(um(x, "span.legenda")) };
        else if (e(x, "ul.anos-dado")) r.x.push(...tags(x).map((y) => rico(y)));
        else if (x.tagName === "dl") { const k = tags(x); for (let i = 0; i < k.length; i += 2) r.d.push([texto(k[i]), rico(k[i + 1])]); }
        else estranho(x, "no aviso");
      }
      return r;
    }) };
    return "avisos";
  }

  // ---- A página do estado e a de Brasília: um cartão por pergunta ----
  /** Um cartão. A lista de nomes que o site põe num cartão ao lado volta para a pergunta dela. */
  function cartao(s, anos) {
    const id = atr(s, "id"), corpo = um(s, "div.corpo"), titulo = texto(um(s, "h3.pergunta")), dona = perguntas[id.replace(/-lista(-\d+)?$/, "")];
    aqui = id;
    if (tem(s, "lista")) {
      if (!dona) return estranho(s, "lista sem pergunta");
      const dela = pedacos(corpo), frase = dela[0]?.t === "p" ? dela.shift() : null;
      dona.b.push({ t: "h", x: titulo }, ...(frase ? [{ t: "nota", x: frase.x }] : []), ...dela);
      return tags(s).filter((x) => tem(x, "pe-lista")).forEach((x) => fora.push(limpo(cru(x))));
    }
    const todosOsPedacos = pedacos(corpo), vistas = new Set(), q = { id, p: titulo, r: todosOsPedacos.filter((b) => b.t === "resp").map((b) => b.x), b: [] };
    for (const b of todosOsPedacos) {
      if (b.t === "resp") continue;
      // As duas colunas de barras repetem a tabela que vem antes delas.
      const medida = b.t === "medida" && JSON.stringify(b.l.map((l) => l.slice(0, 2)));
      if (medida && vistas.has(medida)) { if (q.b.at(-1)?.t === "h") fora.push(q.b.pop().x); continue; }
      if (medida) vistas.add(medida);
      q.b.push(b);
    }
    if (anos.length > 1 && todos(corpo, "div.ficha").some((x) => atr(x, "data-parte"))) q.anos = anos;
    Object.assign(q, metodo(s));
    perguntas[id] = q;
    capitulos.at(-1).q.push(id);
  }
  function cartoes(n) {
    const anos = todos(n, "select").filter((x) => atr(x, "id") === "ano-ficha").flatMap((x) => todos(x, "option").map((o) => Number(atr(o, "value"))));
    const parte = (p) => {
      for (const x of tags(p)) {
        if (["script", "style"].includes(x.tagName)) continue;
        if (e(x, "h2.grupo-pagina")) { const s = um(x, "span.sub"); capitulos.push({ id: atr(x, "id"), n: texto(x).slice(0, s ? -texto(s).length || undefined : undefined).replace(/^\d+ · /, "").trim(), s: s ? texto(s) : "", q: [] }); }
        else if (e(x, "section.bloco")) cartao(x, anos);
        else if (e(x, "div.faixa")) faixa = tags(x).map((a) => ({ n: texto(um(a, "span")), v: texto(um(a, "strong")), s: texto(um(a, "small")) }));
        else if (e(x, "div.entrada")) { publica = todos(x, "p.quem-publica").map((q) => rico(q, (y) => y.tagName === "a"))[0]; fora.push(...todos(x, "a").map((a) => limpo(cru(a))), ...tags(x).filter((q) => !tem(q, "quem-publica")).map((q) => limpo(cru(q)))); }
        else if (e(x, "section.avisos")) { capitulos.push({ id: "avisos", n: "", s: "", q: [avisos(x)] }); }
        else if (["div", "section"].includes(x.tagName)) parte(x);
        else { aqui = "página"; estranho(x, "não conheço"); }
      }
    };
    let faixa = null, publica = "";
    todos(n, "section.avisos").forEach((x) => { if (!todos(n, "div.parte").some((p) => todos(p, "section.avisos").includes(x))) capitulos.push({ id: "avisos", n: "", s: "", q: [avisos(x)] }); });
    todos(n, "div.parte").forEach(parte);
    // Os três números do topo de "O governo" ficam com a pergunta deles; a frase sobre o que o governo publica, com a do portal.
    if (faixa) perguntas.receitas?.b.push({ t: "conta", l: faixa.map((l, i) => ({ ...l, cor: ["entrou", "saiu", "resto"][i] })) });
    if (publica) perguntas.transparencia?.b.push({ t: "p", x: publica });
    pagina.push(...todos(n, "p.nota").filter((p) => /^Fonte: /.test(texto(p))).map((p) => rico(p)));
  }

  // ---- A página inteira ----
  const pagina = [];
  const PULA = ["ch-caminho", "ch-cabeca", "un-barra", "un-indice", "video-cidade", "video-janela", "rodape", "wrap"];
  let capitulo = null;
  const achar = (n) => {
    for (const x of tags(n)) {
      if (["script", "style", "svg", "dialog"].includes(x.tagName) || (PULA.some((c) => tem(x, c)) && !tem(x, "ch"))) continue;
      if (e(x, "header.un-titulo")) { capitulo = { id: atr(x, "id"), n: texto(um(x, "h2")), s: um(x, "p") ? rico(um(x, "p")) : "", q: [] }; capitulos.push(capitulo); }
      else if (e(x, "footer.ch-pe")) pagina.push(...tags(x).filter((k) => k.tagName === "p").map((k) => rico(k, (y) => y.tagName === "a")));
      else if (e(x, "p.ch-aviso")) { (capitulo?.av ? capitulo.av : (capitulo ??= { id: atr(x, "id") ?? "aviso", n: "", s: "", q: [] }).av = []).push(rico(x)); if (!capitulos.includes(capitulo)) capitulos.push(capitulo); }
      else if (e(x, "section.avisos") || (x.tagName === "section" && atr(x, "id"))) {
        const proprio = e(x, "section.ch-topo") || (e(x, "section.ch-parte") && !tem(x, "dt"));   // "Saúde", "De onde vem": a pergunta que abre o capítulo
        if (proprio) { capitulo = { id: atr(x, "id"), n: "", s: "", q: [] }; capitulos.push(capitulo); }
        const id = e(x, "section.avisos") ? avisos(x) : secao(x);
        if (id) capitulo.q.push(id);
      } else if (x.tagName === "p" && capitulo) (capitulo.av ??= []).push(rico(x));
      else if (["div", "section", "main", "article", "header"].includes(x.tagName)) achar(x);
      else { aqui = "página"; estranho(x, "não conheço"); }
    }
  };
  const solto = pedaco === "listas" ? todos(raiz, "div.lista").flatMap((d) => [{ t: "h", x: texto(um(d, "h3")), lista: 1 }, lista(um(d, "ol") ?? um(d, "ul"))])
    : pedaco === "repasses" ? tags(raiz).filter((x) => x.tagName === "li").map(repasse) : null;
  if (pedaco === "cartoes") cartoes(raiz);
  else if (!solto) achar(raiz);
  return { solto, capitulos: capitulos.filter((c) => c.q.length || c.av), perguntas, glossario, como: pagina.filter(Boolean), estranhos, fora: [...new Set(fora.filter(Boolean))] };
}

/** O que o aplicativo escreve por conta própria. */
const NOSSO = /^\s*(Abrir ↗|O que esta conta não diz)\s*$/;
/** Os textos de um pedaço de página que ainda não estão em `dados`: a prova de que nada ficou para trás. */
export function faltando(html, dados, fora = []) {
  const chato = (s) => semMarcas(s).replace(/[\s\u00a0\u00ad]+/g, "").toLowerCase();
  const palha = [];
  (function juntar(v) { if (typeof v === "string" || typeof v === "number") palha.push(chato(String(v))); else if (v && typeof v === "object") Object.values(v).forEach(juntar); })(dados);
  const palheiro = `${palha.join("|")}|${fora.map(chato).join("|")}`, faltam = [];
  const andar = (n, id) => {
    if (n.nodeName === "#text") {
      for (const f of id ? n.value.split(/(?<=[.!?])\s+/) : []) { const t = chato(f); if (t.length > 1 && !palheiro.includes(t) && !NOSSO.test(f)) faltam.push(`${id}: ${limpo(f).slice(0, 90)}`); }
      return;
    }
    if (["script", "style", "svg", "option", "select", "label", "button"].includes(n.tagName)) return;
    if (tem(n, "balao")) return;
    const cs = classes(n);
    if (["ch-caminho", "ch-cabeca", "un-barra", "un-indice", "video-cidade", "video-janela", "rodape", "wrap", "ch-ver", "cc-link", "mais", "ibdm-links", "ch-legenda", "cc-cols", "cc-meses-rot", "anos", "cc-x-serie", "cabeca", "caminho", "aviso-ano", "barra-abas", "nesta-pagina", "rodape-nav"].some((c) => cs.includes(c))) return;
    if (n.tagName === "summary" && /^(Como lemos este número|Ver as? )/.test(limpo(cru(n)))) return;
    for (const x of n.childNodes ?? []) andar(x, (n.tagName === "section" && atr(n, "id")) || id);
  };
  andar(parseFragment(html), "");
  return faltam;
}
