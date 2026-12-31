/**
 * Gera em mcp/dados/ os arquivos que o servidor MCP lê: um por cidade e estado, a lista de lugares e um ranking
 * por indicador. As contas não são refeitas aqui: gerar/lugares.ts chama as mesmas funções de site/src/lib que
 * montam as páginas, então o MCP e o site dão sempre o mesmo número. As emendas por político (dados/emendas/) vêm depois, de
 * pipeline/…/mcp_emendas.py: `npm run gerar` roda os dois, e este apaga dados/ inteiro antes de gravar.
 *
 * Uso: node gerar.mjs   (precisa de site/public/data e das dependências do site instaladas)
 */
import { createRequire } from "node:module";
import { mkdir, rm, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const aqui = path.dirname(fileURLToPath(import.meta.url));
const site = path.resolve(aqui, "../site");
const { createServer } = await import(pathToFileURL(createRequire(path.join(site, "package.json")).resolve("vite")).href);

const inicio = Date.now();
const vite = await createServer({
  root: site, configFile: false, logLevel: "error", appType: "custom", envFile: false,
  server: { middlewareMode: true, hmr: false, watch: null, ws: false },
  optimizeDeps: { noDiscovery: true },
});
try {
  const { gerar } = await vite.ssrLoadModule(path.join(aqui, "gerar/lugares.ts"));
  const arquivos = await gerar();
  const destino = path.join(aqui, "dados");
  await rm(destino, { recursive: true, force: true });
  const pastas = new Set([...arquivos.keys()].map((f) => path.join(destino, path.dirname(f))));
  for (const p of pastas) await mkdir(p, { recursive: true });
  let bytes = 0;
  const lista = [...arquivos];
  for (let i = 0; i < lista.length; i += 200) {
    await Promise.all(lista.slice(i, i + 200).map(([f, conteudo]) => {
      const texto = JSON.stringify(conteudo);
      bytes += Buffer.byteLength(texto);
      return writeFile(path.join(destino, f), texto);
    }));
  }
  console.log(`${arquivos.size} arquivos, ${(bytes / 1e6).toFixed(1)} MB, ${((Date.now() - inicio) / 1000).toFixed(0)} s`);
} finally {
  await vite.close();
}
