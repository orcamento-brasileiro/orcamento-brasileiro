// O site aberto por dentro: as funções de site/src/lib e as páginas montadas na memória, com os mesmos dados de site/public/data. É o que os
// scripts daqui usam para que o aplicativo tenha os números do site, e não uma segunda conta.
import { mkdtempSync, rmSync } from "node:fs";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { fileURLToPath, pathToFileURL } from "node:url";

export async function abrirSite() {
  const SITE = fileURLToPath(new URL("../../site/", import.meta.url)), req = createRequire(`${SITE}package.json`);
  process.chdir(SITE);   // o Astro procura a pasta de onde é chamado
  const { getViteConfig } = await import(pathToFileURL(req.resolve("astro/config")).href), { createServer } = await import(pathToFileURL(req.resolve("vite")).href);
  const cacheDir = mkdtempSync(`${tmpdir()}/orcamento-vite-`);
  process.on("exit", () => rmSync(cacheDir, { recursive: true, force: true }));
  const vite = await createServer(await getViteConfig(
    // Cada processo com a sua pasta: vários abrindo o site ao mesmo tempo, com ela vazia, atropelavam a mesma.
    { cacheDir, server: { middlewareMode: true, hmr: false, watch: null }, logLevel: "error", optimizeDeps: { noDiscovery: true }, appType: "custom" },
    { root: SITE, logLevel: "error", devToolbar: { enabled: false } })({ mode: "production", command: "serve" }));
  const container = await (await vite.ssrLoadModule("astro/container")).experimental_AstroContainer.create();
  // As peças que só funcionam no navegador ficam vazias.
  container.addServerRenderer({ name: "@astrojs/solid-js", renderer: { name: "@astrojs/solid-js", check: async () => true, renderToStaticMarkup: async () => ({ html: "" }) } });
  const pecas = new Map(), montar = async (arquivo, opcoes) => {
    if (!pecas.has(arquivo)) pecas.set(arquivo, (await vite.ssrLoadModule(arquivo)).default);
    return (await container.renderToString(pecas.get(arquivo), opcoes)).replace(/ data-astro-source-(file|loc)="[^"]*"/g, "");
  };
  return {
    lib: (nome) => vite.ssrLoadModule(`/src/lib/${nome}.ts`),
    /** O HTML de um componente do site. */
    peca: (caminho, props) => montar(`/src/components/${caminho}.astro`, { props }),
    /** O HTML de uma página inteira do site: "divida", "impostos/carga-e-renuncias". */
    pagina: (caminho) => montar(`/src/pages/${caminho}.astro`, { partial: false, request: new Request(`https://orcamento.com.br/${caminho}/`) }),
    fechar: () => vite.close(),
  };
}
