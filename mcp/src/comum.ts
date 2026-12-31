/** O que todas as ferramentas usam: ler os arquivos e montar a resposta. */
export type Ler = <T>(caminho: string) => Promise<T | null>;

export const resposta = (o: unknown) => ({ content: [{ type: "text" as const, text: JSON.stringify(o) }] });
export const erro = (texto: string) => ({ isError: true, content: [{ type: "text" as const, text: texto }] });
export const SO_LEITURA = { readOnlyHint: true, destructiveHint: false, idempotentHint: true, openWorldHint: false };
