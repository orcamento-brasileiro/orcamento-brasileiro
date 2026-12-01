/**
 * Crédito público (página /credito-publico), lido no build de pipeline/…/credito_publico.py: o crédito com regra do
 * governo (o "crédito direcionado") e o livre, o crédito dos bancos públicos, os juros e o atraso de cada tipo
 * (séries do Banco Central), a carteira dos três maiores bancos públicos (IF.data), quem empresta em cada mercado
 * com regra (Relatório de Economia Bancária) e o custo dos subsídios de crédito (Orçamento de Subsídios da União).
 * Valores em R$ bilhões; juros em % ao ano; atraso e partes em % (de cada R$ 100). Sem o arquivo, vem null.
 */

export interface DocCreditoPublico {
  fonte: string;
  gerado_em: string;
  pagina: string;
  /** o último mês com todas as séries, "2026-10" */
  mes: string;
  saldo: {
    total: number; livre: number; direcionado: number; pessoas: number; empresas: number;
    destino: { imobiliario: number; rural: number; bndes: number; outros: number };
  };
  bancos: { publico: number; privado: number; privado_nacional: number; estrangeiro: number };
  juros: { total: number; livre: number; direcionado: number; imobiliario: number; rural_pessoas: number; rural_empresas: number; bndes_empresas: number; selic: number | null };
  atraso: { total: number; livre: number; direcionado: number };
  /** anos fechados; as séries trazem dezembro de cada um (null onde a série ainda não existia) */
  anos: number[];
  serie: Record<"direcionado" | "publico" | "bndes" | "juro_direcionado" | "juro_livre" | "atraso_direcionado" | "atraso_livre", (number | null)[]>;
  /** o mês de `mes`, na mesma medida das séries de partes */
  agora: { direcionado: number | null; publico: number | null; bndes: number | null };
  /** a carteira de crédito dos três maiores bancos públicos no último balanço trimestral: [nome, R$ bilhões] */
  carteiras: { mes: string; pagina: string; bancos: [string, number][] } | null;
  /** os mercados em que predomina o crédito com regra, em dezembro de `ano`:
   *  [mercado, % de bancos públicos, % com recursos direcionados, a maior instituição, % dela] */
  mercados: { ano: number; fonte: string; pagina: string; linhas: [string, number, number, string, number][] };
  subsidios: {
    edicao: number; ano: number; pagina: string;
    /** pagos pelo orçamento e fora dele (o fundo empresta por menos do que o Tesouro paga para se financiar) */
    financeiros: number; crediticios: number;
    /** [nome, pago pelo orçamento, fora do orçamento], do maior para o menor */
    programas: [string, number, number][];
    /** linhas pagas pelo orçamento que não são crédito: [nome, valor] */
    nao_credito: [string, number][];
  } | null;
}

const arquivos = import.meta.glob<DocCreditoPublico>("../../public/data/federal/credito-publico.json", { eager: true, import: "default" });
export const docCredito: DocCreditoPublico | null = Object.values(arquivos)[0] ?? null;

const MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"];
const ABREV = ["jan.", "fev.", "mar.", "abr.", "maio", "jun.", "jul.", "ago.", "set.", "out.", "nov.", "dez."];
/** "2026-10" → "outubro de 2026" */
export const mesDe = (mes: string) => `${MESES[Number(mes.slice(5, 7)) - 1]} de ${mes.slice(0, 4)}`;
/** "2026-10" → "out. 2026" */
export const mesCurto = (mes: string) => `${ABREV[Number(mes.slice(5, 7)) - 1]} ${mes.slice(0, 4)}`;

export interface Ponto { rotulo: string; ano: number; valor: number; atual: boolean }

/**
 * Uma série de dezembro de cada ano, de `passo` em `passo` anos contando para trás a partir do último, mais o mês
 * do documento quando ele não é dezembro. Os anos sem valor ficam de fora; os de `tambem` entram sempre (o ano do
 * pico, por exemplo, para a figura mostrar o número que o texto cita).
 */
export function pontos(d: DocCreditoPublico, anual: (number | null)[], agora: number | null, tambem: number[] = [], passo = 2): Ponto[] {
  const ultimo = d.anos[d.anos.length - 1];
  const lista: Ponto[] = [];
  d.anos.forEach((ano, i) => {
    const v = anual[i];
    if (v !== null && ((ultimo - ano) % passo === 0 || tambem.includes(ano))) lista.push({ rotulo: String(ano), ano, valor: v, atual: false });
  });
  if (agora !== null && !d.mes.endsWith("-12")) lista.push({ rotulo: mesCurto(d.mes), ano: Number(d.mes.slice(0, 4)), valor: agora, atual: true });
  else if (lista.length) lista[lista.length - 1].atual = true;
  return lista;
}

/** O ano e o valor do maior ponto de uma série anual (ignora os anos sem valor). */
export function pico(d: DocCreditoPublico, anual: (number | null)[]): { ano: number; valor: number } | null {
  let melhor: { ano: number; valor: number } | null = null;
  for (let i = 0; i < d.anos.length; i++) {
    const v = anual[i];
    if (v !== null && (melhor === null || v > melhor.valor)) melhor = { ano: d.anos[i], valor: v };
  }
  return melhor;
}

/**
 * Reparte `total` quadrados entre as partes sem que o arredondamento faça a soma passar ou faltar: cada parte fica
 * com o inteiro logo abaixo e as sobras vão para quem ficou mais longe do seu valor (maiores restos).
 */
export function emQuadrados(valores: number[], total = 100): number[] {
  const soma = valores.reduce((s, v) => s + v, 0);
  if (!(soma > 0) || total <= 0) return valores.map(() => 0);
  const exatos = valores.map((v) => (v / soma) * total);
  const partes = exatos.map(Math.floor);
  let falta = total - partes.reduce((s, v) => s + v, 0);
  const ordem = exatos.map((v, i) => [v - Math.floor(v), i] as const).sort((a, b) => b[0] - a[0]);
  for (const [, i] of ordem) {
    if (falta-- <= 0) break;
    partes[i] += 1;
  }
  return partes;
}
