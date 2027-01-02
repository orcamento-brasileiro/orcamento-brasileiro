// O Início: tudo sobre um lugar. No alto, a busca; em cima, só o nome do lugar; depois, os R$ 100 numa faixa recolhida, que um toque abre; e os assuntos todos à vista, um toque cada. Embaixo, perto do
// dedo, a cidade, o estado e o país: o mapa tem a busca e a barra nos mesmos lugares (mapas.js). Comparar os três lugares fica dentro de cada assunto (comparar.js). A tela de outra cidade, que a
// busca e o mapa abrem, não tem a barra: o voltar e a busca ficam no alto.
//
// A moldura (o nome, a barra dos lugares e os Ajustes) aparece na hora, com ou sem internet; os números entram embaixo quando chegam. Cada aba tem o seu endereço, mas trocar de aba não
// deixa um passo no "voltar": a pessoa volta para onde estava antes do Início.
import { CAPITULOS, lugares } from "./assuntos.js";
import { dica, grupo, resultado } from "./busca.js";
import { comConversar } from "./avisos.js";
import { deixarPergunta } from "./ouvir.js";
import { arquivo, gosta, guardarGosto } from "./dados.js";
import { ONDA } from "./escuta.js";
import { bandeira, desenho } from "./desenhos.js";
import { guardadas } from "./guardar.js";
import { LIGADO } from "./ligado.js";
import { daCidade, doEstado, emUf, FALAS, oBrasil } from "./lugar.js";
import { abrirNota, mostrador, naGrade, notaDe, notaDoMeio } from "./notas.js";
import { assuntosDe, avisosDoLugar, buscaNosAssuntos, fonteDa, linhaDoIndice } from "./perguntas.js";
import { abrirCartao, barraDoAlto, BOTAO_ENDERECO, botaoVoltar, continuar, desviar, FORA, GUARDA, milhar, pintar, reais, SETA } from "./telas.js";
import { escapar as x, UFS } from "./texto.js";

const SITE = import.meta.env?.VITE_SITE || "https://orcamento.com.br";
const CONTROLES = `<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><path d="M3 8h9M18 8h3M3 16h3M12 16h9"/><circle cx="15" cy="8" r="2.6"/><circle cx="9" cy="16" r="2.6"/></svg>`;

// ---- Os assuntos ----
/** Os que mais gente procura vêm primeiro; os outros ficam na ordem da página. */
const PRIMEIRO = ["saude", "educacao", "ruas", "seguranca-g", "emendas", "aposentados", "bolsa-familia", "servidores", "politicos", "salarios", "compras", "obras"];
/** Os assuntos de um lugar na ordem do Início. Antes de todos, os que a pessoa escolheu nos Ajustes. Com a faixa dos R$ 100 em cima, "Para onde vai" sai daqui, porque é nela que se entra. */
export function emOrdem(d, c, escolhidos = [], comFaixa = false) {
  const de = (cod, id) => CAPITULOS[cod]?.includes(id) || (cod === "impostos" && id === "imposto");
  const quer = (id) => { const k = escolhidos.findIndex((cod) => de(cod, id)); return k < 0 ? escolhidos.length : k; }, vez = (id) => { const k = PRIMEIRO.indexOf(id); return k < 0 ? PRIMEIRO.length : k; };
  const todos = assuntosDe(d, c).filter((a) => !(comFaixa && a.id === "para-onde")).map((a, i) => [a, quer(a.id), vez(a.id), i]).sort((a, b) => a[1] - b[1] || a[2] - b[2] || a[3] - b[3]).map(([a]) => a);
  // Em alguns lugares, as obras paradas e os impostos são uma pergunta dentro de outro assunto: quem os escolheu os encontra aqui.
  const soltas = [["obras", "obras-paradas", "Obras paradas"], ["impostos", "impostos", "Impostos"]].filter(([cod, id]) => escolhidos.includes(cod) && d.perguntas[id] && !todos.some((a) => de(cod, a.id)));
  return [...soltas.map(([, id, nome]) => ({ id, nome, onde: `${c.raiz}p/${id}` })), ...todos];
}

