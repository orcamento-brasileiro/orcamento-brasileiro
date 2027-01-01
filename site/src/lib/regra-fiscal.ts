/**
 * A regra fiscal do governo federal (página /regra-fiscal), lida no build de pipeline/…/regra_fiscal.py:
 * limite de gasto, meta, descontos e gasto segurado, tirados de leis e dos relatórios bimestrais do governo
 * (fontes em docs/regra-fiscal.md). Valores em R$ milhões, como nas fontes. Sem o arquivo, vem null.
 */

/** [nome do gasto, valor em R$ milhões] */
export type Parcela = [string, number];

export interface AnoRegra {
  ano: number;
  /** "fechado": ano encerrado; "previsao": a última previsão do governo para o ano em andamento; "projeto": só projeto de lei */
  situacao: "fechado" | "previsao" | "projeto";
  /** limite de gasto do ano */
  limite: number;
  /** quanto o limite cresceu acima da inflação, em % */
  crescimento: number;
  /** quanto a arrecadação cresceu acima da inflação, em %: a base da conta do limite (falta quando o governo não publicou) */
  receita?: number;
  /** meta de resultado antes dos juros: positivo é sobra, negativo é falta */
  meta: number;
  /** [mínimo, máximo] que a lei aceita */
  faixa: [number, number];
  /** resultado do governo federal antes dos juros (Banco Central): negativo é falta */
  resultado?: number;
  /** gastos que a lei ou a Justiça mandou não contar na meta */
  descontos?: Parcela[];
  descontos_total?: number;
  /** gasto previsto no orçamento, sem os juros */
  orcado?: number;
  /** repasses obrigatórios a estados e prefeituras, fora do limite */
  repasses?: number;
  /** gasto dentro do limite */
  dentro?: number;
  /** os outros gastos fora do limite */
  fora?: Parcela[];
  fora_total?: number;
}
/** Um ano que já tem resultado ou previsão. */
export type AnoComResultado = AnoRegra & Required<Pick<AnoRegra, "resultado" | "descontos" | "descontos_total" | "orcado" | "repasses" | "dentro" | "fora" | "fora_total">>;

export interface Contencao {
  ano: number;
  relatorio: string;
  /** dia da publicação, "2026-11-25" */
  data: string;
  /** gasto segurado para caber no limite */
  bloqueio: number;
  /** gasto segurado para cumprir a meta */
  contingenciamento: number;
}

/** O máximo menor que vale nos anos em que a dívida sobe (Emenda Constitucional 143, art. 2º, § 2º). */
export interface Freio {
  emenda: string;
  url: string;
  /** dia da promulgação */
  data: string;
  /** o primeiro ano em que pode valer */
  desde: number;
  /** quanto o gasto pode crescer acima da inflação, no máximo, em % */
  teto: number;
  /** o orçamento de `desde` aprovado pelo Congresso: quanto ele deixou o gasto crescer, em %, e o relatório que diz isso */
  orcamento?: { data: string; url: string; crescimento: number; relatorio: string };
}

export interface ProjecaoDivida { feita_em: number; documento: string; url: string; anos: Record<string, number> }

export interface DocRegraFiscal {
  fonte: string;
  atualizado_em: string;
  relatorio: { titulo: string; data: string; url: string };
  regra: { lei: string; url: string; parcela: number; parcela_sem_meta: number; piso: number; teto: number; tolerancia_pib: number; freio?: Freio };
  anos: AnoRegra[];
  contencao: Contencao[];
  historico: { ano: number; marco: boolean; texto: string }[];
  /** quantas emendas à Constituição mudaram o teto de gastos antes de ele acabar */
  emendas_do_teto: number;
  /** dívida bruta do governo geral projetada pelo governo, em % do PIB, em dois anos seguidos */
  divida_projetada: { anterior: ProjecaoDivida; atual: ProjecaoDivida };
  fontes: { metas: string; orcamento_2027: string };
}

const arquivos = import.meta.glob<DocRegraFiscal>("../../public/data/federal/regra-fiscal.json", { eager: true, import: "default" });
export const docRegra: DocRegraFiscal | null = Object.values(arquivos)[0] ?? null;

export const temResultado = (a: AnoRegra): a is AnoComResultado => a.resultado !== undefined && a.descontos_total !== undefined;

/** O que conta para a meta: o resultado mais os descontos que a lei permite. */
export const paraAMeta = (a: AnoComResultado) => a.resultado + a.descontos_total;
/** A meta é cumprida quando o que conta para ela fica no mínimo da faixa ou acima dele. */
export const cumpriu = (a: AnoComResultado) => paraAMeta(a) >= a.faixa[0];
/** Quanto falta para o mínimo da faixa (zero se já está dentro). */
export const abaixoDoMinimo = (a: AnoComResultado) => Math.max(0, a.faixa[0] - paraAMeta(a));
/** Total de gasto segurado depois de um relatório. */
export const segurado = (c: Contencao) => c.bloqueio + c.contingenciamento;
/** De cada R$ 100 de gasto (sem os repasses), quantos ficam dentro do limite. */
export const parteDentro = (a: AnoComResultado) => a.dentro / (a.orcado - a.repasses);

const nf = (casas: number) => new Intl.NumberFormat("pt-BR", { minimumFractionDigits: casas, maximumFractionDigits: casas });
const nf0 = nf(0), nf1 = nf(1), nf2 = nf(2);

/** R$ milhões → "R$ 34 bi", "R$ 12,6 bi" (com `casas`), "R$ 2,39 tri" */
export function curto(milhoes: number, casas = 0): string {
  const a = Math.abs(milhoes);
  if (a >= 1e6) return `R$ ${nf2.format(a / 1e6)} tri`;
  return `R$ ${nf(casas).format(a / 1e3)} bi`;
}
/** R$ milhões → "R$ 34 bilhões", "R$ 12,6 bilhões" (com `casas`), "R$ 2,39 trilhões" */
export function extenso(milhoes: number, casas = 0): string {
  const a = Math.abs(milhoes);
  if (a >= 1e6) return `R$ ${nf2.format(a / 1e6)} trilhões`;
  const x = nf(casas).format(a / 1e3);
  return `R$ ${x} ${Number(x.replace(",", ".")) < 2 ? "bilhão" : "bilhões"}`;
}
/** "sobra de R$ 34 bilhões", "falta de R$ 13,5 bilhões", "zero" */
export function sobraOuFalta(milhoes: number, formato: (v: number, casas?: number) => string = extenso, casas = 0): string {
  if (Math.abs(milhoes) < 0.05) return "zero";
  return `${milhoes > 0 ? "sobra" : "falta"} de ${formato(milhoes, casas)}`;
}
export const porcento = (v: number, casas = 1) => `${nf(casas).format(v)}%`;
export const numero = { nf0, nf1, nf2 };

const MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"];
const ABREV = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];
/** "2026-11-25" → "novembro de 2026" */
export const mesDe = (data: string) => `${MESES[Number(data.slice(5, 7)) - 1]} de ${data.slice(0, 4)}`;
/** "2026-11-25" → "25 de novembro de 2026" */
export const diaDe = (data: string) => `${Number(data.slice(8, 10))} de ${mesDe(data)}`;
/** "2026-11-25" → "nov/26" */
export const mesCurtoDe = (data: string) => `${ABREV[Number(data.slice(5, 7)) - 1]}/${data.slice(2, 4)}`;
