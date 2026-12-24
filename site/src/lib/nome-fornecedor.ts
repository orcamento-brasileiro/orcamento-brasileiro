/** Separado de emendas-fornecedores.ts (que lê os dados de todas as cidades) para valer também no navegador. */
const CPF_NO_NOME = /[\s,–-]*\(?(?:\bcpf\b[\s:.nº°-]*)?(?<!\d)\d{3}[.\s]?\d{3}[.\s]?\d{3}\s*[-–/.]?\s*\d{2}(?!\d)\)?/gi;

/** O nome para a tela. O MEI novo vem no cadastro com a raiz do próprio CNPJ na frente ("64.319.090 Fulano"):
 *  o número sai (está no CNPJ, logo ao lado). O CPF que alguns põem no próprio nome sai também, com ou sem pontos e com
 *  ou sem espaço em volta do traço. Sem nome, "Microempreendedor individual". */
export function nomeFornecedor(nome: string): string {
  if (/^não consta/i.test(nome)) return "Quem recebeu não aparece no extrato";
  return nome.replace(/^\d{2}\.\d{3}\.\d{3}\s+/, "").replace(CPF_NO_NOME, "").trim() || "Microempreendedor individual";
}
