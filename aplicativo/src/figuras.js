// As figuras das respostas: o número grande com a frase, a coluna que se divide, as pilhas de moedas e de notas, as bolinhas, os lápis. A cor da área fica
// só nelas (--cor, em estilo.css); o que não é daqui, ou o que falta para o inteiro, é cinza.
import { milhar, reais, SETA } from "./telas.js";
import { escapar as x, numeroEFrase, rico, semMarcas } from "./texto.js";

const TAMANHO = (n) => (n.length > 13 ? " p" : n.length > 9 ? " m" : "");
/** O número na frente e a frase ao lado. O leitor de tela lê a frase como ela é (`inteira`). */
export const numeroGrande = (n, frase, inteira = "") => `<p class="grande${semMarcas(frase).length > 64 ? " comprida" : /\u00a0[\d.,]{5,}\u00a0(?:mi|bi)lhões/.test(frase) ? " com-valor" : ""}">${inteira ? `<span class="so-leitor">${inteira}</span>` : ""}<span class="num${TAMANHO(n)}"${inteira ? ' aria-hidden="true"' : ""}>${x(n)}</span><span class="ao-lado"${inteira ? ' aria-hidden="true"' : ""}>${frase}</span></p>`;
/** Uma frase dos dados: com o número grande, quando ela tem um; senão, inteira, em letra de título. */
export function frase(t, tem) {
  const r = numeroEFrase(t), certa = rico(t, tem);
  if (!r) return `<p class="fala${semMarcas(t).length > 90 ? " longa" : ""}">${certa}</p>`;
  // A frase comprida se divide nos dois pontos: a segunda parte vai embaixo, em cinza.
  const m = semMarcas(r[1]).length > 62 && /^(.{8,}?): (.+)$/.exec(r[1]), solta = m && m[1].split("<").length === m[1].split("</").length * 2 - 1;
  if (solta) return `${numeroGrande(r[0], rico(m[1], tem))}<p class="texto">${rico(m[2].replace(/^((?:<b>)?)(\p{Ll})/u, (_, b, l) => b + l.toUpperCase()), tem).replace(/\.((?:<\/b>)?)$/, "$1")}.</p>`;
  // As palavras explicadas e as ligações da frase precisam continuar tocáveis: aí o leitor de tela lê as duas partes.
  return numeroGrande(r[0], rico(r[1], tem), /<[gar] /.test(t) ? "" : x(semMarcas(t)));
}

/** Um pedaço da coluna que vale R$ 100 (ou o total): a tira de cor, o nome e o valor ao lado. `n` é a altura; `dita` é a linha de baixo já pronta, com as ligações dela. */
export const pedaco = ({ n, vale = n, tom = 0, nome, sub = "", dita = x(sub), valor, junto = "", href = "", classe = "", icone = "" }) => {
  const dentro = `<i class="tira tom${Math.min(tom, 4)}"></i><span class="corpo">${icone}<span class="nome">${x(nome)}${dita ? `<small>${dita}</small>` : ""}</span><b>${valor}${junto ? `<small>${x(junto)}</small>` : ""}</b>${href ? SETA : ""}</span>`;
  return href ? `<a class="pedaco ${classe}" style="flex-grow:${n}" data-n="${vale}" href="${href}">${dentro}</a>` : `<li class="pedaco ${classe}" style="flex-grow:${n}" data-n="${vale}">${dentro}</li>`;
};
/** Onde o texto ocupa mais lugar do que o pedaço vale (tela pequena, letra grande), as tiras encolhem todas na mesma medida: a de R$ 5 nunca parece maior que a
 *  de R$ 49. Com lugar de sobra, cada uma ocupa a linha dela inteira. */
