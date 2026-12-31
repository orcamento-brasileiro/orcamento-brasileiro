
// O motor de consulta das páginas que leem os Parquet no navegador (/emendas/buscar, /emendas/explorar, /contratos e
// /impostos/empresas): abre o DuckDB e cuida da rede ruim. Três coisas podem dar errado, e cada uma tem o seu cuidado:
// - um pedaço do arquivo não chega: o próprio motor pede de novo, até três vezes, com um limite de tempo (insistir);
// - mesmo assim a consulta falha: o motor fica com a memória estragada e não pode ser usado de novo. Ele guarda, no lugar
//   do pedaço que faltou, o que estava ali, e toda consulta seguinte dá "ZSTD Decompression failure", mesmo com a rede
//   boa. Quem chama fecha esse motor (fechar) e abre outro;
// - a rede está só devagar: a página avisa (avisarDemora), em vez de ficar parada sem dizer nada.

const DUCKDB = "https://cdn.jsdelivr.net/npm/@duckdb/duckdb-wasm@1.29.0/+esm";
const LIMITE_LIGAR = 120_000;   // baixar e ligar o motor (~7 MB, uma vez: depois fica no cache)
const DEMORA = 12_000;

/**
 * Roda DENTRO do worker do DuckDB, antes dele (vai como texto: não pode usar nada de fora). O DuckDB lê o arquivo aos pedaços, com
 * XMLHttpRequest síncrono, sem limite de tempo e sem tentar de novo. Aqui cada pedido ganha as duas coisas.
 */
function insistir() {
  const TENTATIVAS = 3, BASE = 15_000, BYTES_POR_MS = 25;   // menos de 25 KB/s conta como parado
  const Nativo = self.XMLHttpRequest;
  self.XMLHttpRequest = class extends Nativo {
    #pedido = []; #cabecalhos = [];
    open(...pedido) { this.#pedido = pedido; this.#cabecalhos = []; super.open(...pedido); }
    setRequestHeader(nome, valor) { this.#cabecalhos.push([nome, valor]); super.setRequestHeader(nome, valor); }
    /** Quanto esperar: pelo tamanho do pedaço. Do arquivo inteiro (sem pedaço) não se sabe o tamanho: sem limite. */
    #limite() {
      const [, de, ate] = /bytes=(\d+)-(\d+)/.exec(this.#cabecalhos.find(([n]) => n.toLowerCase() === "range")?.[1] ?? "") ?? [];
      return ate ? BASE + (ate - de + 1) / BYTES_POR_MS : String(this.#pedido[0]).toUpperCase() === "HEAD" ? BASE : 0;
    }
    send(corpo) {
      if (this.#pedido[2] !== false) return super.send(corpo);   // só os síncronos, que são os do DuckDB
      for (let vez = 1; ; vez++) {
        this.timeout = this.#limite();
        try {
          super.send(corpo);
          if (vez === TENTATIVAS || !(this.status >= 500 || this.status === 429)) return;
        } catch (erro) {
          if (vez === TENTATIVAS) throw erro;
        }
        const tipo = this.responseType;
        super.open(...this.#pedido);
        this.responseType = tipo;
        for (const [n, v] of this.#cabecalhos) super.setRequestHeader(n, v);
      }
    }
  };
}

/**
 * Abre um motor novo. `conn` e `db` são os do DuckDB; `consulta(sql, valores)` devolve as linhas; `fechar()` desliga o motor,
 * e o que ainda estava esperando nele falha na hora (o DuckDB deixaria essas consultas esperando para sempre).
 */
export async function abrirMotor() {
  let falhar;
  const fechado = new Promise((_, rejeitar) => { falhar = rejeitar; });
  fechado.catch(() => {});   // sem ninguém esperando, não é um erro da página
  const ou = (promessa) => Promise.race([promessa, fechado]);
  let worker;
  const fechar = (motivo = new Error("o motor de consulta foi fechado")) => { worker?.terminate(); falhar(motivo); };
  const relogio = setTimeout(() => fechar(new Error("o motor de consulta demorou demais para ligar")), LIMITE_LIGAR);
  try {
    const duckdb = await ou(import(DUCKDB));
    const bundle = await ou(duckdb.selectBundle(duckdb.getJsDelivrBundles()));
    const url = URL.createObjectURL(new Blob([`(${insistir})();importScripts("${bundle.mainWorker}");`], { type: "text/javascript" }));
    worker = new Worker(url);
    worker.addEventListener("error", (e) => fechar(new Error(`o motor de consulta parou: ${e.message || "não carregou"}`)));
    const db = new duckdb.AsyncDuckDB(new duckdb.VoidLogger(), worker);
    await ou(db.instantiate(bundle.mainModule, bundle.pthreadWorker));
    URL.revokeObjectURL(url);
    const conn = await ou(db.connect());
    const consulta = (sql, valores = []) => ou((async () => {
      const stmt = await conn.prepare(sql);
      const r = await stmt.query(...valores);
      await stmt.close();
      return r.toArray().map((l) => l.toJSON());
    })());
    return { db, conn, consulta, fechar };
  } catch (erro) {
    fechar(erro);
    throw erro;
  } finally {
    clearTimeout(relogio);
  }
}

let espera;
/** Chamada a cada passo do carregamento: se ele passar de 12 segundos, o painel (.carregando, dentro de `el`) diz por quê. */
export function avisarDemora(el) {
  clearTimeout(espera);
  espera = setTimeout(() => {
    el.querySelector(".carregando")?.insertAdjacentHTML("beforeend", `<p class="menor"><strong>A conexão com os dados está lenta.</strong> Pode levar mais um minuto.</p>`);
  }, DEMORA);
}

/** No lugar do resultado, quando não deu: uma frase e o botão. O erro técnico vai para o console. `oQue`: "as emendas". */
export function mostrarFalha(el, oQue, erro, classe = "erro") {
  clearTimeout(espera);
  console.error(erro);
  el.hidden = false;
  el.innerHTML = `<div role="alert"><p class="${classe}">Não deu para carregar ${oQue}. A conexão pode ter falhado no meio do caminho.</p>
    <p style="margin:0"><button type="button" class="botao">Tentar de novo</button></p></div>`;
  el.querySelector("button").addEventListener("click", () => location.reload());
}
