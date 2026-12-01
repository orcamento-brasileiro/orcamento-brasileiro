/**
 * A carga tributária e as renúncias de imposto (página /impostos/carga-e-renuncias), lido no build do arquivo que
 * pipeline/…/impostos_renuncias.py confere e copia: a arrecadação dos três governos (boletim do Tesouro Nacional),
 * as renúncias projetadas nos projetos de diretrizes orçamentárias (só para a comparação com o ano seguinte) e a
 * meta da Emenda Constitucional 109/2021. Valores em R$ bilhões. Sem o arquivo, vem null.
 *
 * O total das renúncias federais, a série e as maiores renúncias vêm de caminho-impostos.ts (docCaminho.deixa).
 */

export type Esfera = "federal" | "estados" | "prefeituras";
export type Base = "consumo" | "renda" | "salarios" | "propriedade" | "comercio_exterior" | "folha";
/** [id, R$ do ano anterior, R$ do ano, % do PIB do ano anterior, % do PIB do ano] */
export type LinhaCarga<T extends string> = [T, number, number, number, number];

export interface DocImpostosRenuncias {
  fonte: string;
  atualizado_em: string;
  carga: {
    ano: number; anterior: number; preliminar: boolean; boletim: string; pagina: string; url: string;
    /** [R$ do ano anterior, R$ do ano, % do PIB do ano anterior, % do PIB do ano] */
    total: [number, number, number, number];
    esferas: LinhaCarga<Esfera>[];
    bases: LinhaCarga<Base>[];
    /** [imposto, quem cobra, R$ do ano] */
    impostos: [string, Esfera, number][];
    /** por que a conta mudou de um ano para o outro, pelo boletim */
    nota?: string;
    fora?: { fgts: number; texto: string };
  };
  /** A projeção das renúncias federais no projeto de diretrizes orçamentárias do ano */
  diretrizes: {
    ano: number;
    /** mês em que a projeção foi feita, "2025-04" */
    feita_em: string;
    documento: string; url: string;
    total: number;
    /** o PIB e a arrecadação federal usados na projeção */
    pib: number; arrecadacao: number; pib_pct: number; arrecadacao_pct: number;
    /** [imposto, R$] */
    tributos: [string, number][];
  };
  /** A mesma projeção no projeto do ano seguinte */
  seguinte: {
    ano: number; documento: string; url: string; total: number; pib_pct: number; arrecadacao_pct: number;
    /** [linha, R$ no ano das diretrizes (null quando o imposto não existia), R$ no ano seguinte] */
    linhas: [string, number | null, number][];
  };
  meta: {
    pib_pct: number; anos: number; desde: number; norma: string; url: string;
    /** o começo do nome das renúncias que a emenda deixou fora da meta */
    fora: string[];
    fora_outras: string;
  };
}

const arquivos = import.meta.glob<DocImpostosRenuncias>("../../public/data/federal/impostos-renuncias.json", { eager: true, import: "default" });
export const docImpostos: DocImpostosRenuncias | null = Object.values(arquivos)[0] ?? null;

export const NOME_ESFERA: Record<Esfera, string> = { federal: "Federal", estados: "Estados", prefeituras: "Prefeituras" };
export const NOME_BASE: Record<Base, { nome: string; explica: string }> = {
  consumo: { nome: "Consumo", explica: "o que se compra" },
  renda: { nome: "Renda e lucro", explica: "salários, lucros e aplicações" },
  salarios: { nome: "Contribuições à Previdência", explica: "INSS e previdência dos servidores" },
  propriedade: { nome: "Propriedade", explica: "imóvel, carro e herança" },
  comercio_exterior: { nome: "Importação e exportação", explica: "" },
  folha: { nome: "Outros sobre a folha de salários", explica: "" },
};

/**
 * Quanto imposto voltaria a ser cobrado, em R$ bilhões, se renúncias de `total`, que hoje são `pibPct` reais de
 * cada R$ 100 que o país produz, caíssem para `alvo` reais.
 */
export function seFosse(total: number, pibPct: number, alvo: number): number {
  return pibPct > 0 ? Math.max(0, total * (1 - alvo / pibPct)) : 0;
}

/** A renúncia ficou fora da meta da emenda? (pelo começo do nome) */
export const foraDaMeta = (d: DocImpostosRenuncias, nome: string) => d.meta.fora.some((f) => nome.startsWith(f));

/** "Simples Nacional (impostos menores para pequenas empresas)" → nome e explicação separados. */
export function nomeEExplica(nome: string): { nome: string; explica: string } {
  const m = nome.match(/^(.*?) \((.*)\)$/);
  return m ? { nome: m[1], explica: m[2] } : { nome, explica: "" };
}
