// Cada pedaço de uma resposta (scripts/converter.mjs) desenhado para o celular: as barras, as colunas, as listas, as notas. Uma função para cada tipo.
import { blocos, cemMoedas, lapis, numeroGrande, pedaco, pilhas, tanque } from "./figuras.js";
import { colunas, FORA, milhar, reais } from "./telas.js";
import { escapar as x, numeroEFrase, primeiraFrase, rico, semMarcas } from "./texto.js";

const VISTAS = 5, CABEM = 8;   // uma lista de até oito linhas aparece inteira; a maior mostra cinco e abre em outra tela, com busca
/** A barra com fundo é uma régua de 0 a 100, e a cheia vale 100. A `solta` só se compara com as outras do mesmo grupo: não tem fundo. */
export const barra = (largura, risco, classe = "", solta = false) => `<span class="trilho${solta ? " solta" : ""}">${largura > 0 ? `<i class="${classe}" style="width:${Math.max(0.6, Math.min(100, largura))}%"></i>` : ""}${risco == null ? "" : `<em style="left:clamp(1.5px, ${Math.min(100, risco)}%, 100% - 1.5px)"></em>`}</span>`;
/** "R$ 4,6 bi", "3,7 milhões", "R$ 1,2 tri" → o número inteiro, para a altura da coluna. */
export function numero(t) {
  const m = /(-?[\d.]+(?:,\d+)?)\s*(mil(?!h)|mi|bi|tri)?/.exec(String(t).replace(/\u00a0/g, " "));
  return m ? Number(m[1].replace(/\./g, "").replace(",", ".")) * ({ mil: 1e3, mi: 1e6, bi: 1e9, tri: 1e12 }[m[2]] ?? 1) : 0;
}
const CEM = /\bcada (R\$\s)?100\b(?!\smil)/i;   // "de cada R$ 100", "de cada 100 moradores", mas não "a cada 100 mil"
/** "37%", "R$ 37", "menos de R$ 1" → a parte de cem que o número diz; NaN se não for uma. */
function parteDeCem(v) {
  const m = /^(−\s?)?(menos de |<)?(?:R\$\s)?(-?\d+(?:,\d+)?)\s?%?$/.exec(semMarcas(v ?? ""));
  return m ? (m[1] ? 0 : (m[2] ? 0.5 : 1) * Math.max(0, numero(m[3]))) : NaN;
}
/** As larguras das barras de um grupo, todas na mesma escala, e se ela é a régua de 0 a 100 (`tr`). Quando os valores são partes de cem, cada barra vai até
 *  onde o número diz; senão, valem as larguras do site, em relação à maior. `grupo`: [valor escrito, largura do site]; `lista`: as linhas são partes de um todo. */
function escala(grupo, unidade, { tr, lista, cem }) {
  const todas = (re) => grupo.every(([v]) => re.test(v ?? "")), n = grupo.map(([v]) => parteDeCem(v)), maior = Math.max(...n), larguras = grupo.map(([, l]) => l);
  if (tr && !todas(/R\$/)) return { tr: 1, larguras };
  const inteiro = () => Math.abs(n.reduce((s, v) => s + v, 0) - 100) <= 3 && (todas(/R\$/) || n.every((v, i) => Math.abs(v - larguras[i]) <= 1));
  return maior <= 100 && (CEM.test(semMarcas(unidade)) || (todas(/%/) && (maior >= 5 || cem)) || (lista && inteiro())) ? { tr: 1, larguras: n } : { larguras };
}
const LADOS = { m: "Melhor", p: "Pior" };

