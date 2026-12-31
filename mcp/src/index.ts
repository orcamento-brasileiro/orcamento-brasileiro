/** O Worker: o MCP em /mcp, sem login e sem sessão, lendo os arquivos de dados/ publicados junto com ele. */
import { createMcpHandler } from "@modelcontextprotocol/server";
import type { Ler } from "./comum";
import { criarServidor } from "./servidor";

interface Env { DADOS: { fetch(url: string): Promise<Response> } }

// Os arquivos mudam só quando o Worker é publicado de novo, então o que é lido sempre pode ficar na memória.
const FIXOS = new Set(["lugares.json", "meta.json", "emendas/politicos.json", "emendas/meta.json"]);
const memoria = new Map<string, Promise<unknown>>();

function leitor(env: Env): Ler {
  const buscar = async (caminho: string) => {
    const r = await env.DADOS.fetch(`https://dados/${caminho}`);
    return r.ok ? r.json() : null;
  };
  return ((caminho: string) => {
    if (!FIXOS.has(caminho)) return buscar(caminho);
    if (!memoria.has(caminho)) {
      const p = buscar(caminho);
      p.catch(() => memoria.delete(caminho));
      memoria.set(caminho, p);
    }
    return memoria.get(caminho)!;
  }) as Ler;
}

const CORS = {
  "access-control-allow-origin": "*", "access-control-allow-methods": "POST, OPTIONS",
  "access-control-allow-headers": "content-type, accept, authorization, mcp-protocol-version, mcp-session-id, mcp-method, mcp-name",
};

export default {
  async fetch(req: Request, env: Env): Promise<Response> {
    const { pathname } = new URL(req.url);
    if (pathname === "/mcp") {
      if (req.method === "OPTIONS") return new Response(null, { status: 204, headers: CORS });
      const r = await createMcpHandler(() => criarServidor(leitor(env)), { maxRequestBodySize: 64 * 1024 }).fetch(req);
      const saida = new Response(r.body, r);
      for (const [k, v] of Object.entries(CORS)) saida.headers.set(k, v);
      return saida;
    }
    if (pathname === "/") return new Response("MCP do Orçamento Brasileiro. Conecte sua IA em /mcp. O site: https://orcamento.com.br\n", { headers: { "content-type": "text/plain; charset=utf-8" } });
    return new Response("Não existe.\n", { status: 404, headers: { "content-type": "text/plain; charset=utf-8" } });
  },
};
