/**
 * As partes da página de cidade e de estado que mudam com o ano, montadas como HTML.
 * As mesmas funções desenham o ano mais recente no build (set:html) e os outros anos no
 * navegador (lib/troca-de-ano.ts), para as duas versões serem sempre iguais. Os estilos
 * ficam em styles/ficha.css, sob a classe .ficha.
 */
import { moedaCompleta, moedaCurta, moedaExtenso, pct } from "./formato";
import { contaErrada, longe, muitoPouco } from "./conta-errada";
import { corDaRampa } from "./cores";
import { avisoFundoHtml, metodoFundo } from "./fundo-df";
import { saudeEstimada } from "./emendas-destino";
import { termoHtml } from "./glossario";
import { recolherMetodo } from "./metodo";
import { separouOrigem } from "./origem-receita";
import type { Ficha, Pacote } from "./ficha";

export interface Contexto {
  ano: number;
  esfera: "mun" | "uf";
  ibge: number;
  nome: string;
  uf: string;
  /** "a prefeitura de Fortaleza", "o governo do Ceará" */
  quem: string;
  /** "em Fortaleza", "no estado" */
  onde: string;
  destaques: { cod: string; titulo: string }[];
  /** Só nas cidades: as emendas pagas em cada ano, [à prefeitura, a entidades e empresas da cidade]. */
  emendas?: Record<string, [number, number]>;
  ficha: Ficha;
  pacote: Pacote;
}

