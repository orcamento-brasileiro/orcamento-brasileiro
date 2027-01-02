// As notas: a da cidade e a de cada assunto, de 0 a 10. Vêm do IBDM, o índice do Orçamento Brasileiro, que já está entre as perguntas de cada cidade ("tudo"): nada aqui é outra conta. A nota é
// da vida na cidade, e não do trabalho da prefeitura. Quem não quer vê-las desliga nos Ajustes. Só as cidades têm nota; no estado e no país, vale a da cidade do meio (scripts/mapas.mjs).
import { FALAS } from "./lugar.js";
import { abrirCartao, DUVIDA, milhar, SETA } from "./telas.js";
import { emCidade, emDuasLinhas, escapar as x } from "./texto.js";

/** De "8,51" para 851: as contas são em centésimos, para o arredondamento não depender da máquina. */
const centesimos = (t) => Math.round(Number(t.replace(",", ".")) * 100);
/** Com uma casa: 851 → "8,5". */
export const escrita = (n) => (Math.round(n / 10) / 10).toFixed(1).replace(".", ",");
/** As seis partes da nota, com o nome que elas têm aqui. */
const NOMES = { "Vida longa": "Vida longa", "Segurança": "Segurança", "Saúde": "Saúde", "Educação": "Educação", Renda: "Renda", "Moradia e infraestrutura": "Casa, rua e água" };
/** A nota de uma cidade: {geral, posicao, de, seis: [{nome, minha, parecidas}]}, em centésimos; null, se ela não tem. `d`: o arquivo "tudo" dela. */
export function notaDe(d) {
  const q = d?.perguntas?.ibdm, medidas = q?.b.filter((b) => b.t === "medida") ?? [], geral = medidas.find((m) => m.n === "IBDM");
  if (!geral) return null;
  const ler = (m) => ({ nome: NOMES[m.n] ?? m.n, minha: centesimos(m.l[0][1]), parecidas: m.l.find(([quem]) => quem === "Parecidas") ? centesimos(m.l.find(([quem]) => quem === "Parecidas")[1]) : null });
  // "…e a 74ª das 5.570 do Brasil"; em Brasília, "a 58ª das 5.570 cidades do Brasil".
  const [, lugar, de] = /(primeira|[\d.]+ª) das ([\d.]+)(?: cidades)?(?:<\/b>)? do Brasil/.exec(q.r.join(" ")) ?? [];
  return { geral: ler(geral).minha, posicao: lugar === "primeira" ? 1 : lugar ? Number(lugar.replace(/\D/g, "")) : null, de: de ? Number(de.replace(/\D/g, "")) : null, seis: medidas.filter((m) => m !== geral).map(ler) };
}
/** O assunto do Início que tem nota, e qual das seis é. */
const DO_ASSUNTO = { saude: "Saúde", educacao: "Educação", trabalho: "Renda", ruas: "Casa, rua e água" };
export const notaDoAssunto = (nota, id) => nota?.seis.find((s) => s.nome === DO_ASSUNTO[id]) ?? null;
/** Nos assuntos sem nota, o número do dinheiro: o valor que a resposta da própria cidade diz, [a pergunta, onde ele está nela]. */
const R = String.raw`(R\$[\s\u00a0][\d.,]+(?:[\s\u00a0](?:mil|milhão|milhões|bilhão|bilhões))?)`;
const DO_DINHEIRO = {
  emendas: ["emendas", new RegExp(`recebeu (?:cerca de )?<b>${R}</b>`)], "de-onde": ["receitas", new RegExp(`recebeu <b>${R}</b>`)], prefeitura: ["receitas", new RegExp(`gastos comprometidos somaram ${R}`)],
  servidores: ["pessoal", new RegExp(`^Em \\d{4}, <b>${R}</b>`)], compras: ["pagamentos", new RegExp(`<b>${R} foram para`)],
};
export function valorDoAssunto(d, id) {
  const [qual, onde] = DO_DINHEIRO[id] ?? [], q = d?.perguntas?.[qual];
  return q ? onde.exec(q.r.join(" "))?.[1] ?? "" : "";
}

const fita = (n) => `--q: ${Math.max(0, Math.min(100, n / 10))}%`;
/** A nota da cidade, ao lado do nome dela: só o número, e embaixo a palavra com um "?", que diz que o toque explica. */
export const mostrador = (nota) => `<button type="button" class="nota-geral" data-nota aria-label="A nota da cidade é ${escrita(nota.geral)}. O que é esta nota?"><b>${escrita(nota.geral)}</b><small>nota${DUVIDA}</small></button>`;
/** A nota embaixo do nome do assunto, na grade. */
export const naGrade = (d, nota, id) => { const n = notaDoAssunto(nota, id), v = n ? "" : valorDoAssunto(d, id); return n ? `<small class="nota-do"><span>nota <b>${escrita(n.minha)}</b></span><i style="${fita(n.minha)}"></i></small>` : v ? `<small class="valor-do">${x(emDuasLinhas(v))}</small>` : ""; };

