import { createReadStream, existsSync } from "node:fs";
import { basename } from "node:path";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";

// No computador, os arquivos das cidades vêm de data/publico (uv run aplicativo); no aparelho, do bucket.
const PASTA = fileURLToPath(new URL("../data/publico/aplicativo/v1/", import.meta.url));
const dadosLocais = {
  name: "dados-locais",
  configureServer(servidor) {
    servidor.middlewares.use("/dados", (pedido, resposta) => {
      const arquivo = PASTA + basename(pedido.url.split("?")[0]);
      if (!existsSync(arquivo)) { resposta.statusCode = 404; return resposta.end(); }
      resposta.setHeader("Content-Type", "application/json; charset=utf-8");
      createReadStream(arquivo).pipe(resposta);
    });
  },
};

export default defineConfig({ base: "./", build: { target: "es2022" }, server: { watch: { ignored: ["**/android/**", "**/_*"] } }, plugins: [dadosLocais] });