// ---- Os R$ 100 numa faixa ----
const CURTO = { "Aposentadorias dos servidores": "Aposentadorias", "Aposentadorias e pensões": "Aposentadorias", "Dívida pública": "Dívida" };
const GASTOU = new Map([[FALAS.cidade, "a prefeitura"], [FALAS.estado, "o governo do estado"], [FALAS.brasil, "o governo federal"], [FALAS.df, "o governo do DF"]]);
/** Recolhida, a pergunta e a tira de cores; aberta, as duas áreas maiores e todo o resto, que somam R$ 100 e levam à lista inteira. O aparelho lembra como a pessoa a deixou. `p`: o arquivo da
 *  pilha. Numa conta com erro pode haver uma área só, e o aviso aparece com a faixa recolhida também. */
export function faixaDosCem(p, c, aberta = false) {
  const partes = p.areas.filter((k) => k.id !== "outras").slice(0, 2).map((k) => [k.n, CURTO[k.nome] ?? k.nome]), resto = partes.reduce((falta, [n]) => falta - n, 100);
  return `<details class="faixa-dos-cem"${aberta ? " open" : ""}><summary><span class="titulo-dos-cem"><b>Para onde vai cada ${reais(100)}</b>${SETA}</span>
    <span class="tira-dos-cem" aria-hidden="true">${p.areas.filter((k) => k.n).map((k) => `<i class="cor-${k.cod}" style="flex: ${k.n}"></i>`).join("")}</span>
    ${p.aviso ? `<small>${x(p.aviso)}</small>` : ""}</summary>
    <a href="${c.raiz}dinheiro"><span class="de-cada-cem">De cada ${reais(100)} que ${GASTOU.get(c.fala)} gastou em ${p.ano}:</span>
    <span class="tres-partes">${[...partes, [resto, "Todo o resto"]].filter(([n]) => n).map(([n, nome]) => `<span><b>${reais(n)}</b> ${x(nome)}</span>`).join(" ")}</span>
    <span class="ver-a-lista">Ver a lista inteira${SETA}</span></a></details>`;
}

// ---- A tela ----
/** Os lugares da barra de baixo. Com um lugar só não há o que trocar. A cidade e o estado de mesmo nome dizem o que são. */
export function abas(c, lugar) {
  const onde = lugares(c, UFS), mesmo = c?.nome === UFS[c?.uf];
  return onde.length < 2 ? "" : `<nav class="abas" aria-label="Lugares">${onde.map((l) => { const nome = !mesmo || l.lugar === "uniao" ? l.nome : l.lugar === "cidade" ? "Cidade" : "Estado"; return `<a href="${l.endereco}"${l.endereco === lugar.indice ? ' aria-current="page"' : ""}>${bandeira(l.lugar, c)}<span>${x(nome)}</span></a>`; }).join("")}</nav>`;
}
/** O que a pessoa guardou é um desenho no alto, com a conta; sem nada guardado, ele não aparece. */
const oQueGuardou = (n) => (n ? `<a class="o-que-guardou" href="#/guardadas" aria-label="O que você guardou: ${n}">${GUARDA}<b>${n}</b></a>` : "");
/** As notas aparecem, a não ser que a pessoa as tenha desligado nos Ajustes. */
const comNotas = () => gosta().notas !== false;
/** O que entra embaixo da busca. `d`: as perguntas; `p`: a pilha; um dos dois pode não ter vindo. `notas`: as da cidade aparecem na grade; `mapa`: os números do mapa, com a nota da cidade do meio
 *  do estado e do país. */
