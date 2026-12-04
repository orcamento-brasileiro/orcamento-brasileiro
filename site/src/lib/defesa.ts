/**
 * A Defesa e os militares (página /defesa), lidos no build de pipeline/…/defesa.py: o que o Ministério da Defesa
 * pagou em cada ano (orçamento da despesa), a contribuição e os benefícios de militares, servidores civis e INSS
 * (relatório do Tesouro), quantos são e quanto recebem (folha do Portal da Transparência, só as somas) e o gasto
 * militar de cada país (Banco Mundial, com dados do SIPRI). Sem o arquivo, vem null.
 */

/** As linhas do orçamento da Defesa, em R$ bilhões pagos em cada ano */
export type Serie =
  | "total" | "pessoal" | "ativa" | "reserva" | "pensoes" | "dia_a_dia" | "investimento" | "civis_outros" | "divida_outros"
  /** inversoes: o dinheiro posto no capital de estatais (está dentro de divida_outros) */
  | "inversoes" | "pessoal_uniao" | "total_corrigido"
  /** sem_divida: a Defesa sem juros nem amortização; uniao_sem_divida: todo o governo federal, na mesma conta */
  | "sem_divida" | "uniao_sem_divida";
export type GrupoPosto = "praca" | "graduado" | "oficial";
export type TipoPensao = "filha" | "conjuge" | "companheiro" | "outros";

/** Quantas pessoas, quanto receberam no mês (R$ milhões) e quanto recebeu a do meio (R$) */
interface Resumo { n: number; bruto: number; mediana: number }
interface Regime { contribuicao: number; beneficios: number }
interface Norma { lei: string; url: string }

export interface DocDefesa {
  fonte: string;
  gerado_em: string;
  orcamento: Record<Serie, number[]> & {
    anos: number[];
    /** o ano dos reais de total_corrigido */
    ipca_base: number;
    /** o último ano, por força (o comando e os fundos de cada uma) */
    forcas: { id: "exercito" | "marinha" | "aeronautica"; nome: string; gasto: number; pessoal: number; investimento: number }[];
    /** os maiores investimentos do último ano */
    investimentos: { acao: string; nome: string; valor: number }[];
    /** os maiores ministérios do último ano, sem a dívida, e a posição da Defesa entre todos */
    ministerios: { cod: string; nome: string; valor: number }[];
    posicao_entre_ministerios: number;
  };
  /** O relatório do Tesouro (valores liquidados): a contribuição para a pensão militar e a despesa com pensões e inativos */
  protecao: {
    anos: number[];
    contribuicao: number[];
    pensoes: (number | null)[];
    inativos: (number | null)[];
    comparacao: { ano: number; inss: Regime; civis: Regime & { servidores: number; governo: number }; militares: Regime };
  };
  /** A folha de um mês */
  pessoas: {
    /** "2026-08" */
    mes: string;
    ativa: Resumo & {
      por_forca: Record<"exercito" | "marinha" | "aeronautica", number>;
      /** recrutas, soldados e marinheiros; e só os recrutas */
      soldados: number; recrutas: number;
      /** quem paga 1,5% a mais para manter a regra antiga das pensões (pelo desconto na folha) */
      mantem_regra: number;
      postos: { nome: string; grupo: GrupoPosto; n: number; mediana: number }[];
    };
    reserva: Resumo & { soldados: number; mantem_regra: number; /** os postos mais comuns: [nome, quantos] */ postos: [string, number][] };
    pensionistas: Resumo & {
      tipos: ({ id: TipoPensao } & Resumo)[];
      /** quando começou cada pensão paga hoje: [faixa, quantas] */
      inicio: [string, number][];
      antes_1950: number;
      /** as pensões pagas a filhas */
      filhas: Resumo & {
        /** as que pagam o adicional que a lei cobra da filha com pensão vitalícia */
        vitalicias: Resumo;
        /** os filhos homens, para comparar */
        filhos: number;
        /** quantos militares deixaram essas pensões */
        instituidores: number;
        desde_2001: number; antes_2001: number;
        /** pensões novas em cada ano completo: [ano, quantas, quantas vitalícias] */
        por_ano: [number, number, number][];
        /** [faixa de valor, quantas] */
        faixas: [string, number][];
      };
    };
  };
  /** Gasto militar em % do PIB */
  paises: {
    ano: number; brasil: number; posicao: number; total: number; mediana: number; posicao_g20: number;
    /** [sigla, nome, % do PIB], do maior para o menor */
    g20: [string, string, number][];
  };
  regras: {
    protecao: Norma; pensoes: Norma; estatuto: Norma; mp_2001: Norma; sipri_url: string;
    aliquota_antes: number; aliquota: number; aliquota_desde: number;
    filhas_adicional: number; regra_antiga_adicional: number;
    idade_filhos: number; idade_filhos_estudantes: number;
    anos_servico_antes: number; anos_servico: number;
  };
}

const arquivos = import.meta.glob<DocDefesa>("../../public/data/federal/defesa.json", { eager: true, import: "default" });
export const docDefesa: DocDefesa | null = Object.values(arquivos)[0] ?? null;

/** O valor da linha no ano, em R$ bilhões (0 quando não há). */
export function bi(d: DocDefesa, linha: Serie, ano: number): number {
  const j = d.orcamento.anos.indexOf(ano);
  return j < 0 ? 0 : d.orcamento[linha][j] ?? 0;
}

/** Quanto a contribuição cobriu de cada R$ 100 pagos a inativos e pensionistas militares no ano (null se o relatório não abre). */
export function cobertura(d: DocDefesa, ano: number): number | null {
  const j = d.protecao.anos.indexOf(ano);
  const pensoes = d.protecao.pensoes[j], inativos = d.protecao.inativos[j];
  if (j < 0 || pensoes == null || inativos == null) return null;
  return (100 * d.protecao.contribuicao[j]) / (pensoes + inativos);
}

export const NOMES_TIPO: Record<TipoPensao, string> = {
  filha: "Filha", conjuge: "Viúva ou viúvo", companheiro: "Companheira ou companheiro", outros: "Outros",
};
export const NOMES_INICIO: Record<string, string> = {
  "ate-1989": "Até 1989", "1990": "Anos 1990", "2000": "Anos 2000", "2010": "Anos 2010", "2020": "Desde 2020",
};
export const NOMES_FAIXA: Record<string, string> = {
  "ate-3": "Até R$ 3 mil", "3-6": "De R$ 3 mil a R$ 6 mil", "6-10": "De R$ 6 mil a R$ 10 mil", "10-20": "De R$ 10 mil a R$ 20 mil",
  "mais-de-20": "Mais de R$ 20 mil",
};
export const NOMES_GRUPO: Record<GrupoPosto, string> = {
  praca: "Soldados e cabos", graduado: "Sargentos e subtenentes", oficial: "Oficiais",
};
