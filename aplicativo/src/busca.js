// O que a busca do Início acha além dos assuntos: cidades, estados, políticos e obras paradas. Os nomes dos políticos e das obras vêm de scripts/mapas.mjs, num arquivo que
// fica no aparelho: a busca funciona sem internet, e o que a pessoa escreve não sai dele.
import CIDADES from "./cidades.json" with { type: "json" };
import { LIGADO } from "./ligado.js";
import { milhar, SETA } from "./telas.js";
import { buscador, emCidade, escapar as x, paraBusca, procurar, UFS } from "./texto.js";

const SITE = import.meta.env?.VITE_SITE || "https://orcamento.com.br";
const linha = (onde, nome, sub = "") => `<li><a href="${x(onde)}"><span><b>${x(nome)}</b>${sub ? `<small>${x(sub)}</small>` : ""}</span>${SETA}</a></li>`;
/** Um pedaço do resultado, com o título dele; `mais`: quantos ficaram de fora. */
export const grupo = (titulo, linhas, mais = 0) => (linhas.length ? `<h2>${titulo}</h2><ul class="perguntas menores">${linhas.join("")}</ul>${mais ? `<p class="nota">E mais ${milhar(mais)}. Escreva o nome inteiro.</p>` : ""}` : "");

/** O texto dentro do campo e a largura dele, em letras (--largo). Na tela estreita, ou com a letra do telefone maior, fica o curto: a lupa já diz "procurar". */
export const dica = () => (innerWidth / (Number(getComputedStyle(document.documentElement).getPropertyValue("--z")) || 1) >= 340 ? (LIGADO.ajudante ? ["Pergunte ou procure", 9] : ["Assunto, cidade ou político", 11.9]) : [LIGADO.ajudante ? "Pergunte" : "Procurar", 4]);

const textos = new WeakMap();
/** As linhas da lista cujo texto (`de`) tem as palavras da busca: primeiro as que começam com ela. */
function achar(lista, tem, comeca, de) {
  if (!textos.has(lista)) textos.set(lista, lista.map((l) => paraBusca(de(l))));
  const t = textos.get(lista), achadas = lista.filter((_, i) => tem(t[i]));
  return [...achadas.filter((l) => paraBusca(de(l)).startsWith(comeca)), ...achadas.filter((l) => !paraBusca(de(l)).startsWith(comeca))];
}
let obrasUmaAUma = null;
/** O que a busca acha: cidades, estados, políticos e obras paradas. `dados` é null enquanto o arquivo não chega. */
export function resultado(busca, c, dados) {
  const tem = buscador(busca), comeca = paraBusca(busca).trimEnd();
  if (!tem) return "";
  const deCasa = (ibge) => (ibge === c?.ibge ? "#/" : `#/de/${ibge}/`), inteira = (ibge) => (ibge === c?.ibge ? "#/inicio" : `#/de/${ibge}/tudo`);
  const cidades = procurar(CIDADES, busca, 5).map(([nome, uf, ibge]) => linha(inteira(ibge), nome, ibge === c?.ibge ? "a sua cidade" : UFS[uf]));
  const estados = Object.entries(UFS).filter(([uf, nome]) => uf !== "DF" && tem(paraBusca(`${nome} ${uf}`))).slice(0, 3).map(([uf, nome]) => (uf === c?.uf ? linha("#/inicio/estado", nome, "o seu estado") : linha(`#/mapa/origem/${uf}?busca`, nome, "no mapa do dinheiro")));
  if (dados && obrasUmaAUma?.de !== dados) obrasUmaAUma = { de: dados, lista: dados.obras.flatMap(([ibge, nomes]) => { const k = CIDADES.find((o) => o[2] === ibge); return nomes.map((n) => [n, ibge, k]); }) };
  const politicos = dados ? achar(dados.politicos, tem, comeca, ([nome]) => nome) : [], obras = dados && busca.trim().length > 2 ? achar(obrasUmaAUma.lista, tem, comeca, ([nome, , [cidade, uf]]) => `${nome} ${cidade} ${uf}`) : [];   // "creche araguari"
  const daObra = ([nome, ibge, [cidade, uf]]) => linha(`${deCasa(ibge)}p/obras-paradas`, nome, `parada ${emCidade(cidade)}, ${uf}`);
  return grupo("Cidades", cidades) + grupo("Estados", estados) + grupo("Políticos", politicos.slice(0, 6).map(([nome, cargo, onde]) => linha(`${SITE}/politicos/${onde}/`, nome, cargo)), Math.max(0, politicos.length - 6)) + grupo("Obras paradas", obras.slice(0, 6).map(daObra), Math.max(0, obras.length - 6));
}
