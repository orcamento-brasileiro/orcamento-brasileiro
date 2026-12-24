// Funções de texto, sem nada da tela: dá para testar sozinho (teste/texto.test.js).
const TROCA = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };

export const escapar = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => TROCA[c]);
export const simples = (s) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();

/** A primeira frase, com as marcas. O ponto de "art. 37", de "Dr. João" e de "R$ 1.242" não acaba a frase. */
export function primeiraFrase(t) {
  const m = /^(.*?[.!?](?:<\/b>)?)\s+(?=[<“"(]?[A-ZÀ-Ú0-9])/.exec(t.replace(/\b(arts?|Dr|Dra|Sr|Sra|Prof|Cia|n)\. /g, "$1.\u0001"));
  return m ? m[1].replace(/\u0001/g, " ") : t;
}
/** O texto dos arquivos traz quatro marcas (scripts/converter.mjs): negrito, página de fora, palavra explicada e outra tela daqui. O resto sai escapado.
 *  `tem` diz se a outra tela existe nesta cidade; se não existe, fica só o texto. */
export function rico(t, tem = () => true) {
  const abertas = [];
  return String(t ?? "").split(/(<\/?[bagr](?: [^<>]*)?>)/).map((p) => {
    const m = /^<(\/?)([bagr])(?: (.*))?>$/.exec(p);
    if (!m) return escapar(p);
    const [, fecha, marca, onde = ""] = m;
    if (fecha) return abertas.pop() ?? "";
    const url = marca === "a" && /^href="(https?:[^"]+)"$/.exec(onde)?.[1], tela = marca === "r" && /^#\/[\w/-]+$/.test(onde) && tem(onde);
    const [abre, fim] = marca === "b" ? ["<b>", "</b>"] : url ? [`<a href="${escapar(url)}">`, "</a>"] : tela ? [`<a href="${onde}">`, "</a>"] : marca === "g" && /^[\w-]+$/.test(onde) ? [`<button type="button" class="termo" data-termo="${onde}">`, "</button>"] : ["", ""];
    abertas.push(fim);
    return abre;
  }).join("");
}
/** Só as quatro marcas saem: o "<" de "<0,01%" é do número. */
export const semMarcas = (t) => t.replace(/<\/?[bagr](?: [^<>]*)?>/g, "");
/** A resposta de uma pergunta em uma frase, para as listas de perguntas. */
export function curta(q) {
  if (q.c) return q.c;
  const b = q.b.find((x) => ["p", "portal"].includes(x.t) || (x.t === "medida" && x.l) || x.t === "destaques");
  const de = q.r[0] ?? (b?.t === "medida" ? `${b.n ? `${b.n}: ` : ""}${b.l[0][1]}` : b?.t === "destaques" ? b.l.map(([t]) => t).join(". ") : b?.x) ?? "";
  return semMarcas(primeiraFrase(de)).replace(/[:.]$/, "");
}

/** As cidades que começam com o que a pessoa escreveu; depois, as que têm uma palavra que começa assim. A lista já vem da maior para a menor. */
export function procurar(cidades, busca, quantas = 6) {
  const b = simples(busca);
  if (!b) return [];
  const comeco = [], meio = [];
  for (const c of cidades) {
    const n = simples(c[0]);
    if (n.startsWith(b)) comeco.push(c);
    else if (n.includes(` ${b}`)) meio.push(c);
    if (comeco.length === quantas) break;
  }
  return [...comeco, ...meio].slice(0, quantas);
}

/** "de Uberlândia", mas "do Rio de Janeiro"; "em" e o nome sozinho seguem a mesma regra. */
const ARTIGO = new Set(["Rio de Janeiro"]);
export const deCidade = (n) => (ARTIGO.has(n) ? `do ${n}` : `de ${n}`);
export const emCidade = (n) => (ARTIGO.has(n) ? `no ${n}` : `em ${n}`);
export const aCidade = (n) => (ARTIGO.has(n) ? `o ${n}` : n);
/** "R$ 70,4 mi", como o site escreve (site/src/lib/formato.ts). */
const nf = (c) => new Intl.NumberFormat("pt-BR", { minimumFractionDigits: c, maximumFractionDigits: c });
const nf0 = nf(0), nf1 = nf(1);
export const moeda = (v) => `R$\u00a0${v >= 1e9 ? `${nf1.format(v / 1e9)}\u00a0bi` : v >= 1e6 ? `${nf1.format(v / 1e6)}\u00a0mi` : v >= 1e3 ? `${nf0.format(v / 1e3)}\u00a0mil` : nf0.format(v)}`;
/** Só o que a pessoa lê num pedaço de resposta, para a busca: sem os nomes dos campos, os endereços e as cores. */
const ESCONDIDOS = new Set(["t", "lado", "ir", "cor", "u", "ut", "url", "quais"]);
export const visivel = (v) => (typeof v === "string" ? semMarcas(v) : Array.isArray(v) ? v.map(visivel).join(" ") : v && typeof v === "object" ? Object.entries(v).map(([k, x]) => (ESCONDIDOS.has(k) && !Array.isArray(x) ? "" : visivel(x))).join(" ") : "");
