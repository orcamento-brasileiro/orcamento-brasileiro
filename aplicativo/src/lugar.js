// De quem são as telas: a cidade escolhida, o estado dela, Brasília, que é os dois, ou o governo federal. As telas são as mesmas (dinheiro.js e perguntas.js); o que muda é o endereço,
// o arquivo e as palavras. Os geradores (scripts/areas.mjs, estados.mjs e federal.mjs) escrevem as frases com as mesmas palavras. Dá para testar sozinho (teste/lugar.test.js).
import { aCidade, deCidade, emCidade, UFS } from "./texto.js";

/** quem gasta; "de cada R$ 100 …"; quem entra na conta; o nome dos outros na comparação; "nos outros", "os outros", "dos outros", "quase o mesmo que …"; o ano sem gasto
 *  (`nada`: no governo federal é zero mesmo; na prefeitura pode ser conta que ela não entregou direito); o exemplo da busca. */
export const FALAS = {
  cidade: { quem: "a prefeitura", de: "da prefeitura", todos: "a prefeitura e a Câmara gastaram", compara: "Cidades parecidas", nos: "nas cidades parecidas", os: "as cidades parecidas", dos: "das cidades parecidas", curto: "nas parecidas", camara: "A Câmara de Vereadores custa", busca: "Vacina, asfalto…" },
  estado: { quem: "o estado", de: "do estado", todos: "o governo do estado, a Assembleia, a Justiça e o Ministério Público gastaram", compara: "Outros estados", nos: "nos outros estados", os: "os outros estados", dos: "dos estados", curto: "nos outros estados", busca: "Polícia, escola…" },
  brasil: { quem: "ele", de: "do governo federal", todos: "o governo federal gastou", nada: "nada", semGasto: "o governo federal não gastou com", busca: "Juros, vacina, estrada…" },
  df: { quem: "o governo do DF", de: "do governo do DF", todos: "o governo do DF e a Câmara Legislativa gastaram", busca: "Polícia, escola…" },   // Brasília não é comparada com ninguém
};
const DO = new Set("AC AM AP CE DF ES MA PA PI PR RJ RN RS TO".split(" ")), DA = new Set(["BA", "PB"]);
export const deUf = (uf) => `${DO.has(uf) ? "do" : DA.has(uf) ? "da" : "de"} ${UFS[uf]}`, emUf = (uf) => `${DO.has(uf) ? "no" : DA.has(uf) ? "na" : "em"} ${UFS[uf]}`, aUf = (uf) => `${DO.has(uf) ? "o " : DA.has(uf) ? "a " : ""}${UFS[uf]}`, paraUf = (uf) => `para ${aUf(uf)}`;
/** O código do estado no IBGE são os dois primeiros números do da cidade. */
export const codigoDoEstado = (ibge) => Number(String(ibge).slice(0, 2));

/** As telas da cidade: `raiz` é o começo do endereço delas; `noAlto`, o título da tela com tudo sobre o lugar, que é também o nome do voltar para ela; `indice`, a tela com tudo sobre o lugar (inicio.js); `de`, `em` e `o` são o nome com a palavra antes ("de Uberlândia", "do estado do Acre"). */
export const daCidade = (c) => ({ ...c, lugar: "cidade", raiz: "#/", indice: "#/inicio", fala: c.uf === "DF" ? FALAS.df : FALAS.cidade, de: deCidade(c.nome), em: emCidade(c.nome), tudo: `Tudo sobre ${aCidade(c.nome)}`, noAlto: c.nome, assina: `${c.nome} (${c.uf})` });
/** As telas do estado da cidade. Brasília não tem: as dela já são as dos dois. */
export const doEstado = (c) => ({ nome: UFS[c.uf], uf: c.uf, ibge: codigoDoEstado(c.ibge), caminho: `/estados/${c.uf.toLowerCase()}`, lugar: "estado", raiz: "#/estado/", indice: "#/inicio/estado", fala: FALAS.estado, de: `do estado ${deUf(c.uf)}`, em: `no estado ${deUf(c.uf)}`, tudo: "Tudo sobre o estado", noAlto: UFS[c.uf], assina: `Estado ${deUf(c.uf)}` });
/** As telas do governo federal (scripts/federal.mjs): não dependem da cidade. */
export const oBrasil = { nome: "Governo federal", ibge: "brasil", caminho: "", lugar: "brasil", raiz: "#/brasil/", indice: "#/inicio/brasil", fala: FALAS.brasil, de: "do governo federal", em: "no governo federal", tudo: "Tudo sobre o governo federal", noAlto: "Brasil", assina: "Governo federal" };
/** As telas de outra cidade, aberta no mapa ou na busca do Início: a escolhida continua a mesma. */
export const deOutra = (c) => ({ ...daCidade(c), raiz: `#/de/${c.ibge}/`, indice: `#/de/${c.ibge}/tudo`, noAlto: daCidade(c).tudo, outra: true });
/** As telas de um estado que não é o da cidade escolhida: uma pergunta guardada antes de a pessoa trocar de cidade (guardar.js). `c`: uma cidade dele. */
const deOutroEstado = (c) => ({ ...doEstado(c), raiz: `#/uf/${c.uf}/`, indice: `#/uf/${c.uf}/tudo`, tudo: `Tudo sobre ${["RJ", "SP"].includes(c.uf) ? `o estado ${deUf(c.uf)}` : aUf(c.uf)}`, noAlto: `Tudo sobre ${["RJ", "SP"].includes(c.uf) ? `o estado ${deUf(c.uf)}` : aUf(c.uf)}`, outra: true });   // esses dois têm o nome da capital
/** O lugar de um endereço daqui e o resto dele: "#/estado/area/saude" → [o estado, ["area", "saude"]]. `achar` dá a cidade de um código do IBGE, ou uma do estado, pela sigla. */
export function lugarDe(endereco, c, achar) {
  const [, ...partes] = endereco.split(/[/?]/), estado = partes[0] === "estado";
  if (partes[0] === "brasil") return [oBrasil, partes.slice(1)];
  if (["de", "uf"].includes(partes[0])) { const o = achar?.(partes[1]); return o ? [partes[0] === "uf" ? deOutroEstado(o) : deOutra(o), partes.slice(2)] : [null, [""]]; }
  return [c && (estado && c.uf !== "DF" ? doEstado(c) : daCidade(c)), estado ? partes.slice(1) : partes];
}
