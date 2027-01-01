// Os assuntos que a pessoa pode escolher e onde cada um está: na cidade e no estado, uma tela do aplicativo; no governo federal, uma página do site. Sem nada
// da tela, para dar para testar sozinho (teste/assuntos.test.js).

/** [código, nome, na cidade, no estado, no governo federal]; cada lugar é [nome do botão, endereço]. */
export const ASSUNTOS = [
  ["saude", "Saúde", ["Saúde", "#/area/saude"], ["Saúde", "#/estado/area/saude"], ["Saúde", "/explorer?ano=ANO&f=funcao:10&por=subfuncao&refin=0"]],
  ["educacao", "Educação", ["Educação", "#/area/educacao"], ["Educação", "#/estado/area/educacao"], ["Educação", "/explorer?ano=ANO&f=funcao:12&por=subfuncao&refin=0"]],
  ["obras", "Obras", ["Ruas e obras", "#/area/ruas"], ["Obras paradas", "#/estado/p/obras-paradas"], ["Obras", "/obras"]],
  ["emendas", "Emendas", ["Emendas", "#/cap/emendas"], ["Emendas", "#/estado/cap/emendas"], ["Emendas", "/emendas"]],
  ["salarios", "Salários", ["Servidores", "#/cap/servidores"], ["Servidores", "#/estado/cap/servidores"], ["Salários acima do teto", "/supersalarios"]],
  ["impostos", "Impostos", ["De onde vem", "#/cap/de-onde"], ["De onde vem", "#/estado/p/receitas"], ["Impostos", "/impostos"]],
  ["compras", "Compras", ["Compras", "#/cap/compras"], ["Compras", "#/estado/cap/compras"], ["Contratos", "/contratos"]],
  ["contas", "Dívidas e contas", ["Sobrou ou faltou", "#/p/prefeitura"], ["Dívidas e contas", "#/estado/cap/contas"], ["A dívida", "/divida"]],
];
/** Brasília é cidade e estado ao mesmo tempo: as telas dela têm os assuntos dos dois (scripts/estados.mjs), alguns noutro lugar. */
const BRASILIA = { impostos: "#/p/receitas", contas: "#/cap/contas" };
/** Quem não escolheu nada vê estes. */
export const COMUNS = ["saude", "educacao", "emendas", "contas"];
export const LUGARES = ["cidade", "estado", "uniao"];

/** O que aparece em "Para você": cada lugar com a tela dele e os botões dos assuntos. Sem cidade, só o governo federal. */
export function paraVoce(cidade, gosta, estados, ano = new Date().getFullYear() - 1) {
  const df = cidade?.uf === "DF", lugares = LUGARES.filter((l) => gosta.lugares.includes(l) && (l === "uniao" || (cidade && !(l === "estado" && df))));
  if (!lugares.length) lugares.push(cidade ? "cidade" : "uniao");
  const escolhidos = ASSUNTOS.filter(([cod]) => (gosta.assuntos.length ? gosta.assuntos : COMUNS).includes(cod));
  return lugares.map((l) => ({
    lugar: l,
    nome: { cidade: cidade?.nome, estado: estados[cidade?.uf], uniao: "Governo federal" }[l],
    endereco: { cidade: "#/dinheiro", estado: "#/estado/dinheiro", uniao: "/explorer" }[l],
    botoes: escolhidos.map((a) => { const [nome, onde] = a[2 + LUGARES.indexOf(l)]; return [nome, (l === "cidade" && df && BRASILIA[a[0]]) || onde.replace("ANO", ano), a[0]]; }),
  }));
}
