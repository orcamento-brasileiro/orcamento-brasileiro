// Cada pedaço de uma resposta (scripts/converter.mjs) desenhado para o celular: as barras, as colunas, as listas, as notas. Uma função para cada tipo.
import { colunas, FORA, milhar, SETA } from "./telas.js";
import { escapar as x, rico } from "./texto.js";

const VISTAS = 5, CABEM = 8;   // uma lista de até oito linhas aparece inteira; a maior mostra cinco e abre em outra tela, com busca
const barra = (largura, risco, classe = "") => `<span class="trilho"><i class="${classe}" style="width:${Math.max(largura > 0 ? 1.5 : 0, Math.min(100, largura))}%"></i>${risco == null ? "" : `<em style="left:clamp(1.5px, ${Math.min(100, risco)}%, 100% - 1.5px)"></em>`}</span>`;
/** "R$ 4,6 bi" → 4600000000, para a altura da coluna. */
export function numero(t) {
  const m = /(-?[\d.]+(?:,\d+)?)\s*(mil|mi|bi)?/.exec(String(t).replace(/\u00a0/g, " "));
  return m ? Number(m[1].replace(/\./g, "").replace(",", ".")) * ({ mil: 1e3, mi: 1e6, bi: 1e9 }[m[2]] ?? 1) : 0;
}
/** A barra tem contorno, e a cheia parece 100%: quando os valores são "%" ou as partes de R$ 100, ela vai até onde o número diz. Devolve por quanto
 *  multiplicar as larguras, que vêm do site em relação à maior linha. */
function escala(valores, larguras) {
  const n = valores.map((v) => (/^(<b>)?(menos de )?(R\$[\u00a0 ])?\d+(,\d+)?%?(<\/b>)?$/.test(v ?? "") ? numero(v) : NaN)), pct = valores.every((v) => /%/.test(v ?? "")), i = larguras.indexOf(Math.max(...larguras.map((l) => l ?? 0)));
  if (n.some(Number.isNaN) || !(larguras[i] > 0) || Math.max(...n) > 100) return 1;
  const deCem = !pct && valores.length > 1 && valores.every((v) => /R\$/.test(v)) && Math.abs(n.reduce((s, v) => s + v, 0) - 100) <= 2;
  return (pct && Math.max(...n) >= 5) || deCem ? n[i] / larguras[i] : 1;
}
const LADOS = { m: "Melhor", p: "Pior" };

/** As linhas com a largura certa da barra, e do risco. */
export function medidas(l) {
  const com = l.filter((i) => i.p != null), k = com.length ? escala(com.map((i) => i.v), com.map((i) => i.p)) : 1;
  return k === 1 ? l : l.map((i) => (i.p == null ? i : { ...i, p: k * i.p, ...(i.r == null ? {} : { r: k * i.r }) }));
}
export const linhaDaLista = (l, r) => `<li${l.o ? ' class="outros"' : ""}><p><span>${r(l.n)}</span>${l.v ? `<b>${r(l.v)}${l.vs ? `<small>${x(l.vs)}</small>` : ""}</b>` : ""}</p>${l.p == null ? "" : barra(l.p)}${l.s ? `<small>${r(l.s)}</small>` : ""}${(l.x ?? []).map((t) => `<small>${r(t)}</small>`).join("")}</li>`;
export const cartaoDoRepasse = (l) => `<li class="repasse"><p><span>${x(l.n)}</span><b>${x(l.v)}</b></p>${l.q ? `<small>${x(l.q)}</small>` : ""}${l.p == null ? "" : barra(l.p)}${l.s ? `<small class="situacao">${x(l.s)}</small>` : ""}
    ${l.l ? `<ul>${l.l.map(([n, v, s]) => `<li><span>${x(n)}${s ? `<small>${x(s)}</small>` : ""}</span><b>${x(v)}</b></li>`).join("")}${l.mais ? `<li><small>${x(l.mais)}</small></li>` : ""}</ul>` : ""}
    ${l.u ? `<a class="fora" href="${x(l.u)}">${x(l.ut)}${FORA}</a>` : ""}</li>`;