export function acertarTiras(tela) {
  tela.querySelectorAll(".coluna").forEach((c) => {
    const tiras = [...c.querySelectorAll(".pedaco")].map((p) => [p, p.querySelector(".tira"), Number(p.dataset.n)]);
    const acertar = () => {
      tiras.forEach(([, t]) => { t.style.height = "0"; });
      const cada = Math.min(...tiras.map(([p, , n]) => (p.offsetHeight - 3) / n));   // quantos pontos da tela vale cada real
      tiras.forEach(([, t, n]) => { t.style.height = `${Math.max(3, cada * n).toFixed(1)}px`; });
    };
    acertar();
    new ResizeObserver(acertar).observe(c);
  });
}
const PORTE = (n) => (n >= 24 ? "g" : n >= 14 ? "m" : "");
/** Uma parte de cada R$ 100, dividida: [{nome, n}]. */
export const coluna = (partes) => `<ul class="coluna">${partes.map((p, i) => pedaco({ n: Math.max(p.n, 1), vale: p.texto ? 0.5 : p.n, tom: i, nome: p.nome, valor: p.texto ? `<span class="menos">menos de</span> ${reais(1)}` : reais(p.n), classe: PORTE(p.n) })).join("")}</ul>`;

/** Quanto vale cada moeda (ou nota) para a pilha maior ter no máximo `ate`. */
export const valorDaPeca = (maior, ate = 24) => [0.05, 0.1, 0.5, 1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000].find((v) => maior / v <= ate) ?? 20000;
/** Duas pilhas lado a lado, na mesma escala. `montes`: [nome, valor, escrito, é daqui?]. */
export function pilhas(montes, peca = "moeda") {
  const maior = Math.max(...montes.map(([, v]) => v)), quantas = (v, vale) => (v > 0 ? Math.max(1, Math.round(v / vale)) : 0), empata = (vale) => montes.length > 1 && montes[0][1] !== montes[1][1] && quantas(montes[0][1], vale) === quantas(montes[1][1], vale);
  let vale = valorDaPeca(maior, peca === "nota" ? 16 : 24);
  if (empata(vale)) { const menor = valorDaPeca(maior, 34); if (!empata(menor)) vale = menor; }   // valores diferentes não podem ter pilhas iguais, quando cabe
  const n = (v) => quantas(v, vale), topo = n(maior);
  return `<div class="montes ${peca}s" style="--alto:${topo * 15}px">${montes.map(([nome, v, escrito, aqui]) => `<div><div class="monte${aqui ? " aqui" : ""}" style="height:${(100 * n(v)) / topo}%;max-height:${n(v) * 16}px">${"<i></i>".repeat(n(v))}</div><p>${x(nome)}<b>${escrito}</b></p></div>`).join("")}</div>
    <p class="vale">Cada ${peca} vale ${vale < 1 ? `${Math.round(100 * vale)} centavos` : reais(vale >= 1000 ? `${milhar(vale / 1000)}\u00a0mil` : milhar(vale))}</p>`;
}

