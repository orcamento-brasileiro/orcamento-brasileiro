import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { LIGADO } from "../src/ligado.js";

test("a conversa e o mapa dos vizinhos estão desligados, e nenhum arquivo do projeto os liga", () => {
  assert.deepEqual(LIGADO, { conversa: false, vizinhos: false });
  for (const arquivo of ["../package.json", "../vite.config.js", "../../.github/workflows/aplicativo.yml"]) {
    let texto = "";
    try { texto = readFileSync(new URL(arquivo, import.meta.url), "utf8"); } catch { continue; }
    assert.ok(!texto.includes("VITE_LIGAR"), arquivo);
  }
});