export function miolo(d, p, lugar, escolhidos = [], notas = false, mapa = null) {
  const faixa = p?.areas ? faixaDosCem(p, lugar, gosta().cem === true) : "";
  if (!d) return `${faixa}<div class="sem-numeros"><p class="texto">Não deu para abrir os números ${x(lugar.de)}. Confira a internet e tente de novo.</p><button type="button" class="contorno" data-de-novo>Tentar de novo</button></div>`;
  const assuntos = emOrdem(d, lugar, escolhidos, !!faixa), onome = lugar.tudo.replace("Tudo sobre ", ""), impar = assuntos.length % 2, VIDEO = "Ver em vídeo", COMO = "Como lemos as contas";
  // Um assunto sozinho na última linha ganha a companhia do que viria embaixo.
  const par = !impar ? "" : d.video ? `<li><a href="${x(d.video)}">${desenho("video", "cor-geral")}<span><b>${VIDEO}</b></span></a></li>` : `<li><button type="button" data-como>${desenho("balanca", "cor-geral")}<span><b>${COMO}</b></span></button></li>`;
  const nota = notas && lugar.lugar === "cidade" ? notaDe(d) : null;
  return `${avisosDoLugar(d, lugar)}${faixa}
    ${notas && lugar.lugar !== "cidade" ? notaDoMeio(mapa, lugar.lugar === "brasil" ? "BR" : lugar.uf, lugar.lugar === "brasil" ? "no Brasil" : emUf(lugar.uf)) : ""}
    <ul class="perguntas com-desenho grade">${assuntos.map((a) => linhaDoIndice(a.onde, a.nome, "", a.id, nota ? naGrade(d, nota, a.id) : "")).join("")}${par}</ul>
    ${d.video && !impar ? `<a class="tudo" href="${x(d.video)}">Ver ${x(onome)} em vídeo${FORA}</a>` : ""}
    ${!impar || d.video ? `<button type="button" class="tudo" data-como>${COMO}${SETA}</button>` : ""}
    ${lugar.outra ? "" : `<button type="button" class="tudo" data-mandar="endereco">Mandar para alguém${SETA}</button>`}`;
}
/** `c`: a cidade escolhida, se há uma; `lugar`: de quem é a tela (lugar.js); `pop`, os moradores (sem ele, os números ainda não chegaram, e a linha guarda o lugar). */
export function telaDoLugar(lugar, c, dentro, pop, nota = null) {
  const [diz, largo] = dica(), campo = `<input class="busca lupa" type="search" autocomplete="off" autocapitalize="none" spellcheck="false" placeholder="${diz}" style="--largo: ${largo}" aria-label="Procurar um assunto, uma cidade ou um político" enterkeyhint="search">`;
  const aNota = `<span id="a-nota">${nota ? mostrador(nota) : ""}</span>`, gente = `<p class="no-ano" id="moradores">${moradores(lugar, pop)}</p>`, onde = lugar.outra ? "" : abas(c, lugar);
  return `<main class="cheia assunto inicio cor-geral${onde && " com-lugares"}">
    ${lugar.outra ? barraDoAlto(botaoVoltar("#/inicio", "Início"), BOTAO_ENDERECO) : `<div class="linha-da-busca${comConversar ? " com-voz" : ""}"><div class="campo">${campo}${comConversar ? `<a class="por-voz" href="#/ajudante/ouvir" aria-label="Conversar por voz">${ONDA}</a>` : ""}</div><button type="button" class="fechar" data-fechar-busca>Fechar</button></div>
    <div class="alto-do-inicio"><div class="quem-e-o-lugar"><h1 tabindex="-1"${/\S{12}/.test(lugar.noAlto) ? ' class="comprido"' : ""}>${bandeira(lugar.lugar, lugar)}${x(lugar.noAlto)}</h1>${gente}</div>${oQueGuardou(guardadas().length)}${comConversar ? "" : `<a class="mudar" href="#/ajustes" aria-label="Ajustes">${CONTROLES}</a>`}${aNota}</div>`}
    <div class="cabeca">
      ${lugar.outra ? `<div class="cabeca-com-nota"><div><div class="titulo">${bandeira(lugar.lugar, lugar)}<h1 tabindex="-1">${x(lugar.tudo)}</h1></div>${gente}</div>${aNota}</div>${campo}` : ""}
      <p class="nota" role="status"></p>
      <p class="so-leitor" role="status" id="quantos"></p>
      ${LIGADO.conversa && !LIGADO.ajudante ? `<a class="pergunte" href="#/perguntar"><span>Ou pergunte do seu jeito</span></a>` : ""}
      ${c || lugar.outra ? "" : `<a class="contorno" href="#/cidade">Escolher a minha cidade</a>`}
    </div>
    <div id="achados"></div>
    <div id="do-lugar-inteiro">${dentro}</div>
    ${onde && `<div class="lugares-embaixo">${onde}</div>`}
  </main>`;
}
/** A linha embaixo do nome: quanta gente mora ali. No estado e no país, antes, de quem são as contas. Na cidade, enquanto os números não chegam, ela guarda o lugar. */
function moradores(lugar, pop) {
  const quantos = pop ? `${milhar(pop)} moradores` : "";
  if (lugar.lugar === "brasil") return "Governo federal";
  if (lugar.outra) return [lugar.uf ? UFS[lugar.uf] : "", quantos].filter(Boolean).join(", ");
  if (lugar.lugar === "estado") return ["Governo do estado", quantos].filter(Boolean).join(", ");
  return quantos || (pop === undefined ? "\u00a0" : "");
}

