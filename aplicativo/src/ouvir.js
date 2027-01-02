// O que a voz do telefone conta à tela (ios/Orcamento/Tela.swift): a força do som, mais uma palavra, a pessoa acabou de falar, o telefone acabou de ler. E a pergunta escrita no Início espera aqui até a conversa (ajudante.js) abrir.
let espera = "", porVoz = false;
/** `f` recebe {o: "nivel" | "texto" | "fim" | "falou", nivel, texto} a cada recado. Devolve o que chamar para deixar de ouvir. */
export function escutar(f) { const g = ({ detail }) => f(detail); addEventListener("voz", g); return () => removeEventListener("voz", g); }
/** `falada`: a pergunta veio da conversa por voz, e a resposta dela também é lida. */
export const deixarPergunta = (texto, falada = false) => { espera = texto; porVoz = falada; };
export const pegarPergunta = () => { const t = espera; espera = ""; return t; };
export const foiFalada = () => porVoz;
