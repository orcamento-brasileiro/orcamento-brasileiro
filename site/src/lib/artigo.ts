/**
 * O nome de um lugar depois de um verbo: "seguir o Distrito Federal", "seguir a Bahia", "seguir Joinville".
 * O artigo sai do `de` do resumo do lugar (lib/resumo.ts). Arquivo à parte, sem os dados das cidades, porque
 * também roda no navegador e nas funções do Cloudflare.
 */
export const comArtigo = (nome: string, de?: string) => `${de === "do" ? "o " : de === "da" ? "a " : ""}${nome}`;
