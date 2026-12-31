/**
 * Índice de gestão municipal: a prefeitura cuida bem do dinheiro e cumpre o que a lei manda? Uma letra de A a D por
 * prefeitura, da média geométrica de três partes (contas, regras da lei e portal), com o "−" para quem descumpre uma
 * regra ou põe barreira no portal. Dados de pipeline/…/indice_gestao.py (`uv run indice-gestao site`):
 * - indice-gestao.json: o resumo, as medianas por estado e a lista das prefeituras (a página do índice busca no navegador);
 * - indice-gestao-cidades.json: o detalhe de cada prefeitura, lido só aqui, na montagem da página da cidade.
 * Usado por pages/indice-de-gestao.astro e pelo bloco da cidade (components/gasto/GestaoCidade.astro).
 */
import { percentual } from "./avisos";
import { LETRAS, MENOS, COR_SEM_NOTA } from "./transparencia-respostas";

/** [ibge, município, uf, índice (0–100), letra ("B−", "" sem letra), posição entre as com letra, contas, regras, portal] */
export type LinhaGestao = [number, string, string, number | null, string, number | null, number | null, number | null, number | null];

export interface ResumoGestao {
  prefeituras: number;
  com_letra: number;
  indice: number | null;
  letras: Record<string, number>;
  menos: number;
  menos_regra: number;
  menos_barreira: number;
  descumpriu: Record<string, number>;
  gastou_mais: number;
  sem_portal: number;
  quadro: {
    prefeituras: number; pessoas: number; comissao_mediana_fora_go: number | null; comissao_acima_30: number;
    comissao_acima_30_go: number; temporarios_acima_50: number; parcial: number;
  };
}

export interface DocGestao {
  gerado: string;
  anoContas: number;
  mesPortal: string;
  resumo: ResumoGestao;
  /** uf: [prefeituras com letra, índice, contas, regras, portal] (medianas de 0 a 100) */
  ufs: Record<string, [number, number | null, number | null, number | null, number | null]>;
  colunas: string[];
  lista: LinhaGestao[];
}

export interface QuadroPessoal {
  mes: string;
  ativos: number;
  /** [concursados, em cargo de comissão, dos quais concursados, temporários, CLT, outros] */
  vinculos: [number, number, number, number, number, number];
  /** a folha do mês × 13 ÷ o gasto com pessoal declarado (null se não dá para dizer) */
  folha: number | null;
  parcial: boolean;
  acima_prefeito: number | null;
  /** quantos de cada 100 ativos entraram nos últimos 12 meses */
  admitidos: number | null;
}

export interface CidadeGestao {
  /** "" | "contas-inconsistentes" | "contas-nao-entregues" | "sem-contas" */
  marca: string;
  descumpriu: string[];
  barreiras: string[];
  /** [gasto do dia a dia, salários, obras, caixa livre, dívida], em R$ de cada R$ 100 */
  contas: (number | null)[] | null;
  notasContas: (number | null)[] | null;
  /** [educação %, saúde %, pessoal LRF %, previdência (A–D, "inss"), DCA, prazo RREO, prazo DCA, prazo RGF, acertos] */
  regras: [number | null, number | null, number | null, string, string, number | null, number | null, number | null, number | null] | null;
  /** [[publica, em dia, formato, completo], fatos da folha, aviso (b|m|""), texto do aviso] */
  portal: [(number | null)[] | null, [number | null, string, string, string, number | null] | null, string, string] | null;
  quadro: QuadroPessoal | null;
}

const arquivos = import.meta.glob<DocGestao>("../../public/data/indicadores/indice-gestao.json", { eager: true, import: "default" });
export const docGestao: DocGestao | null = Object.values(arquivos)[0] ?? null;
const arquivosCidades = import.meta.glob<{ anoContas: number; cidades: Record<string, CidadeGestao> }>(
  "../../public/data/indicadores/indice-gestao-cidades.json", { eager: true, import: "default" });
const docCidadesGestao = Object.values(arquivosCidades)[0] ?? null;

let porIbge: Map<number, LinhaGestao> | null = null;

/** O percentual dos impostos que não dá para ler como foi declarado: fração, zero, negativo ou mais de 100% (percentual, em lib/avisos.ts). */
export const semSentido = (v: number | null): boolean => v !== null && percentual(v) !== v;

/** A linha e o detalhe de uma prefeitura (null se ela não está no índice). */
export function gestaoDe(ibge: number): { linha: LinhaGestao | null; det: CidadeGestao | null } {
  if (!docGestao) return { linha: null, det: null };
  if (!porIbge) porIbge = new Map(docGestao.lista.map((l) => [l[0], l]));
  return { linha: porIbge.get(ibge) ?? null, det: docCidadesGestao?.cidades[String(ibge)] ?? null };
}

/** A letra de um índice de 0 a 100, sem o sinal: os mesmos degraus da transparência (90, 75, 50). */
export const letraDoIndice = (v: number | null) => (v === null ? "" : LETRAS.find((f) => v >= f.de)!.l);

/** A cor e a cor do texto do selo ("B−" usa a de "B"). */
export function estiloGestao(letra: string): string {
  const f = LETRAS.find((x) => x.l === letra.replace(MENOS, ""));
  return f ? `--cor:${f.cor};--tx:${f.tx}` : `--cor:${COR_SEM_NOTA};--tx:#191919`;
}

export { LETRAS, MENOS, COR_SEM_NOTA };

/** As 26 capitais com prefeitura (Brasília é o Distrito Federal), o grupo que a página mostra antes da busca. */
export const CAPITAIS = [1100205, 1302603, 1200401, 5002704, 1600303, 1400100, 5103403, 1721000, 3550308, 2211001,
  3304557, 1501402, 5208707, 2927408, 4205407, 2111300, 2704302, 4314902, 4106902, 3106200, 2304400, 2611606, 2507507,
  2800308, 2408102, 3205309];

const MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"];
/** "2026-12" → "dezembro de 2026" */
export const mesExtenso = (aaaamm: string) => (aaaamm ? `${MESES[Number(aaaamm.slice(5, 7)) - 1]} de ${aaaamm.slice(0, 4)}` : "");

/** Como a prefeitura ficou em cada regra da lei que tem resposta certa; "falta" é o número que ela não declarou, e "erro", o que não faz sentido (nos mínimos, semSentido; nos salários, menos que zero). */
export type SituacaoRegra = "ok" | "nao" | "parte" | "falta" | "erro";
export function situacaoDasRegras(g: NonNullable<CidadeGestao["regras"]>): Record<"educacao" | "saude" | "salarios" | "contas" | "relatorios", SituacaoRegra | null> {
  const minimo = (v: number | null, piso: number): SituacaoRegra => (v === null ? "falta" : semSentido(v) ? "erro" : v >= piso ? "ok" : "nao");
  const prazos = [g[5], g[7]].filter((v): v is number => v !== null);
  return {
    educacao: minimo(g[0], 25), saude: minimo(g[1], 15), salarios: g[2] === null ? "falta" : g[2] < 0 ? "erro" : g[2] <= 54 ? "ok" : "nao",
    contas: g[4] === "nao-entregue" ? "nao" : g[4] === "inconsistente" || g[6] === 0 ? "parte" : "ok",
    relatorios: !prazos.length ? null : prazos.every((v) => v >= 1) ? "ok" : prazos.every((v) => v <= 0) ? "nao" : "parte",
  };
}
