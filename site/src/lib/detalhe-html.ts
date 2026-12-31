/**
 * o HTML que os componentes de components/gasto/ já escrevem (com `cartao`, styles/cartoes.css), arrumado para
 * o desenho novo (components/cidade/partes/Detalhe.astro): a resposta em texto vai para a esquerda; à direita, a tabela "Aqui ×
 * Parecidas" vira barras, a barra dividida em fatias vira uma barra por linha, e as listas ganham a barra do valor.
 * Só muda a forma: os números são os que o componente escreveu.
 */
import { fim, separarMetodo, metodoHtml } from "./metodo";

const limpo = (h: string) => h.replace(/<span class="balao"[\s\S]*?<\/span>/g, "").replace(/<[^>]+>/g, "").replace(/&nbsp;| /g, " ").replace(/\s+/g, " ").trim();
interface Valor { v: number; tipo: string }
/** "R$ 5,6 bi" → 5,6 bilhões; "99%" → 99; "4.024" → 4024. Null quando não é um número sozinho. */
export function valorDoTexto(html: string): Valor | null {
  const m = /^(?:menos de )?(R\$ ?)?(−|-)?\s?([\d.]+(?:,\d+)?) ?(tri|bi|mi|mil)?(%| anos?)?$/.exec(limpo(html));
  if (!m || m[2]) return null;
  const v = Number(m[3].replace(/\./g, "").replace(",", ".")) * ({ tri: 1e12, bi: 1e9, mi: 1e6, mil: 1e3 }[m[4] ?? ""] ?? 1);
  return Number.isFinite(v) ? { v, tipo: `${m[1] ? "R$" : ""}${(m[5] ?? "").trim().replace(/s$/, "")}` } : null;
}

/** Troca cada elemento que começa com `abre` pelo que `troca` devolver. */
function trocar(html: string, tag: string, abre: string, troca: (el: string) => string): string {
  let saida = "", i = 0;
  for (let k = html.indexOf(abre); k >= 0; k = html.indexOf(abre, i)) {
    const ate = fim(html, tag, k);
    saida += html.slice(i, k) + troca(html.slice(k, ate));
    i = ate;
  }
  return saida + html.slice(i);
}
const celulas = (h: string, tag: string) => [...h.matchAll(new RegExp(`<${tag}\\b[^>]*>([\\s\\S]*?)</${tag}>`, "g"))].map((m) => m[1]);
const largura = (v: number, m: number) => `${Math.min(100, (100 * v) / m).toFixed(1)}%`;

/** A tabela "Aqui × Parecidas × Brasil" em barras, uma por coluna. */
function tabela(html: string, nome: string): string {
  const cab = celulas(html.slice(0, html.indexOf("</thead>")), "th"), corpo = html.slice(html.indexOf("<tbody"));
  const unidade = limpo(cab[0] ?? "");
  return celulas(corpo, "tr").map((tr) => {
    const th = celulas(tr, "th")[0] ?? "", sub = /<small[^>]*>([\s\S]*?)<\/small>/.exec(th)?.[1] ?? "";
    const titulo = th.replace(/<small[\s\S]*<\/small>/, "");
    const linhas = celulas(tr, "td").map((texto, i) => ({ texto, rotulo: cab[i + 1] ?? "", valor: valorDoTexto(texto) }));
    const tipos = new Set(linhas.flatMap((l) => (l.valor ? [l.valor.tipo] : [])));
    const com = linhas.filter((l) => l.valor), barras = com.length >= 2 && tipos.size === 1;
    const max = Math.max(...com.map((l) => l.valor!.v), 0), escala = /de 0 a 10\b/.test(unidade) ? 10 : tipos.has("%") && max >= 10 && max <= 100 ? 100 : max || 1;
    const legenda = [unidade, sub].filter(Boolean).join("; ");
    if (!barras) return `<div class="ch-medida so"><div class="cab"><div><h4>${titulo}</h4>${legenda ? `<p class="ch-miudo">${legenda}</p>` : ""}</div><strong>${linhas[0]?.texto ?? ""}</strong></div>${linhas.slice(1).filter((l) => l.valor).map((l) => `<p class="ch-miudo">${l.rotulo}: ${l.texto}</p>`).join("")}</div>`;
    return `<div class="ch-medida"><div class="cab"><div><h4>${titulo}</h4>${legenda ? `<p class="ch-miudo">${legenda}</p>` : ""}</div></div>${linhas.filter((l) => l.valor || l.rotulo === "Aqui").map((l) => {
      const aqui = l.rotulo === "Aqui";
      return `<div class="ch-comp${aqui ? " aqui" : ""}"><span>${aqui ? nome : l.rotulo}</span><i${escala === 100 || escala === 10 ? ' class="trilho"' : ""}><b style="width:${largura(l.valor?.v ?? 0, escala)}"></b></i><strong>${l.texto}</strong></div>`;
    }).join("")}</div>`;
  }).join("");
}

