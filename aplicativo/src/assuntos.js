// Os assuntos do Início e onde cada um abre: na cidade e no estado, uma tela do aplicativo; no governo federal, uma página do site. Sem nada da tela, para dar
// para testar sozinho (teste/assuntos.test.js).

/** [código, nome, na cidade, no estado, no governo federal]; cada lugar é [o que se vê lá, endereço]. */
export const ASSUNTOS = [
  ["saude", "Saúde", ["o gasto da prefeitura", "#/area/saude"], ["o gasto do estado", "#/estado/area/saude"], ["o gasto do governo federal", "/explorer?ano=ANO&f=funcao:10&por=subfuncao&refin=0"]],
  ["educacao", "Educação", ["o gasto da prefeitura", "#/area/educacao"], ["o gasto do estado", "#/estado/area/educacao"], ["o gasto do governo federal", "/explorer?ano=ANO&f=funcao:12&por=subfuncao&refin=0"]],
  ["obras", "Obras", ["obras federais paradas", "#/p/obras-paradas"], ["obras federais paradas", "#/estado/p/obras-paradas"], ["obras federais paradas", "/obras/paradas"]],
  ["emendas", "Emendas", ["o que chegou à cidade", "#/cap/emendas"], ["o que chegou ao estado", "#/estado/cap/emendas"], ["quem manda e para onde vai", "/emendas"]],
  ["salarios", "Salários", ["quem trabalha na prefeitura", "#/cap/servidores"], ["quem trabalha no estado", "#/estado/cap/servidores"], ["quem ganha acima do teto", "/supersalarios"]],
  ["impostos", "Impostos", ["de onde vem o dinheiro", "#/cap/de-onde"], ["que impostos ele cobra", "#/estado/p/impostos"], ["para quem vai cada imposto", "/impostos"]],
  ["compras", "Compras", ["o que a prefeitura compra", "#/cap/compras"], ["o que o estado compra", "#/estado/cap/compras"], ["a busca em todos os contratos", "/contratos"]],
  ["contas", "Dívidas e contas", ["se sobrou ou faltou", "#/p/prefeitura"], ["a dívida e as contas", "#/estado/cap/contas"], ["a dívida do governo federal", "/divida"]],
];
/** Brasília é cidade e estado ao mesmo tempo: as telas dela têm os assuntos dos dois (scripts/estados.mjs), alguns noutro lugar. */
const BRASILIA = {
  saude: ["o gasto do governo do DF"], educacao: ["o gasto do governo do DF"], emendas: ["o que chegou ao DF"], salarios: ["quem trabalha no governo do DF"], impostos: ["que impostos ele cobra", "#/p/impostos"],
  compras: ["o que o governo do DF compra"], contas: ["a dívida e as contas", "#/cap/contas"],
};
/** Quem não escolheu nada vê estes. */
export const COMUNS = ["saude", "educacao", "emendas", "contas"];

/** Os assuntos que aparecem no Início, na ordem de sempre. */
export const escolhidos = (gosta) => ASSUNTOS.filter(([cod]) => (gosta.assuntos.length ? gosta.assuntos : COMUNS).includes(cod));

/** Os lugares de quem escolheu `cidade`: ela, o estado e o país. Brasília já é o estado dela; sem cidade, só o país. `tipo` é o que se lê embaixo do nome. */
export function lugares(cidade, estados) {
  const df = cidade?.uf === "DF";
  return [
    ...(cidade ? [{ lugar: "cidade", nome: cidade.nome, tipo: df ? "cidade e estado" : "cidade", endereco: "#/dinheiro" }] : []),
    ...(cidade && !df ? [{ lugar: "estado", nome: estados[cidade.uf], tipo: "estado", endereco: "#/estado/dinheiro" }] : []),
    { lugar: "uniao", nome: "Brasil", tipo: "país", endereco: "/explorer" },
  ];
}
/** Onde o assunto abre em cada lugar: [{lugar, nome, ve, endereco}]. `ano`: o das contas do governo federal, que são uma página por ano. */
export function aberturas(cod, cidade, estados, ano = new Date().getFullYear() - 1) {
  const [, , ...onde] = ASSUNTOS.find(([c]) => c === cod), df = cidade?.uf === "DF" ? BRASILIA[cod] ?? [] : [];
  return lugares(cidade, estados).map(({ lugar, nome }) => {
    const [ve, endereco] = onde[["cidade", "estado", "uniao"].indexOf(lugar)];
    return { lugar, nome, ve: (lugar === "cidade" && df[0]) || ve, endereco: ((lugar === "cidade" && df[1]) || endereco).replace("ANO", ano) };
  });
}
