// A comparação: o mesmo assunto na cidade, no estado e no país, juntos, e dali se entra em cada um. Quem leva a ela é o próprio assunto, em qualquer um dos três lugares.
//
// Em cima, quanto custou para todos, juntos; embaixo, de onde saem R$ 100 disso. Nada por morador: pareceria uma conta de cada um, e não o dinheiro de todos. As partes dão
// sempre R$ 100, porque as pessoas somam o que veem. Na saúde e na educação cada governo entra só com o dinheiro dele, e o que um repassa a outro conta uma vez. Nas emendas
// e nas obras uma parte está dentro da outra. Os números são de scripts/juntos.mjs. Um assunto não se soma com outro: o salário do médico já está na Saúde.
import { aberturas, ASSUNTOS, CAPITULOS, lugares } from "./assuntos.js";
import { arquivo } from "./dados.js";
import { bandeira, desenhoDoAssunto } from "./desenhos.js";
import { aUf, deUf, emUf, paraUf } from "./lugar.js";
import { barraDoAlto, botaoVoltar, BOTAO_MANDAR, desviar, milhar, pintar, SETA } from "./telas.js";
import { aCidade, deCidade, emCidade, escapar as x, UFS } from "./texto.js";

const SITE = import.meta.env?.VITE_SITE || "https://orcamento.com.br";
const href = (onde) => x(onde.startsWith("#") ? onde : SITE + onde);
const comprido = (nome) => /\S{11}/.test(nome) || nome.length > 20;

/** O que cada assunto diz. `custou` e `gastaram`: a frase de cima, com e sem a prefeitura; `cem`: o título dos R$ 100. */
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
/** Onde está, na cidade, o número da comparação. Quem não tem o número abre o assunto inteiro (src/assuntos.js). */
const DO_NUMERO = { contas: "#/p/divida", impostos: "#/p/impostos" };
const QUEM = { cidade: ["da", "prefeitura"], estado: ["do", "governo do estado"], uniao: ["do", "governo federal"], df: ["do", "governo do DF"] };
const LUPA = `<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.200" stroke-linecap="round" aria-hidden="true"><circle cx="10.500" cy="10.500" r="6.500"/><path d="M15.500 15.500L20.500 20.500"/></svg>`;
const inteiro = (t) => t.replace(/\S+-\S+/g, '<span class="inteiro">$&</span>');   // Governador Dix-Sept Rosado não quebra no traço

/** A faixa e as partes. `p`: quanto sai de cada governo em R$ 100, na ordem de `onde`; nas dívidas, `v` é o valor de cada um, por extenso. */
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
    <h2>${titulo}</h2>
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
    <ul class="partes">${onde.map((l) => `<li><a href="${href(l.endereco)}">${bandeira(l.lugar, c)}<span><b${comprido(l.nome) ? ' class="comprido"' : ""}>${x(l.nome)}</b><small>${l.ve}</small></span>${SETA}</a></li>`).join("")}</ul><p class="pe">${d === undefined ? "A comparação está demorando para chegar. Volte e abra de novo daqui a pouco." : "Não deu para abrir a comparação. Confira a internet e abra de novo."}</p>`;

/** O que vai na tela. `d`: o arquivo de scripts/juntos.mjs. */
export function folha(cod, d, c) {
  const onde = aberturas(cod, c, UFS);
  if (!d?.gente || !d[cod]) return folhaDosLugares(onde, c, d);
  return cod === "emendas" ? folhaDasEmendas(d.emendas, onde, c) : cod === "obras" ? folhaDasObras(d.obras, onde, c) : folhaDoConjunto(cod, { ano: d.ano, ultima: d.ultima, gente: d.gente, ...d[cod] }, onde, c);
}

// ---- A tela e o caminho até ela ----
/** O que se compara quando a tela fala também de outras coisas: "Comparar a dívida com…". */
const SO = { salarios: " os salários", impostos: " os impostos", contas: " a dívida", obras: " as obras paradas" };
const DE = { ...Object.fromEntries(Object.entries(CAPITULOS).flatMap(([cod, caps]) => caps.map((cap) => [cap, cod]))), "obras-paradas": "obras", impostos: "impostos" };
/** "Comparar com Minas Gerais e o Brasil", na tela de um assunto (um capítulo, ou a pergunta das obras ou dos impostos) de `lugar`. `c`, a cidade escolhida: sem ela, ou na tela de outra cidade, não há
 *  o que comparar. */
export function linkDeComparar(tela, { lugar, outra }, c) {
  const cod = DE[tela];
  if (!cod || !c || outra) return "";
  const mesmo = c.nome === UFS[c.uf], nomes = { cidade: mesmo ? "a cidade" : aCidade(c.nome), ...(c.uf === "DF" ? {} : { estado: mesmo ? "o estado" : ["SP", "RJ"].includes(c.uf) ? `o estado ${deUf(c.uf)}` : aUf(c.uf) }), brasil: "o Brasil" };
  return `<a class="ir-para so comparar-com" href="#/comparar/${cod}"><span><b>Comparar${SO[cod] ?? ""} com ${x(Object.keys(nomes).filter((l) => l !== lugar).map((l) => nomes[l]).join(" e "))}</b></span>${SETA}</a>`;
}
/** Abre #/comparar/saude. */
export async function abrir([, cod], c, mostrar) {
  const assunto = ASSUNTOS.find(([a]) => a === cod);
  if (!c || !assunto) return desviar("#/inicio");
  const aqui = location.hash, pedido = arquivo("juntos", c.ibge), ate = (ms) => Promise.race([pedido, new Promise((r) => setTimeout(r, ms))]);
  const texto = `${assunto[1]}: ${lugares(c, UFS).slice(0, -1).map((l) => l.nome).join(", ")} e o Brasil`;
  const tela = (dentro) => ({ nome: "Comparação", assina: { texto }, titulo: `${assunto[1]}: a comparação`, site: `${SITE}${c.caminho}/`, html: `<main class="cheia assunto comparar ${desenhoDoAssunto(cod).match(/cor-[\w-]+/)[0]}">
    ${barraDoAlto(botaoVoltar("#/inicio", "Início"), BOTAO_MANDAR)}
    <div class="cabeca"><div class="titulo">${desenhoDoAssunto(cod)}<h1 tabindex="-1">${assunto[1]}</h1></div></div>
    <div class="da-comparacao">${dentro}</div>
  </main>`, ligar(t) { onde = t.querySelector(".da-comparacao"); } });
  let onde = null, d = await ate(250);   // quase sempre já está no aparelho
  if (location.hash !== aqui) return;
  if (d !== undefined) return pintar(tela(folha(cod, d, c)), mostrar);
  await pintar(tela(`<p class="frase" role="status">Abrindo…</p>`), mostrar);
  d = await ate(2500);   // o que aparecer fica: nada muda embaixo do dedo
  if (onde?.isConnected) onde.innerHTML = folha(cod, d, c);
}
