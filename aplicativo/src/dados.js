// O que fica guardado no aparelho. Não há conta, nem identificação de quem usa.
import { codigoDoEstado } from "./lugar.js";
import { simples } from "./texto.js";

/** Os arquivos que o aparelho confere uma vez por dia para avisar (pipeline/src/orcamento_pipeline/aplicativo.py). */
export const BASE = import.meta.env?.VITE_DADOS || "https://dados.orcamentobrasileiro.com.br/file/orcamento-brasileiro-dados/explorador/aplicativo/v1";
/** Tudo o que o aplicativo mostra de cada cidade (scripts/dados.mjs) e de cada estado (scripts/estados.mjs). */
const CIDADES = import.meta.env?.VITE_CIDADES || `${BASE}/cidades`;
/** As bandeiras das cidades, uma imagem pequena por código do IBGE. */
export const BANDEIRAS = import.meta.env?.VITE_BANDEIRAS || `${BASE}/bandeiras`;

const ler = (k) => { try { return JSON.parse(localStorage.getItem(k)); } catch { return null; } };
const gravar = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* sem espaço: só não guarda */ } };

// ---- Os arquivos da cidade e do estado ----
// O último de cada tipo fica no aparelho (IndexedDB): a cidade escolhida e o estado dela abrem na hora, e também sem internet. Os que têm mais de uma hora
// aparecem do mesmo jeito, e o novo vem por trás, para a próxima tela.
const APERTADO = import.meta.env?.VITE_APERTADO;   // na cópia de teste os arquivos vão apertados dentro do aplicativo: não há o que guardar
const FORMATO = 3;   // sobe quando os arquivos mudam de forma: o que está guardado na forma antiga some
const banco = () => new Promise((certo, erro) => {
  const p = indexedDB.open("arquivos", FORMATO);
  p.onupgradeneeded = () => { if (p.result.objectStoreNames.contains("a")) p.result.deleteObjectStore("a"); p.result.createObjectStore("a"); };
  p.onsuccess = () => { p.result.onversionchange = () => p.result.close(); certo(p.result); };
  p.onerror = p.onblocked = () => erro(p.error);
});
const pedir = async (modo, fazer) => { try { const b = await banco(), p = fazer(b.transaction("a", modo).objectStore("a")); return await new Promise((certo, erro) => { p.onsuccess = () => certo(p.result); p.onerror = () => erro(p.error); }); } catch { return null; } };   // sem banco: só não guarda
/** Espera no máximo `ms`; depois disso, segue sem a resposta. */
const ate = (p, ms) => Promise.race([p, new Promise((r) => setTimeout(r, ms, null))]);
const HORA = 36e5, naMao = new Map(), vindo = new Map();
/** Os arquivos da cidade escolhida, do estado dela e do país ficam no aparelho. Os de outra cidade, só enquanto o aplicativo está aberto, e só os da última. */
const fica = (tipo, qual) => tipo === "geral" || qual === "brasil" || [cidade()?.ibge, codigoDoEstado(cidade()?.ibge)].includes(qual);
/** Onde o arquivo fica guardado: o estado e o governo federal têm o lugar deles, ao lado do da cidade. */
const gaveta = (tipo, qual) => (!fica(tipo, qual) ? `outra/${tipo}` : qual === "brasil" ? `brasil/${tipo}` : qual < 100 ? `estado/${tipo}` : tipo);
async function baixar(tipo, qual) {
  const parar = new AbortController(), relogio = setTimeout(() => parar.abort(), 12000);
  try {
    const r = await fetch(`${CIDADES}/${tipo && `${tipo}/`}${qual}.${APERTADO ? "z" : "json"}`, { signal: parar.signal });
    if (!r.ok) throw new Error(r.status);
    const dado = APERTADO ? await new Response(r.body.pipeThrough(new DecompressionStream("gzip"))).json() : await r.json();
    // Quem trocou de cidade no meio do caminho não guarda o arquivo da cidade de antes.
    if (!APERTADO && fica(tipo, qual)) pedir("readwrite", (a) => a.put({ qual, quando: Date.now(), dado }, gaveta(tipo, qual)));
    naMao.set(gaveta(tipo, qual), { qual, dado });
    return dado;
  } catch { return null; } finally { clearTimeout(relogio); }
}
/** Um arquivo de scripts/dados.mjs, de estados.mjs ou de juntos.mjs: "" (a pilha e as áreas), "tudo", "anos", "emendas", "contratos" ou "juntos", de um lugar (o
 *  código do IBGE dele, ou "brasil"); ou null, se não deu. */