/** Quantas de cem pintar: 99,6 não são todas. */
export const deCadaCem = (v) => (v > 99 && v < 100 ? 99 : Math.round(v));
/** Cem bolinhas, as primeiras pintadas. Com `palpite`, começam vazias, e a pessoa pinta com o dedo (dinheiro.js). */
export const bolinhas = (pintadas, de = 100, nome = "") => `<div class="bolinhas${de < 100 ? " poucas" : ""}" role="img" aria-label="${x(nome || `${pintadas} de ${de}`)}">${Array.from({ length: de }, (_, i) => `<i${i < pintadas ? ' class="sim"' : ""}></i>`).join("")}</div>`;
/** Mil pontos, para o que acontece a poucos em cada mil. */
export function mil(pintadas) {
  const ponto = (i) => `<circle cx="${(i % 40) * 10 + 5}" cy="${Math.floor(i / 40) * 10 + 5}" r="3.7"/>`, de = (a, b) => Array.from({ length: b - a }, (_, k) => ponto(a + k)).join("");
  return `<svg class="mil" viewBox="0 0 400 250" aria-hidden="true"><g class="sim">${de(0, pintadas)}</g><g>${de(pintadas, 1000)}</g></svg>`;
}
/** Uma nota até dez, em dez lápis. */
let quantos = 0;
export function lapis(v, nome = "") {
  const FORMA = "M4 15L13 2l9 13v47a4 4 0 0 1-4 4H8a4 4 0 0 1-4-4z", id = `lapis${++quantos}`;
  return `<svg class="lapis" viewBox="0 0 296 68" role="img" aria-label="${x(nome || `Nota ${milhar(v)} de 10`)}"><defs><clipPath id="${id}"><path d="${FORMA}"/></clipPath></defs>${Array.from({ length: 10 }, (_, k) => { const parte = Math.max(0, Math.min(1, v - k)), y = (66 - 64 * parte).toFixed(1); return `<g transform="translate(${k * 30} 0)"><g clip-path="url(#${id})"><path class="falta" d="M0 0h26v68H0z"/>${parte ? `<path class="sim" d="M0 ${y}h26v68H0z"/>` : ""}<path class="risca" d="M0 15.5h26M0 56h26"/></g></g>`; }).join("")}</svg>`;
}
/** As duas barras grossas, para o que não é uma parte de cem. `linhas`: [nome, tamanho, escrito, é daqui?]. */
export function duasBarras(linhas) {
  const maior = Math.max(...linhas.map(([, v]) => v), 0.0001);
  return `<div class="barras grossas">${linhas.map(([nome, v, escrito, aqui]) => `<div class="barra"><p>${x(nome)}<b>${x(escrito)}</b></p><span class="trilho solta">${v > 0 ? `<i class="${aqui ? "cheia-barra" : ""}" style="width:${Math.max(0.6, (100 * v) / maior)}%"></i>` : ""}</span></div>`).join("")}</div>`;
}
/** Tudo o que entrou é o tanque; o que vai para pessoal o enche até a altura certa. `niveis`: {v: a altura, t: o escrito, nome, classe}. */
export const tanque = (cheio, escrito, niveis) => `<div class="tanque"><span class="caixa"><i style="height:${cheio}%"></i><b>${x(escrito)}<small>aqui</small></b></span>${niveis.map((n) => `<p class="nivel ${n.classe}" style="bottom:${Math.min(100, n.v)}%"><span><b>${x(n.t)}</b> ${x(n.nome)}</span></p>`).join("")}</div>`;
/** O que se pagou de imposto, ao lado do que voltou e da diferença: a altura de cada bloco é o que ele vale. `[pagou, voltou, resto]`: {n, v, s, p}. */
export function blocos([pagou, voltou, resto]) {
  const bloco = (l, classe, alto) => `<li class="${classe}" style="flex-grow:${alto}"><span>${x(l.n)}</span><b>${x(l.v)}</b><small>${l.s}</small></li>`, sobra = voltou.p > pagou.p;
  // Onde voltou mais do que saiu, o que passou fica do lado do que se pagou.
  return `<div class="blocos"><ul>${sobra && resto ? bloco(resto, "vazio", resto.p) : ""}${bloco(pagou, "saiu", pagou.p)}</ul><ul>${!sobra && resto ? bloco(resto, "vazio", resto.p) : ""}${bloco(voltou, "voltou", voltou.p)}</ul></div>`;
}
/** Cem moedas que entraram e, embaixo, a que faltou; quando sobrou, ela está entre as cem, só com o contorno. `legenda` já vem em HTML. */
export const cemMoedas = (quantas, texto, sobrou, legenda) => `<div class="cem-moedas"><div class="bolinhas" role="img" aria-label="${x(texto)}">${Array.from({ length: 100 }, (_, i) => `<i class="${sobrou && i >= 100 - quantas ? "fora" : "sim"}"></i>`).join("")}</div><p class="legenda${quantas > 3 ? " em-cima" : ""}"><span>${`<i class="${sobrou ? "fora" : "falta"}"></i>`.repeat(sobrou ? 1 : quantas)}</span><span>${legenda}</span></p></div>`;
