/**
 * Obras paradas: as obras com dinheiro federal que o TCU considera paralisadas (Painel de Obras Paralisadas),
 * por cidade e estado. Gerado por pipeline/…/obras_paradas.py a partir das tabelas exportadas do painel;
 * lido no build. Sem o arquivo, tudo vem null.
 */
import { NOMES_UF, type Cidade } from "./cidades";
import { moedaExtenso } from "./formato";

/** [n.º de obras, valor previsto, valor liberado] */
type Soma = [number, number, number];
/** [número do convênio, ano da assinatura, fim do prazo (AAAA-MM-DD), situação do convênio, valor global,
 *  desembolsado, saldo em conta] */
type ConvenioBruto = [string, number | null, string | null, string | null, number, number, number];
/** [nome, base, quem paga, instrumento, % feito, previsto, liberado, causa, situação no órgão, desde, setor,
 *  quis repactuar (0/1), convênio do Transferegov ou null, (local, ibge)] */
type ObraBruta = [string, string, string, string | null, number | null, number, number, string | null, string | null,
  string, string, number, ConvenioBruto | null, string?, (number | null)?];
/** [obras com convênio, valor global, desembolsado, saldo em conta] */
type SomaTg = [number, number, number, number];
/** [obras em andamento (em execução + paradas), previsto, liberado, quantas paradas, previsto das paradas] */
type SomaAndamento = [number, number, number, number, number];
/** [nome, quem paga, setor, % feito, previsto, liberado, local, ibge, parada (0/1), PAC ou null] */
type AndamentoBruta = [string, string, string, number | null, number, number, string | null, number | null, number, string | null];

interface DocObras {
  data_base: string;
  datas: string[];
  fonte: string;
  url: string;
  bases: Record<string, string>;
  brasil: {
    total: Soma;
    ativas: number;
    /** A lista inteira (em execução + paradas); cópias de referência antigas não têm. */
    andamento?: {
      total: SomaAndamento;
      setor: [string, ...SomaAndamento][];
      quem_paga: [string, ...SomaAndamento][];
      uf: Record<string, SomaAndamento>;
      maiores: AndamentoBruta[];
    };
    cidades_com_obra: number;
    sem_cidade: Soma;
    quem_paga: [string, ...Soma][];
    base: [string, ...Soma][];
    setor: [string, ...Soma][];
    causa: [string, ...Soma][];
    sem_causa: number;
    origem: [string, ...Soma][];
    desde: [string, ...Soma][];
    pacto: Soma;
    maiores: ObraBruta[];
    uf: Record<string, [...Soma, number]>;
    historico: { data: string; paralisadas: number; em_execucao: number; previsto: number; liberado: number }[];
    destino: { de: string; total: number; situacoes: [string, number][] } | null;
    transferegov?: { data: string | null; fonte: string; url: string; total: SomaTg; maiores_saldo: ObraBruta[] };
  };
  uf: Record<string, {
    total: Soma;
    ativas: number;
    cidades_com_obra: number;
    cidades: [string, ...Soma][];
    quem_paga: [string, ...Soma][];
    maiores: ObraBruta[];
    sem_cidade: ObraBruta[];
    transferegov?: SomaTg;
  }>;
  /** ibge → [n.º, previsto, liberado, obras ativas (em execução + paradas), obras] */
  mun: Record<string, [...Soma, number, ObraBruta[]]>;
}

const arquivos = import.meta.glob<DocObras>("../../public/data/obras-paradas/obras-paradas.json", { import: "default" });
let doc: Promise<DocObras | null> | null = null;
export const docObrasParadas = () => (doc ??= Object.values(arquivos)[0]?.() ?? Promise.resolve(null));

const MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"];
/** "2026-04" → "abril de 2026" */
export const mesAno = (d: string) => `${MESES[Number(d.slice(5, 7)) - 1]} de ${d.slice(0, 4)}`;
/** "2026-04" → "abr/2026" */
export const mesAnoCurto = (d: string) => `${MESES[Number(d.slice(5, 7)) - 1].slice(0, 3)}/${d.slice(0, 4)}`;

/** Situações do órgão que dizem a mesma coisa que o TCU: não vale repetir ao lado da obra. */
const MESMA_SITUACAO = /^(paralisad[ao]|obra paralisada)$/i;