/** As linhas de uma lista com a largura certa da barra, e do risco. Na `solta`, as porcentagens não são partes de cem: as barras só se comparam entre si. */
export function medidas({ l, solta }) {
  if (solta) return l;
  const com = l.filter((i) => i.p != null), e = escala(com.map((i) => [i.v, i.p]), "", { lista: true }), k = com.findIndex((i) => i.p === Math.max(...com.map((o) => o.p)));
  return e.tr ? l.map((i) => { const c = com.indexOf(i); return c < 0 ? i : { ...i, tr: 1, p: e.larguras[c], ...(i.r == null ? {} : { r: (i.r * e.larguras[k]) / (com[k].p || 1) }) }; }) : l;
}
/** A lista comprida mostra as primeiras linhas. A destacada (o Brasil entre os países) aparece sempre, com a posição dela. */
function vistas(b) {
  const l = medidas(b), k = l.findIndex((i) => i.aqui);
  return l.length <= CABEM || b.todas ? l : k < VISTAS ? l.slice(0, VISTAS) : [...l.slice(0, VISTAS - 1), { ...l[k], s: [`${k + 1}º de ${l.length}`, l[k].s].filter(Boolean).join(" · ") }];
}
const COMPRIDO = 45;   // letras: daí em diante o valor vai para baixo do nome, para o nome usar a linha toda
/** "Conservação/Recuperação" pode mudar de linha depois da barra. */
const comFolga = (n) => (/</.test(n ?? "") ? n : n?.replace(/(\p{L}{5})\/(?=\p{L}{5})/gu, "$1/\u200b"));
export const linhaDaLista = (l, r) => `<li${l.o || l.aqui || l.n?.length > COMPRIDO ? ` class="${[l.o ? "outros" : l.n?.length > COMPRIDO ? "comprida" : "", l.aqui ? "aqui" : ""].filter(Boolean).join(" ")}"` : ""}><p><span>${r(comFolga(l.n))}</span>${l.v ? `<b>${r(l.v)}${l.vs ? `<small>${x(l.vs)}</small>` : ""}</b>` : ""}</p>${l.p == null ? "" : barra(l.p, null, l.aqui ? "cheia-barra" : "", !l.tr)}${l.s ? `<small>${r(l.s)}</small>` : ""}${(l.x ?? []).map((t) => `<small>${r(t)}</small>`).join("")}${l.g ? `<details><summary>${x(l.g[0])}</summary><p>${r(l.g[1])}</p></details>` : ""}</li>`;
export const cartaoDoRepasse = (l) => `<li class="repasse"><p><span>${x(l.n)}</span><b>${x(l.v)}</b></p>${l.q ? `<small>${x(l.q)}</small>` : ""}${l.p == null ? "" : barra(l.p)}${l.s ? `<small class="situacao">${x(l.s)}</small>` : ""}
    ${l.l ? `<ul>${l.l.map(([n, v, s]) => `<li><span>${x(n)}${s ? `<small>${x(s)}</small>` : ""}</span><b>${x(v)}</b></li>`).join("")}${l.mais ? `<li><small>${x(l.mais)}</small></li>` : ""}</ul>` : ""}
    ${l.u ? `<a class="fora" href="${x(l.u)}">${x(l.ut)}${FORA}</a>` : ""}</li>`;

