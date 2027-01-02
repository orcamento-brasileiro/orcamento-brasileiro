// Entende o que a pessoa escreveu ou ditou: de que lugar ela fala, de que ano, e qual das telas e ações da lista fechada (sabe.js) ela quer. Tudo no aparelho, sem internet. Não escreve
// resposta nenhuma: devolve um código, e quem mostra o número é a tela (ajudante.js). O modelo é uma tabela de pesos por pedaço de palavra, feita por scripts/ajudante.mjs com frases de exemplo.
import { paraBusca, simples, UFS } from "./texto.js";

const LIGA = new Set("em de do da no na para pra pro a o e prefeitura cidade municipio sobre la ver abrir mudar trocar".split(" "));
/** Siglas que também são palavras: escritas em minúscula, só valem logo depois do nome de uma cidade. */
const PALAVRA = new Set(["se", "to", "ma", "pa", "al", "es", "am", "ac", "go", "ap", "pi", "pe", "ce", "ro"]);
/** As que valem sozinhas no começo ou no fim da frase ("mg tem dinheiro?"); "mt" no fim costuma ser "muito". */
const SOLTA = new Set(["MG", "SP", "RJ", "RS", "SC", "PR", "BA", "DF"]);
/** Como as pessoas chamam alguns lugares. */
const APELIDOS = { bh: "belo horizonte", beaga: "belo horizonte", sampa: "sao paulo", floripa: "florianopolis", poa: "porto alegre", udi: "uberlandia", jampa: "joao pessoa", bsb: "brasilia" };
const ESTADOS = [...Object.entries(UFS), ["MG", "Minas"], ["RS", "Rio Grande"]].map(([uf, nome]) => [simples(nome).split(" "), uf]).sort((a, b) => b[0].length - a[0].length);
const igual = (t, i, nome) => nome.every((p, k) => t[i + k] === p);

/** A distância entre duas palavras, contando a troca de duas letras vizinhas como um erro só; para em `max`. */
export function distancia(a, b, max = 2) {
  if (Math.abs(a.length - b.length) > max) return max + 1;
  let antes = [], linha = Array.from({ length: b.length + 1 }, (_, k) => k);
  for (let i = 1; i <= a.length; i++) {
    const nova = [i];
    for (let j = 1; j <= b.length; j++) {
      nova[j] = Math.min(linha[j] + 1, nova[j - 1] + 1, linha[j - 1] + (a[i - 1] !== b[j - 1]));
      if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) nova[j] = Math.min(nova[j], antes[j - 2] + 1);
    }
    if (Math.min(...nova) > max) return max + 1;
    [antes, linha] = [linha, nova];
  }
  return linha[b.length];
}

/** As cidades por nome: {nome simples: [as que têm esse nome, da maior para a menor]}. */
const indices = new WeakMap();
function indice(cidades) {
  if (!indices.has(cidades)) { const m = new Map(); cidades.forEach((c, i) => { const n = simples(c[0]); m.set(n, [...(m.get(n) ?? []), { nome: c[0], uf: c[1], ibge: c[2], vez: i }]); }); indices.set(cidades, m); }
  return indices.get(cidades);
}
/** O lugar de que a frase fala: {lugar: "cidade" | "estado" | "brasil" | "outra" | "uf" | "duvida" | null, cidade, uf, opcoes, dito (a pessoa disse), texto: a frase com {c} ou {e} no lugar do nome}.
 *  `palavras`: as que o modelo conhece; o nome de cidade que também é palavra ("Saúde", "Natal") só vale com o estado ou com "cidade de" antes. `c`: a cidade escolhida. */
