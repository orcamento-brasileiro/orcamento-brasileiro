/**
 * Transparência verificada: o portal de cada Prefeitura e Câmara entrega a folha dos políticos? Quatro notas
 * separadas e um aviso (barreira ou folha não achada), de pipeline/…/folha_municipal/indice_site.py
 * (site/public/data/indicadores/transparencia-verificada.json). Usado por pages/transparencia-verificada.astro e
 * pelo bloco da cidade (components/gasto/TransparenciaCidade.astro).
 */
import type { Cidade } from "./cidades";

/** [uf, municipio, ibge, orgao (p|c), publica, emDia, formato, completo, aviso (b|m|""), texto, extra ("tce"|"")] */
export type LinhaOrgao = [string, string, number | null, "p" | "c", number | null, number | null, number | null, number | null, "" | "b" | "m", string, string];

export interface DocTransparencia {
  gerado: string;
  mesColeta: string;
  resumo: Record<string, number> & { barreiras: Record<string, number>; pntp: Record<string, number> };
  /** uf: [órgãos no mapa, órgãos que entregaram a folha] */
  ufs: Record<string, [number, number]>;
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

export const PERGUNTAS = ["Publica todo mês?", "Está em dia?", "Dá para baixar?", "Vem completo?"] as const;
