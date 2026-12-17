/**
 * Quem a prefeitura pagou com o dinheiro das emendas: os extratos das contas das emendas, no Painel de
 * Transferências e Emendas do TCU (pipeline/…/emendas_fornecedores.py, `uv run emendas-fornecedores`).
 *
 * Dois valores, sempre separados: exato (a conta só recebeu dinheiro de emenda, então o que ela pagou é de
 * emenda) e estimado (a conta misturava emenda com outros repasses: a parte da emenda em cada pagamento).
 */

/** Uma linha de "quem mais recebeu": nome (do MEI, o do dono), CNPJ, atividade (índice), valor da emenda, tudo o que
 *  as contas pagaram a ele, exato (1/0), primeiro e último ano, MEI (1/0), grupo (e empresa, o outros) e,
 *  do MEI, o CPF do dono mascarado como no Portal da Transparência ("***.456.789-**"; vazio para as empresas). */
export type LinhaFornecedor = [string, string, number, number, number, number, number, number, number, string, string?];

export interface FornecedoresCidade {
  /** O que saiu das contas das emendas (estimado): tudo, para empresas, para a própria prefeitura, o resto. */
  t: number; e: number; p: number; o: number;
  /** A parte exata (contas só de emenda). */
  x: number;
  /** Empresas diferentes que receberam. */
  ne: number;
  anos: [number, number];
  /** O que as empresas venderam: [tipo, valor], do maior para o menor. */
  tipos: [string, number][];
  top: LinhaFornecedor[];
}

interface Doc {
  carga: string;
  ultima_transferencia: string | null;
  fichas: string;
  tipos: Record<string, string>;
  exato: number;
  atividades: string[];
  cidades: Record<string, FornecedoresCidade>;
}

const arquivos = import.meta.glob<Doc>("../../public/data/indicadores/emendas-fornecedores.json", { eager: true, import: "default" });
export const docFornecedores: Doc | null = Object.values(arquivos)[0] ?? null;

export function fornecedoresDe(ibge: number | string): FornecedoresCidade | null {
  return docFornecedores?.cidades[String(ibge)] ?? null;
}

export function atividade(i: number): string {
  const a = docFornecedores?.atividades[i] ?? "";
  return a.charAt(0).toLowerCase() + a.slice(1);
}

export function rotuloTipo(t: string): string {
  return docFornecedores?.tipos[t] ?? t;
}

/** O nome para a tela. O MEI novo vem no cadastro com a raiz do próprio CNPJ na frente ("64.319.090 Fulano"):
 *  o número sai (está no CNPJ, logo ao lado). Sem nome, "Microempreendedor individual". */
export function nomeFornecedor(nome: string): string {
  if (/^não consta/i.test(nome)) return "Quem recebeu não aparece no extrato";
  return nome.replace(/^\d{2}\.\d{3}\.\d{3}\s+/, "") || "Microempreendedor individual";
}

/** "33.530.702/0001-36" */
export function cnpjFormatado(c: string): string {
  return c.length === 14 ? `${c.slice(0, 2)}.${c.slice(2, 5)}.${c.slice(5, 8)}/${c.slice(8, 12)}-${c.slice(12)}` : c;
}

/** "10/12/2026" */
export function dataBr(iso: string | null | undefined): string {
  if (!iso) return "";
  const [a, m, d] = iso.split("-");
  return `${d}/${m}/${a}`;
}
