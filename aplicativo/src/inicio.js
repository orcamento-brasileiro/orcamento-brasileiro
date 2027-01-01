// O Início: primeiro o assunto, depois o lugar. Tocar num assunto abre uma folha com a cidade, o estado e o país juntos, e dali se entra em cada um.
//
// Em cima, quanto custou para todos, juntos; embaixo, de onde saem R$ 100 disso. Nada por morador: pareceria uma conta de cada um, e não o dinheiro de todos. As partes dão
// sempre R$ 100, porque as pessoas somam o que veem. Na saúde e na educação cada governo entra só com o dinheiro dele, e o que um repassa a outro conta uma vez. Nas emendas
// e nas obras uma parte está dentro da outra. Os números são de scripts/juntos.mjs. Um assunto não se soma com outro: o salário do médico já está na Saúde.
import { aberturas, ASSUNTOS, escolhidos, lugares } from "./assuntos.js";
import { arquivo } from "./dados.js";
import { bandeira, desenhoDoAssunto, mapinha } from "./desenhos.js";
import { deUf, emUf, paraUf } from "./lugar.js";
import { milhar, porCimaDe, sairDeCima, SETA } from "./telas.js";
import { aCidade, deCidade, emCidade, escapar as x, UFS } from "./texto.js";
import { LIGADO } from "./ligado.js";

const SITE = import.meta.env?.VITE_SITE || "https://orcamento.com.br";
const href = (onde) => x(onde.startsWith("#") ? onde : SITE + onde);
const longo = ({ nome }) => /\S{10}/.test(nome) || nome.length > 20;   // nos cartões dos lugares, 10 letras seguidas já não cabem: os três ficam com a letra menor
const comprido = (nome) => /\S{11}/.test(nome) || nome.length > 20;

// ---- A tela ----
export function telaDoInicio({ marca, cidade: c, gosta }) {
  const assuntos = escolhidos(gosta), onde = lugares(c, UFS), df = c?.uf === "DF", menor = onde.some(longo) ? ' class="comprido"' : "";
  // Sem cidade só há o governo federal: o assunto abre direto.
  const abre = ([cod]) => (c ? `#/inicio/${cod}` : href(aberturas(cod, null, UFS)[0].endereco));
  return `<main class="pagina inicio">
    <div class="alto-do-inicio"><p class="marca-nome">${marca}<span>Orçamento Brasileiro</span></p><a class="mudar" href="#/assuntos"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><path d="M3 8h9M18 8h3M3 16h3M12 16h9"/><circle cx="15" cy="8" r="2.600"/><circle cx="9" cy="16" r="2.600"/></svg>Mudar</a></div>
    <h1 tabindex="-1">Escolha um assunto</h1>
    <p class="linha">${!c ? "Veja o que o governo federal faz com o dinheiro." : df ? "Compare Brasília e o país." : "Compare a cidade, o estado e o país."}</p>
    <div class="botoes${assuntos.length > 4 ? "" : " altos"}">${assuntos.map((a) => `<a href="${abre(a)}">${desenhoDoAssunto(a[0])}<span>${a[1]}</span></a>`).join("")}</div>
    ${LIGADO.conversa ? `<a class="pergunte" href="#/perguntar"><span>Ou pergunte do seu jeito</span></a>` : ""}
    <h2>Ou veja um lugar inteiro</h2>
    <div class="tres-lugares${onde.some((l) => /\S{12}/.test(l.nome)) ? " longo" : ""}"><ul class="inteiros">${onde.map((l) => `<li><a href="${href(l.endereco)}">${mapinha(l.lugar, c)}${bandeira(l.lugar, c)}<span><b${menor}>${x(l.nome)}</b><small>${l.tipo}</small></span>${SETA}</a></li>`).join("")}</ul></div>
    ${c ? "" : `<a class="contorno" href="#/cidade">Escolher a minha cidade</a>`}
  </main>`;
}

