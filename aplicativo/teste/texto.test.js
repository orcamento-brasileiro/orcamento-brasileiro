import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { caminho } from "../src/dados.js";
import { FALAS } from "../src/lugar.js";
import { buscador, curta, deCidade, emCidade, moeda, numeroEFrase, paraBusca, primeiraFrase, procurar, rico, visivel } from "../src/texto.js";

const cidades = JSON.parse(readFileSync(new URL("../src/cidades.json", import.meta.url)));

test("busca sem acento, da maior para a menor, e Brasília com o código certo", () => {
  assert.deepEqual(procurar(cidades, "uberl")[0], ["Uberlândia", "MG", 3170206]);
  assert.equal(procurar(cidades, "sao p")[0][0], "São Paulo");
  assert.deepEqual(procurar(cidades, "brasilia")[0], ["Brasília", "DF", 5300108]);
  assert.equal(procurar(cidades, "  ").length, 0);
  assert.equal(cidades.length, 5570);
});

test("toda cidade aparece quando a pessoa escreve o nome dela, e vem primeiro com o estado junto", () => {
  assert.deepEqual(cidades.filter((c) => !procurar(cidades, c[0]).includes(c)), []);
  assert.deepEqual(cidades.filter((c) => procurar(cidades, `${c[0]} ${c[1]}`)[0] !== c), []);
  const nomes = (b) => procurar(cidades, b).map(([n, uf]) => `${n}/${uf}`);
  assert.equal(nomes("bom jesus/rs")[0], "Bom Jesus/RS");
  assert.equal(nomes("santana ba")[0], "Santana/BA");
  assert.equal(nomes("itá")[0], "Itá/SC");   // o nome exato vem antes de Itaquaquecetuba
  assert.equal(nomes("jesus da lapa")[0], "Bom Jesus da Lapa/BA");   // e do meio do nome também
  assert.deepEqual(nomes("cidade que não existe"), []);
});

test("a busca acha todas as palavras, em qualquer ordem, no singular e no plural", () => {
  const acha = (busca, texto) => buscador(busca)(paraBusca(texto));
  assert.ok(acha("coleta de lixo", "Ruas e obras: lixo, coleta e praças"));
  assert.ok(acha("médicos", "Falta médico no posto") && acha("hospital", "Os hospitais") && acha("licitações", "Sem licitação") && acha("professores", "professor") && acha("vagens", "vagem"));
  assert.ok(acha("prado weliton", "Weliton Prado") && acha("ubsf tib", "Tibery, UBSF"));
  assert.ok(!acha("coleta de lixo", "coleta de sangue") && !acha("arte", "parte"));   // todas as palavras, e só do começo delas
  assert.ok(acha("de", "Dedetização"));   // sozinha, a palavra pequena vale
  assert.equal(buscador(" - "), null);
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
  assert.equal(rico("a <g mediana>mediana</g>"), 'a <span role="button" tabindex="0" class="termo" data-termo="mediana">mediana</span>');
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
  assert.equal(curta({ r: ["Não. Era <b>R$ 34</b> em 2007. Hoje são 44."], b: [] }), "Não. Era R$ 34 em 2007");
  // Poucas palavras, sem número, não respondem numa lista: vai a frase seguinte também, se couber.
  assert.equal(curta({ r: ["Sim, com atraso. Ela sobe depois."], b: [] }), "Sim, com atraso. Ela sobe depois");
  assert.equal(curta({ r: ["Por dois motivos. " + "Um motivo muito comprido ".repeat(8).trim() + "."], b: [] }), "Por dois motivos");
  assert.equal(curta({ r: ["Foram 34. Hoje são 44."], b: [] }), "Foram 34");
  assert.equal(curta({ r: [], b: [{ t: "destaques", l: [["O Banco Central", "Decide."], ["Quem empresta", "Cobra."]] }] }), "O Banco Central. Quem empresta");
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

test("o número da frase vira o número grande, com o resto ao lado", () => {
  const e = "\u00a0", com = (f) => numeroEFrase(f);
  assert.deepEqual(com(`A prefeitura gasta R$${e}398 a mais por morador no ano com a saúde do que as cidades parecidas.`), [`R$${e}398 a mais`, "com a saúde, por morador no ano, do que nas cidades parecidas"]);
  assert.deepEqual(com(`A Câmara de Vereadores custa R$${e}9 a menos por morador no ano.`), [`R$${e}9 a menos`, "com a Câmara de Vereadores, por morador no ano, do que nas cidades parecidas"]);
  assert.deepEqual(com(`Em 2024, <b>25 moradores</b> foram vítimas de homicídio: <b>23,0 a cada 100 mil</b>, acima do meio.`), ["25", "moradores foram vítimas de homicídio em 2024: <b>23,0 a cada 100 mil</b>, acima do meio"]);
  assert.deepEqual(com("De cada 100 bebês, 82 estão com as vacinas em dia."), ["82", "de cada 100 bebês estão com as vacinas em dia"]);
  assert.deepEqual(com(`Em 2025, a cidade recebeu <b>R$${e}67,1${e}milhões</b>.`), [`R$${e}67,1${e}milhões`, "foi o que a cidade recebeu em 2025"]);   // o ponto do fim não entra no número
  assert.equal(com("A prefeitura não declarou quanto recebeu."), null);
  assert.equal(com(undefined), null);
});

test("as frases do estado e de Brasília, escritas com as palavras de lugar.js, também viram número grande", () => {
  const e = "\u00a0", comeca = ({ quem }) => quem[0].toUpperCase() + quem.slice(1);
  assert.deepEqual(numeroEFrase(`${comeca(FALAS.estado)} gasta R$${e}551 a mais por morador no ano com a educação.`), [`R$${e}551 a mais`, "com a educação, por morador no ano, do que nos outros estados"]);
  assert.equal(numeroEFrase(`${comeca(FALAS.df)} gasta R$${e}2.094 por morador no ano com a saúde.`)[0], `R$${e}2.094`);
});

test("no estado, o que leva a outra pergunta leva à pergunta do estado", () => {
  assert.equal(rico("<r #/p/areas>veja</r>", (onde) => onde.replace("#/", "#/estado/")), '<a href="#/estado/p/areas">veja</a>');
});

test("os trilhões ficam junto do número grande", () => {
  const e = "\u00a0";
  assert.deepEqual(numeroEFrase(`<b>R$${e}7,2${e}trilhões</b> no fim de 2025, já descontado o que ele tem.`), [`R$${e}7,2${e}trilhões`, "no fim de 2025, já descontado o que ele tem"]);
});