/** O convênio da obra no Transferegov (Caixa, Funasa, parte do FNDE), com os valores do dia da carga. */
export interface Convenio {
  numero: string;
  assinado: number | null;
  /** Fim do prazo do convênio (AAAA-MM-DD). */
  prazo: string | null;
  situacao: string | null;
  global: number;
  /** O que a União já depositou na conta da obra. */
  depositado: number;
  /** O que está na conta agora (inclui contrapartida e rendimentos). */
  naConta: number;
}

export interface Obra {
  nome: string;
  /** Quem acompanha a obra (a base de onde o TCU tirou a linha), já por extenso. */
  base: string;
  quemPaga: string;
  instrumento: string | null;
  feito: number | null;
  previsto: number;
  liberado: number;
  causa: string | null;
  /** A situação que o órgão informa, quando é diferente de "paralisada". */
  noOrgao: string | null;
  desde: string;
  setor: string;
  repactuar: boolean;
  convenio: Convenio | null;
  local: string | null;
  ibge: number | null;
}

const obra = (o: ObraBruta, bases: Record<string, string>): Obra => ({
  nome: o[0],
  base: bases[o[1]] ?? o[1],
  quemPaga: o[2],
  instrumento: o[3],
  feito: o[4],
  previsto: o[5],
  liberado: o[6],
  causa: o[7],
  noOrgao: o[8] && !MESMA_SITUACAO.test(o[8]) ? o[8] : null,
  desde: o[9],
  setor: o[10],
  repactuar: o[11] === 1,
  convenio: o[12]
    ? { numero: o[12][0], assinado: o[12][1], prazo: o[12][2], situacao: o[12][3], global: o[12][4], depositado: o[12][5], naConta: o[12][6] }
    : null,
  local: o[13] ?? null,
  ibge: o[14] ?? null,
});

/** Totais do Transferegov de uma lista de obras (cada convênio uma vez). */
export function somaConvenios(obras: Obra[]): { n: number; depositado: number; naConta: number } {
  const vistos = new Set<string>();
  let depositado = 0, naConta = 0;
  for (const o of obras) {
    if (!o.convenio || vistos.has(o.convenio.numero)) continue;
    vistos.add(o.convenio.numero);
    depositado += o.convenio.depositado;
    naConta += o.convenio.naConta;
  }
  return { n: vistos.size, depositado, naConta };
}

export interface InfoTransferegov { data: string | null; url: string; n: number; global: number; depositado: number; naConta: number }

/** "2026-11-23" → "23/11/2026" */
export const dataBr = (d: string | null) => (d ? d.split("-").reverse().join("/") : "");

export interface Contagem { nome: string; n: number; previsto: number; liberado: number }
const contagem = ([nome, n, previsto, liberado]: [string, ...Soma]): Contagem => ({ nome, n, previsto, liberado });

interface Comum {
  dataBase: string;
  datas: string[];
  fonte: string;
  url: string;
  /** Data dos arquivos do Transferegov e o total no Brasil; null se a carga não ligou ao Transferegov. */
  transferegov: InfoTransferegov | null;
}
const comum = (d: DocObras): Comum => {
  const t = d.brasil.transferegov;
  return {
    dataBase: d.data_base, datas: d.datas, fonte: d.fonte, url: d.url,
    transferegov: t ? { data: t.data, url: t.url, n: t.total[0], global: t.total[1], depositado: t.total[2], naConta: t.total[3] } : null,
  };
};

/** O código de Brasília no IBGE, com que o TCU registra as obras do DF. */
const BRASILIA = "5300108";

/**
 * O que a lista registra só como "DF", sem cidade. Os órgãos federais têm sede em Brasília e lançam nela contratos de
 * outros lugares: não entram na conta de Brasília, e a página diz quantos são. null fora do DF ou quando não há nenhum.
 */
export function notaSoDF(obras: Obra[]): string | null {
  if (!obras.length) return null;
  const um = obras.length === 1, soma = moedaExtenso(obras.reduce((s, o) => s + o.previsto, 0));
  const rios = obras.every((o) => /dragagem/i.test(o.nome) && /amazonas|solim[õo]es/i.test(o.nome));
  return `A lista do TCU tem ${um ? "mais um contrato registrado" : `mais ${obras.length} contratos registrados`} só como “DF”, sem a cidade, de ${soma}${um ? "" : " somados"}. ${rios
    ? `${um ? "É dragagem de rio" : "São dragagens de rios"} no Amazonas, que o DNIT registra no endereço da sede dele, em Brasília, e por isso não ${um ? "entra" : "entram"} nesta conta.`
    : `${um ? "Não entra" : "Não entram"} nesta conta: os órgãos federais têm sede em Brasília e registram aqui contratos que podem ser de outros lugares.`}`;
}

