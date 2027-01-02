// O que muda no texto da página da cidade para ela virar uma tela por pergunta: a palavra técnica é explicada em cada tela (na página, só na primeira
// vez), e some o que manda a pessoa a um lugar que só existe no site. Os números não mudam.
import { semMarcas } from "../src/texto.js";
import { maiuscula } from "./areas.mjs";
import { nomeSemCpf } from "./cpf.mjs";

const TROCAS = [
  ["que no resto da página chamamos de", "que aqui chamamos de"], ["“Como lemos este número”", "“De onde vem este número”"], [/ \(veja a camada ["“]Dinheiro federal["”] do mapa\)/g, ""],
  [/\bmediana das cidades parecidas/g, "cidade do meio das parecidas"], ["na conta da LRF", "na conta da Lei de Responsabilidade Fiscal"], [/\bo o maior salário/g, "o maior salário"], [/\bo 1º menor salário/g, "o menor salário"], [/\b(abaixo|acima) da da região/g, "$1 da região"],
  ["dos outros cartões", "das outras perguntas"], ["Este cartão é contexto", "Esta pergunta é só contexto"], ["estão no cartão das emendas parlamentares", "estão em <r #/p/emendas>emendas parlamentares</r>"],
  [" O que esta conta não diz. ", " "], [" O que esta conta não diz · O Brasil todo.", ""], ["nenhum nome sai desta página", "nenhum nome aparece aqui"], ["esta página não calcula", "não calculamos aqui"], [/ ?O nome de cada fornecedor leva aos contratos dele no [^.]*\./g, ""],
  ["ficam de fora.O valor", "ficam de fora. O valor"], ["Pede captcha", "Pede prova de que não é robô"], ["pede captcha", "pede para provar que você não é um robô"], ["Barreira (captcha,", "Barreira (prova de que não é robô,"],
  [/[ÂÃ][\u00a1-\u00bf]/g, (m) => Buffer.from(m, "latin1").toString()],   // "SÃ£o" → "São"
  // Letra que veio como código no texto do órgão ("&#807;", "&amp;"); a de uso particular (um marcador do Word) não tem desenho.
  [/^(?:&lt;|<)(?=\d[\d.,]*%? [a-z])/g, "Menos de "], [/(?:&lt;|<)(?=\d)/g, "menos de "], ["&amp;", "&"], ["&quot;", '"'], ["&nbsp;", " "], ["&lt;", "<"], ["&gt;", ">"], [/&#(\d+);/g, (_, n) => ((n >= 57344 && n <= 63743) || n >= 983040 ? "" : String.fromCodePoint(n))],
];
const trocar = (t) => TROCAS.reduce((s, [de, para]) => s.replaceAll(de, para), t);
/** O título de um pedaço da página que aqui ficou sozinho: não há letra na tela. */
const SOBRA = "Fora da letra, por enquanto";
/** As listas de quem recebeu (nome ou texto pequeno): nas outras, o número do fim é o de um convênio ou de uma obra. */
const DE_QUEM = ["pagamentos", "sem-licitacao", "origem", "destino-saude", "destino-educacao", "emendas-pagou", "estado-aqui"];
export const emTudo = (v, f) => (typeof v === "string" ? f(v) : Array.isArray(v) ? v.map((x) => emTudo(x, f)) : v && typeof v === "object" ? Object.fromEntries(Object.entries(v).map(([k, x]) => [k, emTudo(x, f)])) : v);

const TERMOS = [["mediana", /\bmediana\b/i], ["receita-corrente-liquida", /\breceita corrente líquida\b/i], ["empenho", /\bempenhos?\b/i], ["lrf", /\bLei de Responsabilidade Fiscal\b/]];
export const EXPLICADOS = TERMOS.map(([slug]) => slug);
/** Os campos que a tela mostra com as marcas (rico, em src/pecas.js); os outros são nomes, sem lugar para tocar. */
const COM_MARCAS = { p: ["x"], aviso: ["x"], medida: ["s", "fato", "nota"], anos: ["s"], portal: ["x", "nota"], pontos: ["l"] }, DA_LINHA = { lista: ["s"], numeros: ["s"], conta: ["s"] };
/** A primeira vez de cada palavra técnica na pergunta ganha a explicação, se a página já não deu. */
function explicar(q) {
  for (const [slug, palavra] of TERMOS) {
    if (JSON.stringify([q.r, q.b]).includes(`<g ${slug}>`)) continue;
    let feito = false;
    const marcar = (t) => {
      if (feito || typeof t !== "string") return t;
      return t.split(/(<[^<>]*>)/).map((p) => (feito || p.startsWith("<") ? p : p.replace(palavra, (m) => { feito = true; return `<g ${slug}>${m}</g>`; }))).join("");
    };
    const campos = (o, quais) => quais.forEach((k) => { if (typeof o[k] === "string") o[k] = marcar(o[k]); else if (Array.isArray(o[k])) o[k] = o[k].map(marcar); });
    q.r = q.r.map(marcar);
    for (const b of q.b) { campos(b, COM_MARCAS[b.t] ?? []); if (DA_LINHA[b.t]) b.l.forEach((l) => campos(l, DA_LINHA[b.t])); }
  }
}
const lido = (t) => { const m = /^R\$\u00a0([\d.]+)(,\d+)?$/.exec(t ?? ""); return m ? Number(m[1].replace(/\./g, "") + (m[2] ?? "").replace(",", ".")) : null; };
/** A diferença é a dos dois números da tela, que a pessoa consegue refazer: 1.819 menos 1.421 dá 398, e não 397. */
function diferenca(b) {
  if (b.t !== "medida" || !/^R\$\u00a0[\d.,]+ a (mais|menos) por morador$/.test(b.nota ?? "") || b.l?.length !== 2) return;
  const [a, p] = b.l.map((l) => lido(l[1]));
  if (a === null || p === null || a === p) return;
  const casas = Number.isInteger(a) && Number.isInteger(p) ? 0 : 2;
  b.nota = `R$\u00a0${new Intl.NumberFormat("pt-BR", { minimumFractionDigits: casas, maximumFractionDigits: casas }).format(Math.abs(a - p))} a ${a > p ? "mais" : "menos"} por morador`;
}
/** A resposta curta das listas, quando a primeira frase da página usa termo técnico ou não responde à pergunta. */
function resumir(q) {
  const parte = () => /^([\d.,]+)%$/.exec(q.b.find((b) => b.t === "medida" && b.l)?.l[0][1] ?? "")?.[1];
  if (q.id === "pessoal" && parte()) q.c = `De cada R$\u00a0100 que entram, R$\u00a0${Math.round(Number(parte().replace(/\./g, "").replace(",", ".")))} vão para pessoal. O máximo da lei é R$\u00a0${(q.b.find((b) => b.l?.some(([n]) => n === "Limite"))?.l.find(([n]) => n === "Limite")[1] ?? "54%").replace("%", "")}`;
  // Aqui a resposta vem antes da explicação: primeiro quanto a cidade recebeu.
  if (q.id === "emendas-apoio" && q.r[0]) q.r[0] = q.r[0].replace(/^(As comissões da Câmara e do Senado) (também escolhem [^.]+\.) (Em \d{4}, .+? recebeu <b>[^<]+<\/b>) assim(?=[.,])(.*)$/, (_, quem, oque, quanto, resto) => `${quanto} d${quem.replace("As", "as")}${resto} Elas ${oque}`);
  const { x, quem = [] } = q.b.find((b) => b.t === "portal") ?? {}, com = quem.filter((k) => /^[A-D]/.test(k.l));
  const o = (k) => ({ Governo: "o governo", Prefeitura: "a Prefeitura", "Câmara": "a Câmara", Assembleia: "a Assembleia", "Câmara Legislativa": "a Câmara Legislativa" })[k.n];
  // A pergunta é sobre os dois: o "sim" de um só não pode parecer o dos dois.
  if (x && quem.length === 2 && com.length === 1 && quem.every(o) && /^[AO] \S+( Legislativa)? entrega bem/.test(x)) q.c = `${maiuscula(o(com[0]))} mostra; ${o(quem.find((k) => k !== com[0]))} ainda está sem nota`;
  else if (x) q.c = x.split(/(?<=\.) /)[0].replace(/\.$/, "").replace(/^A Prefeitura e a Câmara entregam bem/, "Sim, a Prefeitura e a Câmara mostram").replace(/^A (Prefeitura|Câmara) entrega bem/, "Sim, a $1 mostra").replace(/^O Governo e a Assembleia entregam bem/, "Sim, o governo e a Assembleia mostram").replace(/^O Governo entrega bem/, "Sim, o governo mostra").replace(/^A Assembleia entrega bem/, "A Assembleia mostra").replace("entregam só em parte", "mostram só uma parte").replace("entrega só em parte", "mostra só uma parte");
}
export function lapidar(dados) {
  const d = emTudo(dados, trocar);
  for (const q of Object.values(d.perguntas)) {
    q.b = q.b.filter((b) => b.t !== "rotulo" || b.x !== SOBRA);
    for (const b of q.b) { diferenca(b); if (b.t === "lista" && DE_QUEM.includes(q.id)) for (const l of b.l) for (const k of ["n", "s"]) if (l[k]) l[k] = l[k].split(" · ").map(nomeSemCpf).filter(Boolean).join(" · "); }
    explicar(q); resumir(q);
  }
  return d;
}

/** As perguntas que saem das contas da prefeitura, e as que não dizem de que ano é o dinheiro. */
const DAS_CONTAS = ["prefeitura", "para-onde", "de-onde", "areas", "com-o-que", "receitas", "dentro-saude", "dentro-educacao", "saude", "educacao", "ruas", "imposto"], SEM_ANO = ["para-onde", "de-onde", "saude", "educacao", "ruas"];
/** O que não dá para concluir de uma conta que pode estar errada. */
const CONCLUSOES = [
  [/\. A prefeitura usou dinheiro guardado ou deixou contas para o ano seguinte/g, ""], [/(<b>(?:sobraram|faltaram) [^<]*<\/b>), [\d.,]+% da receita/g, "$1"], [/, [\d.,]+% do que ela recebeu/g, ""],
  [/ Isso fica (?:[\d.,]+% (?:acima|abaixo)|perto) da (.+?) \((R\$[^)]+)\), (que aqui chamamos de cidades parecidas)\./g, " A $1, $3, é de $2."], [/ (?:Equivale a [\d.,]+% de|É mais do que) todo o gasto da prefeitura[^.]* no ano\./g, ""],
];
/** No site, o aviso do alto da página vale para tudo o que vem embaixo. Aqui cada pergunta é uma tela: a que sai das contas leva o aviso junto.
 *  `errados`: os anos em que a conta entregue pode estar errada; `semEntregar`: a frase das contas mais novas que faltam (avisosDasContas, em areas.mjs). */
