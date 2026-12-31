// O texto da página da cidade, arrumado para virar uma tela por pergunta: node --test
import assert from "node:assert/strict";
import test from "node:test";
import { duvidar, igualar, lapidar } from "../scripts/lapidar.mjs";

const um = (q) => lapidar({ perguntas: { q: { id: "q", p: "?", r: [], b: [], ...q } } }).perguntas.q;

test("a palavra técnica é explicada na primeira vez, sem repetir a marca que a página já deu", () => {
  assert.deepEqual(um({ r: ["É a mediana. A mediana é a do meio."] }).r, ["É a <g mediana>mediana</g>. A mediana é a do meio."]);
  assert.deepEqual(um({ r: ["A <g mediana>mediana</g> e a mediana."] }).r, ["A <g mediana>mediana</g> e a mediana."]);
});
test("quem apoiou as emendas: primeiro quanto a cidade recebeu, depois o que são as comissões", () => {
  const antes = "As comissões da Câmara e do Senado também escolhem para onde vai uma parte do dinheiro. Em 2025, Mata recebeu <b>R$\u00a02,7\u00a0milhões</b> assim";
  const certo = (resto) => `Em 2025, Mata recebeu <b>R$\u00a02,7\u00a0milhões</b> das comissões da Câmara e do Senado${resto}. Elas também escolhem para onde vai uma parte do dinheiro.`;
  for (const resto of ["", ", em duas emendas"]) assert.equal(um({ id: "emendas-apoio", r: [`${antes}${resto}.`] }).r[0], certo(resto));
});
test("a diferença é a dos dois números da tela", () => {
  const b = [{ t: "medida", l: [["Aqui", "R$\u00a01.819", 100, 1], ["Parecidas", "R$\u00a01.421", 78]], nota: "R$\u00a0397 a mais por morador" }];
  assert.equal(um({ b }).b[0].nota, "R$\u00a0398 a mais por morador");
});
test("some o que só existe no site", () => {
  assert.equal(um({ r: ["O município, que no resto da página chamamos de cidade, tem o o maior salário."] }).r[0], "O município, que aqui chamamos de cidade, tem o maior salário.");
});
test("o que só faz sentido na página do site sai ou vira outra pergunta", () => {
  assert.equal(um({ r: ["Só contagens: nenhum nome sai desta página."] }).r[0], "Só contagens: nenhum nome aparece aqui.");
  assert.equal(um({ m: ["As outras estão no cartão das emendas parlamentares."] }).m[0], "As outras estão em <r #/p/emendas>emendas parlamentares</r>.");
  assert.equal(um({ m: ["Conta só o que foi pago. O nome de cada fornecedor leva aos contratos dele no <g pncp>Portal Nacional de Contratações Públicas</g>."] }).m[0], "Conta só o que foi pago.");
  assert.deepEqual(um({ b: [{ t: "rotulo", x: "Fora da letra, por enquanto" }, { t: "rotulo", x: "Outro" }] }).b, [{ t: "rotulo", x: "Outro" }]);
  assert.equal(um({ r: ["O portal pede captcha."] }).r[0], "O portal pede para provar que você não é um robô.");
});
test("a letra que veio como código volta a ser letra; o marcador sem desenho sai", () => {
  assert.equal(um({ r: ["J &amp; J &#193;gua&#61485; e&#1048579; luz"] }).r[0], "J & J Água e luz");
  assert.equal(um({ r: ["ACADEMIA DA SA\u00c3\u00baDE S\u00c3\u00a3O e MANHÃ\u00a0clara"] }).r[0], "ACADEMIA DA SAúDE SãO e MANHÃ\u00a0clara");   // acento quebrado no texto do órgão
  assert.equal(um({ r: ['<a href="https://x.br/?a=1&amp;b=2">portal</a>'] }).r[0], '<a href="https://x.br/?a=1&b=2">portal</a>');
});
test("CPF cortado sai do nome de quem recebeu; o número de um convênio fica no nome da compra", () => {
  const b = () => [{ t: "lista", l: [{ n: "Fulana de Tal 123456789", v: "R$\u00a01 mil", s: "Fulana de Tal 1234567890 · Secretaria" }] }];
  const de = (id) => lapidar({ perguntas: { [id]: { id, p: "?", r: [], b: b() } } }).perguntas[id].b[0].l[0];
  assert.deepEqual([de("pagamentos").n, de("pagamentos").s], ["Fulana de Tal", "Fulana de Tal · Secretaria"]);
  assert.equal(de("contratos").n, "Fulana de Tal 123456789");
});

