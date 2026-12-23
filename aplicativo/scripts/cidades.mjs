// A lista das cidades que vai dentro do aplicativo, para a busca funcionar na hora e sem internet: node scripts/cidades.mjs
import { writeFileSync } from "node:fs";

const lista = await (await fetch("https://orcamentobrasileiro.com.br/cidades/lista.json")).json();
const saida = lista
  .sort((a, b) => b[3] - a[3])
  .map(([nome, uf, , , ibge]) => [nome.replace(" (Distrito Federal)", ""), uf, ibge === 53 ? 5300108 : ibge]);
writeFileSync(new URL("../src/cidades.json", import.meta.url), JSON.stringify(saida));
console.log(`${saida.length} cidades`);