const nf0 = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 0 });
const porPessoa = (v: number) => `R$ ${nf0.format(Math.round(v))}`;
const ESC: Record<string, string> = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" };
const esc = (t: string) => t.replace(/[&<>"]/g, (c) => ESC[c]);
const lista = new Intl.ListFormat("pt-BR", { style: "long", type: "conjunction" });
/** "a, b e c", também quando a última parte já tem vírgulas e "e" ("serviços, materiais e contas do dia a dia"). */
const juntar = (xs: string[]) => (xs.length < 2 ? xs.join("") : `${xs.slice(0, -1).join(", ")} e ${xs.at(-1)}`);
/** A resposta curta de um assunto (components/Resposta.astro): Bloco.astro e lib/troca-de-ano.ts a levam para a linha fechada. */
const respostaHtml = (html: string) => `<template data-resposta>${html}</template>`;

/** No lugar de "de cada R$ 100, R$ 30 ela mesma arrecadou", quando só o total foi declarado ou as partes não fecham (lib/origem-receita.ts). */
const semOrigemHtml = (municipal: boolean, propria: number) => propria < 0
  ? `Não dá para dizer de onde veio esse dinheiro: nas contas que ${municipal ? "a prefeitura" : "o governo"} enviou ao Tesouro, o que veio de fora soma mais do que tudo o que entrou.`
  : `${municipal ? "A prefeitura" : "O governo"} não separou de onde veio esse dinheiro: nas contas que
    ${municipal ? "ela" : "ele"} enviou ao Tesouro não aparece nenhum repasse do governo federal, do estado ou do Fundeb.`;

/** "Em 2025, 26 de cada 100 prefeituras também gastaram mais do que receberam (1.410 de 5.505)." */
function vermelhoHtml(ctx: Contexto, municipal: boolean, sobrou: boolean): string {
  const v = ctx.pacote.vermelho;
  // O DF aparece entre as cidades, mas a contagem da página é a das prefeituras: não se compara.
  if (!v || v.ano !== ctx.ano || v.total < 10 || ctx.ibge === 53) return "";
  const quem = municipal ? "prefeituras" : "governos estaduais";
  const conta = municipal
    ? `${Math.round((v.vermelho / v.total) * 100)} de cada 100 ${quem}${sobrou ? "" : " também"} gastaram mais do que receberam (${nf0.format(v.vermelho)} de ${nf0.format(v.total)})`
    : `${v.vermelho} dos ${v.total} ${quem}${sobrou ? "" : " também"} gastaram mais do que receberam`;
  return `<p class="menor" data-dado>Em ${v.ano}, ${conta}. <a href="/contas#estados-e-cidades">As contas no país →</a></p>`;
}

/** Nos estados que declaram como gasto a parte das prefeituras no ICMS e no IPVA: quanto ficou de fora, e por quê. */
function repasseHtml(ctx: Contexto): string {
  const r = ctx.ficha.repasse;
  return r ? `<p class="cc-mi">Ficaram de fora <strong>${moedaExtenso(r[0])}</strong> de ICMS e IPVA que o governo só repassou às prefeituras. Por lei, essa parte
    dos impostos é delas, e são elas que decidem como gastar.</p>` : "";
}

/** No Distrito Federal: a saúde e a educação que a União paga direto, fora destas contas. */
const fundoHtml = ({ ficha: f, ano }: Contexto): string => (f.fundo ? `<p class="cc-mi">${avisoFundoHtml(f.fundo, ano, f.pop)}</p>` : "");

function comum(ctx: Contexto) {
  const ehDF = ctx.ibge === 53;
  const municipal = ctx.esfera === "mun" && !ehDF;
  const f = ctx.ficha;
  /** Mediana por morador do grupo de comparação naquele ano; null sem grupo ou com menos de 10 entes. */
  const mediana = (chave: string): number | null => {
    if (ehDF || f.faixa === undefined) return null;
    const m = ctx.pacote.medianas[f.faixa];
    return m && m.n >= 10 ? m[chave] ?? 0 : null;
  };
  let grupo: string | null = null;
  if (!ehDF && ctx.esfera === "uf") grupo = "dos estados";
  else if (!ehDF && f.faixa !== undefined && ctx.pacote.faixas[f.faixa]) {
    const r = ctx.pacote.faixas[f.faixa].replace(/habitantes$/, "moradores");   // dados antigos ainda dizem "habitantes"
    grupo = `das cidades ${/^(até|mais)\b/.test(r) ? `com ${r}` : r}`;
  }
  // Depois da frase do topo, que diz quem são, as cidades do mesmo porte viram só "as cidades parecidas".
  const parecidas = municipal && grupo ? "das cidades parecidas" : grupo;
  /** Quem faz as leis e entra nestas contas junto com o governo. */
  const casa = ehDF ? "Câmara Legislativa" : municipal ? "Câmara" : "Assembleia";
  return { ehDF, municipal, f, mediana, grupo, parecidas, casa };
}

/** Até esta diferença, o gasto por morador fica "perto" da mediana; acima dela, a frase diz quanto. */
const PERTO = 0.1;

function comparar(v: number, m: number | null): string | null {
  if (m === null || m <= 0) return null;
  const d = v / m - 1;
  if (Math.abs(d) <= PERTO) return "perto";
  return `${pct(Math.abs(d))} ${d > 0 ? "acima" : "abaixo"}`;
}

/** A frase do topo: quanto comprometeu (empenhou) e como fica frente à mediana. */
export function fraseHtml(ctx: Contexto): string {
  const { f, mediana, grupo, municipal } = comum(ctx);
  const emp = f.total[0], porHab = emp / f.pop, med = mediana("total"), comp = comparar(porHab, med);
  return `<p class="ficha-frase">Em ${ctx.ano}, ${esc(ctx.quem)} ${termoHtml("empenho", "comprometeu")} <strong class="marca">${moedaExtenso(emp)}</strong> em gastos,
    ou <strong>${porPessoa(porHab)} por morador</strong>.${comp && grupo ? ` Isso fica ${comp} da ${termoHtml("mediana", "mediana")} ${grupo} (${porPessoa(med!)})${municipal ? ", que no resto da página chamamos de cidades parecidas" : ""}.` : ""}</p>`;
}

/** Os quatro números grandes: empenhado, pago, por morador e a variação frente ao ano anterior. */
export function numerosHtml(ctx: Contexto): string {
  const { f } = comum(ctx);
  const [emp, pago] = f.total;
  const variacao = f.anterior && !longe(emp, f.anterior) ? emp / f.anterior - 1 : null;
  return `<section class="numeros" aria-label="Totais de ${ctx.ano}">
    <div><span>Gasto comprometido em ${ctx.ano}</span><strong class="num" title="${moedaCompleta(emp)}">${moedaCurta(emp)}</strong></div>
    <div><span>Pago no ano</span><strong class="num pago" title="${moedaCompleta(pago)}">${moedaCurta(pago)}</strong></div>
    <div><span>Por morador</span><strong class="num">${porPessoa(emp / f.pop)}</strong></div>
    <div><span>Em relação a ${ctx.ano - 1}</span><strong class="num">${variacao === null ? "—" : `${variacao >= 0 ? "+" : "−"}${pct(Math.abs(variacao))}`}</strong></div>
  </section>`;
}

/** Uma explicação curta para os nomes oficiais das áreas que não dizem o que são. */
const DICA_AREA: Record<string, (mun: boolean) => string> = {
  "01": (mun) => (mun ? "a Câmara de Vereadores" : "a Assembleia e o Tribunal de Contas"),
  "02": (mun) => (mun ? "advogados da prefeitura e ações na Justiça" : "o Tribunal de Justiça"),
  "03": (mun) => (mun ? "a procuradoria do município" : "Ministério Público, Defensoria e Procuradoria"),
  "09": () => "aposentadorias e pensões dos servidores",
  "14": () => "direitos humanos, defesa do consumidor e outros",
  "15": (mun) => (mun ? "ruas, praças e obras na cidade" : "obras urbanas"),
  "24": () => "em geral, publicidade e comunicação oficial",
  "25": (mun) => (mun ? "em geral, a iluminação pública" : ""),
  "28": (mun) => (mun ? "dívida, repasses obrigatórios e outros gastos que não são de uma área" : "dívida e outros gastos que não são de uma área"),
};

/** Destaques (saúde, educação…) com as subáreas, e a tabela de gasto por morador em cada área. */
export function areasHtml(ctx: Contexto): string {
  const { f, mediana, parecidas: grupo } = comum(ctx);
  const emp = f.total[0];
  const funcoes = Object.entries(f.f)
    .map(([cod, [v]]) => ({ cod, nome: ctx.pacote.funcoes[cod] ?? cod, emp: v, perCapita: v / f.pop, mediana: mediana(cod) }))
    .filter((l) => l.emp > 0)
    .sort((a, b) => b.emp - a.emp);
  const subfuncoes = (funcao: string) => Object.entries(f.s)
    .filter(([cod, v]) => cod.startsWith(`${funcao}.`) && v > 0)
    .map(([cod, v]) => ({ nome: ctx.pacote.subfuncoes[cod] ?? cod, emp: v }))
    .sort((a, b) => b.emp - a.emp);
  const maxBarra = Math.max(1, ...funcoes.map((l) => Math.max(l.perCapita, l.mediana ?? 0)));
  const blocos = ctx.destaques
    .map((d) => ({ ...d, l: funcoes.find((x) => x.cod === d.cod), subs: subfuncoes(d.cod) }))
    .filter((b) => b.l);

  const destaques = blocos.length ? `<section class="destaques" style="--colunas:${Math.min(blocos.length, 3)}">
    ${blocos.map(({ l, subs, titulo }) => `<div class="destaque">
      <h2>${esc(titulo)}</h2>
      <p><strong class="num">${moedaCurta(l!.emp)}</strong> (${pct(l!.emp / emp)} do gasto), ${porPessoa(l!.perCapita)} por morador.</p>
      <ul class="subs">${subs.slice(0, 6).map((s, k) => `<li>
        <span class="lb-linha"><span>${esc(s.nome)}</span><strong class="num">${moedaCurta(s.emp)}</strong></span>
        <span class="lb-barra" style="width:${(s.emp / Math.max(1, subs[0].emp)) * 100}%;background:${corDaRampa(Math.min(1, k / 4))}"></span>
      </li>`).join("")}</ul>
    </div>`).join("")}
  </section>` : "";

  // A resposta curta (components/Resposta.astro): as duas áreas que mais levam. O valor vem antes do nome
  // da área para o verbo não depender dele ("Saúde leva", mas "Encargos especiais levam").
  const [a1, a2] = funcoes;
  const resposta = a1 ? respostaHtml(`<strong>${porPessoa(a1.perCapita)} por morador</strong> vão para ${esc(a1.nome.toLowerCase())}${a2 ? ` e ${porPessoa(a2.perCapita)} para ${esc(a2.nome.toLowerCase())}` : ""}.`) : "";

  return `<section class="areas">${resposta}
    <div class="areas-topo">
      <h2 data-titulo-bloco>Para onde vai o dinheiro</h2>
      <p>Gasto por morador em cada área.${grupo ? ` O traço mostra a mediana ${grupo}.` : ""}</p>
    </div>
    <div class="tabela" role="table" aria-label="Gasto por área em ${ctx.ano}" data-lista-longa="Ver todas as {n} áreas">
      <div class="linha cab" role="row">
        <span role="columnheader">Área</span>
        <span role="columnheader" class="so-largo">Por morador</span>
        <span role="columnheader" class="d">Por morador</span>
        <span role="columnheader" class="d so-largo">Mediana</span>
        <span role="columnheader" class="d">Total</span>
      </div>
      ${funcoes.map((l, i) => `<div class="linha" role="row">
        <span role="cell" class="nome">${esc(l.nome)}${DICA_AREA[l.cod]?.(ctx.esfera === "mun") ? `<small>${esc(DICA_AREA[l.cod](ctx.esfera === "mun"))}</small>` : ""}</span>
        <span role="cell" class="trilho">
          <span class="barra" style="width:${(l.perCapita / maxBarra) * 100}%;background:${corDaRampa(Math.min(1, i / 8))}"></span>
          ${l.mediana !== null && l.mediana > 0 ? `<span class="mediana" style="left:${(l.mediana / maxBarra) * 100}%" title="Mediana: ${porPessoa(l.mediana)}"></span>` : ""}
        </span>
        <span role="cell" class="d num">${porPessoa(l.perCapita)}</span>
        <span role="cell" class="d num so-largo muted">${l.mediana === null ? "—" : porPessoa(l.mediana)}</span>
        <span role="cell" class="d num" title="${moedaCompleta(l.emp)}">${moedaCurta(l.emp)}</span>
      </div>`).join("")}
    </div>
  </section>
  ${destaques}`;
}

/** Os nomes das áreas em palavras do dia a dia, nos cartões e no resumo da cidade. As outras ficam com o nome oficial. */
export const NOME_AREA: Record<string, string> = {
  "09": "Aposentadorias dos servidores", "15": "Ruas, praças e obras", "28": "Dívida e repasses", "17": "Água e esgoto",
  "06": "Segurança", "08": "Assistência social", "26": "Transporte", "01": "Câmara de Vereadores", "16": "Habitação",
  "13": "Cultura", "27": "Esporte e lazer", "18": "Meio ambiente", "02": "Processos na Justiça", "03": "Procuradoria",
  "04": "Administração", "23": "Comércio e serviços", "14": "Direitos da cidadania", "19": "Ciência e tecnologia",
  "20": "Agricultura", "11": "Trabalho", "24": "Comunicação", "25": "Energia e iluminação", "22": "Indústria",
};

/** O nome de uma área para quem lê: o simples nas cidades (em Brasília, a casa das leis é a Câmara Legislativa) e o oficial nos estados. */
function nomeArea(ctx: Contexto, cod: string): string {
  if (ctx.esfera === "mun" && cod === "01" && ctx.ibge === 53) return "Câmara Legislativa";
  return (ctx.esfera === "mun" && NOME_AREA[cod]) || (ctx.pacote.funcoes[cod] ?? cod);
}

/**
 * Em cartão (página da cidade): o total do ano com a comparação, o pago e a variação, e todas as áreas em duas
 * colunas, cada uma com a barra por morador, o traço da mediana e o total.
 */
export function areasCartaoHtml(ctx: Contexto): string {
  const { f, mediana, grupo, municipal, ehDF, parecidas, casa } = comum(ctx);
  const [emp, pago] = f.total;
  const porHab = emp / f.pop, med = mediana("total"), comp = comparar(porHab, med);
  const errada = municipal && muitoPouco(emp, f.pop, med);   // "comprometeu R$ 1 em gastos, R$ 0 por morador"
  const variacao = !errada && f.anterior && !longe(emp, f.anterior) ? emp / f.anterior - 1 : null;
  const mun = ctx.esfera === "mun";
  const funcoes = Object.entries(f.f)
    .map(([cod, [v]]) => ({ cod, nome: nomeArea(ctx, cod), emp: v, perCapita: v / f.pop, mediana: mediana(cod) }))
    .filter((l) => l.emp > 0)
    .sort((a, b) => b.emp - a.emp);
  const max = Math.max(1, ...funcoes.map((l) => Math.max(l.perCapita, l.mediana ?? 0)));
  const se = funcoes.filter((l) => l.cod === "10" || l.cod === "12").reduce((s, l) => s + l.emp, 0);
  const linha = (l: (typeof funcoes)[number], i: number) => `<li>
      <span>${esc(l.nome)}</span>
      <span class="cc-trilho" role="img" aria-label="${esc(l.nome)}: ${porPessoa(l.perCapita)} por morador${l.mediana ? `; mediana ${porPessoa(l.mediana)}` : ""}"><span style="width:${(l.perCapita / max) * 100}%;background:${i < 2 ? "var(--verde)" : "#5f9c74"}"></span>${l.mediana ? `<i style="left:${(l.mediana / max) * 100}%"></i>` : ""}</span>
      <strong>${porPessoa(l.perCapita)}</strong>
      <small title="${moedaCompleta(l.emp)}">${moedaCurta(l.emp)}</small>
    </li>`;
  const metade = Math.ceil(funcoes.length / 2);
  return recolherMetodo(`<section class="cc">
    <p class="cc-resp">${errada ? `Em ${ctx.ano}, ${esc(ctx.quem)} declarou só <strong>${moedaExtenso(emp)}</strong> em gastos${porHab < 1 ? "" : `, <strong>${porPessoa(porHab)} por morador</strong>`}. A conta que ela entregou nesse ano parece errada: nas cidades parecidas, o comum é ${porPessoa(med!)} por morador.`
    : `Em ${ctx.ano}, ${esc(ctx.quem)} ${termoHtml("empenho", "comprometeu")} <strong>${moedaExtenso(emp)}</strong> em gastos, <strong>${porPessoa(porHab)} por morador</strong>.${comp && grupo ? ` Isso fica ${comp} da ${termoHtml("mediana", "mediana")} ${grupo} (${porPessoa(med!)})${municipal ? ", que no resto da página chamamos de cidades parecidas" : ""}.` : ""}${se > 0 ? ` Saúde e educação levam R$ ${Math.round((se / emp) * 100)} de cada R$ 100.` : ""}`}</p>
    <p class="cc-mi">Até o fim do ano, pagou <strong>${moedaExtenso(pago)}</strong>.${variacao === null ? "" : Math.abs(variacao) < 0.0005 ? ` O gasto comprometido ficou quase igual ao de ${ctx.ano - 1}.` : ` O gasto comprometido ${variacao >= 0 ? "subiu" : "caiu"} ${pct(Math.abs(variacao))} em relação a ${ctx.ano - 1}.`}</p>
    ${repasseHtml(ctx)}
    ${fundoHtml(ctx)}
    <div class="cc-areas">
      <ul>${funcoes.slice(0, metade).map((l, i) => linha(l, i)).join("")}</ul>
      <ul>${funcoes.slice(metade).map((l, i) => linha(l, i + metade)).join("")}</ul>
    </div>
    <p class="cc-mi">${parecidas ? `<span class="cc-traco"></span>o traço é a mediana ${parecidas} · ` : ""}por morador, e o total ao lado</p>
    <p class="menor">Empenhado é o gasto comprometido no ano, incluindo a ${casa}; pago é o que saiu do caixa até 31 de dezembro.
      ${mun ? `“Dívida e repasses” são os encargos especiais: ${DICA_AREA["28"](mun)}.` : `“Encargos especiais” são ${DICA_AREA["28"](mun)}.`}
      ${mun ? `“Aposentadorias dos servidores” é a previdência dos servidores ${ehDF ? "do governo do DF" : "da prefeitura"}; “Ruas, praças e obras” é o urbanismo.` : ""}</p>
    ${f.fundo && !f.fundo.dentro ? `<p class="menor">${metodoFundo(f.fundo)}</p>` : ""}
  </section>`);
}

/** Em cartão, na aba "A cidade" (ou "O estado"): as 6 áreas que mais levam dinheiro, por morador, com o comum das cidades parecidas. */
export function areasSeisHtml(ctx: Contexto): string {
  const { f, mediana, parecidas, casa } = comum(ctx);
  const [emp] = f.total;
  const mun = ctx.esfera === "mun";
  const todas = Object.entries(f.f)
    .map(([cod, [v]]) => ({ cod, nome: nomeArea(ctx, cod), emp: v, perCapita: v / f.pop, mediana: mediana(cod) }))
    .filter((l) => l.emp > 0)
    .sort((a, b) => b.emp - a.emp);
  if (!todas.length) return "";
  const seis = todas.slice(0, 6);
  const max = Math.max(1, ...seis.map((l) => Math.max(l.perCapita, l.mediana ?? 0)));
  const se = todas.filter((l) => l.cod === "10" || l.cod === "12").reduce((s, l) => s + l.emp, 0);
  // Na frase, os nomes curtos ("ruas", não "ruas, praças e obras", que embola a lista).
  const CURTO: Record<string, string> = { "09": "aposentadorias dos servidores", "15": "ruas", "28": "dívida" };
  const acima = seis.filter((l) => l.mediana && l.perCapita > l.mediana * 1.5 && l.cod !== "10" && l.cod !== "12").map((l) => CURTO[l.cod] ?? l.nome.toLowerCase());
  const temMediana = seis.some((l) => l.mediana);
  const linha = (l: (typeof seis)[number], i: number) => `<div class="l">
      <span>${esc(l.nome)}</span>
      <span class="cc-trilho" role="img" aria-label="${esc(l.nome)}: ${porPessoa(l.perCapita)} por morador${l.mediana ? `; ${mun ? "nas cidades parecidas" : "nos estados"}, ${porPessoa(l.mediana)}` : ""}"><span style="width:${(l.perCapita / max) * 100}%;background:${i < 2 ? "var(--verde)" : "#5f9c74"}"></span>${l.mediana ? `<i style="left:${(l.mediana / max) * 100}%"></i>` : ""}</span>
      <strong>${porPessoa(l.perCapita)}</strong>
      <small>${l.mediana ? porPessoa(l.mediana) : "—"}</small>
    </div>`;
  return recolherMetodo(`<section class="cc">
    <p class="cc-resp">As 6 áreas que mais levam dinheiro, por morador, em ${ctx.ano}.${se > 0 ? ` Saúde e educação levam <strong>R$ ${Math.round((se / emp) * 100)} de cada R$ 100</strong>${acima.length ? ";" : "."}` : ""}${acima.length ? ` ${lista.format(acima).replace(/^./, (x) => (se > 0 ? x : x.toUpperCase()))} ${acima.length > 1 ? "ficam" : "fica"} bem acima ${parecidas ?? "das cidades parecidas"}.` : ""}</p>
    <div class="cc-arq"><span class="h">Por morador, ${ctx.ano}</span><span class="h"></span><span class="h">Aqui</span><span class="h">${temMediana ? (mun ? "Parecidas" : "Estados") : ""}</span>${seis.map(linha).join("")}</div>
    ${temMediana && parecidas ? `<p class="cc-mi"><span class="cc-traco"></span>o traço na barra é o comum ${esc(parecidas.replace(/^das /, "nas "))}</p>` : ""}
    <p class="cc-link"><a href="#areas">As ${todas.length} áreas, mais abaixo em ${mun ? "A prefeitura" : "O governo"} ↓</a></p>
    <p class="menor">Empenhado é o gasto comprometido no ano, incluindo a ${casa}. As áreas são as funções do orçamento declaradas ao Tesouro.</p>
  </section>`);
}

/** As partes da saúde e da educação de uma prefeitura (e de Brasília) em palavras do dia a dia (as mesmas do aplicativo, aplicativo/scripts/areas.mjs). */
const NOME_PARTE: Record<string, string> = {
  "10.122": "Administração da saúde", "10.301": "Postos de saúde", "10.302": "Hospitais e ambulatórios", "10.303": "Remédios", "10.304": "Vigilância sanitária",
  "10.305": "Combate a doenças", "10.306": "Alimentação", "10.999": "Outros gastos", "10.FU": "Outros gastos",
  "12.122": "Administração", "12.361": "Ensino fundamental", "12.362": "Ensino médio", "12.363": "Ensino profissional", "12.364": "Faculdade", "12.365": "Creches e pré-escola",
  "12.366": "Jovens e adultos", "12.367": "Educação especial", "12.368": "Educação básica, sem dividir", "12.999": "Outros gastos", "12.FU": "Outros gastos",
};

/** Em cartão: dentro da saúde e da educação, em que se gasta (as subáreas). */
export function destaquesHtml(ctx: Contexto): string {
  const { f, municipal, ehDF } = comum(ctx);
  const emp = f.total[0];
  const declara = municipal ? "a prefeitura declara" : ehDF ? "o governo do DF declara" : "o governo declara";
  const blocos = ctx.destaques.map((d) => {
    const v = f.f[d.cod]?.[0] ?? 0;
    const subs = Object.entries(f.s).filter(([cod, x]) => cod.startsWith(`${d.cod}.`) && x > 0)
      .map(([cod, x]) => ({ nome: ((municipal || ehDF) && NOME_PARTE[cod]) || (ctx.pacote.subfuncoes[cod] ?? cod), v: x })).sort((a, b) => b.v - a.v);
    return { ...d, v, subs };
  }).filter((b) => b.v > 0 && b.subs.length);
  if (!blocos.length) return "";
  const varios = blocos.length > 1;
  return recolherMetodo(`<section class="cc">
    <p class="cc-resp">${blocos.map((b) => `${esc(b.titulo)}: <strong>${moedaCurta(b.v)}</strong>, ${pct(b.v / emp)} do gasto`).join("; ")}. ${varios ? "Dentro de cada uma, a" : "A"} maior parte vai para ${blocos.map((b) => esc(b.subs[0].nome.toLowerCase())).join(" e ")}.</p>
    ${f.fundo && !f.fundo.dentro ? `<p class="cc-mi">Não entra aqui o que a União paga direto, pelo Fundo Constitucional do DF: <a href="#areas">veja quanto é</a>.</p>` : ""}
    <div class="cc-duas">${blocos.map((b) => `<div>
      ${varios ? `<h4>${esc(b.titulo)}</h4>` : ""}
      <ul class="cc-sub">${b.subs.slice(0, 6).map((s, k) => `<li><span><span>${esc(s.nome)}</span><strong>${moedaCurta(s.v)}</strong></span><i style="width:${(s.v / b.subs[0].v) * 100}%;background:${corDaRampa(Math.min(1, k / 4))}"></i></li>`).join("")}</ul>
    </div>`).join("")}</div>
    <p class="menor">${varios ? `As subáreas são as subfunções que ${declara} ao Tesouro dentro de cada área.` : `São as partes que ${declara} ao Tesouro dentro dessa área; no orçamento, elas se chamam subfunções.`} Só as seis maiores aparecem.</p>
  </section>`);
}

/** Em cartão: com o que gasta (salários, serviços, obras…), numa barra dividida e na lista. */
export function naturezaCartaoHtml(ctx: Contexto): string {
  const { f, municipal, ehDF } = comum(ctx);
  const n = f.natureza;
  if (!n) return "";
  const dia = municipal || ehDF ? "Serviços, materiais e contas do dia a dia" : "Serviços, materiais, repasses às prefeituras e contas do dia a dia";
  const CORES = ["var(--verde)", "#5f9c74", "#a9cdb4", "#c3bba7", "#ddd5c3", "#ece4cf"];
  const tipos = [
    { rotulo: "Salários e encargos dos servidores", curto: "salários", v: n.pessoal },
    { rotulo: dia, curto: municipal || ehDF ? "serviços, materiais e contas do dia a dia" : "serviços, repasses e contas do dia a dia", v: n.custeio },
    { rotulo: "Obras e equipamentos", curto: "obras", v: n.investimentos },
    { rotulo: "Pagamento de dívida", curto: "dívida", v: n.amortizacao },
    { rotulo: "Juros da dívida", curto: "juros", v: n.juros },
    { rotulo: "Compra de imóveis e participações", curto: "imóveis", v: n.inversoes },
  ].filter((x) => x.v > 0).sort((a, b) => b.v - a.v);
  const emCem = (v: number) => Math.round((v / n.total) * 100);
  const tres = tipos.filter((x) => x.curto !== "dívida" && x.curto !== "juros" && x.curto !== "imóveis").slice(0, 3);
  const frase = juntar(tres.map((x, k) => k === 0 ? `<strong>R$ ${emCem(x.v)} ${emCem(x.v) === 1 ? "vai" : "vão"} para ${x.curto}</strong>` : `R$ ${emCem(x.v)} para ${x.curto}`));
  return recolherMetodo(`<section class="cc">
    <p class="cc-resp">${frase ? `De cada R$ 100 que ${esc(ctx.quem)} gastou em ${n.ano}, ${frase}` : `${municipal ? "A prefeitura" : "O governo"} não separou em que gastou em ${n.ano}`}.</p>
    <div class="cc-seg alta" role="img" aria-label="${tipos.map((x) => `${x.rotulo}: R$ ${emCem(x.v)} de cada R$ 100`).join("; ")}">${tipos.map((x, k) => `<span style="width:${(x.v / n.total) * 100}%;background:${CORES[k]}"></span>`).join("")}</div>
    <ul class="cc-ls">${tipos.map((x, k) => `<li><span><i class="cc-cor" style="background:${CORES[k]}"></i>${esc(x.rotulo)}</span><strong title="${moedaCompleta(x.v)}">${moedaCurta(x.v)}</strong></li>`).join("")}</ul>
    <p class="menor"><strong>Serviços, materiais e contas do dia a dia</strong> é tudo o que ${municipal ? "a prefeitura" : "o governo"} gasta para funcionar
      e que não é salário de servidor: empresas contratadas (coleta de lixo, limpeza, vigilância, transporte escolar), organizações que administram hospitais e postos de saúde,
      remédios, merenda, combustível, luz, água e aluguéis.</p>
    <p class="menor">A soma, ${moedaCurta(n.total)}, é maior que o total por área porque aqui entram também os pagamentos entre
      órgãos ${municipal ? "da própria prefeitura" : "do próprio governo"}, como a contribuição ao fundo de previdência dos servidores.</p>
  </section>`);
}

/**
 * Em cartão: de onde veio o dinheiro (numa barra dividida), se sobrou ou faltou no ano e o que tinha e devia em
 * 31 de dezembro. As mesmas contas de contasHtml(ctx, "receitas"), mais curtas.
 */
export function receitasCartaoHtml(ctx: Contexto): string {
  const { f, municipal, ehDF, mediana } = comum(ctx);
  const { contas, balanco, natureza } = f;
  if (!contas) return "";
  const quem = esc(ctx.quem);
  const mi = (html: string) => html.replace('class="menor" data-dado', 'class="cc-mi"');
  const CORES = ["var(--verde)", "#5f9c74", "#a9cdb4", "#d6eadb", "#ece4cf"];
  const origens = [
    { rotulo: municipal ? "Ela mesma arrecadou" : "Arrecadação própria", dica: municipal ? "ISS, IPTU, taxas" : ehDF ? "ICMS, IPVA, ISS, IPTU" : "ICMS, IPVA", v: contas.propria },
    { rotulo: "Da União", dica: municipal ? "FPM, SUS e outros" : "FPE, SUS e outros", v: contas.uniao },
    { rotulo: municipal ? "Do governo do estado" : "De outros estados", dica: municipal ? "parte do ICMS e do IPVA" : "", v: contas.estado },
    { rotulo: "Do Fundeb", termo: "fundeb", dica: "fundo da educação", v: contas.fundeb },
    { rotulo: "Empréstimos", dica: "terão de ser devolvidos", v: contas.credito },
  ].filter((o) => o.v > contas.receita * 0.0005).sort((a, b) => b.v - a.v);
  const separou = separouOrigem(contas);
  const emCem = Math.round((contas.propria / contas.receita) * 100);
  const sobrou = contas.saldo >= 0;
  const parte = Math.abs(contas.saldo) / contas.receita;
  const med = mediana("total"), poucaReceita = muitoPouco(contas.receita, f.pop, med), errada = contaErrada(contas.receita, contas.despesa, f.pop, med);
  const tributos = municipal
    ? ([[termoHtml("iss"), contas.iss], [termoHtml("iptu"), contas.iptu], [`${termoHtml("itbi")} (compra de imóveis)`, contas.itbi],
        ["taxas", contas.taxas], ["contribuição de iluminação pública", contas.cosip]] as [string, number][]).filter((x) => x[1] > 0).sort((a, b) => b[1] - a[1])
    : [];
  const partes: string[] = [];
  partes.push(`<p class="cc-resp">${poucaReceita ? `Em ${contas.ano}, ${quem} declarou que recebeu só <strong>${moedaExtenso(contas.receita)}</strong>.`
    : `Em ${contas.ano}, ${quem} recebeu <strong>${moedaExtenso(contas.receita)}</strong>, ${porPessoa(contas.receita / f.pop)} por morador.`}
    ${separou ? `De cada R$ 100, <strong>R$ ${emCem}</strong> ${municipal ? "ela mesma" : "ele mesmo"} arrecadou; o resto veio de fora.` : semOrigemHtml(municipal, contas.propria)}
    Os gastos comprometidos somaram ${moedaExtenso(contas.despesa)}${errada ? `. A conta que ${municipal ? "a prefeitura" : "o governo"} entregou nesse ano parece errada, por isso não comparamos o que entrou com o que saiu`
      : `: <strong>${sobrou ? "sobraram" : "faltaram"} ${moedaExtenso(Math.abs(contas.saldo))}</strong>, ${parte < 0.0005 ? "quase nada perto do que entrou" : `${pct(parte)} da receita`}`}.</p>`);
  if (separou) partes.push(`<div class="cc-seg alta" role="img" aria-label="${origens.map((o) => `${o.rotulo}: ${pct(o.v / contas.receita)}`).join("; ")}">${origens.map((o, k) => `<span style="width:${(o.v / contas.receita) * 100}%;background:${CORES[k]}"></span>`).join("")}</div>`);
  if (separou) partes.push(`<div class="cc-big5">${origens.map((o, k) => `<div style="--c:${CORES[k]}"><span>${o.termo ? termoHtml(o.termo, o.rotulo) : esc(o.rotulo)}</span><strong title="${moedaCompleta(o.v)}">${moedaCurta(o.v)}</strong><small>R$ ${Math.round((o.v / contas.receita) * 100)} de cada R$ 100${o.dica ? ` · ${esc(o.dica)}` : ""}</small></div>`).join("")}</div>`);
  if (f.repasse) partes.push(`<p class="cc-mi">Os ${moedaExtenso(f.repasse[0])} de ICMS e IPVA que são das prefeituras não contam aqui, nem no que entrou nem no que saiu.</p>`);
  if (tributos.length) partes.push(`<p class="cc-mi">Direto à prefeitura, moradores e empresas pagaram ${lista.format(tributos.map(([nome, v]) => `${moedaCurta(v)} de ${nome}`))}.</p>`);
  partes.push(mi(emendasHtml(ctx, contas.ano, errada ? 0 : contas.receita)));
  if (!errada) partes.push(mi(vermelhoHtml(ctx, municipal, sobrou)));
  if (balanco) {
    const sinal = (v: number) => (v < 0 ? `−${moedaCurta(-v)}` : moedaCurta(v));
    const semPagar = natureza && natureza.restos > 0 ? natureza.restos : Math.max(0, f.total[0] - f.total[1]);
    const linhas = [
      { rotulo: "Dinheiro em caixa", v: moedaCurta(balanco.caixa), mostra: true },
      { rotulo: `${(balanco.sobra ?? 0) >= 0 ? "Sobra" : "Falta"} acumulada`, dica: "dinheiro e aplicações menos contas de curto prazo", v: sinal(balanco.sobra ?? 0), mostra: balanco.sobra !== null },
      { rotulo: "A mesma conta um ano antes", v: sinal(balanco.sobraAntes ?? 0), mostra: balanco.sobraAntes !== null },
      { rotulo: "Gasto do ano que ficou sem pagar", v: moedaCurta(semPagar), mostra: semPagar > 0 },
      { rotulo: "Dívida com empréstimos e financiamentos", v: moedaCurta(balanco.emprestimos), mostra: balanco.emprestimos > 0 },
      { rotulo: "Compromissos de longo prazo", dica: "em geral, aposentadorias futuras dos servidores", v: moedaCurta(balanco.provisoes), mostra: balanco.provisoes > 0 },
    ].filter((l) => l.mostra);
    partes.push(`<h4>O que tinha e o que devia em 31 de dezembro de ${balanco.ano}</h4>
      <ul class="cc-ls">${linhas.map((l) => `<li><div><span>${esc(l.rotulo)}</span>${l.dica ? `<small>${esc(l.dica)}</small>` : ""}</div><strong>${l.v}</strong></li>`).join("")}</ul>`);
  }
  const id = ehDF ? "e53" : `${ctx.esfera === "mun" ? "c" : "e"}${ctx.ibge}`;
  partes.push(`<p class="cc-link"><a href="/mapa/#${id}-a${ctx.ano}-saldo">Ver no mapa, com outros anos e ${municipal ? "as cidades parecidas" : "outros estados"} →</a></p>`);
  if (!errada) partes.push(`<p class="menor">${sobrou
    ? "Sobrou ou faltou é a conta simples do ano, não o resultado fiscal oficial: não considera dívidas antigas nem o dinheiro que já estava em caixa."
    : "Quem gasta mais do que recebe cobre a diferença com dinheiro guardado de anos anteriores ou deixando contas para o ano seguinte."}${parte > 0.3 ? " Uma diferença tão grande costuma indicar erro na declaração enviada ao Tesouro." : ""}</p>`);
  if (balanco) partes.push(`<p class="menor">O que tinha e devia vem do ${termoHtml("balanco-patrimonial", "balanço patrimonial")}, o retrato do fim do ano. A sobra acumulada explica como
    um governo consegue gastar mais do que recebe num ano: ele usa o que guardou nos anteriores. A dívida aqui é só a de empréstimos e financiamentos; a da
    Lei de Responsabilidade Fiscal soma também precatórios e parcelamentos e desconta o dinheiro em caixa, por isso dá outro número.</p>`);
  partes.push(`<p class="fonte">Fonte: contas declaradas ao Tesouro Nacional (DCA, Anexos I-C, I-D e I-AB).</p>`);
  return recolherMetodo(`<section class="cc">${partes.join("\n")}</section>`);
}

/** Em cartão: o que o INSS paga direto aos moradores, numa barra dividida. */
export function inssCartaoHtml(ctx: Contexto): string {
  const { f, municipal, ehDF } = comum(ctx);
  const inss = f.inss;
  if (!inss) return "";
  const deQuem = ehDF ? "do governo do Distrito Federal" : municipal ? "da prefeitura" : "do governo estadual";
  const CORES = ["var(--verde)", "#5f9c74", "#a9cdb4"];
  const p = ([["Aposentadorias", inss.aposentadorias], ["Pensões por morte", inss.pensoes],
    ["Auxílios e outros benefícios", inss.total - inss.aposentadorias - inss.pensoes]] as [string, number][]).filter((x) => x[1] > 0);
  const frente = f.total[0] ? inss.total / f.total[0] : null;
  return recolherMetodo(`<section class="cc">
    <p class="cc-resp">Em ${inss.ano}, o INSS pagou <strong>${moedaExtenso(inss.total)}</strong> em aposentadorias, pensões e auxílios ${esc(ctx.onde)}, <strong>${porPessoa(inss.total / f.pop)} por morador</strong>.${frente === null ? "" : frente >= 1
      ? ` É mais do que todo o gasto ${deQuem} no ano.` : ` Equivale a ${pct(frente)} de todo o gasto ${deQuem} no ano.`}</p>
    <div class="cc-seg alta" role="img" aria-label="${p.map(([n, v]) => `${n}: ${pct(v / inss.total)}`).join("; ")}">${p.map(([, v], k) => `<span style="width:${(v / inss.total) * 100}%;background:${CORES[k]}"></span>`).join("")}</div>
    <ul class="cc-ls">${p.map(([n, v], k) => `<li><span><i class="cc-cor" style="background:${CORES[k]}"></i>${esc(n)}</span><strong title="${moedaCompleta(v)}">${moedaCurta(v)} · ${pct(v / inss.total)}</strong></li>`).join("")}</ul>
    <p class="menor">É o que o governo federal paga direto a quem tem direito, além do que ${esc(ctx.quem)} gasta. Valor líquido pago pelas agências do INSS ${municipal ? "da cidade" : ehDF ? "do Distrito Federal" : "do estado"};
      quem recebe numa agência de outro lugar conta lá. Não inclui BPC nem Bolsa Família.</p>
    <p class="fonte">Fonte: INSS pelo Ministério da Previdência Social (Estatísticas Municipais).</p>
  </section>`);
}

/** Na cidade: quanto do que veio de fora foram emendas parlamentares pagas à prefeitura naquele ano (receita 0: a conta não serve para comparar). */
function emendasHtml(ctx: Contexto, ano: number, receita: number): string {
  const [prefeitura, entidades] = ctx.emendas?.[String(ano)] ?? [0, 0];
  if (ctx.esfera !== "mun" || prefeitura + entidades <= 0) return "";
  const link = `<a href="/emendas/buscar?ente=${ctx.ibge}&amp;ano=${ano}">Quem mandou e para quê</a>.`;
  // Valores pequenos para entidades (abaixo de R$ 100 mil) só atrapalham a frase.
  const fora = entidades >= 1e5 ? `${moedaCurta(entidades)} foram direto para entidades e empresas da cidade (hospitais filantrópicos, associações), sem passar pelo caixa da prefeitura` : "";
  if (prefeitura <= 0) return `<p class="menor" data-dado>Em ${termoHtml("emenda-parlamentar", "emendas parlamentares")}, nada foi pago à prefeitura em ${ano}${fora ? `; ${fora}` : ""}. ${link}</p>`;
  return `<p class="menor" data-dado>Parte do que veio de fora são ${termoHtml("emenda-parlamentar", "emendas parlamentares")}: deputados e senadores mandaram
    <strong>${moedaCurta(prefeitura)}</strong> à prefeitura em ${ano}${receita > 0 ? `, ${pct(prefeitura / receita)} do que ela recebeu` : ""}${fora ? `. Outros ${fora}` : ""}. ${saudeEstimada(ano)} ${link}</p>`;
}

const barras = (itens: { rotulo: string; termo?: string; dica?: string; valor: string; titulo?: string; largura: number; cor: string }[]) =>
  `<ul class="barras">${itens.map((i) => `<li>
    <span class="lb-linha"><span>${i.termo ? termoHtml(i.termo, i.rotulo) : esc(i.rotulo)}${i.dica ? `<small class="so-largo"> · ${esc(i.dica)}</small>` : ""}</span><strong class="num"${i.titulo ? ` title="${i.titulo}"` : ""}>${i.valor}</strong></span>
    <span class="lb-barra" style="width:${i.largura}%;background:${i.cor}"></span>
  </li>`).join("")}</ul>`;

/**
 * Com o quê gasta, de onde vem o dinheiro, se sobrou ou faltou, o balanço e o INSS. `quais` escolhe
 * um pedaço, para a página da cidade, que os põe em lugares diferentes: "natureza" (com o quê
 * gasta), "receitas" (de onde vem, sobrou ou faltou, o balanço) ou "inss".
 */
export function contasHtml(ctx: Contexto, quais: "tudo" | "natureza" | "receitas" | "inss" = "tudo"): string {
  const quer = (q: string) => quais === "tudo" || quais === q;
  const { f, ehDF, municipal } = comum(ctx);
  const { contas, natureza, balanco, inss } = f;
  const quem = esc(ctx.quem);
  const deQuem = ehDF ? "do governo do Distrito Federal" : municipal ? "da prefeitura" : "do governo estadual";
  const partes: string[] = [];

  if (natureza && quer("natureza")) {
    const tipos = [
      { rotulo: "Salários e encargos dos servidores", v: natureza.pessoal },
      { rotulo: municipal ? "Serviços, materiais e contas do dia a dia" : "Serviços, materiais, repasses às prefeituras e contas do dia a dia", v: natureza.custeio },
      { rotulo: "Obras e equipamentos", v: natureza.investimentos },
      { rotulo: "Pagamento de dívida", v: natureza.amortizacao },
      { rotulo: "Juros da dívida", v: natureza.juros },
      { rotulo: "Compra de imóveis e participações", v: natureza.inversoes },
    ].filter((t) => t.v > 0).sort((a, b) => b.v - a.v);
    const emCem = (v: number) => Math.round((v / natureza.total) * 100);
    // A frase: as duas fatias do dia a dia (salários e custeio), da maior para a menor, e as obras.
    const principais = [
      { frase: "salários e encargos dos servidores", v: natureza.pessoal },
      { frase: municipal || ehDF ? "serviços, materiais e contas do dia a dia" : "serviços, materiais, repasses às prefeituras e contas do dia a dia", v: natureza.custeio },
    ].sort((a, b) => b.v - a.v).concat([{ frase: "obras e equipamentos", v: natureza.investimentos }]).filter((t) => t.v > 0);
    // A resposta curta: as mesmas fatias, com nomes curtos.
    const CURTO: Record<string, string> = { "salários e encargos dos servidores": "salários", "obras e equipamentos": "obras" };
    const curtas = principais.map((t, k) => {
      const n = emCem(t.v), nome = CURTO[t.frase] ?? (municipal || ehDF ? "serviços e contas do dia a dia" : "serviços, repasses e contas do dia a dia");
      return k === 0 ? `<strong>R$ ${n} ${n === 1 ? "vai" : "vão"} para ${nome}</strong>` : `R$ ${n} para ${nome}`;
    });
    partes.push(`<section class="bloco">${curtas.length ? respostaHtml(`De cada R$ 100, ${juntar(curtas)}.`) : ""}
      <div class="texto">
        <h2 data-titulo-bloco>Com o quê gasta</h2>
        <p>${principais.length ? `De cada R$ 100 que ${quem} gastou em ${natureza.ano}, ${juntar(principais.map((t, k) => `<strong>R$ ${emCem(t.v)}</strong> ${k === 0 ? "foram " : ""}para ${t.frase}`))}` : `${municipal ? "A prefeitura" : "O governo"} não separou em que gastou em ${natureza.ano}`}.</p>
        <p class="menor"><strong>Serviços, materiais e contas do dia a dia</strong> é tudo o que ${municipal ? "a prefeitura" : "o governo"} gasta para funcionar
          e que não é salário de servidor: ${municipal
            ? "empresas contratadas (coleta de lixo, limpeza, vigilância, transporte escolar), organizações que administram hospitais e postos de saúde"
            : "empresas contratadas (limpeza, vigilância, transporte escolar, manutenção de estradas), organizações que administram hospitais"}, remédios, merenda, combustível, luz, água e aluguéis.</p>
        <p class="menor">A soma, ${moedaCurta(natureza.total)}, é maior que o total por área porque aqui entram também os pagamentos entre
          órgãos ${municipal ? "da própria prefeitura" : "do próprio governo"}, como a contribuição ao fundo de previdência dos servidores.</p>
      </div>
      ${barras(tipos.map((t, k) => ({ rotulo: t.rotulo, valor: `${moedaCurta(t.v)} · ${pct(t.v / natureza.total)}`, titulo: moedaCompleta(t.v), largura: (t.v / tipos[0].v) * 100, cor: corDaRampa(Math.min(1, k / 4)) })))}
    </section>`);
  }

  if (contas && quer("receitas")) {
    // Partes abaixo de 0,05% ficam de fora (resíduos de classificação).
    const origens = [
      { rotulo: "Arrecadação própria", dica: municipal ? "ISS, IPTU, taxas e outras receitas da prefeitura" : ehDF ? "ICMS, IPVA, ISS, IPTU e outras receitas do DF" : "ICMS, IPVA e outras receitas do estado", v: contas.propria },
      { rotulo: "Repasses da União", dica: municipal ? "FPM, SUS e outros" : "FPE, SUS e outros", v: contas.uniao },
      { rotulo: municipal ? "Repasses do governo estadual" : "Repasses de outros estados", dica: municipal ? "parte do ICMS e do IPVA, entre outros" : "", v: contas.estado },
      { rotulo: "FUNDEB", termo: "fundeb", dica: "fundo da educação básica, com dinheiro de estados, municípios e União", v: contas.fundeb },
      { rotulo: "Empréstimos", dica: "dinheiro que terá de ser devolvido", v: contas.credito },
    ].filter((o) => o.v > contas.receita * 0.0005).sort((a, b) => b.v - a.v);
    const separou = separouOrigem(contas);
    const maior = Math.max(1, ...origens.map((o) => o.v));
    const emCem = Math.round((contas.propria / contas.receita) * 100);
    const tributos = municipal
      ? ([[termoHtml("iss"), contas.iss], [termoHtml("iptu"), contas.iptu], [`${termoHtml("itbi")} (compra de imóveis)`, contas.itbi],
          ["taxas", contas.taxas], ["contribuição de iluminação pública", contas.cosip]] as [string, number][]).filter((t) => t[1] > 0).sort((a, b) => b[1] - a[1])
      : [];
    partes.push(`<section class="bloco">${respostaHtml(`Recebeu <strong>${moedaExtenso(contas.receita)}</strong> em ${contas.ano}. ${separou ? `De cada R$ 100, R$ ${emCem} ${municipal ? "ela mesma arrecadou" : "ele mesmo arrecadou"}.` : contas.propria < 0 ? "Não dá para dizer de onde veio esse dinheiro." : `${municipal ? "A prefeitura" : "O governo"} não separou de onde veio esse dinheiro.`}`)}
      <div class="texto">
        <h2 data-titulo-bloco>De onde vem o dinheiro</h2>
        <p>Em ${contas.ano}, ${quem} recebeu <strong>${moedaExtenso(contas.receita)}</strong>,
          ou ${porPessoa(contas.receita / f.pop)} por morador. ${separou ? `De cada R$ 100,
          <strong>R$ ${emCem}</strong> ${emCem === 1 ? "foi arrecadado" : "foram arrecadados"} por ${municipal ? "ela mesma" : "ele mesmo"};
          o resto veio de fora.` : semOrigemHtml(municipal, contas.propria)}</p>
        ${tributos.length ? `<p class="menor" data-dado>Direto à prefeitura, moradores e empresas pagaram ${lista.format(tributos.map(([nome, v]) => `${moedaCurta(v)} de ${nome}`))}.</p>` : ""}
        ${emendasHtml(ctx, contas.ano, contas.receita)}
      </div>
      ${!separou ? "" : barras(origens.map((o, k) => ({ rotulo: o.rotulo, termo: o.termo, dica: o.dica, valor: `${moedaCurta(o.v)} · ${pct(o.v / contas.receita)}`, titulo: moedaCompleta(o.v), largura: (o.v / maior) * 100, cor: corDaRampa(Math.min(1, k / 4)) })))}
    </section>`);

    const sobrou = contas.saldo >= 0;
    const parte = Math.abs(contas.saldo) / contas.receita;
    const maiorLado = Math.max(contas.receita, contas.despesa);
    partes.push(`<section class="bloco">
      <div class="texto">
        <h2>${sobrou ? "Sobrou" : "Faltou"} dinheiro no ano</h2>
        <p>Entraram ${moedaExtenso(contas.receita)} e os gastos comprometidos somaram ${moedaExtenso(contas.despesa)}:
          uma ${sobrou ? "sobra" : "falta"} de <strong class="marca">${moedaExtenso(Math.abs(contas.saldo))}</strong>, ${pct(parte)} da receita.</p>
        <p class="menor">${sobrou
          ? "É a conta simples do ano, não o resultado fiscal oficial: não considera dívidas antigas nem o dinheiro que já estava em caixa."
          : "Quem gasta mais do que recebe cobre a diferença com dinheiro guardado de anos anteriores ou deixando contas para o ano seguinte."}${parte > 0.3 ? " Uma diferença tão grande costuma indicar erro na declaração enviada ao Tesouro." : ""}</p>
        ${vermelhoHtml(ctx, municipal, sobrou)}
      </div>
      <ul class="barras">
        <li><span class="lb-linha"><span>Receita</span><strong class="num" title="${moedaCompleta(contas.receita)}">${moedaCurta(contas.receita)}</strong></span>
          <span class="lb-barra" style="width:${(contas.receita / maiorLado) * 100}%;background:${corDaRampa(0)}"></span></li>
        <li><span class="lb-linha"><span>Despesa <small class="so-largo">· gasto comprometido (empenhado)</small></span><strong class="num" title="${moedaCompleta(contas.despesa)}">${moedaCurta(contas.despesa)}</strong></span>
          <span class="lb-barra" style="width:${(contas.despesa / maiorLado) * 100}%;background:${corDaRampa(0.6)}"></span></li>
        <li class="saldo"><span class="lb-linha"><span>${sobrou ? "Sobrou" : "Faltou"}</span><strong class="num" title="${moedaCompleta(contas.saldo)}">${moedaCurta(Math.abs(contas.saldo))}</strong></span></li>
      </ul>
    </section>`);
  }

  if (balanco && quer("receitas")) {
    const sinal = (v: number) => (v < 0 ? `−${moedaCurta(-v)}` : moedaCurta(v));
    const semPagar = natureza && natureza.restos > 0 ? natureza.restos : Math.max(0, f.total[0] - f.total[1]);
    const linhas = [
      { rotulo: "Dinheiro em caixa", v: moedaCurta(balanco.caixa), mostra: true },
      { rotulo: `${(balanco.sobra ?? 0) >= 0 ? "Sobra" : "Falta"} acumulada`, dica: "dinheiro e aplicações menos contas de curto prazo", v: sinal(balanco.sobra ?? 0), mostra: balanco.sobra !== null },
      { rotulo: "A mesma conta um ano antes", v: sinal(balanco.sobraAntes ?? 0), mostra: balanco.sobraAntes !== null },
      { rotulo: "Gasto do ano que ficou sem pagar", v: moedaCurta(semPagar), mostra: semPagar > 0 },
      { rotulo: "Dívida com empréstimos e financiamentos", v: moedaCurta(balanco.emprestimos), mostra: balanco.emprestimos > 0 },
      { rotulo: "Compromissos de longo prazo", dica: "em geral, aposentadorias futuras dos servidores", v: moedaCurta(balanco.provisoes), mostra: balanco.provisoes > 0 },
    ].filter((l) => l.mostra);
    partes.push(`<section class="bloco">
      <div class="texto">
        <h2>O que tinha e o que devia</h2>
        <p>Em 31 de dezembro de ${balanco.ano}, ${quem} tinha <strong>${moedaExtenso(balanco.caixa)}</strong> em caixa
          ${balanco.emprestimos > 0 ? `e devia <strong>${moedaExtenso(balanco.emprestimos)}</strong> em empréstimos e financiamentos.` : "e não declarou dívida com empréstimos."}</p>
        <p class="menor">Números do ${termoHtml("balanco-patrimonial", "balanço patrimonial")}, o retrato do fim do ano. A sobra acumulada é o que explica como
          um governo consegue gastar mais do que recebe num ano: ele usa o que guardou nos anteriores.
          Aqui a dívida é só a de empréstimos e financiamentos; a dívida da Lei de Responsabilidade Fiscal, mais abaixo,
          soma também precatórios e parcelamentos e desconta o dinheiro em caixa, por isso dá outro número.</p>
      </div>
      <ul class="linhas">${linhas.map((l) => `<li><span>${esc(l.rotulo)}${l.dica ? `<small class="so-largo"> · ${esc(l.dica)}</small>` : ""}</span><strong class="num">${l.v}</strong></li>`).join("")}</ul>
    </section>`);
  }

  if (inss && quer("inss")) {
    const partesInss = ([["Aposentadorias", inss.aposentadorias], ["Pensões por morte", inss.pensoes],
      ["Auxílios e outros benefícios", inss.total - inss.aposentadorias - inss.pensoes]] as [string, number][]).filter((p) => p[1] > 0);
    const frente = f.total[0] ? inss.total / f.total[0] : null;
    partes.push(`<section class="bloco">${respostaHtml(`<strong>${moedaExtenso(inss.total)}</strong> em aposentadorias, pensões e auxílios em ${inss.ano}, ou ${porPessoa(inss.total / f.pop)} por morador.`)}
      <div class="texto">
        <h2 data-titulo-bloco>O que chega direto às pessoas</h2>
        <p>Além do que ${quem} gasta, o governo federal paga aposentadorias, pensões e auxílios do INSS direto a quem tem direito.
          Em ${inss.ano}, foram <strong>${moedaExtenso(inss.total)}</strong> ${esc(ctx.onde)}, ou ${porPessoa(inss.total / f.pop)} por morador.${frente === null ? "" : frente >= 1
            ? ` É mais do que todo o gasto ${deQuem} no ano.` : ` Equivale a ${pct(frente)} de todo o gasto ${deQuem} no ano.`}</p>
        <p class="menor">Valor líquido pago pelas agências do INSS ${municipal ? "da cidade" : ehDF ? "do Distrito Federal" : "do estado"}; quem recebe numa agência de outro lugar
          conta lá. Não inclui BPC nem Bolsa Família.</p>
      </div>
      ${barras(partesInss.map(([nome, v], k) => ({ rotulo: nome, valor: `${moedaCurta(v)} · ${pct(v / inss.total)}`, titulo: moedaCompleta(v), largura: (v / partesInss[0][1]) * 100, cor: corDaRampa(Math.min(1, k / 3)) })))}
    </section>`);
  }

  const fonteInss = "INSS pelo Ministério da Previdência Social (Estatísticas Municipais)";
  if (partes.length && quais === "inss") {
    partes.push(`<p class="fonte">Fonte: ${fonteInss}.</p>`);
  } else if (partes.length && quais !== "natureza") {
    const id = ehDF ? "e53" : `${ctx.esfera === "mun" ? "c" : "e"}${ctx.ibge}`;
    const comInss = inss && quais === "tudo";
    partes.push(`<p class="fonte"><a href="/mapa/#${id}-a${ctx.ano}-saldo">Ver no mapa</a>: impostos pagos, repasses federais, comparação com ${municipal ? "cidades parecidas" : "outros estados"} e outros anos.
      Fontes: ${contas || natureza || balanco ? `contas declaradas ao Tesouro Nacional (DCA, Anexos I-C, I-D e I-AB)${comInss ? "; " : ""}` : ""}${comInss ? fonteInss : ""}.</p>`);
  }
  return recolherMetodo(partes.join("\n"));
}