export interface ObrasCidade extends Comum {
  n: number;
  previsto: number;
  liberado: number;
  /** Obras federais ativas na cidade (em execução + paradas), na mesma lista do TCU. */
  ativas: number;
  obras: Obra[];
  /** Só no DF: o que a lista registra como "DF", sem cidade, e fica fora da conta. */
  soDF: Obra[];
}

/** As obras paradas de uma cidade. null sem o arquivo; n = 0 quando a cidade não tem nenhuma na lista. */
export async function obrasNaCidade(c: Pick<Cidade, "ibge">): Promise<ObrasCidade | null> {
  const d = await docObrasParadas();
  if (!d) return null;
  const ehDF = c.ibge === 53, m = d.mun[ehDF ? BRASILIA : String(c.ibge)];
  const soDF = ehDF ? (d.uf.DF?.sem_cidade ?? []).map((o) => obra(o, d.bases)) : [];
  if (!m) return { ...comum(d), n: 0, previsto: 0, liberado: 0, ativas: 0, obras: [], soDF };
  return { ...comum(d), n: m[0], previsto: m[1], liberado: m[2], ativas: m[3], obras: m[4].map((o) => obra(o, d.bases)), soDF };
}

export interface ObrasEstado extends Comum {
  n: number;
  previsto: number;
  liberado: number;
  ativas: number;
  cidadesComObra: number;
  cidades: { ibge: number; n: number; previsto: number; liberado: number }[];
  quemPaga: Contagem[];
  maiores: Obra[];
  semCidade: Obra[];
  /** Obras do estado ligadas a um convênio do Transferegov, e o que a União depositou e o que está na conta. */
  convenios: { n: number; depositado: number; naConta: number } | null;
  /** Só no DF: o que a lista registra como "DF", sem cidade, e fica fora da conta (semCidade vem vazia). */
  soDF: Obra[];
}

export async function obrasNoEstado(uf: string): Promise<ObrasEstado | null> {
  const d = await docObrasParadas();
  const e = d?.uf[uf];
  if (!d) return null;
  // Brasília é cidade e estado: as duas páginas contam as mesmas obras, as que têm Brasília como lugar.
  if (uf === "DF") {
    const { obras, soDF, ...b } = (await obrasNaCidade({ ibge: 53 }))!;
    const quem = new Map<string, Contagem>();
    for (const o of obras) {
      const q = quem.get(o.quemPaga) ?? { nome: o.quemPaga, n: 0, previsto: 0, liberado: 0 };
      quem.set(o.quemPaga, { ...q, n: q.n + 1, previsto: q.previsto + o.previsto, liberado: q.liberado + o.liberado });
    }
    const conv = somaConvenios(obras);
    return {
      ...b, soDF, cidadesComObra: b.n > 0 ? 1 : 0, cidades: [], semCidade: [],
      quemPaga: [...quem.values()].sort((x, y) => y.n - x.n || y.previsto - x.previsto),
      maiores: [...obras].sort((x, y) => y.previsto - x.previsto), convenios: conv.n > 0 ? conv : null,
    };
  }
  if (!e) return { ...comum(d), n: 0, previsto: 0, liberado: 0, ativas: 0, cidadesComObra: 0, cidades: [], quemPaga: [], maiores: [], semCidade: [], convenios: null, soDF: [] };
  return {
    ...comum(d),
    n: e.total[0],
    previsto: e.total[1],
    liberado: e.total[2],
    ativas: e.ativas,
    cidadesComObra: e.cidades_com_obra,
    cidades: e.cidades.map(([ibge, n, previsto, liberado]) => ({ ibge: Number(ibge), n, previsto, liberado })),
    quemPaga: e.quem_paga.map(contagem),
    maiores: e.maiores.map((o) => obra(o, d.bases)),
    semCidade: e.sem_cidade.map((o) => obra(o, d.bases)),
    convenios: e.transferegov ? { n: e.transferegov[0], depositado: e.transferegov[2], naConta: e.transferegov[3] } : null,
    soDF: [],
  };
}