export function duvidar(perguntas, ano, errados, semEntregar = "") {
  const errado = errados.has(ano);
  for (const q of Object.values(perguntas)) {
    if (/não fecham/.test(semEntregar)) for (const b of q.b) if (b.t === "aviso") b.x = b.x.replace(/^A prefeitura não entregou ao Tesouro as contas de [^.]*\./, semEntregar);   // entregou, com valores impossíveis
    const conclui = (t) => (errado ? CONCLUSOES.reduce((s, [de, para]) => s.replace(de, para), t) : t).replace(/ O gasto comprometido (?:(?:subiu|caiu) [\d.,]+% em relação a|ficou quase igual ao de) (\d{4})\./g, (m, antes) => (errado || errados.has(Number(antes)) ? "" : m));
    if (errado && q.id === "imposto") for (const b of q.b) if (b.t === "conta") b.l = b.l.filter((l) => !["Diferença", "Voltou a mais"].includes(l.n));   // quem ganhou e quem perdeu também sairia dessa conta
    if (q.id === "estado-aqui") q.r = q.r.map((t) => (errados.has(Number(/Em (\d{4})/.exec(t)?.[1])) ? t.replace(/ A prefeitura gastou R\$[^.]* no mesmo ano\./, "") : t));
    if (DAS_CONTAS.includes(q.id) || q.id === "beneficios") { q.r = emTudo(q.r, conclui); q.b = emTudo(q.b, conclui); }
    if (["saude", "educacao", "ruas"].includes(q.id) && !/de cada R\$/.test(q.r[0]) && !q.b.some((b) => /^Gasto por morador/.test(b.n))) continue;   // sem dinheiro na tela, o aviso pareceria das vacinas
    const x = [errado && DAS_CONTAS.includes(q.id) ? `Os números de ${ano} podem estar errados na conta que a prefeitura entregou. <r #/p/avisos>Veja o motivo</r>` : "", semEntregar && SEM_ANO.includes(q.id) ? `O dinheiro aqui é o de ${ano}. ${semEntregar}` : ""].filter(Boolean).join(" ");
    if (x) q.b = [{ t: "aviso", x }, ...q.b.filter((b) => b.t !== "aviso" || !/podem estar errados nas contas/.test(b.x))];
  }
  return perguntas;
}
/** As mesmas partes de R$ 100 em duas telas, com o mesmo número: o da pilha e o de "De onde vem o dinheiro?", que somam 100. */
export function igualar(perguntas, saudeEducacao) {
  const { areas, receitas } = perguntas, vem = new Map(perguntas["de-onde"]?.b.find((b) => b.t === "riscos")?.l.map((l) => [l.n, l.v]));
  if (areas && saudeEducacao !== undefined) areas.r = areas.r.map((t) => t.replace(/(Saúde e educação levam R\$\u00a0)\d+/, `$1${saudeEducacao}`));
  if (!receitas || !vem.size) return;
  const dela = vem.get("Impostos e taxas da cidade");
  if (dela) receitas.r = receitas.r.map((t) => t.replace(/<b>R\$\u00a0\d+<\/b>(?= ela mesma arrecadou)/, `<b>${dela}</b>`));
  for (const b of receitas.b) if (b.t === "lista") for (const l of b.l) { const v = vem.get(NO_DE_ONDE[semMarcas(l.n)]); if (v && l.s) l.s = l.s.replace(/^R\$\u00a0\d+(?= de cada R\$)/, v); }
}
const NO_DE_ONDE = { "Ela mesma arrecadou": "Impostos e taxas da cidade", "Da União": "Governo federal", "Do governo do estado": "Governo do estado", "Do Fundeb": "Fundo da educação", "Empréstimos": "Empréstimos" };
