/**
 * O IBDM e os indicadores dele na página da cidade, ao lado das cidades parecidas e do Brasil, como nos outros
 * cartões: "parecidas" são as cidades da mesma faixa de população (lib/cidades.ts), e a comparação é com a cidade
 * do meio delas. Usado no build por components/gasto/IndiceCidade.astro e components/gasto/IndicadorCartao.astro.
 * Não importar no navegador: lê os indicadores das 5.570 cidades.
 */
import { docCidades, type Cidade } from "./cidades";
import type { Detalhe } from "./indice-ficha";
import { contextoNacional, detalhesDeTodas, type CidadeIndice, type DocIndice, type Indicador } from "./indice-cidades";

const mediana = (v: number[]) => {
  if (!v.length) return null;
  const s = [...v].sort((a, b) => a - b);
  const m = s.length >> 1;
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
};

/** As cidades da mesma faixa de população da cidade, pelo código do IBGE (sem o DF, que não tem faixa). */
const porFaixa = new Map<number, number[]>();
export function parecidasDe(c: Cidade): number[] | null {
  if (c.faixa === undefined || c.ibge === 53 || !docCidades) return null;
  if (!porFaixa.has(c.faixa)) porFaixa.set(c.faixa, docCidades.cidades.filter((x) => x.faixa === c.faixa && x.ibge !== 53).map((x) => x.ibge));
  return porFaixa.get(c.faixa)!;
}

// ---- o índice entre as parecidas (o cartão do IBDM) ----

export interface IndiceParecidas {
  /** quantas parecidas têm índice */
  n: number;
  /** a posição da cidade entre elas (1 = a melhor) */
  posicao: number;
  mediana: number;
  medianas: number[];
  medianaSerie: (number | null)[];
}
const indicePorFaixa = new Map<number, { cs: CidadeIndice[]; mediana: number; medianas: number[]; medianaSerie: (number | null)[] }>();

export function indiceParecidas(c: Cidade, ci: CidadeIndice): IndiceParecidas | null {
  const n = contextoNacional();
  const ibges = parecidasDe(c);
  if (!n || !ibges || c.faixa === undefined) return null;
  if (!indicePorFaixa.has(c.faixa)) {
    const cs = ibges.map((i) => n.porIbge.get(i)).filter((x): x is CidadeIndice => !!x);
    indicePorFaixa.set(c.faixa, {
      cs,
      mediana: mediana(cs.map((x) => x.indice))!,
      medianas: n.doc.dimensoes.map((_, k) => mediana(cs.map((x) => x.dims[k]))!),
      medianaSerie: n.doc.janelas.map((_, j) => mediana(cs.map((x) => x.serie[j]).filter((v): v is number => v !== null))),
    });
  }
  const g = indicePorFaixa.get(c.faixa)!;
  if (g.cs.length < 2) return null;
  return { n: g.cs.length, posicao: 1 + g.cs.filter((x) => x.posicao < ci.posicao).length, mediana: g.mediana, medianas: g.medianas, medianaSerie: g.medianaSerie };
}

// ---- cada indicador entre as parecidas e no Brasil (os cartões novos) ----

export interface Comparacao {
  aqui: number | null;
  /** a cidade do meio das parecidas */
  parecidas: number | null;
  /** a média das cidades, pesada pelos moradores */
  brasil: number | null;
  /** quantas parecidas têm o dado */
  n: number;
  /** a posição contando de cima (1 = a melhor) e de baixo (1 = a pior), e quantas outras têm o mesmo número */
  melhor: number;
  pior: number;
  empate: number;
  /** os valores das parecidas, em ordem, para a régua (lib/regua.ts) */
  valores: number[];
}

export interface IndicadoresDaCidade {
  doc: DocIndice;
  det: Detalhe;
  /** a vida longa e a mortalidade infantil vêm da região imediata (registro de óbitos fraco) */
  regiao: boolean;
  v: (id: string) => Comparacao;
  indicador: (id: string) => Indicador;
  /** Um número de contexto, fora do índice, que é uma razão (hectares desmatados pela área da cidade): a cidade, a do
   *  meio das parecidas e o Brasil inteiro, que é a soma de cima pela soma de baixo de todas as cidades, e não a média
   *  pesada pelos moradores. Na posição, o número menor conta como o melhor. `chave` guarda a conta entre as páginas. */
  razao: (chave: string, cima: (d: Detalhe) => number | null | undefined, baixo: (d: Detalhe) => number | null | undefined) => Comparacao;
}