export interface ObrasBrasil extends Comum {
  n: number;
  previsto: number;
  liberado: number;
  ativas: number;
  cidadesComObra: number;
  semCidade: Contagem;
  quemPaga: Contagem[];
  setor: Contagem[];
  causa: Contagem[];
  semCausa: number;
  noOrgao: Contagem[];
  desde: Contagem[];
  repactuar: Contagem;
  maiores: Obra[];
  estados: { uf: string; nome: string; n: number; previsto: number; liberado: number; ativas: number }[];
  historico: DocObras["brasil"]["historico"];
  destino: DocObras["brasil"]["destino"];
  /** As obras com mais dinheiro parado na conta do convênio. */
  maioresSaldo: Obra[];
}

export async function obrasNoBrasil(): Promise<ObrasBrasil | null> {
  const d = await docObrasParadas();
  if (!d) return null;
  const b = d.brasil;
  return {
    ...comum(d),
    n: b.total[0],
    previsto: b.total[1],
    liberado: b.total[2],
    ativas: b.ativas,
    cidadesComObra: b.cidades_com_obra,
    semCidade: contagem(["", ...b.sem_cidade]),
    quemPaga: b.quem_paga.map(contagem),
    setor: b.setor.map(contagem),
    causa: b.causa.map(contagem),
    semCausa: b.sem_causa,
    noOrgao: b.origem.map(contagem),
    desde: b.desde.map(contagem),
    repactuar: contagem(["", ...b.pacto]),
    maiores: b.maiores.map((o) => obra(o, d.bases)),
    estados: Object.entries(b.uf)
      .map(([uf, [n, previsto, liberado, ativas]]) => ({ uf, nome: NOMES_UF[uf] ?? uf, n, previsto, liberado, ativas }))
      .sort((a, b) => b.n - a.n),
    historico: b.historico,
    destino: b.destino,
    maioresSaldo: (b.transferegov?.maiores_saldo ?? []).map((o) => obra(o, d.bases)),
  };
}

/** Uma linha da lista inteira (em execução + paradas): um tipo de obra, um órgão ou um estado. */
export interface LinhaAndamento { nome: string; n: number; previsto: number; liberado: number; paradas: number; previstoParadas: number }
const linhaAndamento = ([nome, n, previsto, liberado, paradas, previstoParadas]: [string, ...SomaAndamento]): LinhaAndamento =>
  ({ nome, n, previsto, liberado, paradas, previstoParadas });

export interface ObraEmAndamento {
  nome: string;
  quemPaga: string;
  setor: string;
  feito: number | null;
  previsto: number;
  liberado: number;
  local: string | null;
  ibge: number | null;
  parada: boolean;
  /** "Novo PAC" ou "PAC (legado)", quando a obra é do PAC. */
  pac: string | null;
}

export interface ObrasAndamento extends Comum, Omit<LinhaAndamento, "nome"> {
  setor: LinhaAndamento[];
  quemPaga: LinhaAndamento[];
  estados: (LinhaAndamento & { uf: string })[];
  maiores: ObraEmAndamento[];
}

/** O setor que o TCU usa quando não classificou a obra. */
export const SEM_SETOR = "Não identificado";

/** Todas as obras federais em andamento na lista do TCU (em execução + paradas). null sem o arquivo ou sem o bloco. */
export async function obrasEmAndamento(): Promise<ObrasAndamento | null> {
  const d = await docObrasParadas();
  const a = d?.brasil.andamento;
  if (!d || !a) return null;
  const { nome: _, ...total } = linhaAndamento(["", ...a.total]);
  return {
    ...comum(d),
    ...total,
    setor: a.setor.map(linhaAndamento),
    quemPaga: a.quem_paga.map(linhaAndamento),
    estados: Object.entries(a.uf)
      .map(([uf, s]) => ({ uf, ...linhaAndamento([NOMES_UF[uf] ?? uf, ...s]) }))
      .sort((x, y) => y.previsto - x.previsto),
    maiores: a.maiores.map((o) => ({
      nome: o[0], quemPaga: o[1], setor: o[2], feito: o[3], previsto: o[4], liberado: o[5], local: o[6], ibge: o[7],
      parada: o[8] === 1, pac: o[9],
    })),
  };
}
