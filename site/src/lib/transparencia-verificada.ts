/**
 * Índice de Transparência Verificada: o portal de cada Prefeitura e Câmara entrega mesmo os dados? Uma letra de A a
 * D por órgão, que vem de um índice de 0 a 100 (a média das quatro notas de cada tema); a barreira (captcha, login,
 * bloqueio de programas, CPF) põe o sinal "−", e pedir o CPF ainda desce uma letra. Também as notas e o aviso,
 * de pipeline/…/folha_municipal/indice_site.py (site/public/data/indicadores/transparencia-verificada.json).
 * Os dados vêm por tema: hoje só a folha dos políticos; cada tema novo entra na lista `temas` com as mesmas notas.
 * Usado por pages/transparencia-verificada.astro e pelo bloco da cidade (components/gasto/TransparenciaCidade.astro).
 */
import type { Cidade } from "./cidades";
import { letraDe } from "./transparencia-respostas";

/** As notas de um tema: [publica, emDia, formato, completo, índice do tema, "tce" quando a folha vem do Tribunal] */
export type NotasTema = [number | null, number | null, number | null, number | null, number | null, string,
  [number | null, string, string, string, number | null]?];
/** [uf, municipio, ibge, orgao (p|c), portal, índice, aviso (b|m|""), texto do aviso, notas de cada tema (null sem
 * dado), letra ("A", "B−", "" sem índice), barreiras ("cpf;captcha")] */
export type LinhaOrgao = [string, string, number | null, "p" | "c" | "g" | "a", string, number | null, "" | "b" | "m", string, (NotasTema | null)[], string, string];
export interface Tema { id: string; nome: string; pergunta: string }

export interface DocTransparencia {
  gerado: string;
  mesColeta: string;
  indice: number | null;
  /** quantos órgãos em cada letra, sem contar o sinal */
  letras: Record<string, number>;
  temas: Tema[];
  resumo: Record<string, number> & { barreiras: Record<string, number>; pntp: Record<string, number> };
  /** uf: [órgãos no mapa, órgãos que entregaram a folha, índice médio dos que entregaram] */
  ufs: Record<string, [number, number, number | null]>;
  colunas: string[];
  orgaos: LinhaOrgao[];
  /** o Governo ("g") e a Assembleia ("a") de cada estado, na mesma forma */
  estados?: LinhaOrgao[];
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
      if (l[3] === "p" || l[3] === "c") v[l[3]] = l;
      porIbge.set(l[2], v);
    }
  }
  const v = porIbge.get(Number(c.ibge));
  return { p: v?.p ?? null, c: v?.c ?? null };
}

export { COR_BARREIRA, COR_SEM_NOTA, estiloLetra, LETRAS, letraDe, MENOS } from "./transparencia-respostas";
export const barreirasDe = (l: LinhaOrgao | null) => (l?.[10] ? l[10].split(";") : []);

/** O Governo e a Assembleia de um estado. */
export function transparenciaDoEstado(uf: string): { g: LinhaOrgao | null; a: LinhaOrgao | null } {
  const ls = (docTransparencia?.estados ?? []).filter((l) => l[0] === uf);
  return { g: ls.find((l) => l[3] === "g") ?? null, a: ls.find((l) => l[3] === "a") ?? null };
}

/** O índice da cidade: a média dos índices da Prefeitura e da Câmara que têm nota. */
export function indiceDaCidade(p: LinhaOrgao | null, c: LinhaOrgao | null): number | null {
  const v = [p?.[5], c?.[5]].filter((x): x is number => typeof x === "number");
  return v.length ? Math.round(v.reduce((a, b) => a + b, 0) / v.length) : null;
}

/** A letra da cidade: a do índice da cidade, com as barreiras dos dois órgãos. */
export function letraDaCidade(p: LinhaOrgao | null, c: LinhaOrgao | null): string {
  return letraDe(indiceDaCidade(p, c), [...new Set([...barreirasDe(p), ...barreirasDe(c)])]);
}

export { PERGUNTAS, respostas, ROTULO } from "./transparencia-respostas";