const melhorEmCima = (i: Indicador) => i.meta > i.piso;
// Quantos valores de uma lista ordenada são menores que x, e quantos são menores ou iguais.
const abaixo = (s: number[], x: number, igual: boolean) => {
  let lo = 0, hi = s.length;
  while (lo < hi) { const m = (lo + hi) >> 1; if (igual ? s[m] <= x : s[m] < x) lo = m + 1; else hi = m; }
  return lo;
};

let brasil: (number | null)[] | null = null;
const ordenadosPorFaixa = new Map<number, number[][]>();
const brasilRazao = new Map<string, number | null>();
const razaoPorFaixa = new Map<string, number[]>();

export async function indicadoresDaCidade(c: Cidade): Promise<IndicadoresDaCidade | null> {
  const n = contextoNacional();
  if (!n || c.ibge === 53) return null;
  const todos = await detalhesDeTodas();
  const det = todos.get(c.ibge);
  const ci = n.porIbge.get(c.ibge);
  if (!det || !ci) return null;
  const inds = n.doc.indicadores;
  if (!brasil) {
    brasil = inds.map((_, k) => {
      let soma = 0, peso = 0;
      for (const [ibge, d] of todos) {
        const v = d.indicadores[k], h = n.porIbge.get(ibge)?.habitantes ?? 0;
        if (v !== null && h > 0) { soma += v * h; peso += h; }
      }
      return peso > 0 ? soma / peso : null;
    });
  }
  const ibges = parecidasDe(c);
  if (ibges && c.faixa !== undefined && !ordenadosPorFaixa.has(c.faixa)) {
    ordenadosPorFaixa.set(c.faixa, inds.map((_, k) =>
      ibges.map((i) => todos.get(i)?.indicadores[k]).filter((v): v is number => v != null).sort((a, b) => a - b)));
  }
  const ordenados = c.faixa !== undefined ? ordenadosPorFaixa.get(c.faixa) : undefined;
  const indice = new Map(inds.map((ind, k) => [ind.id, k]));
  const cache = new Map<string, Comparacao>();
  const v = (id: string): Comparacao => {
    if (cache.has(id)) return cache.get(id)!;
    const k = indice.get(id);
    if (k === undefined) throw new Error(`indicador desconhecido: ${id}`);
    const aqui = det.indicadores[k];
    const s = ordenados?.[k] ?? [];
    const menores = aqui === null ? 0 : abaixo(s, aqui, false);
    const ate = aqui === null ? 0 : abaixo(s, aqui, true);
    const maiores = s.length - ate;
    const cima = melhorEmCima(inds[k]);
    const r: Comparacao = {
      aqui, parecidas: s.length >= 2 ? mediana(s) : null, brasil: brasil![k], n: s.length,
      melhor: 1 + (cima ? maiores : menores), pior: 1 + (cima ? menores : maiores), empate: Math.max(0, ate - menores - 1),
      valores: s,
    };
    cache.set(id, r);
    return r;
  };
  const razao: IndicadoresDaCidade["razao"] = (chave, cima, baixo) => {
    const r = (d: Detalhe | undefined) => {
      const a = d && cima(d), b = d && baixo(d);
      return a == null || !b ? null : a / b;
    };
    if (!brasilRazao.has(chave)) {
      let sa = 0, sb = 0;
      for (const d of todos.values()) {
        const a = cima(d), b = baixo(d);
        if (a != null && b) { sa += a; sb += b; }
      }
      brasilRazao.set(chave, sb > 0 ? sa / sb : null);
    }
    const kf = `${chave}|${c.faixa}`;
    if (ibges && !razaoPorFaixa.has(kf)) {
      razaoPorFaixa.set(kf, ibges.map((i) => r(todos.get(i))).filter((v): v is number => v !== null).sort((a, b) => a - b));
    }
    const s = razaoPorFaixa.get(kf) ?? [];
    const aqui = r(det);
    const menores = aqui === null ? 0 : abaixo(s, aqui, false);
    const ate = aqui === null ? 0 : abaixo(s, aqui, true);
    return {
      aqui, parecidas: s.length >= 2 ? mediana(s) : null, brasil: brasilRazao.get(chave)!, n: s.length,
      melhor: 1 + menores, pior: 1 + s.length - ate, empate: Math.max(0, ate - menores - 1), valores: s,
    };
  };
  return { doc: n.doc, det, regiao: ci.regiao, v, indicador: (id) => inds[indice.get(id)!], razao };
}
