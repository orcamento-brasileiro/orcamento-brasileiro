// O que fica guardado no aparelho. Não há conta, nem identificação de quem usa.
import { simples } from "./texto.js";

/** Os arquivos que o aparelho confere uma vez por dia para avisar (pipeline/src/orcamento_pipeline/aplicativo.py). */
export const BASE = import.meta.env?.VITE_DADOS || "https://dados.orcamentobrasileiro.com.br/file/orcamento-brasileiro-dados/explorador/aplicativo/v1";
/** O dinheiro da prefeitura de cada cidade, para a pilha de R$ 100 (scripts/dinheiro.mjs). */
export const DINHEIRO = import.meta.env?.VITE_DINHEIRO || `${BASE}/dinheiro`;
/** As bandeiras das cidades, uma imagem pequena por código do IBGE. */
export const BANDEIRAS = import.meta.env?.VITE_BANDEIRAS || `${BASE}/bandeiras`;

const ler = (k) => { try { return JSON.parse(localStorage.getItem(k)); } catch { return null; } };
const gravar = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* sem espaço: só não guarda */ } };

/** A cidade escolhida: {nome, uf, ibge}. */
export const cidade = () => ler("cidade");
export const guardarCidade = (c) => gravar("cidade", c);
/** Que avisos a pessoa quer e se já passou por essa tela. */
export const escolhas = () => ({ emendas: true, contas: true, passou: false, ...ler("avisos") });
export const guardarEscolhas = (e) => gravar("avisos", e);
/** O que a pessoa quer ver em "Para você": os assuntos (nenhum = os mais comuns) e de quem (cidade, estado, uniao). */
export const gosta = () => ({ assuntos: [], lugares: ["cidade", "estado", "uniao"], ...ler("gosta") });
export const guardarGosto = (g) => gravar("gosta", g);
/** Quem preferiu começar pelo Brasil inteiro não vê a pergunta da cidade de novo. */
export const pulou = () => ler("pulou") === true;
export const pular = () => gravar("pulou", true);

/** O endereço da página da cidade no site: /cidades/mg/uberlandia. */
export const caminho = ([nome, uf, , proprio]) => proprio ?? `/cidades/${uf.toLowerCase()}/${simples(nome).replaceAll(" ", "-")}`;
