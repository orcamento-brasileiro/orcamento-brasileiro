// O arquivo da cidade (pipeline/src/orcamento_pipeline/aplicativo.py) e o que fica guardado no aparelho.
// Nada sai do celular além do pedido desse arquivo: não há conta, nem identificação de quem usa.
export const BASE = import.meta.env.VITE_DADOS || (import.meta.env.DEV && "/dados") || "https://dados.orcamentobrasileiro.com.br/file/orcamento-brasileiro-dados/explorador/aplicativo/v1";
export const SITE = "https://orcamentobrasileiro.com.br";

const ler = (k) => { try { return JSON.parse(localStorage.getItem(k)); } catch { return null; } };
const gravar = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* sem espaço: só não guarda */ } };

/** A cidade escolhida: {nome, uf, ibge}. */
export const cidade = () => ler("cidade");
export const guardarCidade = (c) => gravar("cidade", c);
/** Que avisos a pessoa quer e se já passou por essa tela. */
export const escolhas = () => ({ emendas: true, contas: true, passou: false, ...ler("avisos") });
export const guardarEscolhas = (e) => gravar("avisos", e);

const hoje = () => new Date().toISOString().slice(0, 10);

/** {doc, baixado, velho}: o da rede; sem internet, o último guardado desta cidade, com velho = true. */
export async function buscar(ibge) {
  try {
    // O dia no endereço evita que a rede devolva uma cópia velha.
    const r = await fetch(`${BASE}/${ibge}.json?d=${hoje()}`);
    if (!r.ok) throw new Error(`resposta ${r.status}`);
    const doc = await r.json();
    if (String(doc?.ibge) !== String(ibge) || !Array.isArray(doc.meses)) throw new Error("arquivo trocado");
    gravar("dados", { doc, baixado: hoje() });
    return { doc, baixado: hoje(), velho: false };
  } catch (erro) {
    const g = ler("dados");
    if (String(g?.doc?.ibge) === String(ibge)) return { ...g, velho: true };
    throw erro;
  }
}
