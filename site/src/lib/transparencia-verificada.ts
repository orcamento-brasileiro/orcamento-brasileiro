/**
 * Índice de Transparência Verificada: o portal de cada Prefeitura e Câmara entrega mesmo os dados? Um índice de
 * 0 a 100 por órgão (a média das quatro notas de cada tema), as notas e um aviso (barreira ou folha não achada),
 * de pipeline/…/folha_municipal/indice_site.py (site/public/data/indicadores/transparencia-verificada.json).
 * Os dados vêm por tema: hoje só a folha dos políticos; cada tema novo entra na lista `temas` com as mesmas notas.
 * Usado por pages/transparencia-verificada.astro e pelo bloco da cidade (components/gasto/TransparenciaCidade.astro).
 */
import type { Cidade } from "./cidades";

/** As notas de um tema: [publica, emDia, formato, completo, índice do tema, "tce" quando a folha vem do Tribunal] */
export type NotasTema = [number | null, number | null, number | null, number | null, number | null, string];
/** [uf, municipio, ibge, orgao (p|c), portal, índice, aviso (b|m|""), texto do aviso, notas de cada tema (null sem dado)] */
export type LinhaOrgao = [string, string, number | null, "p" | "c", string, number | null, "" | "b" | "m", string, (NotasTema | null)[]];
export interface Tema { id: string; nome: string; pergunta: string }

export interface DocTransparencia {
  gerado: string;
  mesColeta: string;
  indice: number | null;
  temas: Tema[];
  resumo: Record<string, number> & { barreiras: Record<string, number>; pntp: Record<string, number> };
  /** uf: [órgãos no mapa, órgãos que entregaram a folha, índice médio dos que entregaram] */
  ufs: Record<string, [number, number, number | null]>;
  colunas: string[];
  orgaos: LinhaOrgao[];
}

const arquivos = import.meta.glob<DocTransparencia>("../../public/data/indicadores/transparencia-verificada.json", { eager: true, import: "default" });
export const docTransparencia: DocTransparencia | null = Object.values(arquivos)[0] ?? null;

// por código do IBGE, montado uma vez por build
let porIbge: Map<number, { p?: LinhaOrgao; c?: LinhaOrgao }> | null = null;

export function transparenciaDe(c: Pick<Cidade, "ibge">): { p: LinhaOrgao | null; c: LinhaOrgao | null } {
  if (!docTransparencia) return { p: null, c: null };
  if (!porIbge) {
    porIbge = new Map();
    for (const l of docTransparencia.orgaos) {
      if (l[2] === null) continue;
      const v = porIbge.get(l[2]) ?? {};
      v[l[3]] = l;
      porIbge.set(l[2], v);
    }
  }
  const v = porIbge.get(Number(c.ibge));
  return { p: v?.p ?? null, c: v?.c ?? null };
}

/** O índice da cidade: a média dos índices da Prefeitura e da Câmara que têm nota. */
export function indiceDaCidade(p: LinhaOrgao | null, c: LinhaOrgao | null): number | null {
  const v = [p?.[5], c?.[5]].filter((x): x is number => typeof x === "number");
  return v.length ? Math.round(v.reduce((a, b) => a + b, 0) / v.length) : null;
}

export const PERGUNTAS = ["Publica todo mês?", "Está em dia?", "Dá para baixar?", "Vem completo?"] as const;

/** As faixas do índice, as mesmas do mapa e do bloco da cidade. */
export const FAIXAS_INDICE = [
  { id: "i4", de: 90, nome: "90 a 100", cor: "#0a4a29" },
  { id: "i3", de: 75, nome: "75 a 89", cor: "#3d8f5f" },
  { id: "i2", de: 50, nome: "50 a 74", cor: "#9fd0b0" },
  { id: "i1", de: 0, nome: "Abaixo de 50", cor: "#d8ecdd" },
] as const;
export const COR_SEM_NOTA = "#d9d1bf";
export const faixaDoIndice = (v: number | null) => (v === null ? null : FAIXAS_INDICE.find((f) => v >= f.de)!);
