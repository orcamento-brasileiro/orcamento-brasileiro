/**
 * As partes da página principal da cidade que mudam com o ano das contas: quanto a prefeitura recebeu, gastou e
 * sobrou, para onde foi e de onde veio. Como em lib/ficha-html.ts, a mesma função desenha o ano mais recente no build
 * e os outros anos no navegador (lib/troca-de-ano.ts). Os estilos estão em styles/cidade-simples.css.
 */
import { moedaCurta } from "./formato";
import { NOME_AREA, type Contexto } from "./ficha-html";

const nf0 = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 0 });
const reais = (v: number) => `R$ ${nf0.format(Math.round(v))}`;
const ESC: Record<string, string> = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" };
const esc = (t: string) => t.replace(/[&<>"]/g, (c) => ESC[c]);
/** "R$ 25" não se separa no fim da linha. */
const colar = (html: string) => html.replace(/R\$ (?=\d)/g, "R$\u00a0");
/** O que cada parte leva de R$ 100, em reais inteiros que somam 100 (o maior resto ganha o que falta). */
export function cemReais(partes: number[]): number[] {
  const total = partes.reduce((s, x) => s + x, 0) || 1;
  const bruto = partes.map((x) => (x / total) * 100), n = bruto.map(Math.floor);
  const faltam = 100 - n.reduce((s, x) => s + x, 0);
  bruto.map((x, i) => [x - Math.floor(x), i] as const).sort((a, b) => b[0] - a[0]).slice(0, faltam).forEach(([, i]) => n[i]++);
  return n;
}
const emCem = (n: number, v: number) => (n === 0 && v > 0 ? "menos de R$ 1" : `R$ ${n}`);
const barra = (partes: { cor: string; v: number }[]) =>
  `<div class="cs-barra" aria-hidden="true">${partes.map((p) => `<span style="flex-grow:${p.v};background:${p.cor}"></span>`).join("")}</div>`;
const caixa = (rotulo: string, valor: string, sub: string, cor: string, classe = "") =>
  `<div class="cs-caixa${classe}" style="--c:${cor}"><span>${rotulo}</span><strong>${valor}</strong><small>${sub}</small></div>`;

/** Os três números que abrem "A prefeitura". */
export function topoSimplesHtml(ctx: Contexto): string {
  const f = ctx.ficha, k = f.contas, gasto = f.total[0];
  const gastou = caixa(`Gastou${k ? "" : ` em ${ctx.ano}`}`, moedaCurta(gasto), `${reais(gasto / f.pop)} por morador`, "var(--tinta)");
  if (!k) return colar(`<div class="cs-caixas">${gastou}</div>`);
  const sobrou = k.saldo >= 0, parte = Math.round((100 * Math.abs(k.saldo)) / k.receita);
  return colar(`<div class="cs-caixas">
    ${caixa(`Recebeu em ${ctx.ano}`, moedaCurta(k.receita), `${reais(k.receita / f.pop)} por morador`, "var(--areia)")}
    ${gastou}
    ${caixa(sobrou ? "Sobrou" : "Faltou", moedaCurta(Math.abs(k.saldo)), `${parte === 0 ? "menos de R$ 1" : `R$ ${parte}`} de cada R$ 100 que recebeu`, sobrou ? "var(--verde)" : "#b45309", sobrou ? " bom" : "")}
  </div>`);
}

const CORES = ["#0a4a29", "#2b8752", "#61b883", "#ffe14d", "#d9822b", "#b3dfc4"];
const EXPLICA: Record<string, string> = { "10": "hospitais e postos", "12": "creches e escolas", "28": "dívidas antigas e repasses obrigatórios", "02": "ações que a prefeitura perdeu" };

/** "Para onde vai o dinheiro?": as seis maiores áreas de cada R$ 100, e as outras juntas. */
export function areasSimplesHtml(ctx: Contexto): string {
  const f = ctx.ficha, total = f.total[0];
  const mediana = (cod: string) => {
    const m = f.faixa === undefined ? undefined : ctx.pacote.medianas[f.faixa];
    return m && m.n >= 10 ? m[cod] ?? 0 : null;
  };
  const areas = Object.entries(f.f).map(([cod, [v]]) => ({ cod, nome: NOME_AREA[cod] ?? ctx.pacote.funcoes[cod] ?? cod, v, porMorador: v / f.pop, comum: mediana(cod) }))
    .filter((a) => a.v > 0).sort((a, b) => b.v - a.v);
  if (!areas.length) return "";
  // Com sete áreas ou menos, mostrar todas: "outras" com uma só não diz nada.
  const vistas = areas.length <= 7 ? areas : areas.slice(0, 6), outras = areas.slice(vistas.length);
  const somaOutras = outras.reduce((s, a) => s + a.v, 0);
  const cem = cemReais([...vistas.map((a) => a.v), ...(outras.length ? [somaOutras] : [])]);
  const cor = (i: number) => CORES[i] ?? "#c3bba7";
  const se = areas.filter((a) => a.cod === "10" || a.cod === "12").reduce((s, a) => s + a.v, 0);
  const comComum = vistas.filter((a) => a.comum), acima = comComum.filter((a) => a.porMorador > a.comum!).length, n = comComum.length;
  const frente = n < 3 ? "" : acima === n ? ` Gasta mais por morador que as cidades parecidas nas ${n} maiores áreas.`
    : acima === 0 ? ` Gasta menos por morador que as cidades parecidas nas ${n} maiores áreas.`
    : ` Gasta mais por morador que as cidades parecidas em ${acima} das ${n} maiores áreas.`;
  // "Câmara de Vereadores" é nome próprio e fica como está
  const minuscula = (t: string) => (t.startsWith("Câmara") ? t : t.toLowerCase());
  const nomes = outras.map((a) => minuscula(a.nome));
  const listaOutras = nomes.length > 6 ? `${nomes.slice(0, 5).join(", ")} e mais ${nomes.length - 5}` : nomes.length > 1 ? `${nomes.slice(0, -1).join(", ")} e ${nomes.at(-1)}` : nomes[0];
  const linha = (nome: string, sub: string, n100: string, porMorador: number, comum: number | null, c: string) => `<tr role="row">
      <th role="rowheader" scope="row"><div class="cs-area"><i style="background:${c}" aria-hidden="true"></i><span><b>${esc(nome)}</b>${sub ? `<small>${esc(sub)}</small>` : ""}</span></div></th>
      <td role="cell" class="grande">${n100}</td>
      <td role="cell" class="pm">${reais(porMorador)}</td>
      <td role="cell" class="par">${comum ? reais(comum) : ""}</td>
    </tr>`;
  return colar(`<p class="cs-resposta">De cada R$ 100 que gastou em ${ctx.ano}, <strong>R$ ${Math.round((100 * se) / total)} foram para saúde e educação</strong>.${frente}</p>
    ${barra([...vistas.map((a, i) => ({ cor: cor(i), v: a.v })), ...(outras.length ? [{ cor: "#c3bba7", v: somaOutras }] : [])])}
    <table class="cs-tabela cs-areas" role="table"><thead role="rowgroup"><tr role="row"><th role="columnheader" scope="col">Área</th><th role="columnheader" scope="col">De cada R$ 100</th><th role="columnheader" scope="col">Por morador</th><th role="columnheader" scope="col">Cidades parecidas</th></tr></thead>
    <tbody role="rowgroup">${vistas.map((a, i) => linha(a.nome, EXPLICA[a.cod] ?? "", emCem(cem[i], a.v), a.porMorador, a.comum, cor(i))).join("")}
    ${outras.length ? linha(`Outras ${outras.length} áreas`, listaOutras, emCem(cem.at(-1)!, somaOutras), somaOutras / f.pop, null, "#c3bba7") : ""}</tbody></table>`);
}

/** "De onde vem o dinheiro?": o que a prefeitura arrecada e o que vem de fora, de cada R$ 100. */
export function origemSimplesHtml(ctx: Contexto): string {
  const k = ctx.ficha.contas;
  if (!k) return "";
  const partes = [
    { nome: "Impostos e taxas da cidade", sub: "ISS, IPTU, taxas e outras receitas próprias", v: k.propria, cor: "#0e6b3b" },
    { nome: "Governo do estado", sub: "parte do ICMS e do IPVA", v: k.estado, cor: "#61b883" },
    { nome: "Governo federal", sub: "FPM, SUS e outros", v: k.uniao, cor: "#ffe14d" },
    { nome: "Fundeb", sub: "o fundo da educação", v: k.fundeb, cor: "#d9822b" },
    { nome: "Empréstimos", sub: "terão de ser pagos", v: k.credito, cor: "#c3bba7" },
  ].filter((p) => p.v > 0.0005 * k.receita).sort((a, b) => b.v - a.v);
  const cem = cemReais(partes.map((p) => p.v));
  const propria = Math.max(0, cem[partes.findIndex((p) => p.nome.startsWith("Impostos"))] ?? 0);
  return colar(`<p class="cs-resposta">De cada R$ 100 que recebeu em ${ctx.ano}, <strong>${propria === 0 ? "menos de R$ 1" : `R$ ${propria}`} a própria prefeitura arrecadou</strong>. ${propria >= 50 ? "O resto veio de fora." : "A maior parte veio de fora."}</p>
    ${barra(partes)}
    <ul class="cs-lista">${partes.map((p, i) => `<li><i style="background:${p.cor}" aria-hidden="true"></i><span><b>${p.nome}</b><small>${p.sub}</small></span><strong>${emCem(cem[i], p.v)}</strong></li>`).join("")}</ul>`);
}
