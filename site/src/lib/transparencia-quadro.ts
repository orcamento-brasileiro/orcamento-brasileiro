/**
 * O quadro de uma cidade no Índice de Transparência Verificada (o "A, lado a lado" do mock de 20/12/2026): a letra,
 * uma frase com o que está errado, e uma tabela com a Prefeitura e a Câmara em colunas e as perguntas em linhas.
 * O mesmo HTML vai para o quadro do mapa (pages/transparencia-verificada.astro, no navegador) e para a aba da cidade
 * (components/gasto/TransparenciaCidade.astro). O estilo está em styles/transparencia-quadro.css.
 */
import { estiloLetra, juntar, letraDe, respostas, ROTULO, type Nivel, type Notas, type Resposta } from "./transparencia-respostas";

/** [uf, municipio, ibge, orgao (p|c nas cidades, g|a nos estados), portal, índice, aviso (b|m|""), texto do aviso,
 * temas, letra, barreiras] */
export type Orgao = [string, string, number | null, "p" | "c" | "g" | "a", string, number | null, "" | "b" | "m", string, (Notas | null)[], string, string];

const esc = (s: string) => s.replace(/[&<>"']/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[ch]!);
const barreiras = (l: Orgao | null) => (l?.[10] ? l[10].split(";") : []);
/** "Pede captcha e Pede login" → "pede captcha e pede login"; qualquer verbo do aviso ("Proíbe a leitura…"), e CPF continua em maiúsculas */
const minuscula = (t: string) => t.replace(/(^| e )(\p{Lu}\p{Ll})/gu, (_m, a: string, b: string) => a + b.toLowerCase());

const NOMES = { p: "Prefeitura", c: "Câmara", g: "Governo", a: "Assembleia" } as const;
/** com o artigo: "a Prefeitura", "o Governo"; e "da Prefeitura", "do Governo" */
const ART = { p: ["a", "da"], c: ["a", "da"], g: ["o", "do"], a: ["a", "da"] } as const;
/** o que medimos em cada um, embaixo do nome na tabela (só nos estados, onde os dois medem coisas diferentes) */
const TEMA = { p: "", c: "", g: "folha dos servidores", a: "verba dos deputados" } as const;
/** no DF a casa dos deputados distritais é a Câmara Legislativa */
const nomeDe = (l: Orgao) => (l[0] === "DF" && l[3] === "a" ? "Câmara Legislativa" : NOMES[l[3]]);
const cap = (s: string) => s[0].toUpperCase() + s.slice(1);

/** A frase de cima: o que cada órgão faz de errado, ou que entrega bem. */
export function resumo(p: Orgao | null, c: Orgao | null): string {
  const bem: Orgao[] = [];
  const frases: string[] = [];
  for (const l of [p, c]) {
    if (!l) continue;
    const [o, de] = ART[l[3]];
    const nome = nomeDe(l);
    const oque = l[3] === "a" ? "a verba" : "a folha";
    const t = l[8][0];
    if (!t) {
      if (l[6] === "b") frases.push(`${cap(o)} ${nome} ${minuscula(l[7])} e ainda não conseguimos ler ${oque}.`);
      else if (l[7].startsWith("Ainda não achamos")) frases.push(`${l[7]} ${de} ${nome}.`);
      else if (l[7] === "Ainda não medimos") frases.push(`Ainda não medimos o portal ${de} ${nome}.`);
      else if (l[7] && l[7] !== "Em conferência") frases.push(`${l[7]} (${nome}).`);
      else frases.push(`Ainda não conseguimos ler ${oque} ${de} ${nome}.`);
      continue;
    }
    const erros = [
      ...(l[6] === "b" ? [minuscula(l[7])] : []),
      ...respostas(t).map((r) => r.resumo).filter((x): x is string => !!x),
    ];
    if (erros.length) frases.push(`${cap(o)} ${nome} ${juntar(erros)}.`);
    else if (l[9].startsWith("A") || l[9].startsWith("B")) bem.push(l);
    else frases.push(`${cap(o)} ${nome} entrega só em parte.`);
  }
  const quem = bem.map((l) => `${ART[l[3]][0]} ${nomeDe(l)}`);
  const inicio = quem.length === 2 ? `${cap(quem[0])} e ${quem[1]} entregam bem.` : quem.length ? `${cap(quem[0])} entrega bem.` : "";
  return [inicio, ...frases].filter(Boolean).join(" ");
}

function selo(letra: string, barreira: boolean, classe = "tq-selo") {
  return `<span class="${classe}${barreira ? " tq-com-barreira" : ""}" style="${estiloLetra(letra)}">${esc(letra || "—")}</span>`;
}

function celula(r: Resposta | undefined) {
  if (!r) return `<td><span class="tq-nada">—</span></td>`;
  if (!r.nivel) return `<td><span class="tq-nada">${r.fato === "não medimos" ? "—" : esc(r.fato)}</span></td>`;
  const fato = r.nivel !== "sim" && r.fato ? `<span class="tq-fato">${esc(r.fato)}</span>` : "";
  return `<td><span class="tq-resp tq-${r.nivel}">${ROTULO[r.nivel]}</span>${fato}</td>`;
}

/**
 * O que mais conferimos num estado, abaixo do quadro: as duas perguntas da antiga página Quem publica (pesquisa à mão de
 * 19 a 21/11/2026, lib/quem-publica.ts). Só entram na letra (`pontos`) onde um robô nosso leu o dado.
 */
export interface Extra {
  pergunta: string;
  /** quem responde: "Governo do estado", "Tribunal de Contas do Estado" */
  quem: string;
  nivel: Nivel;
  fato: string;
  url?: string;
  /** 0 a 100 quando um robô leu o dado; null quando é só a pesquisa à mão */
  pontos: number | null;
  /** código da barreira vista ("captcha", "login", "token"), ou "" */
  barreira: string;
  /** a frase de cima quando a resposta não é Sim */
  resumo?: string;
}

/** A letra do estado: a média dos pontos do Governo, da Assembleia e do que mais um robô leu, com as barreiras de todos. */
export function letraDoEstado(g: Orgao | null, a: Orgao | null, extras: Extra[]): string {
  const ns = [g?.[5], a?.[5], ...extras.map((x) => x.pontos)].filter((x): x is number => typeof x === "number");
  const media = ns.length ? Math.round(ns.reduce((s, x) => s + x, 0) / ns.length) : null;
  return letraDe(media, barreirasDoEstado(g, a, extras));
}
export function barreirasDoEstado(g: Orgao | null, a: Orgao | null, extras: Extra[]): string[] {
  return [...new Set([...(g ? barreiras(g) : []), ...(a ? barreiras(a) : []), ...extras.map((x) => x.barreira).filter(Boolean)])];
}

function listaExtras(extras: Extra[]): string {
  if (!extras.length) return "";
  let h = `<div class="tq-mais"><strong class="tq-mais-titulo">O que mais conferimos</strong>`;
  for (const x of extras) {
    const letra = x.pontos !== null ? selo(letraDe(x.pontos, x.barreira ? [x.barreira] : []), !!x.barreira) : "";
    const link = x.url ? ` <a href="${esc(x.url)}" target="_blank" rel="noopener nofollow">Abrir ↗</a>` : "";
    h += `<div class="tq-item"><div><strong>${esc(x.pergunta)}</strong><span class="tq-quem">${esc(x.quem)}</span></div>`;
    h += `<div class="tq-item-resp">${letra}<span class="tq-resp tq-${x.nivel}">${ROTULO[x.nivel]}</span></div>`;
    h += `<p>${esc(x.fato)}${link}</p></div>`;
  }
  return h + `</div>`;
}

export interface Quadro {
  /** o nome da cidade ao lado da letra; sem ele, só a letra e a frase */
  titulo?: string;
  letra: string;
  p: Orgao | null;
  c: Orgao | null;
  /** só nos estados: o que mais conferimos, abaixo da tabela */
  extras?: Extra[];
}

export function quadroCidade({ titulo, letra, p, c, extras = [] }: Quadro): string {
  const orgaos = [p, c].filter((x): x is Orgao => !!x);
  const algumaBarreira = orgaos.some((l) => barreiras(l).length > 0) || extras.some((x) => x.barreira);
  const cpf = orgaos.some((l) => barreiras(l).includes("cpf"));
  const rs = orgaos.map((l) => (l[8][0] ? respostas(l[8][0]) : null));

  let h = `<div class="tq">`;
  h += `<div class="tq-topo">${selo(letra, algumaBarreira, "tq-selo tq-grande")}<div class="tq-texto">`;
  if (titulo) h += `<strong class="tq-titulo">${esc(titulo)}</strong>`;
  const vazio = orgaos.some((l) => l[3] === "g" || l[3] === "a") ? "este estado" : "esta cidade";
  const frase = [resumo(p, c), ...extras.map((x) => x.resumo ?? "")].filter(Boolean).join(" ");
  h += `<span>${esc(letra ? frase : `${frase} Por isso ${vazio} ainda fica sem letra.`)}</span></div></div>`;

  h += `<table class="tq-tabela"><thead><tr><td></td>`;
  for (const l of orgaos) {
    const pontos = l[5] !== null ? ` title="${l[5]} pontos de 100"` : "";
    const tema = TEMA[l[3]] ? `<span class="tq-tema">${TEMA[l[3]]}</span>` : "";
    h += `<th scope="col"${pontos}><span class="tq-orgao">${nomeDe(l)}</span>${l[9] ? selo(l[9], !!l[10]) : ""}${tema}</th>`;
  }
  h += `</tr></thead><tbody>`;

  if (orgaos.some((l) => l[6])) {
    h += `<tr><th scope="row">Aviso</th>`;
    for (const l of orgaos) {
      if (l[6] === "b") h += `<td><span class="tq-barreira">${esc(l[7])}</span></td>`;
      else if (l[6] === "m") h += `<td><span class="tq-nada">${esc(l[7])}</span></td>`;
      else h += `<td><span class="tq-nada">Nenhum</span></td>`;
    }
    h += `</tr>`;
  }
  ["Publica todo mês?", "Está em dia?", "Dá para baixar?", "Vem completo?"].forEach((q, i) => {
    h += `<tr><th scope="row">${q}</th>${rs.map((r) => celula(r?.[i])).join("")}</tr>`;
  });
  h += `<tr><th scope="row">Portal</th>`;
  for (const l of orgaos) {
    h += l[4]
      ? `<td><a href="${esc(l[4])}" target="_blank" rel="noopener nofollow" aria-label="Abrir o portal ${ART[l[3]][1]} ${nomeDe(l)}">Abrir ↗</a></td>`
      : `<td><span class="tq-nada">—</span></td>`;
  }
  h += `</tr></tbody></table>`;
  h += listaExtras(extras);

  if (algumaBarreira) {
    h += `<p class="tq-nota">O − marca barreira no portal${cpf ? "; pedir o CPF de quem consulta também desce uma letra" : ""}. A lei pede acesso “por sistemas externos” (Lei 12.527/2011, art. 8º, § 3º, III).</p>`;
  }
  return h + `</div>`;
}