// ---- As folhas ----
/** O que a folha de cada assunto diz. `custou` e `gastaram`: a frase de cima, com e sem a prefeitura; `cem`: o título dos R$ 100. */
const REPASSE = "O que um governo repassa a outro conta uma vez só.";
const CUSTOS = {
  saude: { custou: "a saúde pública custou", gastaram: "a saúde", cem: "usados para pagar a saúde", nota: REPASSE },
  educacao: { custou: "a educação pública custou", gastaram: "a educação", cem: "usados para pagar a educação", nota: REPASSE },
  salarios: { custou: "os salários dos servidores custaram", gastaram: "os salários dos servidores", cem: "usados para pagar os servidores", nota: "Sem os aposentados. Os salários de médicos e professores já estão dentro de Saúde e Educação." },
  compras: { custou: "as compras, os serviços e as obras custaram", gastaram: "compras, serviços e obras", cem: "usados em compras, serviços e obras", nota: "Sem o que vai para entidades, como as que cuidam de hospitais e creches. Os remédios e a merenda já estão dentro de Saúde e Educação." },
};
/** Como se sabe a parte do estado e a do governo federal. `mais` (scripts/juntos.mjs): quem mandou para a cidade mais do que a média. */
const DOS_OUTROS = {
  "00": "A parte do estado e a do governo federal são calculadas pela população.",
  "01": "A parte do estado é calculada pela população. A do governo federal é o que ele mandou para cá, mais do que a média.",
  10: "A parte do governo federal é calculada pela população. A do estado é o que ele mandou para cá, mais do que a média.",
  11: "A parte do estado e a do governo federal são o que eles mandaram para cá, mais do que a média.",
};
/** Por que a parte da prefeitura não entra na conta (scripts/somar.mjs). `g`: o que ela gastou ao todo. */
const FALTA = {
  conta: (ano) => `A conta de ${ano} dela ainda não está no Tesouro.`,
  naofecha: (ano) => `A conta de ${ano} que ela mandou ao Tesouro não fecha.`,
  duvida: (ano) => `A conta de ${ano} dela pode estar errada.`,
  repasse: (ano, g) => `Ela gastou ${g} em ${ano}. Não dá para separar o que é dela e o que é repasse.`,
  gasto: (ano) => `A conta de ${ano} dela não diz quanto foi para isso.`,
  salarios: (ano) => `A conta de ${ano} dela não diz quanto foi para os salários.`,
  compras: (ano) => `A conta de ${ano} dela não diz quanto foi para as compras.`,
  receita: (ano) => `A conta de ${ano} dela não diz quanto ela cobrou de imposto.`,
  imposto: (ano) => `O imposto que ela informou em ${ano} pode estar errado.`,
  divida: (ano) => `Não temos um número seguro da dívida dela em ${ano}.`,
  outro: (ano) => `Ainda não temos a parte dela em ${ano}.`,   // um motivo que esta versão do aplicativo não conhece
};
/** Onde está, na cidade, o número da folha. Quem não tem o número abre o assunto inteiro (src/assuntos.js). */
const DO_NUMERO = { contas: "#/p/divida", impostos: "#/p/impostos" };
const QUEM = { cidade: ["da", "prefeitura"], estado: ["do", "governo do estado"], uniao: ["do", "governo federal"], df: ["do", "governo do DF"] };
const LUPA = `<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.200" stroke-linecap="round" aria-hidden="true"><circle cx="10.500" cy="10.500" r="6.500"/><path d="M15.500 15.500L20.500 20.500"/></svg>`;
const inteiro = (t) => t.replace(/\S+-\S+/g, '<span class="inteiro">$&</span>');   // Governador Dix-Sept Rosado não quebra no traço

