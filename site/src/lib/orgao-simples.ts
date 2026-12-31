/**
 * A página de um ministério ou órgão federal (`/orgaos/26000`), para qualquer pessoa entender: uma pergunta por
 * quadro, uma frase que responde e poucos números. A mesma função desenha o ano mais recente no build e os outros anos
 * no navegador, com o arquivo do ano (public/data/explorer/{ano}.json). Os textos escritos à mão estão em
 * lib/orgao-grupos.ts; os estilos, em styles/cidade-simples.css (prefixo cs-) e styles/orgao-simples.css (os-).
 */
import type { DocAno } from "./dados";
import { cemReais } from "./ficha-simples";
import { moedaCurta, moedaExtenso } from "./formato";
import { NOME_UNIDADE, PERFIL_VAZIO, PERFIS, SIGLA_ENSINO, type Cond, type Grupo, type Perfil } from "./orgao-grupos";

export interface PontoAno { ano: number; real: number }
export interface Contexto {
  cod: string;
  /** O nome oficial no orçamento. */
  nome: string;
  doc: DocAno;
  /** Valor pago em cada ano, já descontada a inflação. */
  serie: PontoAno[];
  /** Os valores da série estão em reais deste ano. */
  baseIpca: number | null;
  /** O ano que ainda não acabou. */
  anoCorrente: number;
}

