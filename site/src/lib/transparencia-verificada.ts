/**
 * Índice de Transparência Verificada: o portal de cada Prefeitura e Câmara entrega mesmo os dados? Uma letra de A a
 * D por órgão, que vem de um índice de 0 a 100 (a média das quatro notas de cada tema); a barreira (captcha, login,
 * bloqueio de programas, CPF) põe o sinal "−", e pedir o CPF ainda desce uma letra. Também as notas e o aviso,
 * de pipeline/…/folha_municipal/indice_site.py (site/public/data/indicadores/transparencia-verificada.json).
 * Os dados vêm por tema: hoje só a folha dos políticos; cada tema novo entra na lista `temas` com as mesmas notas.
 * Usado por pages/transparencia-verificada.astro e pelo bloco da cidade (components/gasto/TransparenciaCidade.astro).
 */
import type { Cidade } from "./cidades";

/** As notas de um tema: [publica, emDia, formato, completo, índice do tema, "tce" quando a folha vem do Tribunal] */
export type NotasTema = [number | null, number | null, number | null, number | null, number | null, string,
  [number | null, string, string, string, number | null]?];
/** [uf, municipio, ibge, orgao (p|c), portal, índice, aviso (b|m|""), texto do aviso, notas de cada tema (null sem
 * dado), letra ("A", "B−", "" sem índice), barreiras ("cpf;captcha")] */
export type LinhaOrgao = [string, string, number | null, "p" | "c", string, number | null, "" | "b" | "m", string, (NotasTema | null)[], string, string];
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

/** As letras: a mesma regra de indice_site.py (letra), com a cor do mapa. */
export const LETRAS = [
  { l: "A", de: 90, nome: "90 a 100 pontos", cor: "#0a4a29", tx: "#ffffff" },
  { l: "B", de: 75, nome: "75 a 89", cor: "#3d8f5f", tx: "#ffffff" },
  { l: "C", de: 50, nome: "50 a 74", cor: "#9fd0b0", tx: "#191919" },
  { l: "D", de: 0, nome: "abaixo de 50", cor: "#d8ecdd", tx: "#191919" },
] as const;
export const MENOS = "−";
export const COR_BARREIRA = "#a8461f";
/** A letra de um índice: qualquer barreira põe o "−"; pedir o CPF também desce uma letra. "" sem índice. */
export function letraDe(indice: number | null, barreiras: string[]): string {
  if (indice === null) return "";
  let i = LETRAS.findIndex((f) => indice >= f.de);
  if (barreiras.includes("cpf")) i = Math.min(i + 1, LETRAS.length - 1);
  return LETRAS[i].l + (barreiras.length ? MENOS : "");
}
/** A cor e a cor do texto do selo de uma letra ("B−" usa a de "B"). */
export function estiloLetra(letra: string): string {
  const f = LETRAS.find((x) => x.l === letra.replace(MENOS, ""));
  return f ? `--cor:${f.cor};--tx:${f.tx}` : `--cor:${COR_SEM_NOTA};--tx:#191919`;
}
export const barreirasDe = (l: LinhaOrgao | null) => (l?.[10] ? l[10].split(";") : []);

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

export const COR_SEM_NOTA = "#d9d1bf";
