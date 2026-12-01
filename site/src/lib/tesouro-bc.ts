/**
 * Tesouro e Banco Central (página /tesouro-e-banco-central), lido no build de pipeline/…/tesouro_bc.py: o balancete
 * mensal do Banco Central (o que ele tem e o que deve), a carteira de títulos do Tesouro, as reservas e o resultado
 * de cada ano. Valores em R$ bilhões, salvo as reservas em dólar (US$ bilhões). Sem o arquivo, vem null.
 */

export interface DocTesouroBc {
  fonte: string;
  gerado_em: string;
  saldos: { url: string; pagina: string };
  /** o mês do último balancete, "2026-10" */
  mes: string;
  balanco: {
    tem: { titulos: number; reservas: number; outros: number };
    deve: { conta_unica: number; compromissadas: number; depositos: number; circulacao: number; outros: number; patrimonio: number };
    total: number;
  };
  /** os títulos do Tesouro na carteira do banco, por uso */
  carteira: { livres: number; compromissadas: number; emprestimo: number; garantia: number; outros: number; total: number };
  reservas: {
    usd: number; dolar: number; reais: number;
    /** os ativos em moeda estrangeira do balancete, em reais */
    tipos: { titulos: number; depositos: number; ouro: number; organismos: number; outras: number; total: number };
  };
  titulos: { emitidos: number; banco_central: number; mercado: number };
  divida_bruta: number;
  /** anos fechados; as séries trazem dezembro de cada um */
  anos: number[];
  serie: { conta_unica: number[]; compromissadas: number[]; titulos: number[]; reserva_resultado: number[] };
  /** [ano, lucro (positivo) ou prejuízo (negativo), o que ficou no banco (ou saiu dele), o que foi para o Tesouro (ou veio dele)] */
  resultado: [number, number, number, number][];
  /** o resultado do ano em andamento até o mês do balancete; null em dezembro */
  resultado_parcial: number | null;
  /** contratos de swap cambial: valor de referência em US$ bilhões; null se a série falhou */
  swaps: number | null;
  /** os números das demonstrações financeiras de cada ano, copiados à mão; null sem o arquivo */
  anual: {
    fonte: string; pagina: string;
    anos: number[];
    /** o endereço da demonstração de cada ano */
    demonstracoes: string[];
    /** o resultado do ano dividido entre as operações com dólar (reservas e swaps) e as outras */
    resultado: { cambial: number[]; outras: number[] };
    /** as reservas por dentro: o que renderam em reais, quanto custou mantê-las, a diferença e o resultado dos swaps */
    reservas: {
      rentabilidade: number[]; captacao: number[]; resultado: number[]; derivativos: number[];
      /** em % do saldo médio das reservas; null nos anos em que a demonstração só traz os trimestres */
      rentabilidade_pct: (number | null)[]; captacao_pct: (number | null)[]; resultado_pct: (number | null)[];
    };
    /** o juro que o Banco Central pagou sobre a conta única no último ano */
    conta_unica: { ano: number; taxa: number; taxa_anterior: number; juros: number; saldo_medio: number };
  } | null;
  regras: {
    constituicao: string; constituicao_url: string; lei: string; lei_url: string;
    resultado_anual: string; resultado_anual_url: string; lrf: string; lrf_url: string;
    remuneracao: string; remuneracao_url: string; lei_anterior: string; lei_anterior_url: string;
    /** o patrimônio do banco só cobre prejuízo até sobrar este tanto (%) do que ele tem */
    piso_patrimonio: number;
    /** o Tesouro repõe títulos quando os livres caem a este tanto (%) da carteira, até o segundo número */
    piso_livres: number; repoe_livres: number;
    sem_titulos_proprios_desde: number;
  };
}

const arquivos = import.meta.glob<DocTesouroBc>("../../public/data/federal/tesouro-bc.json", { eager: true, import: "default" });
export const docTesouroBc: DocTesouroBc | null = Object.values(arquivos)[0] ?? null;

const MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"];
const ABREV = ["jan.", "fev.", "mar.", "abr.", "maio", "jun.", "jul.", "ago.", "set.", "out.", "nov.", "dez."];
/** "2026-10" → "outubro de 2026" */
export const mesDe = (mes: string) => `${MESES[Number(mes.slice(5, 7)) - 1]} de ${mes.slice(0, 4)}`;
/** "2026-10" → "out. 2026" */
export const mesCurto = (mes: string) => `${ABREV[Number(mes.slice(5, 7)) - 1]} ${mes.slice(0, 4)}`;

/** A série de dezembro de cada ano mais o último mês (quando ele não é dezembro): [rótulo, valor, é o último?] */
export function comUltimo(d: DocTesouroBc, anual: number[], ultimo: number): { rotulo: string; valor: number; atual: boolean }[] {
  const pontos = d.anos.map((ano, i) => ({ rotulo: String(ano), valor: anual[i], atual: false }));
  if (!d.mes.endsWith("-12")) pontos.push({ rotulo: mesCurto(d.mes), valor: ultimo, atual: true });
  else if (pontos.length) pontos[pontos.length - 1].atual = true;
  return pontos;
}

/**
 * Reparte `total` quadrados entre as partes sem que o arredondamento faça a soma passar ou faltar: cada parte fica
 * com o inteiro logo abaixo e as sobras vão para quem ficou mais longe do seu valor (maiores restos).
 */
export function emQuadrados(valores: number[], total: number): number[] {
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
