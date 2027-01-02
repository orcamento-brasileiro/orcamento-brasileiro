// O que a voz do telefone conta à tela (ios/Orcamento/Tela.swift): a força do som, mais uma palavra, acabou. E a pergunta escrita no Início espera aqui até a conversa (ajudante.js) abrir.
let espera = "";
/** `f` recebe {o: "nivel" | "texto" | "fim", nivel, texto} a cada recado. Devolve o que chamar para deixar de ouvir. */
export function escutar(f) { const g = ({ detail }) => f(detail); addEventListener("voz", g); return () => removeEventListener("voz", g); }
export const deixarPergunta = (texto) => { espera = texto; };
export const pegarPergunta = () => { const t = espera; espera = ""; return t; };