const contas = () => ({
  areas: { id: "areas", r: ["Gastou <b>R$\u00a01 mil</b>. Isso fica 1.409,0% acima da <g mediana>mediana</g> das cidades de 5 a 10 mil moradores (R$\u00a02), que aqui chamamos de cidades parecidas. Saúde e educação levam R$\u00a060 de cada R$\u00a0100."], b: [{ t: "p", x: "Pagou <b>R$\u00a01</b>. O gasto comprometido subiu 1.311,6% em relação a 2021." }] },
  receitas: { id: "receitas", r: ["De cada R$\u00a0100, <b>R$\u00a015</b> ela mesma arrecadou; o resto veio de fora. Os gastos somaram R$\u00a09: <b>faltaram R$\u00a08</b>, 4,3% da receita."], b: [{ t: "lista", l: [{ n: "<g fundeb>Do Fundeb</g>", v: "R$\u00a09", s: "R$\u00a017 de cada R$\u00a0100 · fundo da educação" }] }] },
  "de-onde": { id: "de-onde", r: [], b: [{ t: "riscos", l: [{ n: "Impostos e taxas da cidade", v: "R$\u00a014" }, { n: "Fundo da educação", v: "R$\u00a016" }] }] },
  prefeitura: { id: "prefeitura", r: [], b: [{ t: "conta", l: [{ n: "Faltou", v: "R$\u00a08", s: "R$\u00a04 para cada R$\u00a0100 que entraram. A prefeitura usou dinheiro guardado ou deixou contas para o ano seguinte" }] }, { t: "aviso", x: "Os números de 2022 podem estar errados nas contas que a prefeitura entregou." }] },
  vida: { id: "vida", r: ["Fica."], b: [] },
  imposto: { id: "imposto", r: ["Tudo o que pagaram em 2022."], b: [{ t: "conta", l: [{ n: "Pagou", v: "R$\u00a09" }, { n: "Voltou, pelo menos", v: "R$\u00a08" }, { n: "Diferença", v: "R$\u00a01", s: "saiu mais do que voltou, pelo que dá para medir" }, { n: "Voltou a mais", v: "R$\u00a01", s: "chegou mais do que saiu" }] }] },
  "estado-aqui": { id: "estado-aqui", r: ["Em 2022, o governo do estado pagou <b>R$\u00a010,4 milhões</b> em salários. A prefeitura gastou R$\u00a06,9 milhões no mesmo ano."], b: [] },
});
test("no ano que pode estar errado, cada pergunta das contas diz isso primeiro e não conclui nada", () => {
  const q = duvidar(contas(), 2022, new Set([2022])), aviso = "Os números de 2022 podem estar errados na conta que a prefeitura entregou. <r #/p/avisos>Veja o motivo</r>";
  for (const id of ["areas", "receitas", "de-onde", "prefeitura"]) { assert.deepEqual(q[id].b[0], { t: "aviso", x: aviso }, id); assert.equal(q[id].b.filter((b) => b.t === "aviso").length, 1, id); }
  assert.equal(q.areas.r[0], "Gastou <b>R$\u00a01 mil</b>. A <g mediana>mediana</g> das cidades de 5 a 10 mil moradores, que aqui chamamos de cidades parecidas, é de R$\u00a02. Saúde e educação levam R$\u00a060 de cada R$\u00a0100.");
  assert.equal(q.areas.b[1].x, "Pagou <b>R$\u00a01</b>.");
  assert.match(q.receitas.r[0], /<b>faltaram R\$\u00a08<\/b>\.$/);
  assert.equal(q.prefeitura.b[1].l[0].s, "R$\u00a04 para cada R$\u00a0100 que entraram");
  assert.deepEqual(q.vida, contas().vida);
  assert.deepEqual([q.imposto.b[0].x, q.imposto.b[1].l.map((l) => l.n)], [aviso, ["Pagou", "Voltou, pelo menos"]]);
  assert.deepEqual([q["estado-aqui"].r[0], q["estado-aqui"].b], ["Em 2022, o governo do estado pagou <b>R$\u00a010,4 milhões</b> em salários.", []]);   // sem número da prefeitura na tela, não precisa do aviso
});
test("no ano certo, só sai a comparação com o ano errado; as contas antigas dizem de que ano são", () => {
  assert.deepEqual(duvidar(contas(), 2022, new Set()), contas());
  assert.equal(duvidar(contas(), 2022, new Set([2021])).areas.b[0].x, "Pagou <b>R$\u00a01</b>.");
  const q = duvidar(contas(), 2022, new Set(), "A prefeitura não entregou ao Tesouro as contas de 2023.");
  assert.equal(q["de-onde"].b[0].x, "O dinheiro aqui é o de 2022. A prefeitura não entregou ao Tesouro as contas de 2023.");
  assert.equal(q.areas.b[0].t, "p");   // esta já diz o ano
});
test("o mesmo dinheiro tem o mesmo número nas duas telas", () => {
  const q = contas();
  igualar(q, 61);
  assert.match(q.areas.r[0], /levam R\$\u00a061 de cada/);
  assert.match(q.receitas.r[0], /<b>R\$\u00a014<\/b> ela mesma/);
  assert.equal(q.receitas.b[0].l[0].s, "R$\u00a016 de cada R$\u00a0100 · fundo da educação");
});