const nf0 = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 0 });
const nf1 = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 1 });
const nf2 = new Intl.NumberFormat("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const ESC: Record<string, string> = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" };
const esc = (t: string) => t.replace(/[&<>"]/g, (c) => ESC[c]);
/** "R$ 25" e "R$ 25 bi" não se separam no fim da linha. */
export const colar = (html: string) => html.replace(/R\$ (?=\d)/g, "R$\u00a0").replace(/(R\$\u00a0[\d.,]+) (?=(?:mil|mi|bi|tri|milh|bilh|trilh))/g, "$1\u00a0");
const emCem = (n: number, v: number) => (n === 0 && v > 0 ? "menos de R$ 1" : `R$ ${n}`);
const juntar = (xs: string[]) => (xs.length < 2 ? xs.join("") : `${xs.slice(0, -1).join(", ")} e ${xs.at(-1)}`);

const VERDE = ["#0a4a29", "#2b8752", "#61b883", "#ffe14d", "#d9822b", "#b3dfc4", "#7fa38c"];
const RESTO = "#c3bba7";

export const perfilDe = (cod: string): Perfil => PERFIS[cod] ?? PERFIL_VAZIO;
export const nomeDe = (cod: string, nome: string) => perfilDe(cod).nome ?? nome;
/** "Ministério da Educação" → "Educação". */
export const nomeCurto = (cod: string, nome: string) => nomeDe(cod, nome).replace(/^Ministério d[aeo]s? /, "");
const eMinisterio = (nome: string) => nome.startsWith("Ministério");
const este = (nome: string) => (eMinisterio(nome) ? "ministério" : "órgão");

// ---------------------------------------------------------------- contas

interface Linha { uo: string; acao: string; gnd: string; tipo: string; atualizado: number; empenhado: number; pago: number }
export interface Contas {
  atualizado: number; empenhado: number; pago: number;
  /** De tudo o que o governo federal pagou no ano. */
  federal: number;
  linhas: Linha[];
}

export function contasDe(doc: DocAno, cod: string): Contas {
  const i = (c: string) => doc.colunas.indexOf(c);
  const [io, iu, ia, ig, it, iat, ie, ir] = ["orgao", "uo", "acao", "gnd", "tipo", "atualizado", "empenhado", "realizado"].map(i);
  const c: Contas = { atualizado: 0, empenhado: 0, pago: 0, federal: 0, linhas: [] };
  for (const l of doc.linhas) {
    const pago = l[ir] as number;
    c.federal += pago;
    if (l[io] !== cod) continue;
    const linha: Linha = {
      uo: String(l[iu]), acao: String(l[ia]), gnd: String(l[ig]), tipo: it < 0 ? "sem" : String(l[it]),
      atualizado: l[iat] as number, empenhado: l[ie] as number, pago,
    };
    c.linhas.push(linha);
    c.atualizado += linha.atualizado; c.empenhado += linha.empenhado; c.pago += pago;
  }
  return c;
}

/** Tribunais só aparecem com dinheiro que outro órgão repassou, sem limite aprovado: não têm o que explicar. */
export const temOrcamento = (c: Contas) => c.pago >= 1e6 && c.atualizado > 0;

const soma = (ls: Linha[], cabe: (l: Linha) => boolean = () => true) => ls.reduce((s, l) => (cabe(l) ? s + l.pago : s), 0);

export interface Fatia { nome: string; sub: string; para: string; v: number; cor: string; resto?: boolean }

/** Para onde foi o dinheiro: os grupos do ministério, do maior para o menor, e "Administração e outros" no fim. */
export function gruposDe(c: Contas, doc: DocAno, perfil: Perfil): Fatia[] {
  const cabe = (l: Linha, q: Cond) =>
    (!q.uo || (Array.isArray(q.uo) ? q.uo.includes(l.uo) : q.uo.test(doc.dims.uo[l.uo] ?? "")))
    && (!q.acao || (Array.isArray(q.acao) ? q.acao.includes(l.acao) : q.acao.test(doc.dims.acao[l.acao] ?? "")))
    && (!q.gnd || q.gnd.includes(l.gnd));
  const valor = new Map<Grupo, number>();
  let resto = 0;
  for (const l of c.linhas) {
    const grupo = perfil.grupos.find((g) => (Array.isArray(g.quando) ? g.quando : [g.quando]).some((q) => cabe(l, q)));
    if (grupo) valor.set(grupo, (valor.get(grupo) ?? 0) + l.pago);
    else resto += l.pago;
  }
  const ordem = [...valor].sort((a, b) => b[1] - a[1]);
  // Grupo com menos de R$ 0,50 de cada R$ 100 vai para o resto, e a lista para em sete.
  const vistos = ordem.filter(([, v]) => v >= 0.005 * c.pago).slice(0, 7);
  resto += ordem.slice(vistos.length).reduce((s, [, v]) => s + v, 0);
  const fatias: Fatia[] = vistos.map(([g, v], i) => ({ nome: g.nome, sub: g.sub, para: g.para, v, cor: VERDE[i] }));
  if (resto > 0.0005 * c.pago || !fatias.length) {
    fatias.push({ nome: "Administração e outros", sub: perfil.outros ?? "Aluguel, luz, sistemas, viagens e gastos menores.", para: "administração e outros gastos", v: resto, cor: RESTO, resto: true });
  }
  return fatias;
}

const APOSENTADOS = new Set(["0181", "214H", "0179", "21BW", "00NS", "00QN", "00Q2", "00UX", "0536", "00S6", "0739", "00QG"]);
const pessoalDe = (c: Contas) => {
  const p = c.linhas.filter((l) => l.gnd === "1");
  const total = soma(p), apos = soma(p, (l) => APOSENTADOS.has(l.acao)), previdencia = soma(p, (l) => l.acao === "09HB");
  return { total, apos, previdencia, ativa: total - apos - previdencia };
};

/** Quem gasta dentro do ministério. Nas universidades, institutos e hospitais, com a sigla e o tipo, para a busca. */
export interface Unidade { titulo: string; sub: string; tipo: "univ" | "inst" | "hosp" | ""; v: number }
export function unidadesDe(c: Contas, doc: DocAno, cod: string): Unidade[] {
  const mapa = new Map<string, Unidade>();
  for (const l of c.linhas) {
    const oficial = (doc.dims.uo[l.uo] ?? l.uo).replace(/\u200b/g, "").trim();
    const u = cod === "26000" ? daEducacao(l.uo, oficial) : unidade(l.uo, oficial);
    if (!u) continue;
    const ja = mapa.get(u.titulo);
    if (ja) ja.v += l.pago; else mapa.set(u.titulo, { ...u, v: l.pago });
  }
  return [...mapa.values()].filter((u) => u.v >= 50_000).sort((a, b) => b.v - a.v);
}
function daEducacao(cod: string, oficial: string): Omit<Unidade, "v"> | null {
  const tipo = /ospital|Maternidade/.test(oficial) ? "hosp" : /niversidade/.test(oficial) ? "univ"
    : /nstituto Federal|Centro Federal|Pedro II/.test(oficial) ? "inst" : null;
  if (!tipo) return null;
  const nome = cod === "26443" ? "Empresa Brasileira de Serviços Hospitalares, que administra hospitais universitários"
    : oficial.replace("Fundação Universidade", "Universidade");
  const sigla = SIGLA_ENSINO[cod];
  return { titulo: sigla ?? nome, sub: sigla && sigla !== nome ? nome : "", tipo };
}
/** A sede: além da administração, paga programas inteiros, como o Bolsa Família. */
const DIRETO = "Pago direto pelo ministério";
function unidade(cod: string, oficial: string): Omit<Unidade, "v"> {
  if (NOME_UNIDADE[cod]) return { titulo: NOME_UNIDADE[cod], sub: "", tipo: "" };
  if (/Adm(inistração|\.) Direta/i.test(oficial)) return { titulo: DIRETO, sub: "", tipo: "" };
  if (/^Recursos sob Sup/i.test(oficial)) return { titulo: DIRETO, sub: "", tipo: "" };
  const [, nome, sigla] = oficial.match(/^(.*?)\s+-\s+([\wÀ-ú/]{2,12})$/) ?? [];
  return sigla ? { titulo: nome, sub: sigla, tipo: "" } : { titulo: oficial, sub: "", tipo: "" };
}

// ---------------------------------------------------------------- pedaços de HTML

const barra = (partes: { cor: string; v: number }[], fina = false) =>
  `<div class="cs-barra${fina ? " os-fina" : ""}" aria-hidden="true">${partes.filter((p) => p.v > 0).map((p) => `<span style="flex-grow:${p.v};background:${p.cor}"></span>`).join("")}</div>`;
const caixa = (rotulo: string, valor: string, sub: string, oficial: string, cor: string, classe = "") =>
  `<div class="cs-caixa os-caixa${classe}" style="--c:${cor}"><span>${rotulo}</span><strong>${valor}</strong><small>${sub}</small><small class="of">Nome oficial: ${oficial}</small></div>`;
const legenda = (itens: { cor: string; valor: string; texto: string }[]) =>
  `<ul class="cs-lista os-legenda">${itens.map((i) => `<li><i style="background:${i.cor}" aria-hidden="true"></i><span><b>${i.valor}</b> ${i.texto}</span></li>`).join("")}</ul>`;
const cartao = (id: string, pergunta: string, corpo: string) => `<section class="cs-cartao" id="${id}"><h2>${pergunta}</h2>${corpo}</section>`;
const resposta = (html: string) => `<p class="cs-resposta">${html}</p>`;
const nota = (html: string) => `<p class="cs-nota">${html}</p>`;

/** Quanto uma parte pequena pesa: "R$ 4 de cada R$ 100", "R$ 9 de cada R$ 10 mil". */
export function deCada(parte: number): string {
  const escalas: [number, string][] = [[100, "R$ 100"], [1e3, "R$ 1 mil"], [1e4, "R$ 10 mil"], [1e5, "R$ 100 mil"], [1e6, "R$ 1 milhão"]];
  const [e, nome] = escalas.find(([x]) => parte * x >= 0.95) ?? escalas.at(-1)!;
  return parte * e < 0.5 ? `menos de R$ 1 de cada ${nome}` : `R$ ${nf0.format(Math.round(parte * e))} de cada ${nome}`;
}

/** A frase de abertura: o que faz, quanto pagou e quanto isso pesa no governo inteiro. */
export function aberturaHtml(ctx: Contexto): string {
  const c = contasDe(ctx.doc, ctx.cod), p = perfilDe(ctx.cod);
  const pagou = `<strong class="marca">pagou ${moedaExtenso(c.pago)}</strong>`;
  return colar(`${p.faz ? `Pela lei, ${p.faz}. ` : ""}Em ${ctx.doc.ano}, ${pagou}: ${deCada(c.pago / c.federal)} que o governo federal pagou.`);
}

/** Tudo o que muda com o ano. */
export function corpoHtml(ctx: Contexto): string {
  const c = contasDe(ctx.doc, ctx.cod), p = perfilDe(ctx.cod);
  return colar([
    podiaHtml(ctx, c),
    destinoHtml(ctx, c, p),
    `<div class="cs-dois">${pessoalHtml(ctx, c)}${escolheHtml(ctx, c, p)}</div>`,
    historiaHtml(ctx, c, p),
    unidadesHtml(ctx, c),
  ].join(""));
}

function podiaHtml(ctx: Contexto, c: Contas): string {
  const pendente = Math.max(0, c.empenhado - c.pago), sobra = Math.max(0, c.atualizado - c.empenhado);
  const [pg, pe, so] = cemReais([c.pago, pendente, sobra]);
  const resto = [
    pe > 0 ? `${pg + pe === 100 ? "Os outros" : "Outros"} R$ ${pe} já ${pe === 1 ? "tinha destino, mas ficou" : "tinham destino, mas ficaram"} para pagar depois.` : "",
    so > 0 ? `${pe > 0 ? "E" : "Os outros"} R$ ${so} não ${so === 1 ? "foi reservado" : "foram reservados"} para nada.` : "",
  ].filter(Boolean).join(" ");
  return cartao("podia-gastar", "Quanto podia gastar e quanto pagou?", `
    ${resposta(`De cada R$ 100 que podia gastar, pagou <strong>R$ ${pg}</strong> até o fim de ${ctx.doc.ano}. ${resto}`)}
    ${barra([{ cor: "var(--verde)", v: c.pago }, { cor: "#a9cdb4", v: pendente }, { cor: "#ddd5c3", v: sobra }], true)}
    <div class="cs-caixas">
      ${caixa("Podia gastar", moedaCurta(c.atualizado), `o limite aprovado para ${ctx.doc.ano}`, "dotação atualizada", "var(--tinta)")}
      ${caixa("Pagou", moedaCurta(c.pago), `saiu do caixa em ${ctx.doc.ano}`, "pago", "var(--verde)", " bom")}
      ${caixa("Ficou para pagar depois", moedaCurta(pendente), "reservado para uma despesa, mas não pago no ano", "empenhado e não pago", "#a9cdb4")}
    </div>
    ${sobra > 0 && so === 0 && sobra >= 1e5 ? nota(`Além disso, ${moedaExtenso(sobra)} não ${/lhão$/.test(moedaExtenso(sobra)) ? "foi reservado" : "foram reservados"} para nada.`) : ""}`);
}

function destinoHtml(ctx: Contexto, c: Contas, p: Perfil): string {
  const fatias = gruposDe(c, ctx.doc, p), cem = cemReais(fatias.map((f) => f.v));
  const frase = fatias.map((f, i) => ({ ...f, n: cem[i] })).filter((f) => !f.resto && f.n > 0);
  const primeiro = frase[0], segundo = frase[1];
  const texto = !primeiro ? "Quase tudo foi para administração e outros gastos."
    : `De cada R$ 100 pagos, <strong>R$ ${primeiro.n} foram para ${primeiro.para}</strong>${segundo && segundo.n >= 5 ? ` e <strong>R$ ${segundo.n} para ${segundo.para}</strong>` : ""}.`;
  return cartao("para-onde", "Para onde foi o dinheiro?", `
    ${resposta(texto)}
    ${barra(fatias)}
    <table class="cs-tabela os-destino" role="table">
      <thead role="rowgroup"><tr role="row"><th role="columnheader" scope="col">Para onde foi</th><th role="columnheader" scope="col">De cada R$ 100</th><th role="columnheader" scope="col">No ano todo</th></tr></thead>
      <tbody role="rowgroup">${fatias.map((f, i) => `<tr role="row">
        <th role="rowheader" scope="row"><div class="cs-area"><i style="background:${f.cor}" aria-hidden="true"></i><span><b>${esc(f.nome)}</b>${f.sub ? `<small>${esc(f.sub)}</small>` : ""}</span></div></th>
        <td role="cell" class="${cem[i] ? "grande" : "grande menor"}">${emCem(cem[i], f.v)}</td>
        <td role="cell" class="ano">${moedaCurta(f.v)}</td>
      </tr>`).join("")}</tbody>
    </table>`);
}

function pessoalHtml(ctx: Contexto, c: Contas): string {
  const p = pessoalDe(c), total = Math.max(c.pago, 1), parte = p.total / total;
  const partes = [
    { cor: "#0a4a29", v: Math.max(0, p.ativa), texto: "para quem está trabalhando" },
    { cor: "#61b883", v: Math.max(0, p.apos), texto: "para aposentados e pensionistas" },
    { cor: "#b3dfc4", v: Math.max(0, p.previdencia), texto: "para a parte do governo na previdência dos servidores" },
    { cor: "#e9e4d8", v: Math.max(0, c.pago - p.total), texto: "para todo o resto" },
  ].filter((x) => x.v > 0.0005 * total);
  const cem = cemReais(partes.map((x) => x.v));
  const n = 100 - (partes.at(-1)?.texto === "para todo o resto" ? cem.at(-1)! : 0);
  if (partes.length < 2) return cartao("pessoal", "Quanto é para pagar pessoal?", resposta(`<strong>Quase nada:</strong> ${moedaExtenso(p.total)} no ano.`));
  const abre = parte < 0.0005 ? "<strong>Quase nada.</strong>" : n === 0 ? "<strong>Menos de R$ 1 de cada R$ 100.</strong>" : `<strong>R$ ${n} de cada R$ 100.</strong>`;
  // Desde 2025, os aposentados destes ministérios são pagos por uma conta única, que aparece na Gestão.
  const contaUnica = ctx.doc.ano >= 2025 && ["25000", "39000", "40000"].includes(ctx.cod);
  return cartao("pessoal", "Quanto é para pagar pessoal?", `
    ${resposta(`${abre}${n >= 50 ? " É a maior parte do gasto." : ""}`)}
    ${barra(partes, true)}
    ${legenda(partes.map((x, i) => ({ cor: x.cor, valor: emCem(cem[i], x.v), texto: x.texto })))}
    ${contaUnica ? nota(`Desde 2025, a maior parte dos aposentados daqui é paga pelo <a href="/orgaos/46000">Ministério da Gestão</a>.`) : ""}`);
}

function escolheHtml(ctx: Contexto, c: Contas, p: Perfil): string {
  const v = (t: string) => Math.max(0, soma(c.linhas, (l) => l.tipo === t));
  const fin = c.linhas.filter((l) => l.tipo === "fin"), somaFin = Math.max(1, soma(fin));
  const doQue = [
    { nome: "dinheiro emprestado ou investido", v: soma(fin, (l) => l.gnd === "5") },
    { nome: ctx.cod === "25000" ? "dívida pública" : "pagamento de dívidas", v: soma(fin, (l) => l.gnd === "2" || l.gnd === "6") },
    { nome: "a parte do governo na previdência dos servidores", v: soma(fin, (l) => l.gnd === "1") },
  ].filter((x) => x.v >= 0.15 * somaFin).map((x) => x.nome);
  const eme = v("eme"), emeEmCem = (100 * eme) / Math.max(c.pago, 1);
  const partes = [
    { cor: "#217a48", v: v("obr"), texto: `a lei manda pagar${p.lei ? `, como ${p.lei}` : ""}` },
    { cor: "#ffe14d", v: v("esc"), texto: `o governo escolhe${p.escolhe ? `, como ${p.escolhe}` : ""}` },
    { cor: "#d9822b", v: emeEmCem >= 0.5 ? eme : 0, texto: "# de emendas, escolhidas por deputados e senadores" },
    { cor: "#c3bba7", v: v("fin"), texto: `# ${doQue.length ? juntar(doQue) : "outros gastos financeiros"}` },
    { cor: "#e9e4d8", v: v("sem") >= 0.005 * c.pago ? v("sem") : 0, texto: "sem essa informação" },
  ].filter((x) => x.v > 0.0005 * c.pago);
  if (!partes.length) return "";
  const cem = cemReais(partes.map((x) => x.v)), de = (cor: string) => cem[partes.findIndex((x) => x.cor === cor)] ?? 0;
  const escolhe = de("#ffe14d"), lei = de("#217a48"), financeiro = de("#c3bba7");
  const abre = escolhe === 0 ? "Quase nada" : escolhe < 25 ? "Pouco" : escolhe <= 50 ? "Uma parte" : "Sim, a maior parte";
  const porque = lei > 50 ? " A maior parte já vem decidida pela lei ou pela Constituição."
    : financeiro > 50 ? (doQue.includes("dívida pública") ? " A maior parte é da dívida pública." : " A maior parte é dinheiro emprestado ou investido, que deve voltar.") : "";
  return cartao("escolhe", "O governo escolhe onde gastar?", `
    ${resposta(`<strong>${abre}: ${escolhe === 0 ? "menos de R$ 1" : `R$ ${escolhe}`} de cada R$ 100.</strong>${porque}`)}
    ${barra(partes, true)}
    ${legenda(partes.map((x, i) => ({ cor: x.cor, valor: emCem(cem[i], x.v), texto: x.texto.replace("#", cem[i] > 1 ? "são" : "é") })))}
    ${eme > 0 && emeEmCem < 0.5 ? nota(emeEmCem >= 0.01 ? `As emendas de deputados e senadores somam R$ ${nf2.format(emeEmCem)} de cada R$ 100.` : "As emendas de deputados e senadores somam menos de um centavo de cada R$ 100.") : ""}`);
}

function historiaHtml(ctx: Contexto, c: Contas, p: Perfil): string {
  // Ano com menos de 2% do maior é de quando o órgão ainda não existia com este nome.
  const tudo = ctx.serie, maior = Math.max(...tudo.map((x) => x.real), 1);
  const anos = tudo.filter((x) => x.ano <= ctx.anoCorrente), fechados = anos.filter((x) => x.ano < ctx.anoCorrente && x.real >= 0.02 * maior);
  const este = fechados.find((x) => x.ano === ctx.doc.ano), primeiro = fechados[0];
  if (!este || fechados.length < 2 || c.pago <= 0) return "";
  const conta = (v: number) => moedaExtenso(v);
  const menor = fechados.reduce((a, b) => (b.real < a.real ? b : a)), pico = fechados.reduce((a, b) => (b.real > a.real ? b : a));
  const muda = este.real / primeiro.real - 1;
  const frase = p.mudou || este === primeiro ? "" : Math.abs(muda) < 0.03 ? "<strong>Quase o mesmo.</strong> " : muda > 0 ? "<strong>Mais.</strong> " : "<strong>Menos.</strong> ";
  // O valor de cima é o do próprio ano: quando a inflação está em reais de outro, a frase diz de qual.
  const semInflacao = ctx.baseIpca && ctx.baseIpca !== este.ano ? `Em reais de ${ctx.baseIpca}, já descontada a inflação` : "Já descontada a inflação";
  const base = `${frase}${semInflacao}, pagou ${conta(este.real)} em ${este.ano}${este === primeiro ? "" : `, contra ${conta(primeiro.real)} em ${primeiro.ano}`}.`;
  // Dos dois extremos, o que mais se afasta dos anos que a frase já diz.
  const longe = (x: PontoAno) => Math.min(...[este, primeiro].map((y) => Math.abs(Math.log(x.real / y.real))));
  const extremo = longe(menor) > longe(pico) ? menor : pico, diz = longe(extremo) >= 0.08;
  const quando = diz ? ` O ${extremo === menor ? "menor" : "maior"} valor foi o de ${extremo.ano}: ${conta(extremo.real)}.` : "";
  const [un, div] = maior >= 1e12 ? ["trilhões", 1e12] : maior >= 1e9 ? ["bilhões", 1e9] : ["milhões", 1e6];
  const numero = (v: number) => (v < 0.0005 * maior ? "–" : (maior / div < 20 ? nf1 : nf0).format(v / div));
  const forte = new Set([primeiro.ano, este.ano, diz ? extremo.ano : 0]);
  // No celular, dois números de três algarismos em anos seguidos encostam: fica o do ano escolhido (a frase diz o outro).
  const rotulo = new Map(anos.map((x) => [x.ano, numero(x.real)])), perto = new Set<number>();
  for (const a of forte) if (forte.has(a + 1) && rotulo.get(a)!.length + rotulo.get(a + 1)!.length > 5) perto.add(a + 1 === este.ano ? a : a + 1);
  const corrente = anos.find((x) => x.ano === ctx.anoCorrente && x.real > 0);
  return cartao("historia", "Gasta mais ou menos que antes?", `
    ${resposta(base + quando)}
    <div class="os-anos" role="img" aria-label="Valor pago por ano, em ${un} de reais${ctx.baseIpca ? ` de ${ctx.baseIpca}` : ""}: ${anos.map((x) => `${x.ano}, ${numero(x.real)}`).join("; ")}">
      ${anos.map((x) => `<div class="${[forte.has(x.ano) ? "forte" : "", perto.has(x.ano) ? "perto" : "", x.ano === este.ano ? "este" : "", x.ano === ctx.anoCorrente ? "corrente" : ""].filter(Boolean).join(" ")}"><b>${numero(x.real)}</b><i style="--h:${Math.max(0, x.real / maior).toFixed(3)}"></i><span><em>20</em>${String(x.ano).slice(2)}</span></div>`).join("")}
    </div>
    ${nota(`Em ${un} de reais${ctx.baseIpca ? ` de ${ctx.baseIpca}` : ""}.${corrente ? ` A barra listrada é ${ctx.anoCorrente} até agora: ${conta(corrente.real)}, com o ano ainda aberto.` : ""}${p.mudou || p.explica ? ` ${esc((p.mudou ?? p.explica)!)}` : ""}`)}`);
}

const LIMITE = 10;
function unidadesHtml(ctx: Contexto, c: Contas): string {
  const us = unidadesDe(c, ctx.doc, ctx.cod), ensino = ctx.cod === "26000";
  // Com menos de três órgãos ou fundos que pesem, a lista não acrescenta nada aos grupos de gasto.
  if (us.filter((u) => u.titulo !== DIRETO && u.v >= 0.005 * c.pago).length < (ensino ? 1 : 3)) return "";
  const lista = `<ul class="os-unidades" data-unidades>${us.map((u, i) => `<li data-tipo="${u.tipo}" data-busca="${esc(semAcento(`${u.titulo} ${u.sub}`))}"${i >= LIMITE ? " hidden" : ""}><span><b>${esc(u.titulo)}</b>${u.sub ? `<small>${esc(u.sub)}</small>` : ""}</span><strong>${moedaCurta(u.v)}</strong></li>`).join("")}</ul>
    <p class="os-vazio" data-vazio hidden>Nada com esse nome neste ministério. Tente a sigla ou o estado.</p>
    ${us.length > LIMITE ? `<button type="button" class="cs-botao os-mais" data-mais>Ver os ${us.length}</button>` : ""}`;
  if (ensino) {
    return cartao("unidades", "Quanto foi para a universidade, o instituto ou o hospital que você conhece?", `
      <label class="os-busca">Procure pelo nome ou pela sigla<input type="search" data-busca-unidade placeholder="Ex.: UFRJ, Ceará, hospital" autocomplete="off"></label>
      <div class="os-tipos" role="group" aria-label="Tipo">${[["", "Todos"], ["univ", "Universidades"], ["inst", "Institutos"], ["hosp", "Hospitais"]].map(([k, n]) => `<button type="button" class="cs-botao" data-tipo-unidade="${k}" aria-pressed="${k === ""}">${n}</button>`).join("")}</div>
      ${lista}
      ${nota(`Valor pago em ${ctx.doc.ano}. O hospital de uma universidade pode aparecer separado dela, porque tem orçamento próprio.`)}`);
  }
  const topo = us.find((u) => u.titulo !== DIRETO)!, parte = (100 * topo.v) / c.pago;
  return cartao("unidades", `Quanto foi para cada parte do ${este(ctx.nome)}?`, `
    ${resposta(`${topo === us[0] ? "Em primeiro lugar" : "Fora o que o ministério paga direto, em primeiro lugar"}, <strong>${esc(topo.titulo)}</strong>: ${parte < 0.5 ? "menos de R$ 1" : `R$ ${Math.round(parte)}`} de cada R$ 100 pagos.`)}
    ${lista}
    ${nota(`Valor pago em ${ctx.doc.ano}. São as divisões do orçamento oficial: órgãos, empresas públicas e fundos ligados ao ${este(ctx.nome)}.`)}`);
}
export const semAcento = (s: string) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

/** Dois ministérios lado a lado, em cinco números. */
export function comparacaoHtml(doc: DocAno, a: { cod: string; nome: string }, b: { cod: string; nome: string }): string {
  const lados = [a, b].map((o) => {
    const c = contasDe(doc, o.cod), pes = pessoalDe(c), n = (v: number, de: number) => (de > 0 ? emCem(Math.round((100 * v) / de), v) : "–");
    return { nome: esc(nomeCurto(o.cod, o.nome)), cod: o.cod, vs: [
      moedaCurta(c.pago), deCada(c.pago / c.federal), n(c.pago, c.atualizado), n(pes.total, c.pago), n(soma(c.linhas, (l) => l.tipo === "esc"), c.pago),
    ] };
  });
  const linhas = [`Quanto pagou em ${doc.ano}`, "De tudo o que o governo federal pagou", "De cada R$ 100 que podia gastar, pagou", "De cada R$ 100 pagos, foi para pessoal", "De cada R$ 100 pagos, o governo escolheu"];
  return colar(`<table class="os-lado" role="table"><thead role="rowgroup"><tr role="row"><td role="cell"></td>${lados.map((l, i) => `<th role="columnheader" scope="col">${i ? `<a href="/orgaos/${l.cod}">${l.nome}</a>` : l.nome}</th>`).join("")}</tr></thead>
    <tbody role="rowgroup">${linhas.map((t, i) => `<tr role="row"><th role="rowheader" scope="row">${t}</th>${lados.map((l) => `<td role="cell"${l.vs[i].length > 14 ? ' class="longo"' : ""}>${l.vs[i]}</td>`).join("")}</tr>`).join("")}</tbody></table>`);
}