const PECAS = {
  p: (b, r) => `<p class="texto">${r(b.x)}</p>`,
  h: (b) => `<h2>${x(b.x)}</h2>`,
  rotulo: (b) => `<p class="rotulo">${x(b.x)}</p>`,
  aviso: (b, r) => `<p class="aviso">${r(b.x)}</p>`,
  medida(b, r) {
    const k = b.l ? escala(b.l.map((l) => l[1]), b.l.map((l) => l[2])) : 1;
    const nome = b.n && (b.ir ? `<a href="${b.ir}">${x(b.n)}</a>` : x(b.n));
    return `<section class="medida" data-lado="${LADOS[b.lado] ?? ""}">${nome || b.e || b.so ? `<div class="cab">${nome ? `<h2>${nome}</h2>` : ""}${b.so ? `<b class="so">${x(b.so)}</b>` : ""}${b.e ? `<span class="selo">${x(b.e)}</span>` : ""}</div>` : ""}
      ${b.s ? `<small>${r(b.s)}</small>` : ""}${b.fato ? `<p class="fato">${r(b.fato)}</p>` : ""}
      ${b.l ? `<div class="barras">${b.l.map(([nome, v, largura, aqui]) => `<div class="barra"><p>${x(nome)}<b>${x(v)}</b></p>${largura == null ? "" : barra(k * largura, null, aqui ? "cheia-barra" : "")}</div>`).join("")}</div>` : ""}
      ${b.nota ? `<p class="nota">${r(b.nota)}</p>` : ""}</section>`;
  },
  lista: (b, r, onde, k) => `<ul class="lista">${medidas(b.l).slice(0, b.l.length > CABEM ? VISTAS : CABEM).map((l) => linhaDaLista(l, r)).join("")}</ul>${b.l.length > CABEM && !b.resto ? `<a class="procurar" href="${onde}/lista/${k}">Ver tudo: ${milhar(b.l.length)}${SETA}</a>` : ""}`,
  resto: (b) => `<a class="procurar" href="#/emendas/empresas">Ver todas as empresas${SETA}</a>`,
  repasses: (b) => `<ul class="repasses">${b.l.slice(0, 3).map(cartaoDoRepasse).join("")}</ul>${b.l.length >= 3 ? `<a class="procurar" href="#/emendas/${b.quais}">${b.quais === "com" ? "Ver todos com nota ou contrato" : "Ver todos sem nota"}${SETA}</a>` : ""}`,
  pontos: (b, r) => `<ul class="pontos">${b.l.map((t) => `<li>${r(t)}</li>`).join("")}</ul>`,
  numeros: (b, r) => `<dl class="numeros">${b.l.map((l) => `<div><dt>${r(l.n)}</dt><dd><b>${x(l.v)}</b>${l.s ? `<small>${r(l.s)}</small>` : ""}</dd></div>`).join("")}</dl>`,
  riscos: (b, r) => `${b.s ? `<p class="rotulo">${x(b.s)}</p>` : ""}<ul class="lista riscos">${medidas(b.l).map((l) => `<li><p><span>${r(l.n)}</span><b>${x(l.v)}</b></p>${barra(l.p, l.r, "cheia-barra")}<small>${[l.s && x(l.s), l.par && `<span class="par">${x(l.par.replace(/^parecidas/, "Parecidas:"))}</span>`].filter(Boolean).join(" · ")}</small></li>`).join("")}</ul>${b.l.some((l) => l.r != null) ? `<p class="nota">O risco preto é a cidade do meio entre as parecidas.</p>` : ""}`,
  anos: (b, r) => `${b.n ? `<h2>${x(b.n)}</h2>` : ""}${b.s ? `<small>${r(b.s)}</small>` : ""}${colunas(b.l.map(([ano, v, marca]) => [marca ? `${ano} ${marca}` : ano, v, Math.max(0, numero(v)), marca ? 1 : 0]), b.n ?? "Ano a ano")}`,
  meses: (b, r, onde, k, antes) => `${antes?.t === "h" ? "" : `<h2>${x(b.n)}</h2>`}${colunas(b.l.map(([mes, ano, v, a]) => [`${mes} de ${ano}`, v, a]), b.n)}`,
  janelas: (b) => `<h2>${x(b.n)}</h2>${colunas(b.l.map(([quando, v, par, br]) => [quando, [v, par && `parecidas ${par}`, br && `Brasil ${br}`].filter(Boolean).join(" · "), numero(v)]), b.n)}${b.nota ? `<p class="nota">${x(b.nota)}</p>` : ""}`,
  rank: (b) => `<div class="rank" role="img" aria-label="${x(b.r[1] ?? "")}"><span class="trilho"><em style="left:clamp(1.5px, ${b.n > 1 ? (100 * b.i) / (b.n - 1) : 50}%, 100% - 1.5px)"></em></span><p><span>${x(b.r[0] ?? "")}</span><span>${x(b.r[2] ?? "")}</span></p><b>${x(b.r[1] ?? "")}</b></div>`,
  letra: (b) => `<p class="letra ${b.lado ?? ""}">${x(b.l)}</p>`,
  portal(b, r) {
    const cel = (c, k) => { const quem = b.quem.length > 1 ? `<small>${x(b.quem[k].n)}</small>` : ""; return `<div class="${c.t ?? ""}">${quem}${c.u ? `<a class="fora" href="${x(c.u)}">Abrir${FORA}</a>` : `<b>${x(c.v)}</b>${c.f ? `<small>${x(c.f)}</small>` : ""}`}</div>`; };
    return `<ul class="notas">${b.letra && b.quem.length > 1 ? `<li><b class="letra">${x(b.letra)}</b><span>A cidade<small>as duas juntas</small></span></li>` : ""}${b.quem.map((q) => `<li><b class="letra">${x(q.l || "–")}</b><span>${x(q.n)}${q.s ? `<small>${x(q.s)}</small>` : ""}</span></li>`).join("")}</ul>
      <dl class="portal">${b.l.map((l) => `<dt>${x(l.n)}</dt><dd>${l.c.map(cel).join("")}</dd>`).join("")}</dl>${b.nota ? `<p class="nota">${r(b.nota)}</p>` : ""}`;
  },
  passos: (b, r) => `<ol class="etapas">${b.l.map(([t, s]) => `<li><b>${x(t)}</b><p>${r(s)}</p></li>`).join("")}</ol>`,
  destaques: (b, r) => `<ul class="destaques">${b.l.map(([t, s]) => `<li><b>${x(t)}</b><p>${r(s)}</p></li>`).join("")}</ul>`,
  vozes: (b, r) => `<dl class="vozes">${b.l.map(([q, s]) => `<div><dt>${x(q)}</dt><dd>${r(s)}</dd></div>`).join("")}</dl>`,
  conta: (b, r) => `<ul class="lista conta">${medidas(b.l).map((l) => `<li><p><span>${x(l.n)}</span><b>${x(l.v)}</b></p>${l.p == null ? "" : barra(l.p, null, l.cor ?? "")}<small>${r(l.s)}</small></li>`).join("")}</ul>`,
  /** Um aviso sobre as contas da cidade: a regra, o que ela fez e a fonte. */
  alerta: (b, r) => `<section class="medida alerta"><p class="rotulo">${x(b.tipo)}</p><h2>${x(b.n)}</h2>${b.x.map((t) => `<p class="texto">${r(t)}</p>`).join("")}${b.barra ? `<div class="barra">${barra(b.barra.v, b.barra.limite, "cheia-barra")}</div><small>${x(b.barra.s)}</small>` : ""}${b.d.length ? `<details class="metodo"><summary>A regra e a fonte</summary>${b.d.map(([t, s]) => `<p><b>${x(t)}:</b> ${r(s)}</p>`).join("")}</details>` : ""}</section>`,
  indicadores: (b, r) => `<h2>${x(b.n)}</h2><p class="nota">O risco é a cidade do meio do Brasil. Toque numa nota para ver os indicadores dela.</p>${b.l.map((g) => `<details class="grupo"><summary><p><span>${x(g.n)}</span><b>${x(g.v)}</b></p>${barra(g.p, g.r, "cheia-barra")}</summary><ul class="lista">${g.l.map((i) => `<li><p><span>${x(i.n)}</span><b>${x(i.v)}</b></p>${i.p == null ? "" : barra(i.p)}<small>${x(i.s)}</small></li>`).join("")}</ul>${g.nota ? `<p class="nota">${r(g.nota)}</p>` : ""}</details>`).join("")}`,
};
/** Os pedaços de uma resposta, do pedaço `de` em diante. `tem` diz que outras telas existem nesta cidade; `onde` é o endereço da pergunta, para as listas inteiras. */
export function desenhar(blocos, tem, onde, de = 0) {
  const r = (t) => rico(t, tem);
  return blocos.map((b, k) => {
    if (k < de) return "";
    // A lista que o site corta abre inteira por outro caminho (o "resto", logo depois dela).
    const cortada = b.t === "lista" && blocos[k + 1]?.t === "resto";
    return PECAS[b.t](cortada ? { ...b, resto: 1 } : b, r, onde, k, blocos[k - 1]);
  }).join("");
}
export const TIPOS = Object.keys(PECAS);
