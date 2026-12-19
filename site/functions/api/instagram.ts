/**
 * /api/instagram — o endereço que a Meta chama quando chega uma DM no Instagram (docs/dm-instagram.md).
 *
 *   GET   a Meta confere o endereço uma vez, ao cadastrar: devolvemos o hub.challenge se o hub.verify_token
 *         for o nosso (IG_VERIFY_TOKEN).
 *   POST  cada mensagem recebida. Conferimos a assinatura (IG_APP_SECRET), respondemos 200 na hora e mandamos
 *         a resposta em seguida: a Meta repete o aviso se o 200 demorar.
 *
 * Variáveis do projeto no Pages, todas secretas: IG_VERIFY_TOKEN, IG_APP_SECRET, IG_TOKEN. Sem IG_TOKEN a
 * resposta só vai para o log (para testar no computador e nas prévias). Opcionais: IG_API (padrão
 * https://graph.facebook.com/v21.0), IG_CONTA (o id da nossa conta; sem ele vale o que vem no aviso) e
 * IG_SO_PARA (ids separados por vírgula: só essas pessoas recebem resposta).
 */
import { assinaturaConfere, atender, lerAviso, montarIndice, type Indice, type Item, type Mensagem, type Videos } from "../../servidor/instagram.ts";

interface Ambiente {
  ASSETS: { fetch(req: Request | string): Promise<Response> };
  IG_VERIFY_TOKEN?: string;
  IG_APP_SECRET?: string;
  IG_TOKEN?: string;
  IG_API?: string;
  IG_CONTA?: string;
  IG_SO_PARA?: string;
}
interface Contexto { request: Request; env: Ambiente; waitUntil(p: Promise<unknown>): void }

const VIDEOS = "https://dados.orcamentobrasileiro.com.br/file/orcamento-brasileiro-dados/social/sua-cidade/videos.json";
const texto = (s: string, status = 200) => new Response(s, { status, headers: { "Content-Type": "text/plain; charset=utf-8", "Cache-Control": "no-store" } });

export async function onRequestGet({ request, env }: Contexto): Promise<Response> {
  const q = new URL(request.url).searchParams;
  const nosso = env.IG_VERIFY_TOKEN;
  if (nosso && q.get("hub.mode") === "subscribe" && q.get("hub.verify_token") === nosso) return texto(q.get("hub.challenge") ?? "");
  return texto("Não autorizado.", 403);
}

export async function onRequestPost({ request, env, waitUntil }: Contexto): Promise<Response> {
  // Sem o segredo não há como saber se o aviso é da Meta: melhor não atender.
  if (!env.IG_APP_SECRET) return texto("Isso ainda não está ligado.", 503);
  const corpo = await request.arrayBuffer();
  if (!(await assinaturaConfere(env.IG_APP_SECRET, corpo, request.headers.get("X-Hub-Signature-256")))) return texto("Assinatura inválida.", 401);

  let aviso: unknown;
  try {
    aviso = JSON.parse(new TextDecoder().decode(corpo));
  } catch {
    return texto("Pedido inválido.", 400);
  }
  const recebidas = lerAviso(aviso);
  if (recebidas.length) {
    waitUntil(
      (async () => {
        const [ix, videos] = await Promise.all([indice(env, request.url), videosDeHoje(env, request.url)]);
        const soPara = (env.IG_SO_PARA ?? "").split(",").map((s) => s.trim()).filter(Boolean);
        for (const m of recebidas) {
          if (soPara.length && !soPara.includes(m.de)) continue;
          for (const msg of atender(m, ix, videos)) await mandar(env, m.conta, m.de, msg);
        }
      })().catch((e) => console.error("[instagram] falha ao responder", e)),
    );
  }
  return texto("EVENT_RECEIVED");
}

// A lista de cidades é do próprio site e só muda numa publicação nova, que troca o servidor: fica guardada
// enquanto ele viver. A dos vídeos muda de 2 em 2 horas no espelho: vale por 10 minutos.
let guardado: Promise<Indice> | null = null;
function indice(env: Ambiente, base: string): Promise<Indice> {
  guardado ??= env.ASSETS.fetch(new URL("/cidades/lista.json", base).toString())
    .then((r) => { if (!r.ok) throw new Error(`lista.json: HTTP ${r.status}`); return r.json() as Promise<Item[]>; })
    .then(montarIndice)
    .catch((e) => { guardado = null; throw e; });
  return guardado;
}

let videos: { ate: number; lista: Videos } | null = null;
async function videosDeHoje(env: Ambiente, base: string): Promise<Videos> {
  if (videos && videos.ate > Date.now()) return videos.lista;
  const ler = async (r: Response) => { if (!r.ok) throw new Error(`HTTP ${r.status}`); return ((await r.json()) as { cidades?: Videos }).cidades ?? {}; };
  let lista: Videos;
  try {
    // O "?v=" muda a cada hora: a Cloudflare guarda o espelho por 30 dias.
    lista = await ler(await fetch(`${VIDEOS}?v=${Math.floor(Date.now() / 36e5)}`));
  } catch {
    // Sem o espelho, a cópia que foi com a última publicação do site; sem ela, a resposta sai sem o vídeo.
    lista = await env.ASSETS.fetch(new URL("/data/cidades/videos.json", base).toString()).then(ler).catch(() => ({}));
  }
  videos = { ate: Date.now() + 10 * 60 * 1000, lista };
  return lista;
}

async function mandar(env: Ambiente, conta: string, para: string, message: Mensagem): Promise<void> {
  if (!env.IG_TOKEN) {
    console.log(`[instagram] IG_TOKEN ausente; resposta não enviada.\nPara: ${para}\n${JSON.stringify(message, null, 1)}`);
    return;
  }
  // O token da conta é endereçado pelo id dela, não por /me (como no publicar.py).
  const r = await fetch(`${env.IG_API || "https://graph.facebook.com/v21.0"}/${env.IG_CONTA || conta || "me"}/messages`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${env.IG_TOKEN}` },
    body: JSON.stringify({ recipient: { id: para }, message }),
  });
  // O texto do erro da Meta não traz o token; o id de quem recebe fica fora do log.
  if (!r.ok) console.error(`[instagram] a Meta recusou a resposta: HTTP ${r.status} ${(await r.text()).slice(0, 300)}`);
}