export async function arquivo(tipo, qual) {
  const guarda = gaveta(tipo, qual), chave = `${tipo}/${qual}`;
  if (naMao.get(guarda)?.qual === qual) return naMao.get(guarda).dado;
  if (!vindo.has(chave)) vindo.set(chave, (async () => {
    const guardado = APERTADO || !fica(tipo, qual) ? null : await ate(pedir("readonly", (a) => a.get(guarda)), 1000);
    if (guardado?.qual !== qual) return baixar(tipo, qual);
    naMao.set(guarda, { qual, dado: guardado.dado });
    if (Date.now() - guardado.quando > HORA) baixar(tipo, qual);
    return guardado.dado;
  })().finally(() => vindo.delete(chave)));
  return vindo.get(chave);
}

/** A cidade escolhida: {nome, uf, ibge}. */
export const cidade = () => ler("cidade");
export const guardarCidade = (c) => gravar("cidade", c);
/** Que avisos a pessoa quer e se já passou por essa tela. */
export const escolhas = () => ({ emendas: true, contas: true, passou: false, ...ler("avisos") });
export const guardarEscolhas = (e) => gravar("avisos", e);
/** O que a pessoa quer ver: os assuntos que vêm primeiro no Início (nenhum = os mais comuns) e se as notas aparecem (`notas: false`, quem as desligou). */
export const gosta = () => ({ assuntos: [], ...ler("gosta") });
export const guardarGosto = (g) => gravar("gosta", g);
/** A divisão que a pessoa fez em "Sugerir o orçamento" (sugerir.js): {ibge, ano, mais: {área: R$ a mais ou a menos}, antes: o que vem primeiro na saúde}. Não sai do aparelho. */
export const sugestao = () => ler("sugestao");
export const guardarSugestao = (s) => gravar("sugestao", s);
/** O mapa dos vizinhos (vizinhos.js, desligado): a versão das regras que a pessoa aceitou (0: nenhuma), a última resposta dela em cada ponto e os pontos que ela mandou. */
export const combinou = () => Number(ler("combinado")) || 0;
export const combinar = (versao) => gravar("combinado", versao);
export const apontei = () => ler("apontei") ?? [];
export const guardarApontei = (l) => gravar("apontei", l);
/** O código sorteado deste aparelho, que só o nosso servidor recebe: conta cada pessoa uma vez e diz quais pontos são dela. Não vem do telefone nem diz quem a pessoa é. */
export const codigo = (novo = false) => { let c = ler("codigo"); if (!c && novo) { c = sortear(); gravar("codigo", c); } return c; };
export const sortear = () => [...crypto.getRandomValues(new Uint8Array(16))].map((n) => n.toString(16).padStart(2, "0")).join("");
export const respondi = (id) => (ler("respostas") ?? {})[id];
export const responder = (id, r) => gravar("respostas", { ...ler("respostas"), [id]: r });
/** A conversa (conversa.js, desligada): se a pessoa deixou mandar as perguntas e quantas fez hoje. As perguntas não ficam guardadas. */
export const conversou = () => ({ pode: false, dia: "", n: 0, ...ler("conversa") });
export const guardarConversa = (c) => gravar("conversa", c);
/** Quem preferiu começar pelo Brasil inteiro não vê a pergunta da cidade de novo. */
export const pulou = () => ler("pulou") === true;
export const pular = () => gravar("pulou", true);

/** O endereço da página da cidade no site: /cidades/mg/uberlandia. */
export const caminho = ([nome, uf, , proprio]) => proprio ?? `/cidades/${uf.toLowerCase()}/${simples(nome).replaceAll(" ", "-")}`;
