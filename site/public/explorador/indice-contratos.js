// A busca de contratos pelo índice (pipeline/…/indice_contratos.py explica os arquivos): acha as palavras no Brasil inteiro
// baixando uns 7 MB, que o navegador guarda, em vez dos 64 MB de textos, e sem ligar o DuckDB.
// `procurar` devolve o que a página mostra: os totais, os contratos do maior para o menor e os grupos.

/** O máximo a ler de ocorrencias.bin (20 MB). Uma palavra comum demais ("a", "de") passa disso, e a página lê os textos. */
const LIMITE = 5e6;
const PEDIDOS = 64;
/** As palavras que, no começo ou no fim da busca, passam do LIMITE (medido no índice de 2026): a busca desiste antes de
 *  baixar qualquer coisa. A lista só poupa tempo: a que faltar aqui para no LIMITE. */
const NO_COMECO = new Set("de e - do a da em no o as na dos das ao os".split(" "));
const NO_FIM = new Set([...NO_COMECO, ..."para com nas nos por pela pelo ou aos que".split(" ")]);
const comumDemais = () => new Error("palavra comum demais para o índice");
const comum = (termo) => { const t = termo.split(" "); return /^[a-z0-9]$/.test(termo) || NO_COMECO.has(t[0]) || NO_FIM.has(t.at(-1)); };

async function baixar(url, init, status = 200) {
  const r = await fetch(url, init);
  if (r.status !== status) throw new Error(`o índice da busca não respondeu: ${r.status}`);
  return r;
}
const abrir = (corpo) => new Response(corpo.pipeThrough(new DecompressionStream("gzip")));
const inteiro = async (url) => abrir((await baixar(url)).body);
// no-store: com o cache, o Chrome faz um pedido de cada vez no mesmo endereço.
const pedaco = async (url, de, ate) => (await baixar(url, { headers: { Range: `bytes=${de}-${ate - 1}` }, cache: "no-store" }, 206)).arrayBuffer();

/** Junta faixas [de, ate) vizinhas, em ordem: as separadas por até `folga` e, se passar de PEDIDOS, os menores vãos. */
function juntar(faixas, folga) {
  const vaos = faixas.slice(1).map(([de], i) => de - faixas[i][1]).sort((a, b) => b - a), corte = Math.max(folga, vaos[PEDIDOS - 1] ?? 0), r = [];
  for (const [de, ate] of faixas) { const u = r.at(-1); if (u && de - u[1] <= corte) u[1] = ate; else r.push([de, ate]); }
  return r;
}

/** O termo cortado como o índice corta os textos: nos espaços, menos depois de uma palavra da cola. O começo do termo pode ser
 *  o fim de uma palavra maior ("de lixo" está em "saúde lixo"), e aí valem os dois cortes. */
export function cortes(termo, cola) {
  const t = termo.split(" ");
  const cortar = (presa) => {
    const r = [t[0]];
    for (let i = 1; i < t.length; i++) if (i === 1 ? presa : cola.has(t[i - 1])) r[r.length - 1] += ` ${t[i]}`; else r.push(t[i]);
    return r;
  };
  return t.length > 1 && [...cola].some((p) => p.endsWith(t[0])) ? [cortar(true), cortar(false)] : [cortar(false)];
}

