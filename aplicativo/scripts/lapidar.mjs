// O que muda no texto da página da cidade para ela virar uma tela por pergunta: a palavra técnica é explicada em cada tela (na página, só na primeira
// vez), e some o que manda a pessoa a um lugar que só existe no site. Os números não mudam.
const TROCAS = [
  ["que no resto da página chamamos de", "que aqui chamamos de"], ["“Como lemos este número”", "“De onde vem este número”"], [/ \(veja a camada ["“]Dinheiro federal["”] do mapa\)/g, ""],
  [/\bmediana das cidades parecidas/g, "cidade do meio das parecidas"], ["na conta da LRF", "na conta da Lei de Responsabilidade Fiscal"], [/\bo o maior salário/g, "o maior salário"], [/\bo 1º menor salário/g, "o menor salário"], [/\b(abaixo|acima) da da região/g, "$1 da região"],
  // Letra que veio como código no texto do órgão ("&#807;"); a de uso particular (um marcador do Word) não tem desenho.
  [/&#(\d+);/g, (_, n) => (n >= 57344 && n <= 63743 ? "" : String.fromCodePoint(n))],
];
const trocar = (t) => TROCAS.reduce((s, [de, para]) => s.replaceAll(de, para), t);
const emTudo = (v, f) => (typeof v === "string" ? f(v) : Array.isArray(v) ? v.map((x) => emTudo(x, f)) : v && typeof v === "object" ? Object.fromEntries(Object.entries(v).map(([k, x]) => [k, emTudo(x, f)])) : v);

const TERMOS = [["mediana", /\bmediana\b/i], ["receita-corrente-liquida", /\breceita corrente líquida\b/i], ["empenho", /\bempenhos?\b/i], ["lrf", /\bLei de Responsabilidade Fiscal\b/]];
export const EXPLICADOS = TERMOS.map(([slug]) => slug);
/** Os campos que a tela mostra com as marcas (rico, em src/pecas.js); os outros são nomes, sem lugar para tocar. */
const COM_MARCAS = { p: ["x"], aviso: ["x"], medida: ["s", "fato", "nota"], anos: ["s"], portal: ["x", "nota"], pontos: ["l"] }, DA_LINHA = { lista: ["s"], numeros: ["s"], conta: ["s"] };
/** A primeira vez de cada palavra técnica na pergunta ganha a explicação, se a página já não deu. */
function explicar(q) {
  for (const [slug, palavra] of TERMOS) {
    if (JSON.stringify([q.r, q.b]).includes(`<g ${slug}>`)) continue;
    let feito = false;
    const marcar = (t) => {
      if (feito || typeof t !== "string") return t;
      return t.split(/(<[^<>]*>)/).map((p) => (feito || p.startsWith("<") ? p : p.replace(palavra, (m) => { feito = true; return `<g ${slug}>${m}</g>`; }))).join("");
    };
    const campos = (o, quais) => quais.forEach((k) => { if (typeof o[k] === "string") o[k] = marcar(o[k]); else if (Array.isArray(o[k])) o[k] = o[k].map(marcar); });
    q.r = q.r.map(marcar);
    for (const b of q.b) { campos(b, COM_MARCAS[b.t] ?? []); if (DA_LINHA[b.t]) b.l.forEach((l) => campos(l, DA_LINHA[b.t])); }
  }
}
const lido = (t) => { const m = /^R\$\u00a0([\d.]+)(,\d+)?$/.exec(t ?? ""); return m ? Number(m[1].replace(/\./g, "") + (m[2] ?? "").replace(",", ".")) : null; };
/** A diferença é a dos dois números da tela, que a pessoa consegue refazer: 1.819 menos 1.421 dá 398, e não 397. */
function diferenca(b) {
  if (b.t !== "medida" || !/^R\$\u00a0[\d.,]+ a (mais|menos) por morador$/.test(b.nota ?? "") || b.l?.length !== 2) return;
  const [a, p] = b.l.map((l) => lido(l[1]));
  if (a === null || p === null || a === p) return;
  const casas = Number.isInteger(a) && Number.isInteger(p) ? 0 : 2;
  b.nota = `R$\u00a0${new Intl.NumberFormat("pt-BR", { minimumFractionDigits: casas, maximumFractionDigits: casas }).format(Math.abs(a - p))} a ${a > p ? "mais" : "menos"} por morador`;
}
/** A resposta curta das listas, quando a primeira frase da página usa termo técnico ou não responde à pergunta. */
function resumir(q) {
  const parte = () => /^([\d.,]+)%$/.exec(q.b.find((b) => b.t === "medida" && b.l)?.l[0][1] ?? "")?.[1];
  if (q.id === "pessoal" && parte()) q.c = `De cada R$\u00a0100 que entram, R$\u00a0${Math.round(Number(parte().replace(/\./g, "").replace(",", ".")))} vão para pessoal. O máximo da lei é R$\u00a054`;
  const x = q.b.find((b) => b.t === "portal")?.x;
  if (x) q.c = x.split(/(?<=\.) /)[0].replace(/\.$/, "").replace(/^A Prefeitura e a Câmara entregam bem/, "Sim, a Prefeitura e a Câmara mostram").replace(/^A (Prefeitura|Câmara) entrega bem/, "Sim, a $1 mostra").replace("entregam só em parte", "mostram só uma parte").replace("entrega só em parte", "mostra só uma parte");
}
export function lapidar(dados) {
  const d = emTudo(dados, trocar);
  for (const q of Object.values(d.perguntas)) { q.b.forEach(diferenca); explicar(q); resumir(q); }
  return d;
}