/** O começo dos endereços do lugar da pergunta: "#/de/4106902/p/emendas-pagou" → "#/de/4106902/". As listas são as dele, e não as da cidade de quem lê. */
const raizDe = (onde) => onde.replace(/p\/[^/]*$/, "");
const PECAS = {
  p: (b, r) => `<p class="texto">${r(b.x)}</p>`,
  h: (b) => `<h3>${x(b.x)}</h3>`,
  rotulo: (b) => `<p class="rotulo">${x(b.x)}</p>`,
  nota: (b, r) => `<p class="nota">${r(b.x)}</p>`,
  aviso: (b, r) => `<p class="aviso">${r(b.x)}</p>`,
  medida(b, r, onde) {
    const e = b.l && escala(b.l.map((l) => l.slice(1, 3)), `${b.n ?? ""} ${b.s ?? ""}${b.deCem ? " de cada R$ 100" : ""}`, b);
    const nome = b.n && (b.ir ? `<a href="${b.ir.replace("#/", raizDe(onde))}">${x(b.n)}</a>` : x(b.n));
    return `<section class="medida" data-lado="${LADOS[b.lado] ?? ""}">${nome || b.e || b.so ? `<div class="cab-da-medida">${nome ? `<h3>${nome}</h3>` : ""}${b.so ? `<b class="so">${x(b.so)}</b>` : ""}${b.e ? `<span class="selo">${x(b.e)}</span>` : ""}</div>` : ""}
      ${b.s ? `<small>${r(b.s)}</small>` : ""}${b.fato ? `<p class="fato">${r(b.fato)}</p>` : ""}
      ${b.l ? `<div class="barras">${b.l.map(([nome, v, largura, aqui], i) => `<div class="barra"><p>${x(NOME[nome] ?? nome)}<b>${x(v)}</b></p>${largura == null ? "" : barra(e.larguras[i], null, aqui ? "cheia-barra" : "", !e.tr)}</div>`).join("")}</div>` : ""}
      ${b.nota ? `<p class="nota">${r(b.nota)}</p>` : ""}</section>`;
  },
  lista: (b, r, onde, k) => `<ul class="lista">${vistas(b).map((l) => linhaDaLista(l, r)).join("")}</ul>${b.l.length > CABEM && !b.resto && !b.todas ? `<a class="contorno" href="${onde}/lista/${k}">Ver tudo: ${milhar(b.l.length)}</a>` : ""}`,
  resto: (b, r, onde) => `<a class="contorno" href="${raizDe(onde)}emendas/empresas">${/^E mais \S+ empresas?\.$/.test(b.x) ? x(b.x.replace(/^E mais (.*)\.$/, "Ver mais $1")) : "Ver todas as empresas"}</a>`,
  repasses: (b, r, onde) => `<ul class="repasses">${b.l.slice(0, 3).map(cartaoDoRepasse).join("")}</ul>${b.l.length >= 3 ? `<a class="contorno" href="${raizDe(onde)}emendas/${b.quais}">${b.quais === "com" ? "Ver todos com nota ou contrato" : "Ver todos sem nota"}</a>` : ""}`,
  pontos: (b, r) => `<ul class="pontos">${b.l.map((t) => `<li>${r(t)}</li>`).join("")}</ul>`,
  numeros: (b, r) => `<dl class="numeros">${b.l.map((l) => `<div><dt>${r(l.n)}</dt><dd><b>${x(l.v)}</b>${l.s ? `<small>${r(l.s)}</small>` : ""}</dd></div>`).join("")}</dl>`,
  riscos: (b, r) => `${b.s ? `<p class="rotulo">${x(b.s)}</p>` : ""}<ul class="lista riscos">${medidas(b).map((l) => `<li><p><span>${r(l.n)}</span><b>${x(l.v)}</b></p>${barra(l.p, l.r, "cheia-barra", !l.tr)}<small>${[l.s && x(l.s), l.par && `<span class="par">${x(l.par.replace(/^parecidas/, "Parecidas:"))}</span>`].filter(Boolean).join(" · ")}</small></li>`).join("")}</ul>${b.l.some((l) => l.r != null) ? `<p class="nota">${x(b.risco ?? "O risco preto é a cidade do meio entre as parecidas.")}</p>` : ""}`,
  anos: (b, r) => `${b.n ? `<h3>${x(b.n.replace(/^Anos (iniciais|finais), edição a edição/, (_, q) => `A nota ${q === "iniciais" ? "do 1º ao 5º" : "do 6º ao 9º"} ano, de ${b.l[0][0]} a ${b.l.at(-1)[0]}`))}</h3>` : ""}${b.s ? `<small>${r(b.s)}</small>` : ""}${colunas(b.l.map(([ano, v, marca, alto]) => [marca ? `${ano} ${marca}` : ano, v, alto ?? Math.max(0, numero(v)), marca ? 1 : 0]), b.n ?? "Ano a ano", "", b.abre ? b.l.filter(([ano]) => ano === b.abre).map(([ano, , marca]) => (marca ? `${ano} ${marca}` : `${ano}`))[0] : "")}`,
  /** O mês sem dado deixa só o lugar dele. */
  meses: (b, r, onde, k, antes) => `${antes?.t === "h" ? "" : `<h3>${x(b.n)}</h3>`}${colunas(b.l.map(([mes, ano, v, a]) => [`${mes} de ${ano}`, v, a, /\d/.test(v) ? 0 : 2]), b.n)}`,
  janelas: (b) => `<h3>${x(b.n)}</h3>${colunas(b.l.map(([quando, v, par, br]) => [quando, [v, par && `parecidas ${par}`, br && `Brasil ${br}`].filter(Boolean).join(" · "), numero(v)]), b.n)}${b.nota ? `<p class="nota">${x(b.nota)}</p>` : ""}`,
  rank: (b) => `<div class="rank" role="img" aria-label="${x(b.r[1] ?? "")}"><span class="trilho"><em class="ponto" style="left:clamp(1.5px, ${b.n > 1 ? (100 * b.i) / (b.n - 1) : 50}%, 100% - 1.5px)"></em></span><p><span>${x(b.r[0] ?? "")}</span><span>${x(b.r[2] ?? "")}</span></p><b>${x(b.r[1] ?? "")}</b></div>`,
  letra: (b) => `<p class="letra ${b.lado ?? ""}">${x(b.l)}</p>`,
  portal(b, r) {
    const cel = (c, k) => { const quem = b.quem.length > 1 ? `<small>${x(b.quem[k].n)}</small>` : ""; return `<div class="${c.t ?? ""}">${quem}${c.u ? `<a class="fora" href="${x(c.u)}">Abrir${FORA}</a>` : `<b>${x(c.v)}</b>${c.f ? `<small>${x(c.f)}</small>` : ""}`}</div>`; };
    const letra = (l) => (!l || l === "—" ? `<b class="letra sem">sem letra</b>` : `<b class="letra">${x(l)}</b>`), linhas = b.l.filter((l) => l.c.some((c) => c.u || c.f || c.v !== "—"));
    return `<ul class="notas-do-portal">${b.letra && b.quem.length > 1 ? `<li>${letra(b.letra)}<span>${x(b.juntos?.[0] ?? "A cidade")}<small>${x(b.juntos?.[1] ?? "as duas juntas")}</small></span></li>` : ""}${b.quem.map((q) => `<li>${letra(q.l)}<span>${x(q.n)}${q.s ? `<small>${x(q.s)}</small>` : ""}</span></li>`).join("")}</ul>
      <dl class="portal">${linhas.map((l) => `<dt>${x(l.n)}</dt><dd>${l.c.map(cel).join("")}</dd>`).join("")}</dl>${b.nota ? `<p class="nota">${r(b.nota)}</p>` : ""}${b.mais ? `<h3>${x(b.mais.n)}</h3><ul class="lista">${b.mais.l.map((m) => `<li><p><span>${x(m.p)}</span><b>${/^[A-D][+−-]?$/.test(m.v) ? `Nota ${x(m.v)}` : x(m.v)}${m.l ? ` · nota ${x(m.l)}` : ""}</b></p><small>${[m.q && x(m.q), m.x && r(m.x)].filter(Boolean).join(": ")}</small>${m.u ? `<a class="fora" href="${x(m.u)}">Abrir${FORA}</a>` : ""}</li>`).join("")}</ul>` : ""}`;
  },
  passos: (b, r) => `<ol class="etapas">${b.l.map(([t, s]) => `<li><b>${x(t)}</b><p>${r(s)}</p></li>`).join("")}</ol>`,
  /** As partes de um todo, uma em cima da outra: a altura é o que cada uma vale. Muitas, ou com nome comprido, viram linhas com barra. */
  partes: (b, r) => (b.l.length > 8 || b.l.some((l) => l.s?.length > 60) ? `<ul class="lista">${b.l.map((l) => linhaDaLista({ ...l, tr: 1 }, r)).join("")}</ul>`
    : `<ul class="coluna">${b.l.map((l, i) => { const [, n, unidade = ""] = /^(R\$\s[\d.,]+)\s?(.*)$/.exec(l.v) ?? [0, l.v]; return pedaco({ n: Math.max(1, l.p), vale: l.p, tom: i, nome: l.n, dita: r(l.s), valor: x(n), junto: { tri: "trilhões", bi: "bilhões", mi: "milhões" }[unidade] ?? unidade, classe: l.p >= 24 ? "g" : l.p >= 14 ? "m" : "" }); }).join("")}</ul>`),
  /** Poucas colunas de números curtos ficam em tabela; as outras, um cartão por linha, com o nome de cada coluna. */
  tabela(b, r) {
    const curta = b.c.length <= 4 && b.l.every((l) => l.every((v, i) => semMarcas(v).length <= (i ? 13 : 16)) && l.reduce((s, v) => s + semMarcas(v).length, 0) <= 32);
    if (curta) return `<table class="tabela${b.c.length > 3 ? " larga" : ""}"><thead><tr>${b.c.map((c) => `<th scope="col">${x(c)}</th>`).join("")}</tr></thead><tbody>${b.l.map(([n, ...v]) => `<tr><th scope="row">${r(n)}</th>${v.map((t, i) => `<td data-c="${x(b.c[i + 1])}">${r(t)}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
    // O nome da primeira coluna às vezes é a medida de todas ("Em 2025, R$ bilhões"): nos cartões ele vai em cima. "Ano" e "Governo" não fazem falta.
    return `${/\d/.test(b.c[0]) || b.c[0].split(" ").length > 3 ? `<p class="rotulo">${x(b.c[0])}</p>` : ""}<ul class="fichas">${b.l.map(([n, ...v]) => `<li><b>${r(n)}</b><dl>${v.map((t, i) => (semMarcas(t) ? `<div><dt>${x(b.c[i + 1])}</dt><dd>${r(t)}</dd></div>` : "")).join("")}</dl></li>`).join("")}</ul>`;
  },
  /** Uma conta passo a passo, com quadrados que valem R$ 10 cada um. `leg` diz o que é cada cor. */
  etapas(b, r) {
    const cores = b.leg.length ? b.leg.map(([c]) => c) : [...new Set(b.l.flatMap((l) => (l.q ?? []).map(([c]) => c)))], tom = (c) => `q${Math.max(0, cores.indexOf(c)) + 1}`;   // sem legenda, a ordem em que aparecem
    return `<ol class="conta-em-quadrados">${b.l.map((l) => `<li><b>${x(l.n)}</b>${l.q ? `<span class="quadrados" aria-hidden="true">${l.q.map(([c, n]) => `<i class="${tom(c)}"></i>`.repeat(n)).join("")}</span>` : ""}${l.x ? `<p>${r(l.x)}</p>` : ""}</li>`).join("")}</ol>${b.leg.length > 1 ? `<ul class="legenda-dos-quadrados">${b.leg.map(([c, t]) => `<li><i class="${tom(c)}"></i>${x(t)}</li>`).join("")}</ul>` : ""}`;
  },
  destaques: (b, r) => `<ul class="destaques">${b.l.map(([t, s]) => `<li><b>${x(t)}</b><p>${r(s)}</p></li>`).join("")}</ul>`,
  vozes: (b, r) => `<dl class="vozes">${b.l.map(([q, s]) => `<div><dt>${x(q)}</dt><dd>${r(s)}</dd></div>`).join("")}</dl>`,
  conta: (b, r) => `<ul class="lista conta">${medidas(b).map((l) => `<li><p><span>${x(l.n)}</span><b>${x(l.v)}</b></p>${l.p == null ? "" : barra(l.p, null, l.cor ?? "", !l.tr)}<small>${r(l.s)}</small></li>`).join("")}</ul>`,
  /** Um aviso sobre as contas da cidade: a regra, o que ela fez e a fonte. */
  alerta: (b, r) => `<section class="medida alerta"><p class="rotulo">${x(b.tipo)}</p><h3>${x(b.n)}</h3>${b.x.map((t) => `<p class="texto">${r(t)}</p>`).join("")}${b.barra ? `<div class="barra">${barra(b.barra.v, b.barra.limite, "cheia-barra", true)}</div><small>${x(b.barra.s)}</small>` : ""}${b.d.length ? `<details class="metodo"><summary>A regra e a fonte</summary>${b.d.map(([t, s]) => `<p><b>${x(t)}:</b> ${r(s)}</p>`).join("")}</details>` : ""}</section>`,
  indicadores: (b, r) => `<h3>${x(b.n)}</h3><p class="nota">O risco é a cidade do meio do Brasil. Toque numa nota para ver os indicadores dela.</p>${b.l.map((g) => `<details class="grupo"><summary><p><span>${x(g.n)}</span><b>${x(g.v)}</b></p>${barra(g.p, g.r, "cheia-barra")}</summary><ul class="lista">${g.l.map((i) => `<li><p><span>${x(i.n)}</span><b>${x(i.v)}</b></p>${i.p == null ? "" : barra(i.p)}<small>${x(i.s)}</small></li>`).join("")}</ul>${g.nota ? `<p class="nota">${r(g.nota)}</p>` : ""}</details>`).join("")}`,
  // ---- as figuras que só uma pergunta tem (comFigura) ----
  figura: (b) => b.html,
};

// ---- As respostas que têm uma figura própria ----
const JUNTO = { Parecidas: "Nas cidades parecidas", Estados: "Nos outros estados", "Estado, aqui": "Nas escolas do estado aqui", Brasil: "No Brasil" };
/** "Nas cidades parecidas, 5,9. No Brasil, 6,0." */
const aoLado = (l) => l.map(([nome, v]) => `${JUNTO[nome] ?? nome}, ${v}.`).join(" ");
/** Seis décimos de diferença na nota ainda são "Parecido" na regra dos 10%, mas a frase da página já diz "acima": a etiqueta diz também. */
export const seloDaNota = (selo, aqui, par) => (selo !== "Parecido" || !(par > 0) || Math.abs(aqui - par) < 0.15 ? selo : aqui > par ? "Um pouco acima" : "Um pouco abaixo");
const NOME = { Parecidas: "Cidades parecidas", Estados: "Outros estados", "Estado, aqui": "Escolas do estado aqui" }, ESCOLA = { "Anos iniciais (1º ao 5º)": "Do 1º ao 5º ano", "Anos finais (6º ao 9º)": "Do 6º ao 9º ano" };
const FIGURAS = {
  /** A letra já está na frase que abre a resposta ("Nota C nas contas de 2025"). */
  letra: (b, q) => (q.r[0] && numeroEFrase(primeiraFrase(q.r[0]))?.[0] === `Nota ${b.l}` ? " " : null),
  medida(b, q) {
    if (!b.l?.[0]?.[3]) return null;
    const nota = /\bIdeb\b/.test(b.s ?? "") || /^Nota da escola/.test(b.n ?? ""), selo = b.e && nota ? seloDaNota(b.e, numero(b.l[0][1]), numero(b.l[1]?.[1])) : b.e;
    const cab = (extra = "") => `<div class="cab-da-medida"><h3>${x(ESCOLA[b.n] ?? b.n)}</h3>${selo ? `<span class="selo">${x(selo)}</span>` : ""}</div>${b.s ? `<small>${extra}</small>` : ""}`, [aqui, ...resto] = b.l;
    if (q.id === "pessoal" && resto.some(([n]) => n === "Limite")) return `<section class="medida">${tanque(Math.min(100, numero(aqui[1])), aqui[1], resto.map(([nome, t]) => ({ v: numero(t), t, nome: nome === "Limite" ? "é o máximo da lei" : JUNTO[nome].replace(/^N/, "n"), classe: nome === "Limite" ? "limite" : "" })))}<small>${rico(b.s)}</small></section>`;
    if (nota && !/\d/.test(aqui[1])) return `<section class="medida nota-da-escola">${cab(rico(b.s))}<p class="texto">As escolas da prefeitura não têm nota nesta etapa. ${x(aoLado(resto))}</p>${b.nota ? `<p class="nota">${rico(b.nota)}</p>` : ""}</section>`;
    if (nota) return `<section class="medida nota-da-escola">${cab(rico(b.s))}<div class="com-lapis"><b class="num">${x(aqui[1])}</b>${lapis(numero(aqui[1]), `${b.n}: nota ${aqui[1]} de 10`)}</div><p class="texto">${x(aoLado(resto))}</p>${b.nota ? `<p class="nota">${rico(b.nota)}</p>` : ""}</section>`;
    if (q.id === "salarios" && resto.length && b.l.every(([, v]) => /R\$/.test(v))) return `<section class="medida">${cab(rico(b.s))}${pilhas(b.l.map(([nome, v, , daqui]) => [NOME[nome] ? NOME[nome] : /\S{12}/.test(nome) ? "Aqui" : nome, numero(v), x(v), daqui]), "nota")}</section>`;
    return null;
  },
  conta(b, q) {
    if (q.id === "imposto" && b.l.length > 1) { const [pagou, voltou, resto] = b.l.map((l) => ({ ...l, s: rico(l.s) })); return blocos([pagou, voltou, resto]); }
    const [entrou, saiu, dif] = b.l, reaisDaDif = /^(?:menos de )?R\$\s(\d+)/.exec(dif?.s ?? "")?.[1];
    if (!["prefeitura", "receitas"].includes(q.id) || !reaisDaDif || Number(reaisDaDif) > 60) return null;
    const lado = (l) => `<li><span>${x(l.n)}</span><b>${x(l.v)}</b><small>${rico(l.s)}</small></li>`, sobrou = dif.n === "Sobrou";
    return `${cemMoedas(Number(reaisDaDif), `${dif.n} ${semMarcas(primeiraFrase(dif.s))}`, sobrou, `<b>${x(dif.n)} ${x(dif.v)}</b>: ${rico(dif.s)}${/[.]$/.test(dif.s) ? "" : "."}`)}<ul class="entrou-e-saiu">${lado(entrou)}${lado(saiu)}</ul>`;
  },
  lista(b, q, k, r) {
    const titulo = q.b[k - 1]?.t === "nota" ? q.b[k - 2] : q.b[k - 1];
    if (q.id !== "emendas" || !/^Quem mais mandou/.test(titulo?.x ?? "") || b.l.length > CABEM || !b.l.every((l) => l.p != null)) return null;
    return `<ul class="coluna">${b.l.map((l, i) => { const [, n, unidade = ""] = /^(R\$\s[\d.,]+)\s?(.*)$/.exec(l.v) ?? [0, l.v]; return pedaco({ n: Math.max(1, l.p), tom: i, nome: l.n, dita: r(l.s), valor: x(n), junto: { mi: "milhões", mil: "mil", bi: "bilhões" }[unidade] ?? unidade, classe: l.p > 60 ? "g" : "" }); }).join("")}</ul>`;
  },
};
/** O número que abre a resposta, quando ele não está na frase escrita, mas na conta. */
const ABRE = {
  pessoal: (q) => { const r = q.c && numeroEFrase(primeiraFrase(`${q.c}.`)); return r ? numeroGrande(r[0], x(r[1])) : ""; },
  imposto(q) {
    const l = q.b.find((b) => b.t === "conta")?.l ?? [], [pagou, voltou] = l.map((o) => numero(o.v));
    return l.length > 1 && pagou > 0 && voltou > 0 ? numeroGrande(reais(milhar(Math.round((100 * voltou) / pagou))), `voltaram, pelo menos, ${voltou > pagou ? "para" : "de"} cada ${reais(100)} de imposto`) : "";
  },
  prefeitura: sobrouOuFaltou, receitas: sobrouOuFaltou,
};
/** Na cidade, a pergunta é "prefeitura"; no estado e em Brasília, "receitas". */
function sobrouOuFaltou(q) {
  const dif = q.b.find((b) => b.t === "conta")?.l[2], m = /^((?:menos de )?R\$\s\d+) ((?:para|de) cada R\$\s100 que entraram)/.exec(dif?.s ?? "");
  return m ? numeroGrande(m[1], `${{ Sobrou: ["sobrou", "sobraram"], Faltou: ["faltou", "faltaram"] }[dif.n]?.[/\s1$/.test(m[1]) ? 0 : 1] ?? ""} ${m[2]}`) : "";
}
export const abreCom = (q) => ABRE[q.id]?.(q) ?? "";
/** Os pedaços da pergunta, com as figuras próprias no lugar das comuns. Cada um continua na posição dele: o endereço das listas conta com isso. */
export function comFigura(q, tem) {
  // A régua é uma só na pergunta inteira: se um grupo vai de 0 a 100, 0,7% no grupo ao lado é uma barra curta, e não uma cheia.
  const medidas = q.b.filter((b) => b.t === "medida" && b.l), un = (b) => semMarcas(`${b.n ?? ""} ${b.s ?? ""}`), partes = medidas.map((b) => b.l.map(([, v]) => parteDeCem(v)));
  const cem = medidas.some((b, i) => b.tr || CEM.test(un(b)) || (b.l.every(([, v]) => /%/.test(v)) && Math.max(...partes[i]) >= 5)), reaisDeCem = medidas.length > 1 && partes.flat().every((v) => v <= 100) && medidas.filter((b) => /R\$\s100\b(?!\smil)/.test(un(b)) && CEM.test(un(b))).length > medidas.length / 2;
  // "Ano a ano" abre no ano que a página marca ou no da resposta, mesmo que ele tenha uma ressalva. Só o valor da coluna aberta está escrito na tela.
  const abre = (b) => b.at ?? b.l.findLast(([ano]) => new RegExp(`\\b${String(ano).replace(/\W/g, "\\$&")}\\b`).test(primeiraFrase(q.r[0] ?? "")))?.[0], aberta = (b) => b.l.find(([ano]) => ano === abre(b)) ?? b.l.at(-1);
  const texto = semMarcas([...q.r, ...q.b.filter((b) => b.t !== "numeros").map((b) => JSON.stringify(b.t === "anos" ? { ...b, l: [aberta(b)] } : b))].join(" "));
  return q.b.map((b, k) => {
    // As contas do ano que ainda corre: quanto do ano já passou é a régua das outras duas barras.
    const passou = q.id === "ano-atual" && b.t === "numeros" && /(\d+)% do ano\b/.exec(texto)?.[1];
    if (passou && b.l.every((l) => /^[\d.,]+%$/.test(l.v))) return { t: "medida", cem: true, l: [["Do ano, já passou", `${passou}%`, Number(passou)], ...b.l.map((l) => [`${l.n} ${l.s.replace(/ (?:para|de) \d{4}$/, "")}`, l.v, Math.min(100, numero(l.v)), true])] };
    const html = b.t === "numeros" && q.b[k - 1]?.t !== "h" && b.l.every((l) => [l.v, l.s ?? ""].every((v) => (semMarcas(v).match(/\d[\d.,]*/g) ?? []).every((n) => jaDito(texto, n)))) ? " " : FIGURAS[b.t]?.(b, q, k, (t) => rico(t, tem));
    if (html) return { t: "figura", html };
    if (b.t === "medida") return { ...b, cem, deCem: reaisDeCem };
    if (b.t === "anos") return { ...b, abre: abre(b) };
    if (b.t === "p" && /^"Estado, aqui" são as escolas do governo do estado na mesma cidade\. /.test(b.x)) return { ...b, x: b.x.replace(/^"Estado, aqui" são as escolas do governo do estado na mesma cidade\. /, "") };
    return b;
  });
}
/** O número já está escrito em outro lugar da resposta, inteiro: "2,2" não é parte de "12,25". */
const jaDito = (texto, n) => new RegExp(`(?<![\\d.,])${n.replace(/[.,]$/, "").replace(/[.,]/g, "\\$&")}(?![\\d]|[.,]\\d)`).test(texto);

/** Os pedaços de uma resposta, do pedaço `de` em diante. `tem` diz que outras telas existem nesta cidade; `onde` é o endereço da pergunta, para as listas inteiras. */
export function desenhar(blocos, tem, onde, de = 0) {
  const r = (t) => rico(t, tem);
  return blocos.map((b, k) => {
    if (k < de) return "";
    // A lista que o site corta abre inteira por outro caminho (o "resto", logo depois dela).
    const cortada = b.t === "lista" && blocos[k + 1]?.t === "resto";
    const colada = b.t === "lista" && blocos[k - 1]?.t === "medida" && medidas(b).every((l) => l.tr);   // as partes de um todo, logo depois de uma comparação entre cidades
    return (colada ? `<h3>${b.l.every((l) => /R\$/.test(l.v)) ? "Como cada R$\u00a0100 se divide aqui" : "Como se divide aqui"}</h3>` : "") + PECAS[b.t](cortada ? { ...b, resto: 1 } : b, r, onde, k, blocos[k - 1]);
  }).join("");
}
export const TIPOS = Object.keys(PECAS);