/** A folha com a faixa e as partes. `p`: quanto sai de cada governo em R$ 100, na ordem de `onde`; nas dívidas, `v` é o valor de cada um, por extenso. */
export function folhaDoConjunto(cod, { ano, ultima, gente, t, p, v, por, g, mais }, onde, c) {
  const df = c.uf === "DF", falta = p[0] === null, custo = CUSTOS[cod], divida = cod === "contas", fundo = df && custo;
  const partes = onde.map((l, i) => ({ ...l, parte: p[i], valor: v ? v[i] : p[i] ? `R$\u00a0${p[i]}` : "menos de R$\u00a01" })).filter((l) => l.parte !== null);
  const antes = custo ? (falta ? `Em ${ano}, o estado e o governo federal gastaram com ${custo.gastaram} cerca de` : `Em ${ano}, ${custo.custou} cerca de`)
    : divida ? `No fim de ${ano}, ${falta ? "o estado e o governo federal" : `os ${df ? "dois" : "três"} governos`} juntos deviam` : "De cada";
  const titulo = custo ? (falta ? "De cada R$\u00a0100 desses dois governos" : `De cada R$\u00a0100 ${custo.cem}`) : divida ? "Quem deve" : "Quem cobra";
  const quem = (l) => {
    const [de, nome] = QUEM[df && l.lugar === "cidade" ? "df" : l.lugar], doFundo = fundo && l.lugar === "uniao";
    if (divida && !l.parte) return "tem mais dinheiro guardado do que dívida";
    return custo ? `<span class="sai${doFundo ? " fica" : ""}">${l.parte > 1 ? "saem" : "sai"} ${de} </span>${nome}${doFundo ? ', <span class="inteiro">com o fundo do DF</span>' : ""}` : nome;
  };
  const endereco = (l) => (!df && l.lugar === "cidade" && DO_NUMERO[cod]) || l.endereco, velha = ultima && ["conta", "naofecha"].includes(por);
  const nota = custo ? `${custo.nota}${cod === "educacao" && c.uf === "SP" ? " A conta do estado inclui aposentados da educação." : ""} ${df ? "A parte do governo federal é calculada pela população. O fundo do DF é dinheiro federal para a saúde, a educação e a polícia de Brasília." : DOS_OUTROS[mais?.join("") ?? "00"]}`
    : divida ? "Já descontado o que têm guardado e a receber." : `Média de ${ano}, pela população. Conta o imposto que vem nos preços, o INSS e o que as empresas pagam. O imposto de renda dos servidores conta para o governo que paga o salário deles.`;
  return `<p class="frase">${antes}</p>
    <p class="total"><b>${t ?? "R$\u00a0100"}</b>${t ? "" : ' <span class="inteiro">de imposto</span>'}${!t && falta ? " desses dois governos" : ""}</p>
    ${custo ? `<p class="frase de-todos">para os ${gente} moradores ${inteiro(x(deCidade(c.nome)))}, juntos</p>` : ""}
    <div class="somada${partes.length < 3 ? " duas" : ""}" aria-hidden="true">${partes.map(({ parte }, i) => (parte ? `<i class="amostra t${i}" style="flex:${parte} 1 0"></i>` : "")).join("")}</div>
    <h3>${titulo}</h3>
    <ul class="partes${partes.length < 3 ? " duas" : ""}${v ? " por-extenso" : ""}${partes.some((l) => /\S{13}/.test(l.nome)) ? " nome-longo" : ""}">${partes.map((l, i) => `<li><a href="${href(endereco(l))}"><i class="amostra t${i}${l.parte ? "" : " sem"}"></i><span><b${comprido(l.nome) ? ' class="comprido"' : ""}>${x(l.nome)}</b><small>${quem(l)}</small></span><b class="valor${l.valor.startsWith("menos") ? " pouco" : ""}">${l.valor}</b>${SETA}</a></li>`).join("")}</ul>
    ${falta ? `<a class="ir-para" href="${href(onde[0].endereco)}"><span><b>Falta a prefeitura ${x(deCidade(c.nome))}</b><small>${(FALTA[por] ?? FALTA.outro)(ano, g)}</small><em>${velha ? `Ver a conta de ${ultima}` : "Ver a cidade"}</em></span>${SETA}</a>` : ""}
    ${cod === "impostos" ? `<div class="para-que"><b>Para que serve</b><p>Esse dinheiro paga a saúde, a escola, as aposentadorias e as outras contas de todos.</p></div>` : ""}
    ${cod === "compras" ? `<a class="ir-para so" href="${href("/contratos")}">${LUPA}<span><b>Procurar um contrato</b></span>${SETA}</a>` : ""}
    <p class="pe">${nota}</p>`;
}

