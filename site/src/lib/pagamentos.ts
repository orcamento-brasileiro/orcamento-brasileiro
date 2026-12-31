/**
 * Para quem cada prefeitura pagou no ano: os empenhos que o Tribunal de Contas do estado publica
 * (por enquanto PB, AC, SC, PE, AM, TO, SP, CE, ES, MG, PR, RS, RJ e MT, e GO pelos portais das prefeituras; pipeline/…/pagamentos.py e os
 * coletores de cada estado, como pagamentos_qlik.py, pagamentos_tcepe.py e pagamentos_mt.py).
 * Um arquivo por estado: pagamentos.json (PB) e pagamentos-{uf}.json. Lido no build; sem arquivo, tudo vem null.
 */
import { docCidades, type Cidade } from "./cidades";

interface DocPagamentos {
  fonte: string;
  ano: number;
  uf: string;
  /** Rótulo de cada posição de "tipos": fornecedores, pessoas físicas, folha, previdência, dívida e bancos, outros órgãos. */
  tipos: string[];
  /** Que unidades do município entram no total ("a prefeitura, a Câmara e…"), quando o estado diz; senão, o texto padrão. */
  entra?: string;
  mun: Record<string, {
    /** Quando a cidade tem fonte ou unidades diferentes das do estado (a capital de SP, pelo TCM-SP). */
    fonte?: string; entra?: string;
    pago: number; empenhado: number; n: number; tipos: number[]; intra: number;
    pessoas: number; empresas: number;
    /** [nome, CNPJ, pago, empenhos] dos maiores fornecedores */
    credores: [string, string, number, number][];
    /** De onde veio o dinheiro de cada pagamento, na ordem de DocPagamentos.fontes (SP e os estados cujo tribunal publica a fonte). */
    fontes?: number[];
    /** [nome, CNPJ, pago com emenda federal ou estadual] */
    deEmenda?: [string, string, number][];
    /** Pago a fornecedores por modalidade, na ordem de DocPagamentos.modalidades (SP, menos a capital). */
    modalidades?: number[];
    /** [nome, CNPJ, por dispensa, por inexigibilidade] */
    semLicitacao?: [string, string, number, number][];
  }>;
  /** Rótulos de "fontes" e "modalidades", na ordem do arquivo (pipeline/…/pagamentos_sp.py: FONTES e MODALIDADES). */
  fontes?: string[];
  modalidades?: string[];
}
const arquivos = import.meta.glob<DocPagamentos>("../../public/data/indicadores/pagamentos*.json", { eager: true, import: "default" });
const docs = Object.values(arquivos);
/** Estados com o arquivo de pagamentos no build (PB, AC, SC, PE…). */
export const ufsComPagamentos = (): string[] => docs.map((d) => d.uf.toUpperCase());

export interface Credor { nome: string; cnpj: string; pago: number; empenhos: number }
export interface Pagamentos {
  fonte: string;
  ano: number;
  /** Que unidades do município entram no total, quando o arquivo diz (SP); null usa o texto padrão. */
  entra: string | null;
  /** Tudo o que foi pago no ano, sem as operações entre unidades do próprio município. */
  pago: number;
  /** Operações entre unidades do município (a prefeitura pagando o próprio instituto de previdência). */
  intra: number;
  fornecedores: number;
  nFornecedores: number;
  pessoas: { n: number; valor: number };
  /** Folha, previdência, dívida e bancos, outros órgãos públicos: o que não é fornecedor. */
  outros: { folha: number; previdencia: number; divida: number; orgaos: number; total: number };
  credores: Credor[];
  /** Fatia dos 5 maiores no que foi pago a fornecedores. */
  cinco: number;
}

export function pagamentosDe(c: Cidade): Pagamentos | null {
  const doc = docs.find((d) => d.mun[String(c.ibge)]);
  const v = doc?.mun[String(c.ibge)];
  if (!doc || !v || !v.pago) return null;
  const [fornecedores, pessoas, folha, previdencia, divida, orgaos] = v.tipos;
  const credores = v.credores.map(([nome, cnpj, pago, empenhos]) => ({ nome, cnpj, pago, empenhos }));
  const cinco = fornecedores ? credores.slice(0, 5).reduce((s, x) => s + x.pago, 0) / fornecedores : 0;
  return {
    fonte: v.fonte ?? doc.fonte, ano: doc.ano, entra: v.entra ?? doc.entra ?? null, pago: v.pago, intra: v.intra, fornecedores, nFornecedores: v.empresas,
    pessoas: { n: v.pessoas, valor: pessoas },
    outros: { folha, previdencia, divida, orgaos, total: folha + previdencia + divida + orgaos },
    credores, cinco,
  };
}

// ---------------------------------------------------------------- de onde veio o dinheiro e se houve licitação (SP)

/** A mediana de `valor` entre as cidades do mesmo arquivo (estado) e da mesma faixa de população; null com menos de 5. */
function comumNaFaixa(doc: DocPagamentos, c: Cidade, valor: (v: DocPagamentos["mun"][string], doc: DocPagamentos) => number | null): { valor: number; n: number } | null {
  if (c.faixa === undefined || !docCidades) return null;
  const faixa = new Map(docCidades.cidades.map((x) => [String(x.ibge), x.faixa]));
  const vs = Object.entries(doc.mun)
    .filter(([ibge]) => faixa.get(ibge) === c.faixa)
    .map(([, v]) => valor(v, doc))
    .filter((x): x is number => x !== null && Number.isFinite(x))
    .sort((a, b) => a - b);
  if (vs.length < 5) return null;
  const m = vs.length >> 1;
  return { valor: vs.length % 2 ? vs[m] : (vs[m - 1] + vs[m]) / 2, n: vs.length };
}

