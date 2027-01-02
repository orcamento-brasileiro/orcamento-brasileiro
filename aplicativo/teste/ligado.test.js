import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { fileURLToPath } from "node:url";
import { loadEnv } from "vite";
import { LIGADO } from "../src/ligado.js";

test("a conversa, o ajudante e o mapa dos vizinhos estão desligados, e nenhum arquivo do projeto os liga", () => {
  assert.deepEqual(LIGADO, { conversa: false, ajudante: false, vizinhos: false });
  for (const arquivo of ["../package.json", "../vite.config.js", "../../.github/workflows/aplicativo.yml"]) {
    let texto = "";
    try { texto = readFileSync(new URL(arquivo, import.meta.url), "utf8"); } catch { continue; }
    assert.ok(!texto.includes("VITE_LIGAR"), arquivo);
  }
});
test("nem um arquivo .env, nem o terminal em que a versão é feita", () => {   // o .env não aparece no git, e o Vite o lê
  const { VITE_LIGAR, VITE_CONVERSA, VITE_VIZINHOS } = loadEnv("production", fileURLToPath(new URL("..", import.meta.url)), "VITE_");
  assert.deepEqual([VITE_LIGAR, VITE_CONVERSA, VITE_VIZINHOS], [undefined, undefined, undefined]);
});
test("o aplicativo não pede o microfone", () => {
  assert.ok(!readFileSync(new URL("../android/app/src/main/AndroidManifest.xml", import.meta.url), "utf8").includes("RECORD_AUDIO"));
  assert.ok(!readFileSync(new URL("../ios/Info.plist", import.meta.url), "utf8").includes("NSMicrophoneUsageDescription"));
});
