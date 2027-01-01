/**
 * O gasto obrigatório do governo federal (página /gastos-obrigatorios), lido no build de
 * pipeline/…/gasto_obrigatorio.py: cada linha da despesa desde 1997 (Resultado do Tesouro Nacional, em R$ bilhões
 * e em % do PIB), os benefícios do INSS (Boletim Estatístico da Previdência Social) e o salário mínimo (decretos e
 * projetos de orçamento). Sem o arquivo, vem null.
 */

export type Linha =
  | "total" | "inss" | "inss_urbano" | "inss_rural" | "pessoal" | "abono_seguro" | "abono" | "seguro" | "bpc" | "bpc_justica"
  | "emergencia" | "fundeb" | "precatorios" | "bolsa_familia" | "saude" | "escolha" | "contribuicao" | "investimento"
  | `escolha_${Area}`;
export type Area = "saude" | "educacao" | "defesa" | "transporte" | "administracao" | "ciencia" | "seguranca" | "assistencia" | "demais";
export type LinhaPib = "total" | "inss" | "pessoal" | "bpc" | "abono_seguro" | "bolsa_familia" | "saude" | "escolha" | "contribuicao";

export interface DocGastoObrigatorio {
  fonte: string;
  gerado_em: string;
  rtn: { url: string; pagina: string; arquivo: string };
  anos: number[];
  /** R$ bilhões de cada ano, sem descontar a inflação. Zero nos anos em que o Tesouro ainda não abria a linha. */
  bi: Record<Linha, (number | null)[]>;
  /** A mesma linha em % do PIB */
  pib: Record<LinhaPib, (number | null)[]>;
  previdencia: {
    boletim: string; url: string;
    /** mês do boletim, "2026-09" */
    mes: string;
    /** benefícios pagos no mês: todos, os do INSS (aposentadorias, pensões e auxílios), os assistenciais (BPC) e os de leis especiais */
    beneficios: number; rgps: number; assistenciais: number; especiais: number;
    valor_medio: number;
    /** benefícios por valor, em salários mínimos */
    faixas: { menos_de_um: number; um: number; um_a_dois: number; dois_a_tres: number; mais_de_tres: number };
    um_rgps: number; um_assistenciais: number;
    /** R$ pagos no mês: tudo e só os benefícios de um salário mínimo */
    valor: number; valor_um: number;
    rurais: number; rurais_um: number;
    /** [mês, todos, INSS, assistenciais]: dezembro de cada ano e o mês do boletim */
    serie: [string, number, number, number][];
  };
  minimo: {
    /** [ano, R$] */
    valores: [number, number][];
    nota_2023?: string;
    decreto: string; decreto_url: string;
    /** o valor do projeto de orçamento: só vale enquanto o decreto daquele ano não está em `valores` */
    previsto?: { ano: number; valor: number; documento: string; url: string };
    /** quanto cada R$ 1 de aumento custa por ano, em R$ milhões */
    custo_por_real: {
      ano: number; despesa: number; inss: number; bpc: number; rmv: number; abono: number; seguro: number; arrecadacao: number;
      documento: string; url: string;
    };
    regra: { lei: string; lei_url: string; limite: string; limite_url: string; piso: number; teto: number; de: number; ate: number };
  };
  regras: {
    constituicao_url: string; reforma: string; reforma_url: string; bpc: string; bpc_url: string;
    idade_homem: number; idade_mulher: number; bpc_idade: number; saude_minimo: number; educacao_minimo: number;
    /** o decreto que aumentou o Bolsa Família: `por_familia` é o mínimo por família, [antes, depois], em reais */
    bolsa_familia?: { lei: string; lei_url: string; decreto: string; decreto_url: string; data: string; por_familia: [number, number] };
  };
}

const arquivos = import.meta.glob<DocGastoObrigatorio>("../../public/data/federal/gasto-obrigatorio.json", { eager: true, import: "default" });
export const docGasto: DocGastoObrigatorio | null = Object.values(arquivos)[0] ?? null;

export const AREAS: { id: Area; nome: string; minimo?: boolean }[] = [
  { id: "saude", nome: "Saúde", minimo: true },
  { id: "educacao", nome: "Educação", minimo: true },
  { id: "transporte", nome: "Transporte" },
  { id: "defesa", nome: "Defesa" },
  { id: "ciencia", nome: "Ciência e tecnologia" },
  { id: "assistencia", nome: "Assistência social" },
  { id: "administracao", nome: "Administração" },
  { id: "seguranca", nome: "Segurança pública" },
  { id: "demais", nome: "Todas as outras áreas" },
];

/** O valor da linha no ano, em R$ bilhões (0 quando não há). */
export function bi(d: DocGastoObrigatorio, linha: Linha, ano: number): number {
  const j = d.anos.indexOf(ano);
  return j < 0 ? 0 : d.bi[linha][j] ?? 0;
}
/** A linha em % do PIB no ano. */
export function noPib(d: DocGastoObrigatorio, linha: LinhaPib, ano: number): number {
  const j = d.anos.indexOf(ano);
  return j < 0 ? 0 : d.pib[linha][j] ?? 0;
}
/** O primeiro ano em que a linha tem valor. */
export const primeiroAno = (d: DocGastoObrigatorio, linha: Linha) => d.anos.find((a) => bi(d, linha, a) > 0) ?? d.anos[0];

/**
 * Reparte 100 entre as partes sem que o arredondamento faça a soma passar ou faltar: cada parte fica com o
 * múltiplo de `passo` logo abaixo e as sobras vão para quem ficou mais longe do seu valor (maiores restos).
 */
export function repartir(valores: number[], passo = 1): number[] {
  const total = valores.reduce((s, v) => s + v, 0);
  if (!(total > 0)) return valores.map(() => 0);
  const unidades = Math.round(100 / passo);
  const exatos = valores.map((v) => (v / total) * unidades);
  const partes = exatos.map(Math.floor);
  let falta = unidades - partes.reduce((s, v) => s + v, 0);
  const ordem = exatos.map((v, i) => [v - Math.floor(v), i] as const).sort((a, b) => b[0] - a[0]);
  for (const [, i] of ordem) {
    if (falta-- <= 0) break;
    partes[i] += 1;
  }
  return partes.map((n) => Math.round(n * passo * 100) / 100);
}

const MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"];
const ABREV = ["jan.", "fev.", "mar.", "abr.", "maio", "jun.", "jul.", "ago.", "set.", "out.", "nov.", "dez."];
/** "2026-09" → "setembro de 2026" */
export const mesDe = (mes: string) => `${MESES[Number(mes.slice(5, 7)) - 1]} de ${mes.slice(0, 4)}`;
/** O rótulo de um ponto da série de benefícios: o ano, se for dezembro; senão "set. 2026". */
export const rotuloDoMes = (mes: string) => (mes.endsWith("-12") ? mes.slice(0, 4) : `${ABREV[Number(mes.slice(5, 7)) - 1]} ${mes.slice(0, 4)}`);

/** Os pontos da série que a página mostra: os dezembros pedidos e os três últimos pontos. */
export function pontos(serie: DocGastoObrigatorio["previdencia"]["serie"], anos: number[]) {
  const pedidos = serie.filter(([mes]) => mes.endsWith("-12") && anos.includes(Number(mes.slice(0, 4))));
  const ultimos = serie.slice(-3);
  return [...pedidos.filter((p) => !ultimos.includes(p)), ...ultimos];
}
