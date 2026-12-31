/**
 * O IBDM, índice de desenvolvimento das cidades (página /onde-se-vive-melhor), lido no build de pipeline/…/indice_cidades.py: uma linha por cidade com o
 * índice, a posição e a faixa de 90%, as seis dimensões e o índice de cada janela de três anos. Os indicadores de
 * cada cidade ficam em public/data/indice-cidades/uf/{UF}.json, que a página busca no navegador. Sem o arquivo, vem
 * null. Não importar daqui no <script> da página: o arquivo inteiro iria junto para o navegador.
 */

import type { Detalhe } from "./indice-ficha";

export interface Indicador { id: string; nome: string; dimensao: string; unidade: string; casas: number; piso: number; meta: number }

/** [ibge, nome, uf, habitantes, índice, posição, melhor, pior, seis dimensões…, vida longa da região (0/1), série] */
export type Linha = [number, string, string, number, number, number, number, number,
  number, number, number, number, number, number, 0 | 1, (number | null)[]];

export interface DocIndice {
  fonte: string;
  gerado_em: string;
  metodologia: string;
  /** a janela do ranking, "2022-2024" */
  janela: string;
  janelas: string[];
  dimensoes: { id: string; nome: string }[];
  indicadores: Indicador[];
  campos: string[];
  cidades: Linha[];
}

export interface CidadeIndice {
  ibge: number; nome: string; uf: string; habitantes: number; indice: number;
  posicao: number; melhor: number; pior: number;
  /** as seis dimensões, na ordem de doc.dimensoes */
  dims: number[];
  /** a vida longa e a mortalidade infantil vêm da região imediata (registro de óbitos fraco) */
  regiao: boolean;
  serie: (number | null)[];
}

const arquivos = import.meta.glob<DocIndice>("../../public/data/indice-cidades/cidades.json", { eager: true, import: "default" });
export const docIndice: DocIndice | null = Object.values(arquivos)[0] ?? null;

export const deLinha = (l: Linha): CidadeIndice => ({
  ibge: l[0], nome: l[1], uf: l[2], habitantes: l[3], indice: l[4], posicao: l[5], melhor: l[6], pior: l[7],
  dims: l.slice(8, 14) as number[], regiao: l[14] === 1, serie: l[15],
});

export const cidadesDoIndice = (d: DocIndice): CidadeIndice[] => d.cidades.map(deLinha);

/** "2022-2024" → "2022–2024" */
export const janelaTexto = (j: string) => j.replace("-", "–");

export const CAPITAIS = new Set([
  1100205, 1200401, 1302603, 1400100, 1501402, 1600303, 1721000, 2111300, 2211001, 2304400, 2408102, 2507507,
  2611606, 2704302, 2800308, 2927408, 3106200, 3205309, 3304557, 3550308, 4106902, 4205407, 4314902, 5002704,
  5103403, 5208707, 5300108,
]);

const mediana = (v: number[]) => {
  const s = [...v].sort((a, b) => a - b);
  const m = s.length >> 1;
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
};

export interface Estado {
  uf: string;
  /** média do índice das cidades, pesada pela população: a nota do morador típico do estado */
  indice: number;
  dims: number[];
  habitantes: number;
  cidades: number;
  melhor: CidadeIndice;
  pior: CidadeIndice;
}

/** Os estados, do maior índice ao menor (média das cidades pesada pela população). */
export function porEstado(cs: CidadeIndice[]): Estado[] {
  const grupos = new Map<string, CidadeIndice[]>();
  for (const c of cs) grupos.set(c.uf, [...(grupos.get(c.uf) ?? []), c]);
  return [...grupos.entries()].map(([uf, g]) => {
    const h = g.reduce((s, c) => s + c.habitantes, 0);
    const media = (f: (c: CidadeIndice) => number) => g.reduce((s, c) => s + f(c) * c.habitantes, 0) / h;
    const ordem = [...g].sort((a, b) => a.posicao - b.posicao);
    return {
      uf, indice: media((c) => c.indice), dims: g[0].dims.map((_, i) => media((c) => c.dims[i])), habitantes: h,
      cidades: g.length, melhor: ordem[0], pior: ordem[ordem.length - 1],
    };
  }).sort((a, b) => b.indice - a.indice);
}

/** As faixas de nota da página (as mesmas do mapa do protótipo). */
export const LIMITES = [0.3, 0.4, 0.5, 0.6, 0.7, 0.8];