// ---- A busca ----
const MUITOS = 8;
/** As linhas do que se procurou: primeiro os assuntos com a palavra no nome, depois as cidades, os estados, os políticos e as obras, e no fim os assuntos que só falam nela. */
export function achadosDe(texto, procurar, c, dados) {
  const [nome = [], ...fala] = procurar?.(texto) ?? [], outros = resultado(texto, c, dados), fim = [...nome.slice(MUITOS), ...fala.flat()], linhas = (l) => l.map((o) => linhaDoIndice(o.onde, o.nome, x(o.sub)));
  return grupo("Assuntos", linhas(nome.slice(0, MUITOS))) + outros + grupo(nome.length ? "Mais assuntos" : "Assuntos", linhas(fim));
}
/** O mesmo campo procura e pergunta: a primeira linha leva à conversa o que foi escrito (ajudante.js, desligado em ligado.js). */
const perguntarIsto = (texto) => (LIGADO.ajudante && texto.length > 2 ? `<ul class="perguntas menores perguntar-isto"><li><a href="#/ajudante" data-perguntar><span><b>${x(texto)}</b><small>Perguntar isto</small></span>${SETA}</a></li></ul>` : "");
/** `ja`: os números, quando já estão no aparelho. Com eles a busca acha os assuntos na hora, e quem volta encontra a lista inteira. */
function ligarBusca(tela, c, lugar, numeros, ja) {
  const campo = tela.querySelector(".busca"), achados = tela.querySelector("#achados"), resto = tela.querySelector("#do-lugar-inteiro"), aviso = tela.querySelector(".cabeca .nota"), quantos = tela.querySelector("#quantos");
  const acha = ([d, p]) => d && buscaNosAssuntos(d, lugar, p);
  let relogio, dados = null, veio = false, procurar = ja && acha(ja);
  // Com o dedo no campo do alto, aparece o "Fechar" e a barra dos lugares sai; quem não escreveu nada e toca fora volta ao que era.
  const principal = campo.closest("main"), fechar = tela.querySelector("[data-fechar-busca]");
  const abrirBusca = () => { if (fechar) principal.classList.add("buscando"); };
  const fecharBusca = () => { campo.value = ""; campo.oninput(); campo.blur(); principal.classList.remove("buscando"); };
  if (fechar) {
    campo.onfocus = abrirBusca;
    campo.onblur = () => { if (!campo.value.trim()) principal.classList.remove("buscando"); };
    fechar.onclick = fecharBusca;
    tela.querySelector(".por-voz")?.addEventListener("mousedown", (e) => e.preventDefault());   // sem isto, o campo perde o foco, a barra muda de largura e o toque erra a onda
  }
  campo.oninput = () => {
    const texto = campo.value.trim(), achou = texto && achadosDe(texto, procurar, c, dados), html = !texto ? "" : / \S+ \S/.test(texto) ? perguntarIsto(texto) + achou : achou + perguntarIsto(texto);   // um nome só: o lugar antes; uma frase: a pergunta antes
    resto.hidden = !!texto;
    achados.innerHTML = html;
    achados.classList.toggle("procurando", !!texto);
    // Para o leitor de tela, que não vê a lista mudar: depois que a pessoa para de escrever.
    clearTimeout(relogio);
    quantos.textContent = "";
    if (html) relogio = setTimeout(() => { const n = achados.querySelectorAll("li").length; quantos.textContent = n === 1 ? "1 resultado" : `${n} resultados`; }, 900);
    aviso.textContent = !texto || (html && (dados || !veio)) ? "" : !veio ? "Procurando…" : !dados ? "Sem internet, os políticos e as obras não aparecem." : / \S/.test(texto) ? "Não achamos. Tente uma palavra só." : "Não achamos nada com esse nome.";
    if (texto && document.activeElement === campo) campo.scrollIntoView({ block: "start" });   // o teclado cobre metade da tela
  };
  // O político abre no site, e a volta carrega esta tela de novo: a busca vai junto com o endereço, e volta uma vez só.
  achados.addEventListener("click", (e) => { if (e.target.closest("[data-perguntar]")) deixarPergunta(campo.value); });
  campo.addEventListener("keydown", (e) => { if (e.key === "Escape" && fechar) { e.preventDefault(); fecharBusca(); } });
  campo.addEventListener("keydown", (e) => { if (LIGADO.ajudante && e.key === "Enter" && campo.value.trim()) { deixarPergunta(campo.value); location.hash = "#/ajudante"; } });
  achados.addEventListener("click", (e) => { if (e.target.closest(`a[href^="${SITE}/"]`)) history.replaceState({ ...history.state, busca: campo.value }, ""); });
  const { busca: antes, ...estado } = history.state ?? {};
  if (antes) { history.replaceState(estado, ""); campo.value = antes; abrirBusca(); campo.oninput(); }
  const chegou = () => { if (campo.isConnected && campo.value.trim()) { campo.oninput(); continuar(); } };
  arquivo("busca", "brasil").then((d) => { dados = d; veio = true; chegou(); });
  if (!ja) numeros.then((n) => { procurar = acha(n); chegou(); });
}