/** Marca os contratos em que um dos termos aparece. */
async function marcar(base, termos, { n, cola, posicoes }) {
  const [palavras, contagens] = await Promise.all([inteiro(`${base}palavras.bin`).then((r) => r.text()), inteiro(`${base}contagens.bin`).then((r) => r.arrayBuffer())]);
  const unidades = palavras.split("\n"), vezes = new Uint32Array(contagens), inicio = new Float64Array(vezes.length + 1);
  for (let i = 0; i < vezes.length; i++) inicio[i + 1] = inicio[i] + vezes[i];
  const colas = new Set(cola), marcados = new Uint8Array(n);

  // Cada parte de cada corte: as unidades que servem e quantas vezes elas aparecem.
  const buscas = termos.flatMap((termo) => cortes(termo, colas)).map((partes) => partes.map((p, k) => {
    const serve = partes.length === 1 ? (u) => u.includes(p) : k === 0 ? (u) => u.endsWith(p) : k === partes.length - 1 ? (u) => u.startsWith(p) : (u) => u === p;
    const quais = [];
    let total = 0;
    unidades.forEach((u, i) => { if (serve(u)) { quais.push(i); total += vezes[i]; } });
    return { k, quais, total, faixas: juntar(quais.map((q) => [inicio[q], inicio[q + 1]]), 1024) };
  })).filter((partes) => partes.every((p) => p.total));
  if (buscas.flat(2).flatMap((p) => p.faixas).reduce((s, [de, ate]) => s + ate - de, 0) > LIMITE) throw comumDemais();

  const onde = async ({ quais, total, faixas }) => {
    const r = new Uint32Array(total);
    let i = 0, em = 0;
    const lidos = await Promise.all(faixas.map(async ([de, ate]) => [de, ate, new Uint32Array(await pedaco(`${base}ocorrencias.bin`, de * 4, ate * 4))]));
    for (const [de, ate, x] of lidos) for (; i < quais.length && inicio[quais[i]] < ate; i++) { r.set(x.subarray(inicio[quais[i]] - de, inicio[quais[i] + 1] - de), em); em += vezes[quais[i]]; }
    return r;
  };
  await Promise.all(buscas.map(async (partes) => {
    const [menor, ...outras] = await Promise.all(partes.sort((a, b) => a.total - b.total).map(async (p) => ({ k: p.k, x: await onde(p) })));
    if (!outras.length) { for (const x of menor.x) marcados[Math.floor(x / posicoes)] = 1; return; }
    // As partes têm de estar em posições seguidas do mesmo texto: ficam os começos em que todas caem.
    let comecos = new Set();
    for (const x of menor.x) comecos.add(x - menor.k);
    for (const { k, x } of outras) { const ficam = new Set(); for (const y of x) if (comecos.has(y - k)) ficam.add(y - k); comecos = ficam; }
    for (const x of comecos) marcados[Math.floor(x / posicoes)] = 1;
  }));
  return marcados;
}

