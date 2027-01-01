// Funções de texto, sem nada da tela: dá para testar sozinho (teste/texto.test.js).
const TROCA = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };

export const escapar = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => TROCA[c]);
export const simples = (s) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();

/** A primeira frase, com as marcas. O ponto de "art. 37", de "Dr. João" e de "R$ 1.242" não acaba a frase. */
export function primeiraFrase(t) {
  const m = /^(.*?[.!?](?:<\/b>)?)\s+(?=[<“"(]?[A-ZÀ-Ú0-9])/.exec(t.replace(/\b(arts?|Dr|Dra|Sr|Sra|Prof|Cia|n)\. /g, "$1.\u0001"));
  return m ? m[1].replace(/\u0001/g, " ") : t;
}
/** O texto dos arquivos traz quatro marcas (scripts/converter.mjs): negrito, página de fora, palavra explicada e outra tela daqui. O resto sai escapado.
 *  `tem` diz se a outra tela existe neste lugar, com o endereço dela nele (o estado tem o seu); se não existe, fica só o texto. A palavra explicada não é um <button>, que o navegador separa da vírgula. */
export function rico(t, tem = () => true) {
  const abertas = [];
  return String(t ?? "").split(/(<\/?[bagr](?: [^<>]*)?>)/).map((p) => {
    const m = /^<(\/?)([bagr])(?: (.*))?>$/.exec(p);
    if (!m) return escapar(p);
    const [, fecha, marca, onde = ""] = m;
    if (fecha) return abertas.pop() ?? "";
    const url = marca === "a" && /^href="(https?:[^"]+)"$/.exec(onde)?.[1], tela = marca === "r" && /^#\/[\w/-]+$/.test(onde) && tem(onde);
    const [abre, fim] = marca === "b" ? ["<b>", "</b>"] : url ? [`<a href="${escapar(url)}">`, "</a>"] : tela ? [`<a href="${tela === true ? onde : escapar(tela)}">`, "</a>"] : marca === "g" && /^[\w-]+$/.test(onde) ? [`<span role="button" tabindex="0" class="termo" data-termo="${onde}">`, "</span>"] : ["", ""];
    abertas.push(fim);
    return abre;
  }).join("");
}
/** Só as quatro marcas saem: o "<" de "<0,01%" é do número. */
export const semMarcas = (t) => t.replace(/<\/?[bagr](?: [^<>]*)?>/g, "");
/** A resposta de uma pergunta em uma frase, para as listas de perguntas. */
export function curta(q) {
  if (q.c) return q.c;
  const b = q.b.find((x) => ["p", "portal"].includes(x.t) || (x.t === "medida" && x.l) || x.t === "destaques");
  if (!q.r[0] && b?.t === "destaques") { const titulos = semMarcas(b.l.map(([t]) => t).join(". ")); if (titulos.length <= 120) return titulos; }
  const de = q.r[0] ?? (b?.t === "medida" ? `${b.n ? `${b.n}: ` : ""}${b.l[0][1]}` : b?.t === "destaques" ? b.l[0][0] : b?.x) ?? "", frase = primeiraFrase(de), dita = semMarcas(frase);
  // "Sim", "Pouco" e "Por dois motivos", sozinhos, não dizem nada numa lista: vai a frase seguinte também, se couber.
  const mais = dita.length <= 24 && !/\d/.test(dita) ? semMarcas(primeiraFrase(de.slice(frase.length).trim())) : "", junta = mais && (dita.length + mais.length <= 150 || /^(?:Sim|Não)\.$/.test(dita));
  return (junta ? `${dita} ${mais}` : dita).replace(/[:.]$/, "");
}

