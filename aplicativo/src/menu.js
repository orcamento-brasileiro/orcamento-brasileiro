// O Menu: procurar uma cidade, um político ou uma obra, o que dá para fazer no aplicativo e os assuntos do país. Os nomes dos políticos e das obras vêm de
// scripts/mapas.mjs, num arquivo que fica no aparelho: a busca funciona sem internet, e o que a pessoa escreve não sai dele.
import CIDADES from "./cidades.json";
import { arquivo } from "./dados.js";
import { desenho } from "./desenhos.js";
import { LIGADO } from "./ligado.js";
import { milhar, pintar, SETA } from "./telas.js";
import { buscador, emCidade, escapar as x, paraBusca, procurar, UFS } from "./texto.js";

const SITE = import.meta.env?.VITE_SITE || "https://orcamento.com.br";
/** [o que faz, desenho, cor, endereço, para quem: a cidade escolhida pode não existir, e Brasília não tem prefeitura]. */
const FAZER = [
  ["Mapa do dinheiro", "mundo", "17", "#/mapa", () => true],
  ["Perguntar", "balao", "20", "#/perguntar", () => LIGADO.conversa],
  ["Sugerir o orçamento", "moedas", "servidores", "#/sugerir", (c) => c && c.uf !== "DF"],
  ["Apontar um problema", "cone", "15", "#/apontar", (c) => c],
];
const ASSUNTOS = [["Governo federal", "#/brasil/dinheiro"], ["Políticos", "#/brasil/cap/politicos"], ["Emendas", "#/brasil/cap/emendas"], ["Obras paradas", "#/brasil/p/obras-paradas"], ["Salários", "#/brasil/cap/salarios"], ["Compras", "#/brasil/cap/compras"], ["Mais no site", `${SITE}/#menu`]];
const linha = (onde, nome, sub = "") => `<li><a href="${x(onde)}"><span><b>${x(nome)}</b>${sub ? `<small>${x(sub)}</small>` : ""}</span>${SETA}</a></li>`;
const grupo = (titulo, linhas, mais = 0) => (linhas.length ? `<h2>${titulo}</h2><ul class="perguntas menores">${linhas.join("")}</ul>${mais ? `<p class="nota">E mais ${milhar(mais)}. Escreva o nome inteiro.</p>` : ""}` : "");

/** O texto dentro do campo e a largura dele, em letras (--largo). Na tela estreita, ou com a letra do telefone maior, fica o curto: a lupa já diz "procurar". */
const dica = () => (innerWidth / (Number(getComputedStyle(document.documentElement).getPropertyValue("--z")) || 1) >= 360 ? ["Procurar cidade, político ou obra", 14.5] : ["Cidade, político ou obra", 10.8]);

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
  const deCasa = (ibge) => (ibge === c?.ibge ? "#/" : `#/de/${ibge}/`);
  const cidades = procurar(CIDADES, busca, 5).map(([nome, uf, ibge]) => linha(`${deCasa(ibge)}dinheiro`, nome, ibge === c?.ibge ? "a sua cidade" : UFS[uf]));
  const estados = Object.entries(UFS).filter(([uf, nome]) => uf !== "DF" && tem(paraBusca(`${nome} ${uf}`))).slice(0, 3).map(([uf, nome]) => (uf === c?.uf ? linha("#/estado/dinheiro", nome, "o seu estado") : linha(`#/mapa/origem/${uf}`, nome, "no mapa do dinheiro")));
  if (dados && obrasUmaAUma?.de !== dados) obrasUmaAUma = { de: dados, lista: dados.obras.flatMap(([ibge, nomes]) => { const k = CIDADES.find((o) => o[2] === ibge); return nomes.map((n) => [n, ibge, k]); }) };
  const politicos = dados ? achar(dados.politicos, tem, comeca, ([nome]) => nome) : [], obras = dados && busca.trim().length > 2 ? achar(obrasUmaAUma.lista, tem, comeca, ([nome, , [cidade, uf]]) => `${nome} ${cidade} ${uf}`) : [];   // "creche araguari"
  const daObra = ([nome, ibge, [cidade, uf]]) => linha(`${deCasa(ibge)}p/obras-paradas`, nome, `parada ${emCidade(cidade)}, ${uf}`);
  return grupo("Cidades", cidades) + grupo("Estados", estados) + grupo("Políticos", politicos.slice(0, 6).map(([nome, cargo, onde]) => linha(`${SITE}/politicos/${onde}/`, nome, cargo)), Math.max(0, politicos.length - 6)) + grupo("Obras paradas", obras.slice(0, 6).map(daObra), Math.max(0, obras.length - 6));
}

function tela(c) {
  const fazer = FAZER.filter(([, , , , para]) => para(c)), [diz, largo] = dica();
  return { nome: "Menu", titulo: "Menu", site: `${SITE}/`, html: `<main class="pagina menu">
    <h1 tabindex="-1">Menu</h1>
    <input class="busca lupa" type="search" autocomplete="off" autocapitalize="words" spellcheck="false" placeholder="${diz}" style="--largo: ${largo}" aria-label="Procurar cidade, político ou obra" enterkeyhint="search">
    <p class="nota" role="status"></p>
    <div id="achados"></div>
    <div id="do-menu">
      <div class="botoes altos">${fazer.map(([nome, figura, cor, onde]) => `<a href="${onde}">${desenho(figura, `cor-${cor}`)}<span>${nome}</span></a>`).join("")}</div>
      <h2>Assuntos</h2>
      <ul class="perguntas menores">${ASSUNTOS.map(([nome, onde]) => linha(onde, nome)).join("")}</ul>
      <ul class="perguntas menores a-parte">${linha(`${SITE}/privacidade/`, "Política de privacidade")}</ul>
    </div>
  </main>`, ligar(onde) {
    const campo = onde.querySelector(".busca"), achados = onde.querySelector("#achados"), menu = onde.querySelector("#do-menu"), aviso = onde.querySelector("[role=status]");
    let dados = null, veio = false;
    campo.oninput = () => {
      const busca = campo.value.trim(), html = resultado(busca, c, dados);
      menu.hidden = !!busca;
      achados.innerHTML = html;
      aviso.textContent = !busca || (html && (dados || !veio)) ? "" : !veio ? "Procurando…" : !dados ? "Sem internet, só as cidades aparecem." : "Não achamos nada com esse nome.";
      if (busca && !html && dados && c) achados.innerHTML = `<ul class="perguntas menores">${linha("#/tudo", "Procurar um assunto", emCidade(c.nome))}</ul>`;
    };
    // O político abre no site, e a volta carrega esta tela de novo: a busca vai junto com o endereço, e volta uma vez só.
    achados.addEventListener("click", (e) => { if (e.target.closest(`a[href^="${SITE}/"]`)) history.replaceState({ ...history.state, busca: campo.value }, ""); });
    const { busca: antes, ...estado } = history.state ?? {};
    if (antes) { history.replaceState(estado, ""); campo.value = antes; campo.oninput(); }
    arquivo("busca", "brasil").then((d) => { dados = d; veio = true; if (campo.isConnected && campo.value.trim()) campo.oninput(); });
    arquivo("mapa", "brasil");   // para o mapa abrir na hora
  } };
}
export async function abrir(partes, c, mostrar) { pintar(tela(c), mostrar); }