/** As caixas, uma dentro da outra: o país, o estado e a cidade. `frases` e `valores` vêm do maior lugar para o menor; onde não há nada, não há aonde ir. */
function caixas(onde, frases, valores, i = 0) {
  const dentro = `<span>${x(frases[i])}<b>${valores[i] ?? valores.nada}</b></span>`;
  return `<div class="caixa-${i}">${valores[i] ? `<a href="${href(onde[i].endereco)}">${dentro}${SETA}</a>` : `<p>${dentro}</p>`}${i < onde.length - 1 ? caixas(onde, frases, valores, i + 1) : ""}</div>`;
}
/** Como se fala do estado e da cidade. Com o mesmo nome (São Paulo, Rio de Janeiro), cada um diz o que é. */
const nomes = (c, comUf, comCidade, estado, cidade) => (c.uf === "DF" ? [comCidade(c.nome)] : c.nome === UFS[c.uf] ? [`${estado} ${deUf(c.uf)}`, `${cidade} ${deUf(c.uf)}`] : [comUf(c.uf), comCidade(c.nome)]);
const doMaior = (v, nada) => Object.assign([...v].reverse(), { nada });
export function folhaDasEmendas({ ano, v }, onde, c) {
  const [estado, cidade] = nomes(c, paraUf, (n) => `para ${aCidade(n)}`, "para o estado", "para a cidade");
  return `<p class="frase">Quanto chegou em ${ano}</p><div class="caixas">${caixas([...onde].reverse(), ["No Brasil inteiro", `Desse dinheiro, ${estado}`, `E dessa parte, ${cidade}`], doMaior(v.map((t) => t?.replace(/\u00a0(?=\D+$)/, " ")), "Nada"))}</div>`;
}
export function folhaDasObras({ em, v }, onde, c) {
  const [estado, cidade] = nomes(c, emUf, emCidade, "no estado", "na cidade");
  return `<p class="frase">Obras paradas que têm dinheiro do governo federal</p><div class="caixas">${caixas([...onde].reverse(), ["No Brasil inteiro", `Dessas, ${estado}`, `E dessas, ${cidade}`], doMaior(v.map((n) => (n ? `${milhar(n)} ${n === 1 ? "obra" : "obras"}` : null)), "Nenhuma"))}</div>
    <p class="pe">Contagem do TCU em ${em}.</p>`;
}
/** Só os lugares, sem número: quando a internet faltou (null) ou está demorando (undefined). */
export const folhaDosLugares = (onde, c, d) => `<p class="frase">Escolha um lugar</p>
    <ul class="partes">${onde.map((l) => `<li><a href="${href(l.endereco)}">${bandeira(l.lugar, c)}<span><b${comprido(l.nome) ? ' class="comprido"' : ""}>${x(l.nome)}</b><small>${l.ve}</small></span>${SETA}</a></li>`).join("")}</ul><p class="pe">${d === undefined ? "A comparação está demorando para chegar. Feche e abra de novo daqui a pouco." : "Não deu para abrir a comparação. Confira a internet e abra de novo."}</p>`;

/** O que vai dentro da folha. `d`: o arquivo de scripts/juntos.mjs. */
export function folha(cod, d, c) {
  const onde = aberturas(cod, c, UFS);
  if (!d?.gente || !d[cod]) return folhaDosLugares(onde, c, d);
  return cod === "emendas" ? folhaDasEmendas(d.emendas, onde, c) : cod === "obras" ? folhaDasObras(d.obras, onde, c) : folhaDoConjunto(cod, { ano: d.ano, ultima: d.ultima, gente: d.gente, ...d[cod] }, onde, c);
}