/** Parte da população e das cidades em cada faixa de nota: abaixo de 0,3, de 0,3 a 0,4… 0,8 ou mais. */
export function distribuicao(cs: CidadeIndice[]) {
  const total = cs.reduce((s, c) => s + c.habitantes, 0);
  const faixas = Array.from({ length: LIMITES.length + 1 }, () => ({ habitantes: 0, cidades: 0 }));
  for (const c of cs) {
    const f = faixas[LIMITES.filter((l) => c.indice >= l).length];
    f.habitantes += c.habitantes;
    f.cidades += 1;
  }
  return faixas.map((f) => ({ ...f, parte: f.habitantes / total }));
}

/** Em cada janela, o índice da cidade do meio e a média pesada pela população. */
export function serieNacional(d: DocIndice, cs: CidadeIndice[]) {
  return d.janelas.map((janela, i) => {
    const com = cs.filter((c) => c.serie[i] !== null);
    const h = com.reduce((s, c) => s + c.habitantes, 0);
    return {
      janela, mediana: mediana(com.map((c) => c.serie[i]!)),
      media: com.reduce((s, c) => s + c.serie[i]! * c.habitantes, 0) / h,
    };
  });
}

/** Quantas cidades subiram o índice entre duas janelas (por padrão, a primeira e a última). */
export function subiram(cs: CidadeIndice[], de = 0, ate = -1) {
  const com = cs.filter((c) => c.serie[de] != null && c.serie.at(ate) != null);
  return { subiram: com.filter((c) => c.serie.at(ate)! > c.serie[de]!).length, total: com.length };
}

/** As medianas das cidades em cada dimensão (a régua do "Brasil" na ficha). */
export const medianasDimensoes = (cs: CidadeIndice[]) => cs[0].dims.map((_, i) => mediana(cs.map((c) => c.dims[i])));

// ---- a página de cada cidade (components/gasto/IndiceCidade.astro) ----

/** O que todas as páginas de cidade usam: calculado uma vez no build. */
let nacional: {
  doc: DocIndice;
  porIbge: Map<number, CidadeIndice>;
  medianas: number[];
  medianaSerie: (number | null)[];
  /** a posição da cidade entre as do estado, e quantas são */
  noEstado: Map<number, [number, number]>;
} | null = null;

export function contextoNacional() {
  if (nacional || !docIndice) return nacional;
  const cs = cidadesDoIndice(docIndice);
  const noEstado = new Map<number, [number, number]>();
  for (const e of porEstado(cs)) {
    const g = cs.filter((c) => c.uf === e.uf).sort((a, b) => a.posicao - b.posicao);
    g.forEach((c, i) => noEstado.set(c.ibge, [i + 1, g.length]));
  }
  nacional = {
    doc: docIndice,
    porIbge: new Map(cs.map((c) => [c.ibge, c])),
    medianas: medianasDimensoes(cs),
    medianaSerie: docIndice.janelas.map((_, j) => {
      const v = cs.map((c) => c.serie[j]).filter((x): x is number => x !== null);
      return v.length ? mediana(v) : null;
    }),
    noEstado,
  };
  return nacional;
}

// Os indicadores de cada cidade, um arquivo por estado, lidos só quando uma página de cidade pede.
const arquivosUf = import.meta.glob<{ janelas: string[]; cidades: Record<string, Detalhe> }>("../../public/data/indice-cidades/uf/*.json", { import: "default" });
const porUf = new Map<string, Promise<Record<string, Detalhe>>>();

let todos: Promise<Map<number, Detalhe>> | null = null;

/** Os indicadores de todas as cidades (os 27 arquivos), para as parecidas e o Brasil dos cartões: lidos uma vez no build. */
export function detalhesDeTodas() {
  todos ??= Promise.all(Object.values(arquivosUf).map((f) => f())).then((ls) => {
    const m = new Map<number, Detalhe>();
    for (const l of ls) for (const [k, d] of Object.entries(l.cidades)) m.set(Number(k), d);
    return m;
  });
  return todos;
}

/** Tudo do IBDM para a página de uma cidade (o DF vem como Brasília, 5300108), ou null sem dados. */
export async function indiceDaCidade(ibge: number) {
  const n = contextoNacional();
  const c = n?.porIbge.get(ibge === 53 ? 5300108 : ibge);
  if (!n || !c) return null;
  const arquivo = arquivosUf[`../../public/data/indice-cidades/uf/${c.uf}.json`] as (() => Promise<{ cidades: Record<string, Detalhe> }>) | undefined;
  if (arquivo && !porUf.has(c.uf)) porUf.set(c.uf, arquivo().then((d) => d.cidades));
  const det = porUf.has(c.uf) ? (await porUf.get(c.uf)!)[String(c.ibge)] : undefined;
  const [posicaoUf, totalUf] = n.noEstado.get(c.ibge) ?? [0, 0];
  return { c, det, doc: n.doc, total: n.porIbge.size, medianas: n.medianas, medianaSerie: n.medianaSerie, posicaoUf, totalUf };
}