/** O que não conta numa busca: "coleta de lixo" acha o que tem "coleta" e "lixo". */
const MIUDAS = new Set("de do da dos das em no na nos nas e o a os as".split(" "));
/** "médicos" acha "médico", "hospital" acha "hospitais": a outra forma da palavra, inteira. */
const FORMAS = [[/[oa]es$/, "ao"], [/([ao])is$/, "$1l"], [/eis$/, "el"], [/ns$/, "m"], [/([rsz])es$/, "$1"], [/s$/, ""], [/ao$/, "oes"], [/l$/, "is"], [/m$/, "ns"]];
/** O texto pronto para a busca, com um espaço em volta de cada palavra. */
export const paraBusca = (t) => ` ${simples(t)} `;
/** De "coleta de lixo" para uma função que diz se um texto (paraBusca) tem todas as palavras, cada uma no começo de uma palavra dele; null se não há o que procurar. */
export function buscador(busca) {
  const todas = simples(busca).split(" ").filter(Boolean), uteis = todas.filter((p) => !MIUDAS.has(p));
  const formas = (uteis.length ? uteis : todas).map((p) => [` ${p}`, ...(p.length > 3 ? FORMAS.flatMap(([de, para]) => (de.test(p) ? [` ${p.replace(de, para)} `] : [])) : [])]);
  return formas.length ? (t) => formas.every((f) => f.some((p) => t.includes(p))) : null;
}

/** As cidades com o nome exato; depois as que começam com o que a pessoa escreveu; depois as que têm as palavras dele. O estado pode vir junto ("bom jesus rs").
 *  A lista já vem da maior para a menor. */
const nomes = new WeakMap();
export function procurar(cidades, busca, quantas = 6) {
  const b = simples(busca), tem = buscador(busca), achadas = [[], [], []];
  if (!tem) return [];
  if (!nomes.has(cidades)) nomes.set(cidades, cidades.map(([nome, uf]) => [simples(nome), paraBusca(`${nome} ${uf}`)]));
  nomes.get(cidades).forEach(([n, comUf], i) => { const k = n === b || comUf === ` ${b} ` ? 0 : comUf.startsWith(` ${b}`) ? 1 : tem(comUf) ? 2 : -1; if (k >= 0) achadas[k].push(cidades[i]); });
  return achadas.flat().slice(0, quantas);
}

/** O nome de cada estado. */
export const UFS = { AC: "Acre", AL: "Alagoas", AM: "Amazonas", AP: "Amapá", BA: "Bahia", CE: "Ceará", DF: "Distrito Federal", ES: "Espírito Santo", GO: "Goiás", MA: "Maranhão", MG: "Minas Gerais", MS: "Mato Grosso do Sul", MT: "Mato Grosso", PA: "Pará", PB: "Paraíba", PE: "Pernambuco", PI: "Piauí", PR: "Paraná", RJ: "Rio de Janeiro", RN: "Rio Grande do Norte", RO: "Rondônia", RR: "Roraima", RS: "Rio Grande do Sul", SC: "Santa Catarina", SE: "Sergipe", SP: "São Paulo", TO: "Tocantins" };
/** "de Uberlândia", mas "do Rio de Janeiro"; "em" e o nome sozinho seguem a mesma regra. */
const ARTIGO = new Set(["Rio de Janeiro"]);
export const deCidade = (n) => (ARTIGO.has(n) ? `do ${n}` : `de ${n}`);
export const emCidade = (n) => (ARTIGO.has(n) ? `no ${n}` : `em ${n}`);
export const aCidade = (n) => (ARTIGO.has(n) ? `o ${n}` : n);
/** "R$ 70,4 mi", como o site escreve (site/src/lib/formato.ts). */
const nf = (c) => new Intl.NumberFormat("pt-BR", { minimumFractionDigits: c, maximumFractionDigits: c });
const nf0 = nf(0), nf1 = nf(1);
export const moeda = (v) => `R$\u00a0${v >= 1e9 ? `${nf1.format(v / 1e9)}\u00a0bi` : v >= 1e6 ? `${nf1.format(v / 1e6)}\u00a0mi` : v >= 1e3 ? `${nf0.format(v / 1e3)}\u00a0mil` : nf0.format(v)}`;
/** Só o que a pessoa lê num pedaço de resposta, para a busca: sem os nomes dos campos, os endereços e as cores. */
const ESCONDIDOS = new Set(["t", "lado", "ir", "cor", "u", "ut", "url", "quais"]);
export const visivel = (v) => (typeof v === "string" ? semMarcas(v) : Array.isArray(v) ? v.map(visivel).join(" ") : v && typeof v === "object" ? Object.entries(v).map(([k, x]) => (ESCONDIDOS.has(k) && !Array.isArray(x) ? "" : visivel(x))).join(" ") : "");