const posicao = (rotulos: string[] | undefined, inicio: string) => rotulos?.findIndex((r) => r.startsWith(inicio)) ?? -1;
const em = (lista: number[], i: number) => (i >= 0 ? lista[i] ?? 0 : 0);

export interface OrigemDoDinheiro {
  fonte: string;
  ano: number;
  pago: number;
  /** O caixa da prefeitura inclui as emendas dos vereadores (dinheiro dela, indicado pela Câmara), que vêm à parte em `vereadores`. */
  caixa: number; vereadores: number; fundeb: number; uniao: number; estado: number;
  emendasFederais: number; emendasEstaduais: number; emprestimos: number; outras: number;
  /** Fornecedores que receberam dinheiro de emenda federal ou estadual. */
  deEmenda: { nome: string; cnpj: string; valor: number }[];
  /** Fatia do caixa da prefeitura no que foi pago: mediana das cidades do estado na mesma faixa de população. */
  comum: { valor: number; n: number } | null;
}

function partesDaOrigem(v: DocPagamentos["mun"][string], doc: DocPagamentos) {
  const f = v.fontes ?? [];
  const i = (s: string) => em(f, posicao(doc.fontes, s));
  const vereadores = i("Emendas dos vereadores");
  return {
    caixa: i("Da própria prefeitura") + vereadores, vereadores, fundeb: i("Fundeb"), uniao: i("Do governo federal"), estado: i("Do governo do estado"),
    emendasFederais: i("Emendas de deputados federais"), emendasEstaduais: i("Emendas de deputados estaduais"), emprestimos: i("Empréstimos"), outras: i("Outras"),
  };
}

export function origemDoDinheiroDe(c: Cidade): OrigemDoDinheiro | null {
  const doc = docs.find((d) => d.mun[String(c.ibge)]);
  const v = doc?.mun[String(c.ibge)];
  // Sem os rótulos no arquivo, o estado tem a fonte de cada cidade mas a marcação não passou na conferência com o
  // Portal da Transparência (pipeline/…/fonte_recurso.py, NO_SITE): o bloco não aparece.
  if (!doc || !doc.fontes || !v?.fontes || !v.pago) return null;
  return {
    fonte: v.fonte ?? doc.fonte, ano: doc.ano, pago: v.pago, ...partesDaOrigem(v, doc),
    deEmenda: (v.deEmenda ?? []).map(([nome, cnpj, valor]) => ({ nome, cnpj, valor })),
    comum: comumNaFaixa(doc, c, (x, d) => (x.fontes && x.pago ? partesDaOrigem(x, d).caixa / x.pago : null)),
  };
}

export interface Licitacao {
  fonte: string;
  ano: number;
  /** Tudo o que foi pago a fornecedores (empresas e entidades), a soma das modalidades. */
  fornecedores: number;
  pregao: number; concorrencia: number; outrasLicitacoes: number; dispensa: number; inexigivel: number; naoInformado: number;
  /** Os fornecedores que mais receberam por dispensa ou inexigibilidade. */
  semLicitacao: { nome: string; cnpj: string; dispensa: number; inexigivel: number }[];
  /** Fatia sem licitação (dispensa + inexigibilidade) no que foi pago a fornecedores: mediana da faixa no estado. */
  comum: { valor: number; n: number } | null;
}

function partesDaLicitacao(v: DocPagamentos["mun"][string], doc: DocPagamentos) {
  const m = v.modalidades ?? [];
  const i = (s: string) => em(m, posicao(doc.modalidades, s));
  return {
    fornecedores: m.reduce((s, x) => s + x, 0), pregao: i("Pregão"), concorrencia: i("Concorrência"), outrasLicitacoes: i("Outras licitações"),
    dispensa: i("Dispensa"), inexigivel: i("Inexigibilidade"), naoInformado: i("Outros caminhos"),
  };
}

export function licitacaoDe(c: Cidade): Licitacao | null {
  const doc = docs.find((d) => d.mun[String(c.ibge)]);
  const v = doc?.mun[String(c.ibge)];
  if (!doc || !v?.modalidades) return null;
  const partes = partesDaLicitacao(v, doc);
  if (!partes.fornecedores) return null;
  return {
    fonte: v.fonte ?? doc.fonte, ano: doc.ano, ...partes,
    semLicitacao: (v.semLicitacao ?? []).map(([nome, cnpj, dispensa, inexigivel]) => ({ nome, cnpj, dispensa, inexigivel })),
    comum: comumNaFaixa(doc, c, (x, d) => {
      const p = x.modalidades ? partesDaLicitacao(x, d) : null;
      return p?.fornecedores ? (p.dispensa + p.inexigivel) / p.fornecedores : null;
    }),
  };
}

/** "R$ 3" de cada R$ 100 (fatia entre 0 e 1); "menos de R$ 1" quando arredonda para zero sem ser zero. */
export function deCada100(fatia: number): string {
  const r = Math.round(fatia * 100);
  if (r === 0) return fatia > 0 ? "menos de R$ 1" : "R$ 0";
  return `R$ ${r}`;
}

/** Cem quadradinhos repartidos pelas fatias, pelo método do maior resto (a soma dá sempre 100). */
export function cemQuadrados(fatias: number[]): number[] {
  const total = fatias.reduce((s, x) => s + x, 0) || 1;
  const bruto = fatias.map((x) => (x / total) * 100);
  const n = bruto.map(Math.floor);
  const faltam = 100 - n.reduce((s, x) => s + x, 0);
  bruto.map((x, i) => [x - Math.floor(x), i] as const).sort((a, b) => b[0] - a[0]).slice(0, faltam).forEach(([, i]) => n[i]++);
  return n;
}
