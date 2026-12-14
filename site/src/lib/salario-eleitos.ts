/**
 * Quanto ganham o prefeito, o vice e os vereadores de cada cidade, pela folha que a prefeitura e a Câmara publicam no
 * portal de transparência (pipeline/…/folha_municipal/site.py). Os valores de cada cargo são os típicos (a mediana dos
 * meses), para o 13º e as férias não virarem salário; a lista de pessoas é a do último mês publicado.
 */
import { docCidades, type Cidade } from "./cidades";

/** [nome, rótulo, bruto, líquido]; rótulo: p, pa, v, pr, vp, ve, va (site.py, _rotulo) */
export type Pessoa = [string, string, number, number | null];

interface Orgao {
  link: string;
  de: string;
  ate: string;
  meses: number;
  coleta: string;
  pessoas: Pessoa[];
  total: number;
  /** só quando o valor é o salário-base do cadastro de pessoal (IPM) nesta data, não a folha do mês */
  base?: string;
  /** só quando o portal do órgão publica apenas o líquido: os valores são o líquido, depois dos descontos */
  liquido?: boolean;
  /** só quando o portal publica o valor de cada cargo, sem o nome de quem recebe (sem-folha.csv): o mês do valor;
   * aí não há pessoas, meses nem total, e `de`/`ate` vêm nulos */
  porCargo?: string;
  /** de onde sai o valor, em palavras (sem-folha.csv: por cargo ou empenho) */
  como?: string;
}
export interface Prefeitura extends Orgao {
  prefeito: number;
  vice: number | null;
  /** bruto do prefeito em cada mês de `meses` do documento; null = o portal não trouxe o prefeito naquele mês */
  serie: (number | null)[];
}
export interface Camara extends Orgao {
  /** só quando a Câmara não publica a folha dos vereadores e o subsídio vem dos empenhos dela (sem-folha.csv):
   * a data do empenho; aí não há pessoas, meses nem total, e `de`/`ate` vêm nulos */
  empenho?: string;
  vereador: number;
  presidente: number | null;
  maior: number | null;
  vereadores: number;
}
interface DocSalarios {
  fonte: string;
  gerado: string;
  versao: string | null;
  teto: number;
  meses: string[];
  mun: Record<string, { p?: Prefeitura; c?: Camara }>;
}

const arquivos = import.meta.glob<DocSalarios>("../../public/data/indicadores/folha-municipal.json", { eager: true, import: "default" });
export const docSalarios: DocSalarios | null = Object.values(arquivos)[0] ?? null;

export const ROTULOS: Record<string, string> = {
  p: "Prefeito", pa: "Prefeita", v: "Vice-prefeito", pr: "Presidente da Câmara", vp: "Vice-presidente da Câmara",
  ve: "Vereador", va: "Vereadora",
};

export interface Comparacao {
  /** quantas cidades da mesma faixa têm o valor */
  n: number;
  /** posição do valor, de baixo para cima (1 = o menor); empates ficam com a primeira posição */
  menor: number;
  /** posição de cima para baixo (1 = o maior) */
  maior: number;
  mediana: number;
}

const MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"];
/** "2026-11" → "novembro de 2026" */
export const mesExtenso = (aaaamm: string) => `${MESES[Number(aaaamm.slice(5, 7)) - 1]} de ${aaaamm.slice(0, 4)}`;
/** "2026-11" → "nov" */
export const mesCurto = (aaaamm: string) => MESES[Number(aaaamm.slice(5, 7)) - 1].slice(0, 3);

export function salariosDe(c: Cidade): { p: Prefeitura | null; c: Camara | null } {
  const v = docSalarios?.mun[String(c.ibge)];
  return { p: v?.p ?? null, c: v?.c ?? null };
}

// Os valores de cada faixa de população, em ordem, montados uma vez por build.
let porFaixa: Map<number, { prefeito: number[]; vereador: number[] }> | null = null;
function faixas() {
  if (porFaixa) return porFaixa;
  porFaixa = new Map();
  for (const cid of docCidades?.cidades ?? []) {
    if (cid.faixa === undefined || cid.ibge === 53) continue;
    const v = docSalarios?.mun[String(cid.ibge)];
    if (!v) continue;
    const g = porFaixa.get(cid.faixa) ?? { prefeito: [], vereador: [] };
    // As parecidas ficam no bruto: o órgão que só publica o líquido não entra na comparação.
    if (v.p && !v.p.liquido) g.prefeito.push(v.p.prefeito);
    if (v.c && !v.c.liquido) g.vereador.push(v.c.vereador);
    porFaixa.set(cid.faixa, g);
  }
  for (const g of porFaixa.values()) { g.prefeito.sort((a, b) => a - b); g.vereador.sort((a, b) => a - b); }
  return porFaixa;
}

/** Onde o valor fica entre as cidades da mesma faixa de população que têm o dado (todas, sem escolher). */
export function comparar(c: Cidade, cargo: "prefeito" | "vereador", valor: number): Comparacao | null {
  if (c.faixa === undefined || c.ibge === 53) return null;
  const lista = faixas().get(c.faixa)?.[cargo] ?? [];
  if (lista.length < 10) return null;
  const meio = lista.length / 2;
  const mediana = lista.length % 2 ? lista[Math.floor(meio)] : (lista[meio - 1] + lista[meio]) / 2;
  const menor = lista.findIndex((x) => x >= valor) + 1 || lista.length;
  const maior = lista.filter((x) => x > valor).length + 1;
  return { n: lista.length, menor, maior, mediana };
}
