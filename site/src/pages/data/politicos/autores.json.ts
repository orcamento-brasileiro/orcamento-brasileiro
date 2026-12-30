/**
 * Autor das emendas → página do político (/data/politicos/autores.json), montado no build a partir de
 * lib/politicos.ts. A busca de emendas (/emendas/buscar?autor=) lê este arquivo para pôr o link no topo.
 * Quem hoje é governador ou deputado estadual entra com as emendas de quando estava no Congresso.
 * A chave é o slug do nome do autor (sem acento, minúsculas, hífens).
 */
import type { APIRoute } from "astro";
import { autoresQueForamParaOEstado } from "../../../lib/duas-esferas";
import { mapaAutores } from "../../../lib/politicos";

export const GET: APIRoute = () => new Response(JSON.stringify({ ...autoresQueForamParaOEstado(), ...mapaAutores() }), { headers: { "Content-Type": "application/json" } });
