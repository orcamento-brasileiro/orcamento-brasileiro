// O arquivo de cada cidade para a tela "entrar no dinheiro" (src/dinheiro.js): os R$ 100 da prefeitura e, por enquanto, a Saúde aberta.
//
//     node scripts/dinheiro.mjs <pasta>             # as 5.569 cidades com contas
//     node scripts/dinheiro.mjs <pasta> 3170206     # só estas
//
// As contas são as do site: o script abre as próprias funções dele (site/src/lib), com os mesmos dados de site/public/data. Se um número daqui
// ficar diferente do da página da cidade, é erro. As frases já saem prontas, para dar para acertar um texto sem versão nova do aplicativo.
import { mkdirSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { fileURLToPath, pathToFileURL } from "node:url";
import { acentuar, nomeDeEntidade } from "./nomes.mjs";

const [pasta, ...so] = process.argv.slice(2);
if (!pasta) throw new Error("diga a pasta: node scripts/dinheiro.mjs <pasta> [códigos do IBGE]");
const SITE = fileURLToPath(new URL("../../site/", import.meta.url));
const { createServer } = await import(pathToFileURL(createRequire(SITE + "package.json").resolve("vite")).href);
const vite = await createServer({ root: SITE, configFile: false, appType: "custom", logLevel: "error", optimizeDeps: { noDiscovery: true }, server: { middlewareMode: true, hmr: false, watch: null, fs: { strict: false } } });
const lib = (nome) => vite.ssrLoadModule(`/src/lib/${nome}.ts`);
const { docCidades } = await lib("cidades"), { cidadeHistoria } = await lib("cidade-historia"), { cidadeSimples } = await lib("cidade-simples");
const { destinoDe, G } = await lib("destino"), { unidadesSaudeDe } = await lib("indicadores"), { cemReais } = await lib("ficha-simples"), { nomeDoCadastro } = await lib("formato"), { avisosDe } = await lib("avisos");

const nf = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 0 }), nf1 = new Intl.NumberFormat("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const reais = (v) => `R$\u00a0${nf.format(Math.round(v))}`;
const juntar = (xs) => (xs.length < 2 ? xs.join("") : `${xs.slice(0, -1).join(", ")} e ${xs.at(-1)}`);
const maiuscula = (s) => s.charAt(0).toUpperCase() + s.slice(1);
/** Reparte n reais inteiros entre as partes. */
const repartir = (n, partes) => {
  const total = partes.reduce((s, x) => s + x, 0) || 1, bruto = partes.map((x) => (x / total) * n), r = bruto.map(Math.floor);
  bruto.map((x, i) => [x - r[i], i]).sort((a, b) => b[0] - a[0]).slice(0, n - r.reduce((s, x) => s + x, 0)).forEach(([, i]) => r[i]++);
  return r;
};
/** As partes de pelo menos R$ 2, no máximo quatro; as outras viram uma só, com o nome delas. Tudo soma n. */
function fatias(n, partes) {
  const certas = partes.filter((p) => p.v > 0).sort((a, b) => b.v - a.v), cem = repartir(n, certas.map((p) => p.v));
  const vistas = certas.filter((p, i) => i < (certas.length === 4 ? 4 : 3) && cem[i] >= 2), resto = certas.slice(vistas.length);
  const saida = vistas.map((p, i) => ({ nome: p.nome, n: cem[i], cod: p.cod }));
  const sobra = n - saida.reduce((s, p) => s + p.n, 0);
  if (resto.length && sobra > 0) saida.push({ nome: resto.length === 1 ? resto[0].nome : maiuscula(juntar([...resto.filter((p) => p.cod !== "10.x").slice(0, 3).map((p) => p.curto), ...(resto.length > 3 || resto.some((p) => p.cod === "10.x") ? ["outros"] : [])])), n: sobra, cod: resto.length === 1 ? resto[0].cod : "resto" });
  return saida;
}

// Os nomes da conta oficial (subfunções) em palavras comuns.
const PARTES = {
  "10.301": ["Postos de saúde", "postos"], "10.302": ["Hospitais e ambulatórios", "hospitais"], "10.303": ["Remédios", "remédios"], "10.304": ["Vigilância sanitária", "vigilância"],
  "10.305": ["Combate a doenças", "combate a doenças"], "10.306": ["Alimentação", "alimentação"], "10.122": ["Administração da saúde", "administração"],
};
const parte = (cod) => PARTES[cod] ?? ["Outros gastos da saúde", "outros gastos"];

function dentro(c, n) {
  const soma = {};
  for (const [cod, v] of Object.entries(c.s ?? {})) if (cod.startsWith("10.") && v > 0) {
    const k = PARTES[cod] ? cod : "10.x";
    soma[k] = (soma[k] ?? 0) + v;
  }
  return fatias(n, Object.entries(soma).map(([cod, v]) => ({ cod, v, nome: parte(cod)[0], curto: parte(cod)[1] })));
}

/** 1. É muito ou pouco? O gasto por morador no ano, ao lado do da cidade do meio das parecidas. */
function muito(c, historia, parecidas) {
  const { aqui, par } = historia;
  if (!aqui) return null;
  const r = par ? aqui / par : null, dif = par ? Math.abs(Math.round(aqui) - Math.round(par)) : 0;   // a conta que a pessoa consegue refazer com os dois números da tela
  const frase = r === null ? `A saúde aqui custa ${reais(aqui)} por morador no ano.`
    : Math.abs(r - 1) < 0.05 ? "A saúde aqui custa quase o mesmo que nas cidades parecidas."
    : `A saúde aqui custa ${reais(dif)} a ${r > 1 ? "mais" : "menos"} por morador no ano.`;
  return { frase, curta: r === null ? `${reais(aqui)} por morador` : Math.abs(r - 1) < 0.05 ? "Quase o mesmo que nas parecidas" : `${r > 1 ? "Mais" : "Menos"} que nas cidades parecidas`, aqui: Math.round(aqui), par: par ? Math.round(par) : null, nota: par ? parecidas : "" };
}

/** 2. Dá resultado? Um sinal de cada vez, nas palavras de quem lê. `de` diz de quantas pessoas é a conta. */
const SINAIS = [
  ["vacinas", "Vacinas", 100, (v) => `De cada 100 bebês, ${v} estão com as vacinas em dia.`, "A meta do país é 95."],
  ["pré-natal", "Pré-natal", 100, (v) => `De cada 100 grávidas, ${v} fizeram 7 consultas ou mais.`, ""],
  ["internações que o posto poderia ter evitado", "Internações", 100, (v) => `De cada 100 internações pelo SUS, o posto poderia evitar ${v}.`, "Quanto menos, melhor."],
  ["parto perto de casa", "Parto", 100, (v) => `De cada 100 bebês, ${v} nascem perto de casa.`, "Perto é a menos de 50 km."],
  ["morte de bebês", "Bebês", 1000, (v) => `De cada mil bebês, ${v} morrem antes de 1 ano.`, "Quanto menos, melhor."],
  ["duração da vida", "Vida", 0, (v) => `Aqui se vive ${v} anos, em média.`, ""],
];
const ajuste = (frase) => frase.replace(/\b1 estão com/, "1 está com").replace(/\b1 fizeram/, "1 fez").replace(/\b1 nascem/, "1 nasce").replace(/ 100 estão com as vacinas/, " todos estão com as vacinas").replace(/ 100 fizeram/, " todas fizeram").replace(/, 100 nascem/, ", todos nascem");
const numero = (t) => (t === null ? null : Number(t.replace(/\./g, "").replace(",", ".").replace(/[^\d.]/g, "")));
const LADO = { m: "Melhor", i: "Parecido", p: "Pior" };
function resultado(simples, aviso) {
  const linhas = new Map(simples.linhas.map((l) => [l.curto, l]));
  const sinais = SINAIS.map(([curto, nome, de, frase, nota]) => {
    const l = linhas.get(curto);
    if (!l || (l.aqui === "100" && l.parecidas === "100")) return null;   // todos, aqui e nas parecidas: não diz nada
    const v = numero(l.aqui), quando = de !== 100 && /, (\d{4}.*)$/.exec(l.sub ?? "")?.[1];
    return { nome, de, v, par: numero(l.parecidas), frase: ajuste(frase(l.aqui.replace(/,0$/, ""))), nota: [l.parecidas ? `Nas cidades parecidas, ${l.parecidas}.` : "", nota, quando ? `${maiuscula(quando)}.` : ""].filter(Boolean).join(" "), lado: l.lado ? LADO[l.lado] : null };
  }).filter(Boolean);
  if (!sinais.length) return null;
  const n = (x) => sinais.filter((s) => s.lado === x).length, bons = n("Melhor"), ruins = n("Pior");
  const curta = bons + ruins ? juntar([bons ? `melhor em ${bons}` : "", ruins ? `pior em ${ruins}` : ""].filter(Boolean)) : "";
  return { curta: curta ? `${maiuscula(curta)}${sinais.length > 1 ? ` de ${sinais.length} sinais` : " sinal"}` : sinais.length === 1 ? "Veja um sinal" : `Veja ${sinais.length} sinais`, sinais, aviso };
}

/** 3. Quem recebe o dinheiro? Os mesmos reais da saúde, agora por quem recebe. */
function quem(c, n) {
  const d = destinoDe(c, "10");
  if (!d) return null;
  const v = d.valores, partes = [
    { cod: "entidades", v: v[G.entidades] + v[G.os] + v[G.empresas], nome: "Entidades e empresas", curto: "entidades e empresas", frase: "entidades e empresas que atendem no lugar da prefeitura", verbo: "para" },
    { cod: "folha", v: v[G.folha], nome: "Servidores da prefeitura", curto: "servidores", frase: "os servidores da prefeitura", verbo: "para" },
    { cod: "terceirizados", v: v[G.terceirizados], nome: "Pessoal terceirizado", curto: "terceirizados", frase: "pessoal terceirizado", verbo: "para" },
    { cod: "governos", v: v[G.governos], nome: "Outros governos e consórcios", curto: "outros governos", frase: "outros governos e consórcios", verbo: "para" },
    { cod: "compras", v: v[G.prefeitura], nome: "Serviços, remédios e material", curto: "serviços e remédios", frase: "serviços contratados, remédios, material e obras", verbo: "para" },
  ];
  const linhas = fatias(n, partes), maior = linhas[0], p = partes.find((x) => x.cod === maior?.cod);
  if (!p) return null;
  const itens = (d.quem?.itens ?? []).slice(0, 3).map((x) => ({ nome: nomeDeEntidade(x.nome, c.nome), v: Math.round(x.pago) }));
  return { frase: `Dos ${reais(n)}, ${reais(maior.n)} vão para ${p.frase}.`, curta: `${reais(maior.n)} vão para ${p.cod === "folha" ? "os servidores" : p.curto}`, partes: linhas.map(({ nome, n: k }) => ({ nome, n: k })), lista: itens.length ? { titulo: `Entidades que mais receberam em ${d.quem.ano}`, itens } : null };
}

/** 4. Onde sou atendido? As unidades da prefeitura, com o bairro. */
const TIPOS = {
  "Posto ou unidade básica": ["posto de saúde", "postos de saúde"], "Urgência": ["unidade de urgência", "unidades de urgência"], "Hospital": ["hospital", "hospitais"], "Especialidades": ["centro de especialistas", "centros de especialistas"],
  "Saúde mental (CAPS)": ["centro de saúde mental", "centros de saúde mental"], "Exames": ["lugar de exames", "lugares de exames"], "Vacinação": ["lugar de vacinação", "lugares de vacinação"], "Atenção domiciliar": ["atendimento em casa", "atendimentos em casa"],
  "Vigilância em saúde": ["unidade de vigilância", "unidades de vigilância"], "Academia da saúde": ["academia da saúde", "academias da saúde"],
};
/** O cadastro do SUS põe a ambulância junto da urgência, como se fosse um lugar. O certo é o grupo "Ambulância", que o site passa a trazer pelo tipo do
 *  cadastro (PR 365). Nos dados sem esse grupo, o nome separa quase todas: das 4.286 do país, escapam umas 30. */
const COM_TIPO = docCidades.cidades.some((c) => unidadesSaudeDe(c)?.unidades.some((x) => x.grupo === "Ambulância"));
const E_AMBULANCIA = /\bSAMU(?!EL)|\bUNIDADES? MOVE(L|IS)|\bUS[AB] ?\d*\b|AMBULANC|MOTOL|HELICOPTERO/, LUGAR = /\bUPA|PRONTO|ESTABILIZ|HOSPITAL|POLICL|CENTRO DE SAUDE/;
const PARECE = /\b(BRAVO|ALFA|MIR|VIR) ?\d|\b192\b|\bMOTO\b|SUPORTE|VIATURA|\bVTR\b|MOVEL|MOVEIS|RESGATE|REMOC|BOMBEIRO|AEROMED|SIATE|\bS[BAI]V\b|DESCENTRALIZAD|VEICULO|TRANSP?ORTE|\bSOS\b|\bURAM\b|(BASIC|AVANCAD)[OA]\b/;
const peloNome = (nome) => E_AMBULANCIA.test(nome) || (PARECE.test(nome) && !LUGAR.test(nome));
const andando = (x) => x.grupo === "Ambulância" || (!COM_TIPO && x.grupo === "Urgência" && peloNome(x.nome.toUpperCase()));
const VISTOS = [["Posto ou unidade básica", "posto"], ["Urgência", "urgencia"], ["Hospital", "hospital"]];
const OUTROS = { "Especialidades": "especialistas", "Saúde mental (CAPS)": "saúde mental", "Exames": "exames", "Vacinação": "vacinação", "Atenção domiciliar": "atendimento em casa", "Academia da saúde": "exercício" };
function onde(c) {
  const unidades = unidadesSaudeDe(c)?.unidades ?? [], ambulancias = unidades.filter(andando).length;
  // A vigilância não atende quem chega.
  const lugares = unidades.filter((x) => !andando(x) && x.grupo !== "Vigilância em saúde");
  if (!lugares.length) return null;
  const um = (k, g) => TIPOS[g]?.[k === 1 ? 0 : 1] ?? g.toLowerCase();
  const tipos = VISTOS.map(([g, tipo]) => { const n = lugares.filter((x) => x.grupo === g).length; return { n, nome: um(n, g), tipo }; });
  if (ambulancias) tipos.push({ n: ambulancias, nome: ambulancias === 1 ? "ambulância" : "ambulâncias", tipo: "ambulancia" });
  const vistos = tipos.filter((x) => x.n), resto = lugares.filter((x) => !VISTOS.some(([g]) => g === x.grupo));
  const deQue = juntar([...new Set(resto.map((x) => OUTROS[x.grupo] ?? x.grupo.toLowerCase()))]);
  return {
    frase: lugares.length === 1 ? "A prefeitura mantém 1 lugar de atendimento." : `A prefeitura mantém ${nf.format(lugares.length)} lugares de atendimento.`,
    curta: maiuscula(juntar(vistos.map((x) => x.nome.replace(/ de saúde$/, "").replace(/^unidades? de /, "")))) || "Os lugares da prefeitura",
    tipos: vistos, outros: resto.length ? `Há mais ${resto.length === 1 ? "1 lugar" : `${nf.format(resto.length)} lugares`}, de ${deQue}.` : "",
    lista: lugares.map((x) => [acentuar(nomeDoCadastro(x.nome), c.nome), um(1, x.grupo), acentuar(nomeDoCadastro(x.bairro ?? ""), c.nome)]),
  };
}

/** O mesmo aviso do alto da página da cidade: as contas deste ano podem estar erradas, ou falta entregar as de um ano mais novo. */
function avisoDasContas(c) {
  const dado = avisosDe(c.ibge, "mun").find((a) => a.tipo === "dado");
  const faltam = dado?.anos.filter((a) => a.motivos.every((m) => m.tipo === "falta")).map((a) => a.ano).filter((a) => a > (c.ano ?? 0)).sort() ?? [];
  return [dado?.anos.some((a) => a.ano === c.ano) ? `Os números de ${c.ano} podem estar errados nas contas que a prefeitura entregou.` : "", faltam.length ? `A prefeitura não entregou ao Tesouro as contas de ${juntar(faltam.map(String))}.` : ""].filter(Boolean).join(" ");
}

const quais = docCidades.cidades.filter((c) => c.ibge !== 53 && c.f && c.total?.[0] > 0 && (!so.length || so.includes(String(c.ibge))));
mkdirSync(pasta, { recursive: true });
const grupo = (c) => docCidades.cidades.filter((x) => x.faixa === c.faixa && x.ano === c.ano && x.ibge !== 53 && x.f && x.total?.[0] > 0).length;
const tamanhos = [], falta = { saude: 0, muito: 0, resultado: 0, quem: 0, onde: 0, avisos: 0 };
for (const c of quais) {
  const h = await cidadeHistoria(c), simples = await cidadeSimples(c), area = h.areas.find((a) => a.cod === "10"), historia = h.historias.find((x) => x.id === "saude");
  const faixa = docCidades.faixas[c.faixa], parecidas = `Parecidas são as ${nf.format(grupo(c))} cidades ${/^de /.test(faixa) ? faixa : `com ${faixa}`}. O número delas é o da cidade do meio.`;
  const doc = { ibge: c.ibge, ano: c.ano, areas: h.areas.map((a) => ({ cod: a.cod, nome: a.nome, sub: a.sub, n: a.n, ...(a.n ? {} : { texto: a.texto }) })) };
  const aviso = avisoDasContas(c);
  if (aviso) { doc.aviso = aviso; falta.avisos++; }
  if (area?.n >= 2 && historia) {
    doc.saude = { n: area.n, partes: dentro(c, area.n), muito: muito(c, historia, parecidas), resultado: resultado(simples, historia.aviso), quem: quem(c, area.n), onde: onde(c) };
    for (const k of ["muito", "resultado", "quem", "onde"]) if (!doc.saude[k]) falta[k]++;
  } else falta.saude++;
  const soma = doc.areas.reduce((s, a) => s + a.n, 0);
  if (soma !== 100) throw new Error(`${c.nome}: as áreas somam ${soma}`);
  for (const [k, ps] of [["partes", doc.saude?.partes], ["quem", doc.saude?.quem?.partes]]) if (ps && ps.reduce((s, p) => s + p.n, 0) !== area.n) throw new Error(`${c.nome}: ${k} não soma ${area.n}`);
  const texto = JSON.stringify(doc);
  tamanhos.push(texto.length);
  writeFileSync(`${pasta}/${c.ibge}.json`, texto);
}
tamanhos.sort((a, b) => a - b);
console.log(`${quais.length} cidades, ${(tamanhos.reduce((s, x) => s + x, 0) / 1e6).toFixed(1)} MB; a do meio tem ${(tamanhos[tamanhos.length >> 1] / 1e3).toFixed(1)} KB, a maior ${(tamanhos.at(-1) / 1e3).toFixed(0)} KB; sem (e com aviso): ${JSON.stringify(falta)}`);
await vite.close();
process.exit(0);
