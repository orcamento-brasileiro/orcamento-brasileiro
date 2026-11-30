/**
 * As previsões do orçamento federal (página /previsoes), lidas no build de pipeline/…/previsoes_orcamento.py:
 * a aposta do projeto de orçamento e a do mercado, o previsto em cada projeto e o que aconteceu (Banco Central),
 * quanto a arrecadação muda a cada ponto, a arrecadação prevista e a efetiva do último ano fechado e o que o
 * Congresso mudou no último orçamento votado. Sem o arquivo, vem null.
 */

export interface ItemAposta { id: string; nome: string; governo: number; mercado: number | null; unidade: "%" | "R$" | "US$" }
export interface Momento { quando: string; pib: number; ipca: number }

export interface DocPrevisoes {
  fonte: string;
  gerado_em: string;
  /** o que aconteceu em cada ano fechado: crescimento do PIB e inflação (IPCA), em % */
  realizado: { anos: number[]; pib: number[]; ipca: number[] };
  aposta: {
    ano: number; documento: string;
    /** dia em que o projeto chegou ao Congresso e dia da pesquisa de mercado, "2026-08-31" */
    enviado: string; mercado_em: string;
    fonte: string; url: string;
    itens: ItemAposta[];
  };
  /** o ano em curso: a previsão do projeto, a da última revisão bimestral e a do mercado */
  corrente: { ano: number; projeto: Momento; revisao: Momento; mercado: Momento };
  /** [ano, crescimento previsto no projeto de orçamento, inflação prevista], em % */
  historico: [number, number, number][];
  /** [ano, documento, endereço] de onde saiu a previsão de cada ano */
  historico_fontes: [number, string, string][];
  /** quanto a arrecadação muda em um ano com 1 ponto em cada número, em R$ bilhões */
  sensibilidade: {
    ano: number; pib: number; inflacao: number; cambio: number; massa_salarial: number; juros: number; total: number;
    massa_salarial_inss: number; gasto_por_decimo_de_inflacao: number; documento: string; url: string;
  };
  /** a arrecadação do último ano fechado, em R$ bilhões: [linha, prevista na lei, efetiva] */
  receita: { ano: number; linhas: [string, number, number][]; total: [number, number]; revisoes: number[]; documento: string; url: string };
  congresso: {
    ano: number; reestimativa: number;
    emendas: { individuais: number; bancada: number; comissao: number; acolhidas: number; total: number };
    exemplo: { orgao: string; projeto: number; lei: number };
    corte: { orgao: string; valor: number };
    fontes: [string, string][];
  };
}

const arquivos = import.meta.glob<DocPrevisoes>("../../public/data/federal/previsoes-orcamento.json", { eager: true, import: "default" });
export const docPrevisoes: DocPrevisoes | null = Object.values(arquivos)[0] ?? null;

export interface Comparacao { ano: number; previsto: number; veio: number }

/** Ano a ano, o previsto no projeto e o que aconteceu, só nos anos que já fecharam. */
export function comparar(d: DocPrevisoes, qual: "pib" | "ipca"): Comparacao[] {
  const coluna = qual === "pib" ? 1 : 2;
  return d.historico.flatMap((linha) => {
    const i = d.realizado.anos.indexOf(linha[0]);
    return i < 0 ? [] : [{ ano: linha[0], previsto: linha[coluna], veio: d.realizado[qual][i] }];
  });
}

/** O ano em que a previsão ficou mais longe do que aconteceu. */
export const maiorErro = (linhas: Comparacao[]) => [...linhas].sort((a, b) => Math.abs(b.veio - b.previsto) - Math.abs(a.veio - a.previsto))[0];

const MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"];
/** "2026-08" ou "2026-08-28" → "agosto de 2026" */
export const mesDe = (data: string) => `${MESES[Number(data.slice(5, 7)) - 1]} de ${data.slice(0, 4)}`;
/** "2026-08-28" → "28 de agosto de 2026" */
export const diaDe = (data: string) => `${Number(data.slice(8, 10))} de ${mesDe(data)}`;
