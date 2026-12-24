// Só para quem pôs o site na tela do celular (quem registra é o topo de src/layouts/Base.astro). Não guarda página nem dado nenhum:
// tudo vem da rede, sempre atual. Serve só para, sem internet, mostrar um aviso nosso em vez da tela de erro do aparelho.
const AVISO = `<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Sem internet · Orçamento Brasileiro</title>
<style>
  body { margin: 0; min-height: 100vh; min-height: 100dvh; display: grid; place-content: center; padding: 24px; box-sizing: border-box; background: #f7f4ec; color: #191919; font: 17px/1.5 Inter, system-ui, sans-serif; text-align: center }
  h1 { font: 700 28px/1.2 "Source Serif 4", Georgia, serif; margin: 0 0 8px }
  p { margin: 0 auto 24px; max-width: 30ch; color: #4a4740 }
  button { font: 600 17px/1 Inter, system-ui, sans-serif; min-height: 48px; padding: 0 24px; border: 0; border-radius: 6px; background: #0e6b3b; color: #fff; justify-self: center }
</style></head><body>
<h1>Sem internet</h1><p>Os números vêm direto do site. Confira a conexão e tente de novo.</p>
<button type="button" onclick="location.reload()">Tentar de novo</button>
<script>addEventListener("online", () => location.reload())</script></body></html>`;

addEventListener("install", () => skipWaiting());
addEventListener("activate", (e) => e.waitUntil(clients.claim()));
addEventListener("fetch", (e) => {
  if (e.request.mode !== "navigate") return;
  e.respondWith(fetch(e.request).catch(() => new Response(AVISO, { status: 503, headers: { "Content-Type": "text/html; charset=utf-8" } })));
});