const barra = (nome, n, classe = "") => `<span${classe ? ` class="${classe}"` : ""}>${x(nome)}</span><i style="${fita(n)}"></i><b>${escrita(n)}</b>`;
const comprido = (nome) => (/\S{12}/.test(nome) ? "Aqui" : nome);
/** O que entra na nota dos dois assuntos que têm uma tela só deles, na conta do índice: se ela mudar, estas frases mudam junto. */
export const JUNTA = { saude: "Junta seis números da saúde de quem mora aqui, como vacinas, pré-natal e bebês que morrem.", educacao: "Junta oito números, como creche, alunos atrasados e as provas do 5º e do 9º ano." };
/** O quadro da nota na tela da Saúde e na da Educação da cidade. */
export function notaNaTela(d, c, id) {
  const n = [FALAS.cidade, FALAS.df].includes(c.fala) ? notaDoAssunto(notaDe(d), id) : null;
  if (!n || !JUNTA[id]) return "";
  // O Ideb da rede municipal também é uma nota de 0 a 10, e é a que as pessoas conhecem.
  const ideb = id === "educacao" ? (d.perguntas.ideb?.b ?? []).filter((b) => b.t === "medida" && /Ideb/.test(b.s ?? "")).map((b) => [/iniciais/.test(b.n) ? "Ideb, 1º ao 5º ano" : "Ideb, 6º ao 9º ano", centesimos(b.l[0][1])]).filter(([, v]) => v > 0) : [];
  return `<section class="nota-do-assunto"><h2>A nota ${id === "saude" ? "da saúde" : "da educação"} é ${escrita(n.minha)}</h2>
    <div class="regua">${barra(comprido(c.nome), n.minha, "aqui")}${n.parecidas === null ? "" : barra("Cidades parecidas", n.parecidas)}</div>
    <p>${JUNTA[id]}</p>
    ${ideb.length ? `<div class="regua do-ideb">${ideb.map(([nome, v]) => barra(nome, v, "aqui")).join("")}</div><p>O Ideb é a nota que o governo federal dá às escolas da prefeitura.</p>` : ""}</section>`;
}
/** A folha que se abre ao tocar na nota da cidade: primeiro o que ela é, depois as seis partes dela, ao lado das cidades parecidas. */
export function abrirNota(d, c, botao) {
  const n = notaDe(d), parecidas = n?.seis.every((s) => s.parecidas !== null);
  if (!n) return null;
  return abrirCartao(`A vida ${emCidade(c.nome)} tem nota\u00a0${escrita(n.geral)}`, `<p>De 0 a 10, o <b>IBDM</b> junta 36 números públicos, como vacinas, escola, renda e esgoto. Mede a vida na cidade, e não o trabalho ${c.uf === "DF" ? "do governo" : "da prefeitura"}.</p>
    ${parecidas ? `<div class="quem-e" aria-hidden="true"><span><i></i>${x(comprido(c.nome))}</span><span><i></i>Cidades parecidas</span></div>` : ""}
    <div class="regua das-seis">${n.seis.map((s) => `<span>${s.nome}</span><div${parecidas ? ` role="img" aria-label="Cidades parecidas: ${escrita(s.parecidas)}"` : ""}><i style="${fita(s.minha)}"></i>${parecidas ? `<i style="${fita(s.parecidas)}"></i>` : ""}</div><b>${escrita(s.minha)}</b>`).join("")}</div>
    <p class="nota">${n.posicao ? `É a ${milhar(n.posicao)}ª das ${milhar(n.de)} cidades. ` : ""}IBDM é o Índice Brasileiro de Desenvolvimento Municipal, feito pelo Orçamento Brasileiro.</p>`, botao, `<div class="dois-botoes"><a class="botao" href="#/mapa/nota/${c.ibge}?volta">Ver no mapa</a><a class="contorno" href="${c.outra ? c.raiz : "#/"}p/ibdm">Como é feita</a></div>`);
}
/** Na aba do estado e na do Brasil: a nota da cidade do meio. `mapa`: os números do mapa. */
export function notaDoMeio(mapa, qual, onde) {
  const n = mapa?.uf[qual]?.nota;
  return n ? `<a class="linha-da-nota" href="#/mapa/nota/${qual}?volta"><b>${escrita(n)}</b><span>é a nota da cidade do meio ${onde}. Ver todas no mapa</span>${SETA}</a>` : "";
}
/** O caminho para o mapa, na tela de um assunto. */
const MAPA = '<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" aria-hidden="true"><path d="M4 6.500l5.500-2 5 2 5.500-2V18l-5.500 2-5-2L4 20zM9.500 4.500V18M14.500 6.500V20"/></svg>';
export const verNoMapa = (tema, qual) => `<a class="no-mapa-tambem" href="#/mapa/${tema}/${qual}?volta">${MAPA}<span>Ver no mapa</span>${SETA}</a>`;