// ---- Abrir e fechar ----
// A folha tem endereço (#/inicio/saude): quem entra num lugar e volta encontra a folha aberta, como deixou.
const aberta = () => document.querySelector("dialog.folha");
/** Tira a folha sem mexer no endereço: a tela de baixo já é outra. */
export const tirarFolha = () => aberta()?.remove();
const parado = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
/** Dois toques seguidos no mesmo ponto: o segundo não vale na folha que acabou de subir, nem na tela que reapareceu embaixo dela. */
let mudou = -Infinity;
globalThis.document?.addEventListener("click", (e) => {
  if (performance.now() - mudou < 400 && e.target.closest?.(".folha, .inicio")) { e.preventDefault(); e.stopPropagation(); }
}, true);

/** `voltando`: a pessoa veio de uma tela de dentro, e a folha aparece no lugar, sem subir. */
export async function abrirFolha(cod, c, voltando) {
  const rota = location.hash, [, nome] = ASSUNTOS.find(([a]) => a === cod);
  if (aberta()?.dataset.rota === rota) return;
  tirarFolha();
  const pedido = arquivo("juntos", c.ibge), daqui = () => location.hash === rota;
  const pronto = await Promise.race([pedido.then((d) => ({ d })), new Promise((r) => setTimeout(r, 250))]);   // quase sempre já está no aparelho
  if (!daqui() || aberta()) return;
  const j = document.createElement("dialog");
  j.className = `cartao folha${voltando ? " ja" : ""}`;
  j.dataset.rota = rota;
  j.setAttribute("aria-labelledby", "da-folha");
  const dentro = (d) => `<div class="da-folha ${desenhoDoAssunto(cod).match(/cor-[\w-]+/)[0]}">${folha(cod, d, c)}</div>`;
  j.innerHTML = `<div class="cab-da-folha"><i class="puxador"></i>${desenhoDoAssunto(cod)}<h2 id="da-folha" tabindex="-1" autofocus>${nome}</h2><button type="button" class="fechar" aria-label="Fechar"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.200" stroke-linecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg></button></div>${pronto ? dentro(pronto.d) : `<div class="da-folha"><p class="frase" role="status">Abrindo…</p></div>`}`;
  document.body.append(j);
  const descer = () => { if (parado()) return j.close(); j.classList.add("desce"); setTimeout(() => j.close(), 170); };
  j.onclick = (e) => { if (e.target === j || e.target.closest(".fechar")) descer(); };
  // Fechar é voltar: o endereço da folha sai do caminho. Quem tocou num lugar já está noutro endereço, e a folha fica até a tela nova chegar.
  j.onclose = () => { mudou = performance.now(); j.remove(); if (daqui()) sairDeCima("#/inicio"); };
  porCimaDe("#/inicio");
  puxar(j, descer);
  j.showModal();
  mudou = performance.now();
  if (pronto) return;
  const d = await Promise.race([pedido, new Promise((r) => setTimeout(r, 2500))]);   // o que aparecer fica: nada muda embaixo do dedo
  if (j.isConnected) { j.querySelector(".da-folha").outerHTML = dentro(d); mudou = performance.now(); }   // a folha cresce: o dedo que ia no X cairia num lugar
}
/** Arrastar o alto da folha para baixo fecha. */
function puxar(j, descer) {
  const cab = j.querySelector(".cab-da-folha");
  let de = null, quando = 0;
  cab.onpointerdown = (e) => { if (e.target.closest("button")) return; de = e.clientY; quando = e.timeStamp; cab.setPointerCapture(e.pointerId); };
  cab.onpointermove = (e) => { if (de !== null) j.style.translate = `0 ${Math.max(0, e.clientY - de)}px`; };
  const soltar = (e) => {
    if (de === null) return;
    const andou = e.clientY - de, depressa = andou > 24 && andou / (e.timeStamp - quando) > 0.5;
    de = null;
    if (e.type === "pointerup" && (andou > j.offsetHeight * 0.3 || depressa)) return descer();
    j.style.translate = "";
  };
  cab.onpointerup = cab.onpointercancel = soltar;
}
