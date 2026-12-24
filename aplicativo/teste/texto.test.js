import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { caminho } from "../src/dados.js";
import { curta, deCidade, emCidade, moeda, primeiraFrase, procurar, rico, visivel } from "../src/texto.js";

const cidades = JSON.parse(readFileSync(new URL("../src/cidades.json", import.meta.url)));

test("busca sem acento, da maior para a menor, e Brasília com o código certo", () => {
  assert.deepEqual(procurar(cidades, "uberl")[0], ["Uberlândia", "MG", 3170206]);
  assert.equal(procurar(cidades, "sao p")[0][0], "São Paulo");
  assert.deepEqual(procurar(cidades, "brasilia")[0], ["Brasília", "DF", 5300108]);
  assert.equal(procurar(cidades, "  ").length, 0);
  assert.equal(cidades.length, 5570);
});

test("o endereço da cidade é o do site", () => {
  assert.equal(caminho(["Uberlândia", "MG", 3170206]), "/cidades/mg/uberlandia");
  assert.equal(caminho(["Alta Floresta D'Oeste", "RO", 1100015]), "/cidades/ro/alta-floresta-d-oeste");
  assert.equal(caminho(["Outra", "SP", 1, "/cidades/sp/outra-coisa"]), "/cidades/sp/outra-coisa");
});

test("o texto dos arquivos: só as quatro marcas passam, o resto sai escapado", () => {
  assert.equal(rico("<b>R$ 10</b> & <i>mais</i>"), "<b>R$ 10</b> &amp; &lt;i&gt;mais&lt;/i&gt;");
  assert.equal(rico('<a href="https://a.gov.br/?x=1&y=2">portal</a>'), '<a href="https://a.gov.br/?x=1&amp;y=2">portal</a>');
  assert.equal(rico('<a href="javascript:alert(1)">não</a>'), "não");
  assert.equal(rico("a <g mediana>mediana</g>"), 'a <button type="button" class="termo" data-termo="mediana">mediana</button>');
  assert.equal(rico("<r #/p/capag>nota</r>", (onde) => onde === "#/p/capag"), '<a href="#/p/capag">nota</a>');
  assert.equal(rico("<r #/p/capag>nota</r>", () => false), "nota");
  assert.equal(rico('<g x"onclick=1>a</g><script>'), "a&lt;script&gt;");
});

test("a primeira frase não para em abreviatura nem em número", () => {
  assert.equal(primeiraFrase("Recebe R$ 1.242 por mês. O resto vem depois."), "Recebe R$ 1.242 por mês.");
  assert.equal(primeiraFrase("Pela Constituição (art. 37), é assim. Fim."), "Pela Constituição (art. 37), é assim.");
  assert.equal(primeiraFrase("<b>De cada R$ 100, R$ 51.</b> Mais."), "<b>De cada R$ 100, R$ 51.</b>");
  assert.equal(curta({ r: ["<b>122 unidades</b> da prefeitura. Outra."], b: [] }), "122 unidades da prefeitura");
  assert.equal(curta({ r: [], b: [{ t: "p", x: "122 escolas. Mais." }] }), "122 escolas");
});

test("a busca lê o que a pessoa lê, e não os nomes dos campos", () => {
  const t = visivel([{ t: "medida", lado: "m", n: "Vacinas", l: [["Aqui", "<b>82</b>", 100]], ir: "#/p/x" }, { t: "lista", l: [{ n: "UBS Brasil", s: "Planalto", u: "https://x" }] }]);
  assert.match(t, /Vacinas/); assert.match(t, /UBS Brasil Planalto|UBS Brasil/); assert.match(t, /82/);
  assert.doesNotMatch(t, /medida|lista|https|#\/p/);
});

test("o nome da cidade com artigo e o dinheiro como o site escreve", () => {
  assert.equal(`${deCidade("Rio de Janeiro")} ${emCidade("Uberlândia")}`, "do Rio de Janeiro em Uberlândia");
  assert.deepEqual([67093000, 1055419922, 5125, 80].map(moeda), ["R$\u00a067,1\u00a0mi", "R$\u00a01,1\u00a0bi", "R$\u00a05\u00a0mil", "R$\u00a080"]);
});