/** `termos` já sem acento e em minúsculas (nenhum: todos os contratos); `filtro`: uf, ente, esfera, orgao, tipo e min. */
export async function procurar(base, termos, filtro = {}) {
  if (termos.some(comum)) throw comumDemais();
  const indice = inteiro(`${base}indice.bin`).then((r) => r.json());
  const [{ n, lugares, tipos, bloco, blocos }, contratos, marcados, tipoDe] = await Promise.all([
    indice, inteiro(`${base}contratos.bin`).then((r) => r.arrayBuffer()), termos.length ? indice.then((i) => marcar(base, termos, i)) : null,
    filtro.tipo ? inteiro(`${base}tipos.bin`).then((r) => r.arrayBuffer()).then((b) => new Uint8Array(b)) : null]);
  const centavos = new Float64Array(contratos, 0, n), lugarDe = new Uint16Array(contratos, n * 8, n);

  const servem = Uint8Array.from(lugares, ([ente, quem, uf, esfera]) =>
    (!filtro.uf || uf === filtro.uf) && (!filtro.ente || ente === filtro.ente) && (!filtro.esfera || esfera === filtro.esfera)
    && (!filtro.orgao || (esfera === "Governo federal" && quem === filtro.orgao)) ? 1 : 0);
  const tipo = filtro.tipo ? tipos.indexOf(filtro.tipo) : -1, minimo = (filtro.min || 0) * 100;
  const linhas = [];
  let soma = 0;
  for (let i = 0; i < n && centavos[i] >= minimo; i++) {   // em ordem de valor: do mínimo para baixo, nenhum serve
    if ((marcados && !marcados[i]) || !servem[lugarDe[i]] || (tipoDe && tipoDe[i] !== tipo)) continue;
    linhas.push(i);
    soma += centavos[i];
  }

  const fim = [0], lidos = new Map();
  for (const b of blocos) fim.push(fim.at(-1) + b);
  /** O que falta para mostrar cada contrato: o texto, o fornecedor, a data. */
  async function textos(quais) {
    const usados = [...new Set(quais.map((i) => Math.floor(i / bloco)))].filter((b) => !lidos.has(b)).sort((a, b) => a - b);
    await Promise.all(juntar(usados.map((b) => [fim[b], fim[b + 1]]), 4096).map(async ([de, ate]) => {
      const x = new Uint8Array(await pedaco(`${base}textos.bin`, de, ate));
      await Promise.all(usados.filter((b) => fim[b] >= de && fim[b] < ate).map(async (b) => lidos.set(b, await abrir(new Blob([x.subarray(fim[b] - de, fim[b + 1] - de)]).stream()).json())));
    }));
    return quais.map((i) => {
      const [id, uf, objeto, fornecedor, pessoa, cnpj, data, teto] = lidos.get(Math.floor(i / bloco))[i % bloco], [ente, quem] = lugares[lugarDe[i]];
      return { id, uf, objeto, fornecedor, pessoa, cnpj, data, teto: !!teto, ente, quem, valor: centavos[i] / 100 };
    });
  }

  let fornecedorDe;
  const fornecedores = () => (fornecedorDe ??= inteiro(`${base}fornecedores.bin`).then((r) => r.arrayBuffer()).then((b) => new Uint32Array(b)));
  const feitos = {};
  /** O que separa um lugar do outro: o código; o órgão federal, que não tem código, vai pelo nome. */
  const chaveDe = lugares.map(([ente, quem]) => ente || quem);
  /** Os grupos (por "lugar" ou "empresa"), do maior para o menor: a soma, quantos contratos, o maior deles e o primeiro lugar. */
  const agrupar = (por) => (feitos[por] ??= (async () => {
    const f = por === "lugar" ? null : await fornecedores(), grupos = new Map();
    for (const i of linhas) {
      const l = lugarDe[i], chave = f ? f[i] : chaveDe[l], g = grupos.get(chave);
      if (!g) grupos.set(chave, { soma: centavos[i], n: 1, maior: i, lugar: l });
      else { g.soma += centavos[i]; g.n += 1; if (l < g.lugar) g.lugar = l; }
    }
    return [...grupos.values()].sort((a, b) => b.soma - a.soma);
  })());

  await textos(linhas.slice(0, 50));   // a primeira página já: se faltar um pedaço do índice, a busca vai pelo outro caminho
  return {
    async resumo(comFornecedores) {
      const usados = new Set();
      for (const i of linhas) usados.add(lugarDe[i]);
      return { n: linhas.length, valor: soma / 100, lugares: new Set([...usados].map((l) => chaveDe[l])).size, fornecedores: comFornecedores ? (await agrupar("empresa")).length : 0 };
    },
    /** Quanto somam o maior, os 3 e os 10 maiores contratos, lugares ou fornecedores. */
    async maiores(por) {
      const v = por === "contrato" ? linhas : await agrupar(por), ate = (k) => { let s = 0; for (const x of v.slice(0, k)) s += por === "contrato" ? centavos[x] : x.soma; return s / 100; };
      return { n: v.length, t1: ate(1), t3: ate(3), t10: ate(10) };
    },
    contratos: (de, quantos) => textos(linhas.slice(de, de + quantos)),
    async grupos(por) {
      const g = (await agrupar(por)).slice(0, 100), t = por === "lugar" ? null : await textos(g.map((x) => x.maior));
      return g.map((x, i) => ({ nome: t ? t[i].fornecedor : lugares[x.lugar][1], ente: lugares[x.lugar][0], uf: lugares[x.lugar][2], cnpj: t?.[i].cnpj, pessoa: t?.[i].pessoa, n: x.n, valor: x.soma / 100 }));
    },
    linhas,
  };
}