export function lugarDaFrase(frase, cidades, c, palavras = new Set()) {
  const original = frase.normalize("NFC").split(/[^\p{L}\p{N}]+/u).filter(Boolean).flatMap((p) => APELIDOS[simples(p)]?.split(" ") ?? [p]), t = original.map(simples), nomes = indice(cidades);
  const sigla = (i, perto) => { const uf = t[i]?.toUpperCase(); return uf in UFS && (original[i] === uf || (perto || !PALAVRA.has(t[i])) && (perto || LIGA.has(t[i - 1]) || ((i === 0 || i === t.length - 1) && SOLTA.has(uf)))) ? uf : null; };
  const com = (i, n, marca) => [...t.slice(0, i), marca, ...t.slice(i + n)].join(" ");
  const daCidade = (i, n, l, extra = 0) => {
    const uf = l.length && extra ? sigla(i + n, true) ?? ESTADOS.find(([nome]) => igual(t, i + n, nome) || (LIGA.has(t[i + n]) && igual(t, i + n + 1, nome)))?.[1] : null, daUf = uf && l.filter((k) => k.uf === uf);
    if (daUf?.length) return { lugar: daUf[0].ibge === c?.ibge ? "cidade" : "outra", cidade: daUf[0], dito: true, texto: com(i, n, "{c}").replace(new RegExp(`\\{c\\}( (?:em|de|do|da|no|na))? (?:${uf.toLowerCase()}|${simples(UFS[uf])})\\b`), "{c}") };
    const minha = l.find((k) => k.ibge === c?.ibge);
    if (minha) return { lugar: "cidade", cidade: minha, dito: true, texto: com(i, n, "{c}") };
    // Uma cidade grande com xará pequena: é dela que se fala. Entre as pequenas, é melhor perguntar.
    if (l.length > 1 && l[0].vez > 120) return { lugar: "duvida", opcoes: l, dito: true, texto: com(i, n, "{c}") };
    return { lugar: "outra", cidade: l[0], dito: true, texto: com(i, n, "{c}") };
  };
  /** O nome escrito com erro: só se há nele uma palavra que o modelo não conhece. */
  const parecido = (i, n) => {
    const nome = t.slice(i, i + n).join(" "), partes = t.slice(i, i + n);
    if (nome.length < 6 || partes.every((p) => palavras.has(p) || LIGA.has(p)) || LIGA.has(partes[0]) || LIGA.has(partes[n - 1]) || (n === 1 && !LIGA.has(t[i - 1]) && nome.length < 7)) return null;
    const max = nome.length > 9 ? 2 : 1;
    return [...nomes].filter(([k]) => k[0] === nome[0] && k.split(" ").length === n).map(([k, l]) => [distancia(nome, k, max), l]).filter(([d]) => d <= max).sort((x, y) => x[0] - y[0] || x[1][0].vez - y[1][0].vez)[0]?.[1];
  };
  // O nome mais comprido primeiro: "Rio Grande do Norte" antes de "Rio Grande", e "ribeirao pretto" antes de "Ribeirão".
  for (let n = Math.min(6, t.length); n > 0; n--) {
    for (let i = 0; i + n <= t.length; i++) {
      const nome = t.slice(i, i + n).join(" "), l = nomes.get(nome), estado = ESTADOS.find(([p]) => p.length === n && igual(t, i, p));
      const capital = l && /^(?:capital|cidade)$/.test(t[i + n] ?? "");   // "São Paulo capital"
      if (estado && !capital && !(l && /(?:prefeit\w*|cidade|municipio|capital)(?: d[eoa])?$/.test(t.slice(0, i).join(" ")))) {   // São Paulo e Rio de Janeiro: a cidade só quando a pessoa diz
        const uf = estado[1];
        if (uf === "DF") return { lugar: c?.uf === "DF" ? "cidade" : "outra", cidade: nomes.get("brasilia")?.[0], uf, dito: true, texto: com(i, n, "{e}") };
        if (uf === "PA" && original[i].toLowerCase() !== "pará" && t[i - 1] !== "do") continue;   // "para"
        return { lugar: uf === c?.uf ? "estado" : "uf", uf, xara: l?.[0], dito: true, texto: com(i, n, "{e}") };
      }
      if (!l || /(?:bairro|rua|avenida|escola|hospital|posto|upa|creche|praca)(?: d[eoa])?$/.test(t.slice(0, i).join(" "))) continue;
      const comum = n === 1 && palavras.has(nome), grande = /^\p{Lu}/u.test(original[i]) && i > 0;   // "Saúde" e "Natal" também são palavras: só com o estado ou com "prefeitura de" antes
      if (capital || sigla(i + n, true) || n === t.length || /(?:prefeitura|cidade|municipio|prefeito) d[eoa]$/.test(t.slice(0, i).join(" ")) || (comum ? grande && LIGA.has(t[i - 1]) : n > 1 || LIGA.has(t[i - 1]) || grande || nome.length > 5)) return daCidade(i, n, l, 1);
    }
    for (let i = 0; i + n <= t.length; i++) { const l = n < 5 && parecido(i, n); if (l) return daCidade(i, n, l, 1); }
  }
  for (let i = 0; i < t.length; i++) { const uf = sigla(i); if (uf) return uf === "DF" ? { lugar: c?.uf === "DF" ? "cidade" : "outra", cidade: nomes.get("brasilia")?.[0], uf, dito: true, texto: com(i, 1, "{e}") } : { lugar: uf === c?.uf ? "estado" : "uf", uf, dito: true, texto: com(i, 1, "{e}") }; }
  const s = ` ${t.join(" ")} `, texto = t.join(" ");
  // "Quanto o governo federal gasta aqui" é da cidade; "o Tesouro Nacional deu para o estado", do estado.
  if (/ (?:prefeitura|prefeit[oa]|prefeitra|pref|(?:minha|nossa|na|da|pra|a|essa|nessa|dessa|esta|nesta) cidade|aqui|aki|daqui|ca|municipio|vereador\w*|vereanca) /.test(s) && !/ nas cidades /.test(s)) return { lugar: "cidade", dito: true, texto };
  if (/ (?:governador\w*|estadual|assembleia|governo do estado|(?:meu|nosso|o|no|do|pro|ao|pelo) estado) /.test(s) && !/ (?:mau|bom|pessimo|que|o) estado d[aeo]s? /.test(s)) return { lugar: "estado", dito: true, texto };
  if (/ (?:brasil|brazil|pais|nacional|presidente|presidencia|ministerios?|ministr[oa]s?|uniao|governo federal) /.test(s) || (/ federa(?:l|is) /.test(s) && !/ (?:deputad\w+|obras?|emendas?) federa\w+ /.test(s))) return { lugar: "brasil", dito: true, texto };
  if (/ (?:estado|estadua\w+) /.test(s) && !/ estado d[aeo]s? /.test(s)) return { lugar: "estado", dito: true, texto };
  if (/ (?:cidade|municip\w+|prefs?) /.test(s)) return { lugar: "cidade", dito: true, texto };
  return { lugar: null, dito: false, texto };
}
/** O ano de que a frase fala, ou null. */
export const anoDaFrase = (frase) => Number(/(?<!\d)(20[0-3]\d)(?!\d)/.exec(frase)?.[1]) || null;
/** O político de que a frase fala: o nome inteiro, com duas palavras ou mais, ou o nome de uma palavra depois do cargo. `lista`: [nome, cargo, endereço]. */
export function politicoDaFrase(frase, lista = []) {
  const s = paraBusca(frase), achados = lista.filter(([nome]) => { const n = simples(nome); return n.includes(" ") ? s.includes(` ${n} `) : new RegExp(` (?:deputad[oa]|senadora?|vereadora?|prefeit[oa]|governadora?|politic[oa])(?: federal| estadual)? ${n} `).test(s); }).sort((a, b) => b[0].length - a[0].length);
  return achados.length ? { nome: achados[0][0], cargo: achados[0][1], onde: achados[0][2], texto: s.replace(` ${simples(achados[0][0])} `, " {p} ").trim() } : null;
}

