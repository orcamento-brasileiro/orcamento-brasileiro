// Os assuntos que a pessoa pode escolher e onde cada um está: na cidade, uma tela do aplicativo; no estado e no governo federal, uma página do
// site. Sem nada da tela, para dar para testar sozinho (teste/assuntos.test.js).
import { caminho } from "./dados.js";

/** [código, nome, na cidade, no estado, no governo federal]; cada lugar é [nome do botão, endereço]. */
export const ASSUNTOS = [
  ["saude", "Saúde", ["Saúde", "#/area/saude"], ["Saúde", "#saude"], ["Saúde", "/explorer?ano=ANO&f=funcao:10&por=subfuncao&refin=0"]],
  ["educacao", "Educação", ["Educação", "#/area/educacao"], ["Educação", "#educacao"], ["Educação", "/explorer?ano=ANO&f=funcao:12&por=subfuncao&refin=0"]],
  ["obras", "Obras", ["Ruas e obras", "#/area/ruas"], ["Obras paradas", "#obras-paradas"], ["Obras", "/obras"]],
  ["emendas", "Emendas", ["Emendas", "#/cap/emendas"], ["Emendas", "#emendas"], ["Emendas", "/emendas"]],
  ["salarios", "Salários", ["Servidores", "#/cap/servidores"], ["Servidores", "#servidores"], ["Salários acima do teto", "/supersalarios"]],
  ["impostos", "Impostos", ["De onde vem", "#/cap/de-onde"], ["De onde vem", "#de-onde"], ["Impostos", "/impostos"]],
  ["compras", "Compras", ["Compras", "#/cap/compras"], ["Contratos", "#contratos"], ["Contratos", "/contratos"]],
  ["contas", "Dívidas e contas", ["Sobrou ou faltou", "#/p/prefeitura"], ["Dívidas e contas", "#contas"], ["A dívida", "/divida"]],
];
/** Brasília é cidade e estado, e a página dela no site junta os dois: cada assunto fica noutro lugar. */
export const BRASILIA = { saude: "#saude-g", educacao: "#educacao-g", obras: "#rua-g", ruas: "#rua-g", emendas: "#de-onde", salarios: "#servidores", servidores: "#servidores", impostos: "#de-onde", "de-onde": "#de-onde", compras: "#compras", contas: "#contas", prefeitura: "#contas" };
/** Quem não escolheu nada vê estes. */
export const COMUNS = ["saude", "educacao", "emendas", "contas"];
export const LUGARES = ["cidade", "estado", "uniao"];

/** A cidade é toda daqui, menos Brasília: ela é cidade e estado ao mesmo tempo, e a página dela no site é outra. */
export const daqui = (cidade) => !!cidade && cidade.uf !== "DF";
/** O que aparece em "Para você": cada lugar com a tela dele e os botões dos assuntos. Sem cidade, só o governo federal. */
export function paraVoce(cidade, gosta, estados, ano = new Date().getFullYear() - 1) {
  const lugares = LUGARES.filter((l) => gosta.lugares.includes(l) && (l === "uniao" || (cidade && !(l === "estado" && cidade.uf === "DF"))));
  if (!lugares.length) lugares.push(cidade ? "cidade" : "uniao");
  const escolhidos = ASSUNTOS.filter(([cod]) => (gosta.assuntos.length ? gosta.assuntos : COMUNS).includes(cod));
  return lugares.map((l) => {
    const base = l === "cidade" ? cidade.caminho ?? caminho([cidade.nome, cidade.uf, cidade.ibge]) : l === "estado" ? `/estados/${cidade.uf.toLowerCase()}` : "";
    return {
      lugar: l,
      nome: l === "cidade" ? cidade.nome : l === "estado" ? estados[cidade.uf] : "Governo federal",
      endereco: l === "cidade" && daqui(cidade) ? "#/dinheiro" : base ? `${base}/` : "/explorer",
      botoes: escolhidos.map((a) => { const [nome, onde] = a[2 + LUGARES.indexOf(l)]; return [nome, l === "cidade" ? (daqui(cidade) ? onde : `${base}/${BRASILIA[a[0]]}`) : base ? `${base}/${onde}` : onde.replace("ANO", ano), a[0]]; }),
    };
  });
}