/** Uma lista com nome e valor ganha a barra do valor (a largura vai em --v; o desenho está em styles/cidade-detalhes.css). */
function lista(html: string): string {
  // "R$ 5,6 bi · 75,1%": a parte do total vai para a linha de baixo.
  html = html.replace(/(<strong[^>]*>[^<]*?) · (\d[\d.,]*%)<\/strong>/g, "$1<small>$2</small></strong>");
  const inicio = html.indexOf(">") + 1, lis: string[] = [];
  let resto = html.slice(inicio), depois = "";
  for (let k = resto.indexOf("<li"); k >= 0; k = resto.indexOf("<li")) { const f = fim(resto, "li", k); lis.push(resto.slice(k, f)); resto = resto.slice(f); }
  depois = resto;
  const vs = lis.map((li) => valorDoTexto((/<strong[^>]*>((?:(?!<strong)[\s\S])*?)<\/strong>(?![\s\S]*<strong)/.exec(li)?.[1] ?? "").split("<small>")[0]));
  // "Dinheiro em caixa", "Dívida": coisas diferentes, que não se comparam numa barra só.
  if (html.includes("Dinheiro em caixa") || lis.length < 2 || vs.some((v) => !v) || new Set(vs.map((v) => v!.tipo)).size > 1) return html;
  const m = Math.max(...vs.map((v) => v!.v));
  if (m <= 0) return html;
  const com = lis.map((li, i) => li.replace(/^<li\b([^>]*)>/, (_, at: string) => `<li${/style="/.test(at) ? at.replace(/style="/, `style="--v:${largura(vs[i]!.v, m)};`) : `${at} style="--v:${largura(vs[i]!.v, m)}"`}>`));
  return html.slice(0, inicio).replace(/class="cc-ls/, 'class="cc-ls com-barra') + com.join("") + depois;
}

export interface Arrumado { resposta: string; corpo: string; metodo: string; listas: { titulo: string; html: string }[] }
export function arrumar(html: string, nome: string): Arrumado {
  let h = html.trim().replace(/Encargos especiais/g, "Sem área definida (emenda Pix)");
  if (h.replace(/<(script|style)\b[\s\S]*?<\/\1>/g, "").replace(/<[^>]+>/g, "").trim() === "") return { resposta: "", corpo: "", metodo: "", listas: [] };
  // O título do componente repete a pergunta.
  h = h.replace(/<h2\b[^>]*>[\s\S]*?<\/h2>/, "");
  // O método: as partes de lib/ficha-html.ts já vêm com ele recolhido.
  let metodo = "";
  h = trocar(h, "details", '<details class="metodo"', (el) => { metodo += el; return ""; });
  const sep = separarMetodo(h);
  h = sep.html; metodo += metodoHtml(sep.metodo);
  // As listas de nomes vão para o fim, cada uma com o título dela.
  const listas: Arrumado["listas"] = [];
  h = trocar(h, "div", '<div class="cc-lista"', (el) => { listas.push({ titulo: /data-titulo="([^"]*)"/.exec(el)?.[1] ?? "", html: el }); return ""; });
  // A resposta em texto (o primeiro parágrafo) vai para a esquerda.
  let resposta = "";
  h = trocar(h, "div", '<div class="cc-resp"', (el) => { resposta += el; return ""; });   // a resposta de mais de um parágrafo
  h = trocar(h, "p", '<p class="cc-resp"', (el) => { if (resposta) return el; resposta = el; return ""; });
  const temTabela = h.includes('class="cc-qd');
  // A barra em fatias com legenda vira uma barra por linha; a que só repete a lista de baixo sai.
  h = trocar(h, "div", '<div class="cc-seg', () => "<!--seg-->");
  h = trocar(h, "div", '<div class="cc-leg"', (el) => {
    const itens = [...el.matchAll(/<\/i>([\s\S]*?)<\/span>(?=<span><i|\s*<\/div>|\s*<span)/g)].map((m) => { const k = m[1].lastIndexOf(" · "); return k < 0 ? null : [m[1].slice(0, k), m[1].slice(k + 3)]; });
    return itens.length && itens.every((x) => x && valorDoTexto(x[1])) ? `<ul class="cc-ls">${itens.map((x) => `<li><span>${x![0]}</span><strong>${x![1]}</strong></li>`).join("")}</ul>` : el;
  });
  h = h.replace(/<!--seg-->/g, "");
  h = trocar(h, "div", '<div class="cc-big5"', (el) => {
    const itens = [...el.matchAll(/<div style="--c:[^"]*"><span>([\s\S]*?)<\/span>(<strong[^>]*>[\s\S]*?<\/strong>)(?:<small>([\s\S]*?)<\/small>)?<\/div>/g)];
    return itens.length ? `<ul class="cc-ls">${itens.map((m) => `<li><div><span>${m[1]}</span>${m[3] ? `<small>${m[3]}</small>` : ""}</div>${m[2]}</li>`).join("")}</ul>` : el;
  });
  // As barras pequenas "Aqui, Parecidas, Brasil" repetem a tabela, que já vira barras.
  if (temTabela) h = trocar(h, "div", '<div class="cc-dupla"', (el) => (el.includes("cc-hb") ? "" : el));
  h = trocar(h, "table", '<table class="cc-qd', (el) => tabela(el, nome));
  const comListas = (x: string) => trocar(trocar(x, "ul", '<ul class="cc-ls', lista), "ol", '<ol class="cc-ls', lista);
  return { resposta, corpo: comListas(h), metodo, listas: listas.map((l) => ({ ...l, html: comListas(l.html) })) };
}
