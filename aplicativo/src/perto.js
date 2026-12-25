// "Usar onde estou": o aparelho diz o bairro e o CEP de onde a pessoa está, e a lista mostra os lugares de lá. A posição não vem para nós: quem a troca pelo
// nome do bairro é o serviço de mapas do sistema (Apple ou Google), e o que volta é comparado com a lista que já está no aparelho.
import { simples, UFS } from "./texto.js";

const igual = (a, b) => !!a && !!b && simples(a) === simples(b);
/** Os lugares do bairro; se nenhum tem esse nome, os que têm o mesmo começo de CEP. `lista`: [nome, tipo, bairro, endereço, telefone, CEP]. */
export function doBairro(lista, { bairro, cep }) {
  // "Jardim Brasil" e "Brasil" podem ser o mesmo lugar escrito de dois jeitos: vale o nome inteiro, ou ele sem a primeira palavra genérica.
  const curto = (b) => simples(b ?? "").replace(/^(bairro|jardim|jd|vila|vl|parque|pq|residencial|conjunto|loteamento|setor|nucleo) /, "");
  const certos = lista.filter((l) => igual(l[2], bairro));
  if (certos.length) return { lugares: certos, como: "bairro" };
  const quase = curto(bairro) ? lista.filter((l) => curto(l[2]) === curto(bairro)) : [];
  if (quase.length) return { lugares: quase, como: "bairro" };
  const comeco = String(cep ?? "").replace(/\D/g, "").slice(0, 5), doCep = comeco.length === 5 && !comeco.endsWith("000") ? lista.filter((l) => l[5]?.startsWith(comeco)) : [];
  return doCep.length && doCep.length < lista.length ? { lugares: doCep, como: "cep" } : { lugares: [], como: "" };
}
/** A pessoa está mesmo na cidade escolhida? O estado conta: há mais de duzentos nomes de cidade repetidos. O telefone diz a sigla ou o nome dele. */
const mesmoEstado = (onde, c) => !onde.estado || igual(onde.estado, c.uf) || igual(onde.estado, UFS[c.uf]);
export const naCidade = (onde, c) => !onde.cidade || (igual(onde.cidade, c.nome) && mesmoEstado(onde, c));
/** O que a tela diz depois de saber onde a pessoa está. `onde`: a resposta do aparelho; `c`: a cidade escolhida. */
export function recadoDe(onde, c, achados) {
  if (!onde || onde.negado) return "O celular não deixou ver onde você está. Escreva o bairro.";
  if (onde.desligado) return "A localização do celular está desligada. Ligue e tente de novo, ou escreva o bairro.";
  if (!onde.cidade && !onde.bairro) return "Não deu para saber onde você está. Escreva o bairro.";
  if (!naCidade(onde, c)) { const outra = igual(onde.cidade, c.nome); return `Você está em ${onde.cidade}${outra ? ` (${onde.estado})` : ""}. Aqui ficam só os lugares de ${c.nome}${outra ? ` (${UFS[c.uf]})` : ""}.`; }
  if (achados.como === "bairro") return `Você está no bairro ${onde.bairro}.`;
  if (achados.como === "cep") return `Perto de você${onde.bairro ? `, no bairro ${onde.bairro}` : ""}:`;
  return onde.bairro ? `Não achamos nenhum no bairro ${onde.bairro}. Tente o nome de um bairro vizinho.` : "O celular só disse a cidade. Escreva o bairro.";
}
