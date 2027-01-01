/**
 * Juros e Banco Central (página /juros), lido no build de pipeline/…/juros.py: a meta da Selic, a inflação,
 * a meta de inflação e o crédito (séries do Banco Central), as taxas dos títulos longos (Tesouro Direto) e o
 * juro dos Estados Unidos (FRED). Sem o arquivo, vem null.
 */

export interface TituloLongo {
  /** dia do vencimento, "2037-01-01" */
  vence: string;
  /** quantos anos faltavam para vencer */
  anos: number;
  /** taxa média nos pregões do mês, % ao ano */
  taxa: number;
  /** taxa no último pregão do mês */
  taxa_no_dia: number;
}
/** O prefixado de vencimento mais distante e o Tesouro IPCA+ mais perto de 10 anos num mês. */
export interface Longos { data: string; mes: string; prefixado: TituloLongo; ipca: TituloLongo }

export interface Noticia {
  dia: string;
  texto: string;
  /** mudança do juro longo em cinco pregões, em centésimos de ponto: no Brasil, nos Estados Unidos e a diferença */
  brasil: number;
  eua: number;
  liquido: number;
  primeiro_dia: number | null;
}

export interface DocJuros {
  fonte: string;
  gerado_em: string;
  regra: {
    meta: number; tolerancia: number; meses_seguidos: number;
    /** primeiro mês da meta conferida todo mês, "2025-01" */
    desde: string;
    norma: string; decreto: string; decreto_url: string; autonomia: string; autonomia_url: string;
    conselho_url: string; copom_url: string;
    cartas: { data: string; url: string }[];
  };
  /** "2014-01" … último mês com Selic */
  meses: string[];
  /** meta da Selic no fim do mês, % ao ano */
  selic: number[];
  /** IPCA acumulado em 12 meses, % */
  ipca12: (number | null)[];
  /** meta de inflação do ano de cada mês, % */
  meta: number[];
  /** ano → média da meta da Selic nos dias do ano */
  selic_media: Record<string, number>;
  /** [dia da decisão, taxa nova], desde 2014 */
  mudancas: [string, number][];
  /** [dia, taxa decidida] das reuniões do Copom, da última mudança para cá: as que vêm depois da primeira mantiveram a taxa */
  reunioes?: [string, number][];
  recordes: {
    minimo: { valor: number; de: string; ate: string };
    /** a maior taxa dos últimos anos e o ano em que tinha sido tão alta pela última vez */
    pico: { valor: number; de: string; ate: string; maior_desde: number | null };
  };
  credito?: {
    /** juro médio do crédito a pessoas físicas, % ao ano: todas as operações e só as de juro livre */
    familias: (number | null)[];
    familias_livre: (number | null)[];
    /** parte (0 a 1) do crédito do país que é direcionado: dinheiro e juro definidos por regra */
    direcionado: (number | null)[];
  };
  longo?: {
    hoje: Longos;
    /** o mês em que a Selic chegou ao mínimo da história */
    no_minimo?: Longos & { selic: number };
    /** juro de verdade de ~10 anos no Brasil contra o dos Estados Unidos, mês a mês */
    eua?: { de: string; ate: string; meses: number; inclinacao: number; r2: number; diferenca: number; brasil: number; eua: number };
    estudo?: { pregoes: number; eventos: Noticia[]; semana_comum: { mediana: number; p90: number } };
  };
}

const arquivos = import.meta.glob<DocJuros>("../../public/data/federal/juros.json", { eager: true, import: "default" });
export const docJuros: DocJuros | null = Object.values(arquivos)[0] ?? null;

/** O juro de verdade: quanto o juro rende acima da inflação, em % ao ano. */
export const juroReal = (juro: number, inflacao: number) => ((1 + juro / 100) / (1 + inflacao / 100) - 1) * 100;

/** O último valor conhecido de uma lista mensal. */
export function ultimo(serie: (number | null)[] | undefined, meses: string[]): { v: number; mes: string; i: number } | null {
  if (!serie) return null;
  for (let i = Math.min(serie.length, meses.length) - 1; i >= 0; i--) {
    const v = serie[i];
    if (v !== null && v !== undefined) return { v, mes: meses[i], i };
  }
  return null;
}

/** Sequências de meses seguidos com a inflação fora da faixa da meta, desde que a meta é conferida todo mês. */
export function foraDaFaixa(j: DocJuros): { de: string; ate: string; meses: number; aberta: boolean }[] {
  const piso = j.regra.meta - j.regra.tolerancia, teto = j.regra.meta + j.regra.tolerancia;
  const saida: { de: string; ate: string; meses: number; aberta: boolean }[] = [];
  let atual: { de: string; ate: string; meses: number; aberta: boolean } | null = null;
  let ultimoComDado = "";
  j.meses.forEach((mes, i) => {
    const v = j.ipca12[i];
    if (mes < j.regra.desde || v === null || v === undefined) return;
    ultimoComDado = mes;
    if (v > teto || v < piso) {
      if (atual) { atual.ate = mes; atual.meses += 1; } else { atual = { de: mes, ate: mes, meses: 1, aberta: false }; saida.push(atual); }
    } else atual = null;
  });
  const fim = saida.at(-1);
  if (fim && fim.ate === ultimoComDado) fim.aberta = true;
  return saida;
}

const MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"];
const ABREV = ["jan.", "fev.", "mar.", "abr.", "maio", "jun.", "jul.", "ago.", "set.", "out.", "nov.", "dez."];
/** "2026-09" ou "2026-09-16" → "setembro" */
export const nomeDoMes = (data: string) => MESES[Number(data.slice(5, 7)) - 1];
/** "2026-09" ou "2026-09-16" → "setembro de 2026" */
export const mesDe = (data: string) => `${nomeDoMes(data)} de ${data.slice(0, 4)}`;
/** "2026-09-16" → "16 de setembro de 2026" */
export const diaDe = (data: string) => `${Number(data.slice(8, 10))} de ${mesDe(data)}`;
/** "2026-09" ou "2026-09-16" → "set. 2026" */
export const mesCurtoDe = (data: string) => `${ABREV[Number(data.slice(5, 7)) - 1]} ${data.slice(0, 4)}`;
/** Quantos meses de `de` até `ate` ("2025-06", "2026-03" → 9). */
export const mesesEntre = (de: string, ate: string) => (Number(ate.slice(0, 4)) - Number(de.slice(0, 4))) * 12 + Number(ate.slice(5, 7)) - Number(de.slice(5, 7));
