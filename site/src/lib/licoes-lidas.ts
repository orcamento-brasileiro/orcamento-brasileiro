/**
 * As lições lidas em Aprenda, guardadas no navegador de cada pessoa (não vão para lugar nenhum).
 *
 * O que o navegador guarda é preso ao endereço do site. Quando o site mudou de orcamentobrasileiro.com.br para
 * orcamento.com.br, as marcas ficaram no endereço antigo. Por isso /aprenda é a única parte que o antigo ainda abre
 * (docs/dominio.md): ela lê as marcas e passa para o novo no "#" do link, que o navegador não manda ao servidor.
 */
const CHAVE = "aprenda:lidas";
const NOVO = "https://orcamento.com.br";
const ANTIGOS = ["orcamentobrasileiro.com.br", "www.orcamentobrasileiro.com.br"];
const PASSAGEM = "#lidas=";
/** "orcamento/quem-decide": o que vem pelo link só entra se tiver esta cara. */
const LICAO = /^[a-z0-9-]{1,60}\/[a-z0-9-]{1,120}$/;

function ler(texto: string | null): string[] {
  try {
    const lista: unknown = JSON.parse(texto ?? "[]");
    return Array.isArray(lista) ? lista.filter((x): x is string => typeof x === "string" && LICAO.test(x)) : [];
  } catch {
    return [];
  }
}

function guardar(lidas: Set<string>): void {
  try { localStorage.setItem(CHAVE, JSON.stringify([...lidas])); } catch { /* sem armazenamento: tudo bem */ }
}

/** No endereço antigo, leva a pessoa ao novo com as marcas dela. Devolve true se está saindo da página. */
function irParaONovo(): boolean {
  if (!ANTIGOS.includes(location.hostname)) return false;
  try {
    // Uma vez por aba: se o novo mandar de volta para cá, a pessoa fica aqui em vez de girar entre os dois.
    if (sessionStorage.getItem("mudou-de-endereco")) return false;
    sessionStorage.setItem("mudou-de-endereco", "1");
    const lidas = ler(localStorage.getItem(CHAVE));
    location.replace(NOVO + location.pathname + location.search + (lidas.length ? PASSAGEM + encodeURIComponent(JSON.stringify(lidas)) : location.hash));
    return true;
  } catch {
    return false; // sem armazenamento não há marca para levar, e a página funciona aqui mesmo
  }
}

/** As lições guardadas neste endereço, somadas às que vieram do antigo. */
function lerGuardadas(): Set<string> {
  let lidas = new Set<string>();
  try { lidas = new Set(ler(localStorage.getItem(CHAVE))); } catch { /* sem armazenamento */ }
  if (location.hash.startsWith(PASSAGEM)) {
    let vindas: string[] = [];
    try { vindas = ler(decodeURIComponent(location.hash.slice(PASSAGEM.length))); } catch { /* link cortado */ }
    for (const l of vindas) lidas.add(l);
    if (vindas.length) guardar(lidas);
    history.replaceState(history.state, "", location.pathname + location.search);
  }
  return lidas;
}

export const licoesLidas = (): Set<string> => (irParaONovo() ? new Set() : lerGuardadas());

export function marcarLida(licao: string): void {
  // Saindo para o novo, não grava nada aqui: é lá que a lição vai ser marcada.
  if (irParaONovo()) return;
  const lidas = lerGuardadas();
  if (!LICAO.test(licao)) return;
  lidas.add(licao);
  guardar(lidas);
}