// ---- O assunto ----
const MIUDAS = new Set("o a os as um uma de do da dos das em no na nos nas e que se".split(" "));
/** Os pedaços da frase: as palavras, os pares de palavras e os pedaços de 3 a 5 letras, que acham a palavra escrita errada. */
export function pedacos(texto) {
  const p = texto.toLowerCase().replace(/\{([cep])\}/g, " #$1 ").split(/\s+/).filter(Boolean).map((w) => (w[0] === "#" ? w : simples(w))).filter((w) => w && !/^(?:20\d\d)$/.test(w)), uteis = p.filter((w) => !MIUDAS.has(w)), todos = new Map();
  const por = (k, v) => todos.set(k, (todos.get(k) ?? 0) + v);
  p.forEach((w) => por(`w${w}`, MIUDAS.has(w) ? 0.3 : 1));
  uteis.forEach((w, i) => { if (i) por(`b${uteis[i - 1]} ${w}`, 0.8); });
  for (const w of uteis) if (w[0] !== "#") { const s = `<${w}>`; for (let n = 3; n <= 5; n++) for (let i = 0; i + n <= s.length; i++) por(s.slice(i, i + n), 0.5); }
  const tamanho = Math.hypot(...todos.values()) || 1;
  return [...todos].map(([k, v]) => [k, v / tamanho]);
}
/** O modelo que scripts/ajudante.mjs grava: {temas, palavras, pedacos: "a|b|…", pesos: base64 de [pedaço, tema, peso]…}, pronto para usar. */
export function abrirModelo(m) {
  const bytes = Uint8Array.from(atob(m.pesos), (k) => k.charCodeAt(0)), nomes = m.pedacos.split("|"), mapa = new Map();
  let k = 0;
  for (let i = 0; i < nomes.length; i++) { const n = bytes[k++], l = []; for (let j = 0; j < n; j++, k += 3) l.push([bytes[k] + 256 * bytes[k + 1], ((bytes[k + 2] << 24) >> 24) * m.escala]); mapa.set(nomes[i], l); }
  return { temas: m.temas, viés: m.vies, mapa, palavras: new Set(m.palavras.split("|")), calor: m.calor };
}
/** [[tema, chance]…], do mais ao menos provável. `pode(tema)`: quanto o lugar da frase deixa aquele tema valer, de 0 a 1. */
export function assuntos(texto, modelo, pode = () => 1) {
  const nota = Float64Array.from(modelo.viés);
  for (const [p, v] of pedacos(texto)) for (const [t, w] of modelo.mapa.get(p) ?? []) nota[t] += v * w;
  const maior = Math.max(...nota), e = nota.map((n, i) => Math.exp((n - maior) * modelo.calor) * pode(modelo.temas[i])), soma = e.reduce((a, b) => a + b, 0);
  return [...e].map((v, i) => [modelo.temas[i], v / soma]).sort((a, b) => b[1] - a[1]);
}