// ---- O número grande e a frase ----
// "De cada 100 bebês, 92 estão com as vacinas em dia." vira 92 em letra grande, com "de cada 100 bebês estão com as vacinas em dia" ao lado. Vale para as
// frases de scripts/areas.mjs e para as da página da cidade. A frase que não cabe em nenhum molde aparece inteira.
const N = String.raw`((?:R\$\s)?\d+(?:\.\d{3})*(?:,\d+)?%?(?:\s(?:milh(?:ão|ões)|bilh(?:ão|ões)|trilh(?:ão|ões)|mil|mi|bi|tri)(?![a-zà-ú]))?)`;
const minuscula = (t) => t.charAt(0).toLowerCase() + t.slice(1), no = (quando) => (dentro, resto) => {
  const t = [dentro, resto].filter(Boolean).join("").replace(/[.:]$/, "");
  if (t.startsWith(",")) return `${quando}${t}`;                                           // "em 2024, ou R$ 2.043 por morador"
  return /^[^:]+: /.test(t) ? t.replace(": ", ` ${quando}: `) : `${t}, ${quando}`;          // antes dos dois pontos, para o ano não cair na segunda parte
};
const GASTOU = "(A prefeitura gasta|O estado gasta|O governo do DF gasta|A Câmara de Vereadores custa)", comQue = (quem, com = "") => (quem.startsWith("A Câmara") ? " com a Câmara de Vereadores" : com);
const MOLDES = [
  // scripts/areas.mjs
  [`^${GASTOU} ${N} (a mais|a menos) por morador no ano( com [^.]*?)?(?: do que [^.]*)?\\.`, (quem, n, quanto, com) => [`${n} ${quanto}`, `${comQue(quem, com).trim()}, por morador no ano, do que ${quem === "O estado gasta" ? "nos outros estados" : "nas cidades parecidas"}`.replace(/^, (.*?),/, "$1")]],
  [`^${GASTOU} ${N} (por morador no ano)(.*)$`, (quem, n, t, com) => [n, `${t}${comQue(quem, com)}`]],
  [`^Dos ${N}, ${N} (vão .*)$`, (de, n, t) => [n, `dos ${de} ${t}`]],
  [`^A prefeitura tem ${N} (escolas?)(.*)$`, (n, o, t) => [n, `${o} da prefeitura${t}`]],
  [`^A prefeitura mantém ${N} (lugar(?:es)? de atendimento)`, (n, o) => [n, `${o} da prefeitura`]],
  [`^(Do \\dº ao \\dº ano), (a nota das escolas .*) é ${N}\\.$`, (etapa, nota, n) => [n, `é ${nota}, ${minuscula(etapa)}`]],
  [`^Aqui se vive ${N} anos, em média`, (n) => [`${n} anos`, "é quanto se vive aqui, em média"]],
  [`^(Para cada [^,]*), há ${N} (.*)$`, (cada, n, t) => [n, `${t.replace(/\.$/, "")} ${minuscula(cada)}`]],
  [`^(Dos \\d tipos de lugar de cultura), há ${N} (.*)$`, (dos, n, t) => [n, `${minuscula(dos)}, ${t}`]],
  [`^A cidade perde por ano vegetação nativa em ${N} da sua área`, (n) => [n, "da área da cidade perde vegetação nativa por ano"]],
  [`^O fogo queima por ano ${N} da área da cidade`, (n) => [n, "da área da cidade queima por ano"]],
  [`^(De cada [^,<]*), o posto poderia evitar ${N}`, (de, n) => [n, `${minuscula(de)} o posto poderia evitar`]],
  [`^Na parte urbana, (de cada [^,<]*), ${N} (.*)$`, (de, n, t) => [n, `${de} ${t.replace(/\.$/, "")}, na parte urbana`]],
  // a página da cidade
  [`^(De cada [^,<]*), <b>${N} ([^<]*)</b>(.*)$`, (de, n, dentro, t) => [n, `${minuscula(de)} ${dentro}${t}`]],
  [`^(De cada [^,<]*), a prefeitura gastou ${N} (.*)$`, (de, n, t) => [n, `${minuscula(de)} a prefeitura gastou ${t}`]],
  [`^(De cada [^,<]*), ${N} (.*)$`, (de, n, t) => [n, `${minuscula(de)} ${t}`]],
  [`^<b>${N}(?: ([^<]*))?</b>(.*)$`, (n, dentro, t) => [n, `${dentro ?? ""}${t}`]],
  [`^Em (\\d{4}), <b>${N}(?: ([^<]*))?</b>(.*)$`, (ano, n, dentro, t) => [n, no(`em ${ano}`)(dentro, t)]],
  [`^Em (\\d{4}), (?!foi |foram )([^<,:]{3,70})(?<! de| com) <b>${N}</b>(.*)$`, (ano, quem, n, t) => (/ só$/.test(quem) ? [`só ${n}`, `foi o que ${quem.slice(0, -3)} em ${ano}${t}`] : [n, `foi o que ${quem} em ${ano}${t}`])],
  [`^No Censo de (\\d{4}), <b>${N}(?: ([^<]*))?</b>(.*)$`, (ano, n, dentro, t) => [n, no(`no Censo de ${ano}`)(dentro, t)]],
  [`^Cada vereador recebe <b>${N} ([^<]*)</b>(.*)$`, (n, dentro, t) => [n, `${dentro} para cada vereador${t}`]],
  [`^No fim de (\\d{4}), (?:(o governo) )?devia <b>${N}</b>(.*)$`, (ano, quem, n, t) => [n, `é o que ${quem ?? "a prefeitura"} devia no fim de ${ano}${t}`]],
  [`^De (\\d{4}) a (\\d{4}), o gasto (cresceu|caiu) <b>${N}</b>(.*)$`, (de, ate, oque, n, t) => [n, `foi quanto o gasto ${oque}${t.replace(/\.$/, "")}, de ${de} a ${ate}`]],
  [`^Dos ${N} pagos em (\\d{4}), <b>${N} ([^<]*)</b>(.*)$`, (de, ano, n, dentro, t) => [n, `dos ${de} pagos em ${ano} ${dentro}${t}`]],
  ["^Nas contas de (\\d{4}), <b>nota ([A-D])</b>: (.*)$", (ano, l, t) => [`Nota ${l}`, `nas contas de ${ano}: ${t}`]],
  ["^Na avaliação de (\\d{4}), <b>nota ([A-D]\\+?)</b>: (.*)$", (ano, l, t) => [`Nota ${l}`, `na avaliação de ${ano}: ${t}`]],
  [`^(.+) tem <b>${N}</b> no IBDM, (.*)$`, (quem, n, t) => [n, `é o que ${quem} tem no IBDM, ${t}`]],
].map(([re, fazer]) => [new RegExp(re), fazer]);
/** De uma frase para [número, resto da frase]; null se ela não tem um número para pôr na frente. */
export function numeroEFrase(frase) {
  const certa = String(frase ?? "").trim();
  for (const [re, fazer] of MOLDES) { const m = re.exec(certa); if (m) { const [n, t] = fazer(...m.slice(1)); return t.trim() ? [n, t.trim().replace(/^[,:]\s*/, "").replace(/\.$/, "")] : null; } }
  return null;
}

