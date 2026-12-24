// Os assuntos que a pessoa pode escolher e onde cada um está no site, na cidade, no estado e no governo federal. Sem nada da tela, para
// dar para testar sozinho (teste/assuntos.test.js).
import { caminho } from "./dados.js";

/** [código, nome, na cidade, no estado, no governo federal]; cada lugar é [nome do botão, endereço]. */
export const ASSUNTOS = [
  ["saude", "Saúde", ["Saúde", "#saude"], ["Saúde", "#saude"], ["Saúde", "/explorer?ano=ANO&f=funcao:10&por=subfuncao&refin=0"]],
  ["educacao", "Educação", ["Educação", "#educacao"], ["Educação", "#educacao"], ["Educação", "/explorer?ano=ANO&f=funcao:12&por=subfuncao&refin=0"]],
  ["obras", "Obras", ["Ruas e obras", "#ruas"], ["Obras paradas", "#obras-paradas"], ["Obras", "/obras"]],
  ["emendas", "Emendas", ["Emendas", "#emendas"], ["Emendas", "#emendas"], ["Emendas", "/emendas"]],
  ["salarios", "Salários", ["Servidores", "#servidores"], ["Servidores", "#servidores"], ["Salários acima do teto", "/supersalarios"]],
  ["impostos", "Impostos", ["De onde vem", "#de-onde"], ["De onde vem", "#de-onde"], ["Impostos", "/impostos"]],
  ["compras", "Compras", ["Quem recebeu", "#compras"], ["Contratos", "#contratos"], ["Contratos", "/contratos"]],
  ["contas", "Dívidas e contas", ["Sobrou ou faltou", "#prefeitura"], ["Dívidas e contas", "#contas"], ["A dívida", "/divida"]],
];
/** Quem não escolheu nada vê estes. */
const COMUNS = ["saude", "educacao", "emendas", "contas"];
export const LUGARES = ["cidade", "estado", "uniao"];

/** O que aparece em "Para você": cada lugar com a página dele e os botões dos assuntos. Sem cidade, só o governo federal. */
export function paraVoce(cidade, gosta, estados, ano = new Date().getFullYear() - 1) {
  const lugares = LUGARES.filter((l) => gosta.lugares.includes(l) && (l === "uniao" || (cidade && !(l === "estado" && cidade.uf === "DF"))));
  if (!lugares.length) lugares.push(cidade ? "cidade" : "uniao");
  const escolhidos = ASSUNTOS.filter(([cod]) => (gosta.assuntos.length ? gosta.assuntos : COMUNS).includes(cod));
  return lugares.map((l) => {
    const base = l === "cidade" ? cidade.caminho ?? caminho([cidade.nome, cidade.uf, cidade.ibge]) : l === "estado" ? `/estados/${cidade.uf.toLowerCase()}` : "";
    return {
      lugar: l,
      nome: l === "cidade" ? cidade.nome : l === "estado" ? estados[cidade.uf] : "Governo federal",
      endereco: base ? `${base}/` : "/explorer",
      botoes: escolhidos.map((a) => { const [nome, onde] = a[2 + LUGARES.indexOf(l)]; return [nome, base ? `${base}/${onde}` : onde.replace("ANO", ano), a[0]]; }),
    };
  });
}