// ---- A decisão ----
/** Os assuntos da comparação (assuntos.js) que a frase cita. */
const COMPARA = [["saude", /saude|hospita|medic|posto|vacina|remedio/], ["educacao", /educa|escola|ensino|aluno|creche|ideb|professor/], ["obras", /obra/], ["emendas", /emenda/], ["salarios", /salario|servidor|funcionario|folha/], ["impostos", /imposto|tributo|iptu|arrecada/], ["compras", /compra|contrato|licita/], ["contas", /conta|divida|gasto|gasta|orcamento|dinheiro/]];
export const comparado = (frase) => COMPARA.find(([, r]) => r.test(simples(frase)))?.[0];
/** "E no estado?", "e em 2023?": só o lugar ou o ano mudam, e o assunto continua o da pergunta de antes. */
const SO_LIGA = new Set("e ou mas a o as os em no na nos nas de do da pro pra para la ai aqui ca minha meu cidade estado brasil pais governo federal prefeitura inteiro todo ano foi qual quanto como".split(" "));
export function continua(r, antes) {
  const sobra = simples(r.texto.replace(/\{[cep]\}/g, " ")).split(" ").filter((p) => p && !SO_LIGA.has(p) && !/^20\d\d$/.test(p)), mudou = r.onde.dito || r.ano;
  if (!antes || antes.faz === "nao" || /^[fn]:/.test(antes.tema) || sobra.length || !mudou || r.politico) return r;
  return { ...r, faz: antes.faz, tema: antes.tema, temas: antes.temas, onde: r.onde.dito ? r.onde : antes.onde, ano: r.ano };
}
/** Quanto cada tema vale no lugar que a pessoa disse: a Selic de Uberlândia não existe, mas a frase pode falar das duas coisas. */
const NO_LUGAR = { cidade: "c", outra: "c", duvida: "c", estado: "e", uf: "e", brasil: "b" };
export const valeEm = (lugar, comuns) => { const k = NO_LUGAR[lugar]; return (tema) => (!k || /^[fn]:/.test(tema) ? 1 : comuns[tema] ? (comuns[tema][k]?.length ? 1 : 0.2) : k === "b" ? 1 : 0.15); };
/** Os lugares em que um tema abre, começando pelo que a pessoa disse; sem dizer, a cidade dela, depois o estado e o país. */
export function ondeAbre(tema, lugar, comuns) {
  if (tema.startsWith("b:")) return ["b"];
  const tem = comuns[tema] ?? {}, k = NO_LUGAR[lugar];
  return [...new Set([k, "c", "e", "b"])].filter((o) => o && tem[o]?.length);
}
/** Com esta chance ou mais, abre direto; com menos, mostra as mais prováveis para a pessoa escolher; com menos que a segunda, diz que não sabe. Medidas em teste/ajudante (medir.mjs). */
export const CERTEZA = { abre: 0.5, mostra: 0.07, recusa: 0.5 };
/** A frase inteira: {faz: "abrir" | "opcoes" | "nao", tema, temas: [[tema, chance]], onde: lugarDaFrase, ano, politico}. Quem não sabe diz que não sabe: nunca inventa um tema fora da lista. */
export function entender(frase, { cidades, c, modelo, comuns, politicos = [], certeza = CERTEZA, notas }) {
  const politico = politicoDaFrase(frase, politicos), onde = lugarDaFrase(politico ? politico.texto.replace("{p}", "xpolx") : frase, cidades, c, modelo.palavras), texto = onde.texto.replace("xpolx", "{p}");
  const temas = (notas ?? assuntos)(texto, modelo, valeEm(onde.lugar, comuns)), [[tema, p], [, q] = [null, 0]] = temas, ano = anoDaFrase(frase);
  const r = { tema, temas, onde, ano, politico, texto, compara: comparado(frase) };
  // O nome de um político vale a página dele, menos quando se pede uma opinião.
  if (politico && tema !== "n:voto") return { ...r, faz: "abrir", tema: "f:politico" };
  // Só o nome de um lugar: abre o lugar.
  if (onde.dito && /^(?:\{[ce]\}|brasil|cidade|estado|minha cidade|meu estado|governo federal)$/.test(onde.texto)) return { ...r, faz: "abrir", tema: "f:lugar" };
  // As recusas somadas: se juntas valem mais do que o melhor tema, a dúvida é se dá para responder.
  const recusas = temas.reduce((s, [t, v]) => s + (t.startsWith("n:") ? v : 0), 0);
  const recusa = temas.find(([t]) => t.startsWith("n:"))[0];
  if (recusas >= certeza.recusa || p < certeza.mostra) return { ...r, faz: "nao", tema: recusa };
  if (tema.startsWith("n:")) return { ...r, faz: "opcoes" };
  return { ...r, faz: p >= certeza.abre && p - q > 0.08 ? "abrir" : "opcoes" };
}