// ---- Abrir ----
const esperar = (p, ms) => Promise.race([p, new Promise((r) => setTimeout(r, ms))]);
/** Os outros lugares e a comparação ficam à mão, para abrir na hora. Espera um pouco, para não disputar a internet com a tela que a pessoa pediu. */
function adiantar(c) {
  const aqui = location.hash;
  setTimeout(() => {
    if (location.hash !== aqui) return;
    for (const l of [...(c ? [daCidade(c), ...(c.uf === "DF" ? [] : [doEstado(c)])] : []), oBrasil]) for (const tipo of ["tudo", ""]) arquivo(tipo, l.ibge);
    if (c) arquivo("juntos", c.ibge);
    arquivo("mapa", "brasil");
  }, 1200);
}
async function abrirLugar(lugar, c, mostrar) {
  const aqui = location.hash, daCidadeDele = lugar.lugar === "cidade", notas = comNotas(), numeros = Promise.all([arquivo("tudo", lugar.ibge), arquivo("", lugar.ibge), notas && !daCidadeDele ? esperar(arquivo("mapa", "brasil"), 2500) : null]), escolhidos = gosta().assuntos;
  const dentroDe = ([d, p, mapa]) => miolo(d, p, lugar, escolhidos, notas, mapa), notaDaqui = (d) => (notas && daCidadeDele ? notaDe(d) : null);
  const ja = await esperar(numeros, 250);   // quase sempre já estão no aparelho
  if (location.hash !== aqui) return;
  const ligarMiolo = (tela) => {
    const como = tela.querySelector("[data-como]"), deNovo = tela.querySelector("[data-de-novo]"), faixa = tela.querySelector(".faixa-dos-cem");
    if (faixa) faixa.ontoggle = () => { if ((gosta().cem === true) !== faixa.open) guardarGosto({ ...gosta(), cem: faixa.open }); };
    if (como) como.onclick = async () => abrirCartao("Como lemos as contas", await fonteDa(lugar, []), como);
    if (deNovo) deNovo.onclick = () => dispatchEvent(new Event("tentar"));
  };
  adiantar(c);
  let onde = null;
  await pintar({ nome: lugar.noAlto, titulo: lugar.tudo, site: `${SITE}${lugar.caminho}/`, html: telaDoLugar(lugar, c, ja ? dentroDe(ja) : `<p class="texto abrindo" role="status">Abrindo…</p>`, ja && (ja[0]?.pop ?? 0), ja && notaDaqui(ja[0])), ligar(tela) {
    onde = tela.querySelector("#do-lugar-inteiro");
    // A aba, ou o mesmo lugar achado na busca, abre do começo e sem deixar um passo.
    tela.firstElementChild.onclick = (e) => { const para = e.target.closest('.abas a, #achados a[href^="#/inicio"]')?.getAttribute("href"); if (para && para !== location.hash) { e.preventDefault(); desviar(para, true); } };
    ligarBusca(tela, c, lugar, numeros, ja);
    tela.querySelector("#a-nota").onclick = async (e) => { const b = e.target.closest("[data-nota]"); if (b) abrirNota((await numeros)[0], lugar, b); };
    ligarMiolo(tela);
  } }, mostrar);
  if (ja) return;
  const vieram = await numeros, [d] = vieram, nota = notaDaqui(d);
  if (!onde?.isConnected) return;   // a pessoa já foi para outra tela, que pode ter este mesmo endereço: a de outra cidade escolhida
  onde.innerHTML = dentroDe(vieram);
  if (nota) document.querySelector("#a-nota").innerHTML = mostrador(nota);
  document.querySelector("#moradores").textContent = moradores(lugar, d?.pop ?? 0);
  ligarMiolo(onde);
  continuar();
}
/** A aba em que a pessoa esteve por último: é por ela que o mapa começa. */
let aba = "";
export const abaDoInicio = () => aba;
/** Abre o Início: #/inicio (a cidade escolhida ou, sem ela, o país), #/inicio/estado ou #/inicio/brasil. */
export async function abrir([, qual], c, mostrar) {
  aba = (qual === "brasil" || qual === "estado") && c ? qual.replace("brasil", "uniao") : c ? "cidade" : "uniao";
  if (!qual) return abrirLugar(c ? daCidade(c) : oBrasil, c, mostrar);
  if (qual === "brasil" && c) return abrirLugar(oBrasil, c, mostrar);
  if (qual === "estado" && c && c.uf !== "DF") return abrirLugar(doEstado(c), c, mostrar);
  // O endereço de antes: a comparação era uma folha em cima do Início.
  desviar(CAPITULOS[qual] && c ? `#/comparar/${qual}` : "#/inicio");
}
/** #/de/3106200/tudo é outra cidade; #/tudo e #/estado/tudo, os endereços de antes, são o próprio Início. */
export const abrirTudo = (lugar, c, mostrar) => (lugar.outra ? abrirLugar(lugar, c, mostrar) : desviar(lugar.indice));