// ---- Os valores em dinheiro ----
const numero = (v, casas = 0) => new Intl.NumberFormat("pt-BR", { maximumFractionDigits: casas }).format(v), E = "\u00a0";
/** Com uma casa até 9,9 e sem nenhuma dali para cima: "2,3 bilhões", "43 bilhões". */
const grande = (v, nomes) => { for (const [n, um, muitos] of nomes) if (v >= n * .9995) { const q = v / n; return `${numero(q, q < 9.95 ? 1 : 0)}${E}${q < 1.95 ? um : muitos}`; } return null; };
/** Um valor em reais, como se fala: "R$ 2,3 bilhões", "R$ 476 milhões", "R$ 85 mil". */
export const emReais = (v) => `R$${E}${grande(v, [[1e12, "trilhão", "trilhões"], [1e9, "bilhão", "bilhões"], [1e6, "milhão", "milhões"]]) ?? (v >= 1e4 ? `${numero(v / 1e3)}${E}mil` : numero(v))}`;
/** O mesmo valor, que pode ir para duas linhas antes de "milhões", onde há pouco lugar. */
export const emDuasLinhas = (v) => v.replace(/[\s\u00a0](?=(?:mil|milhão|milhões|bilhão|bilhões|trilhão|trilhões)$)/, " ");
