// O que o botão de perguntar do telefone fez (ios/Orcamento/Tela.swift): começou a escutar, ouviu mais uma palavra, acabou. A conversa (ajudante.js) pode nem ter aberto ainda quando a
// pessoa já está com o dedo no botão: por isso o último recado fica guardado aqui. E a pergunta escrita no Início espera aqui até a conversa abrir.
const agora = { o: "", texto: "" };
let quem = null, espera = "";
addEventListener("voz", ({ detail }) => { Object.assign(agora, detail); quem?.(agora); });
/** `f` recebe {o: "ouvindo" | "texto" | "fim" | "pode" | "negado" | "sem", texto} a cada recado, e já o último, se a pessoa ainda está falando. */
export function escutar(f) { quem = f; if (agora.o === "ouvindo" || agora.o === "texto") f(agora); return () => { if (quem === f) quem = null; }; }
export const deixarPergunta = (texto) => { espera = texto; };
export const pegarPergunta = () => { const t = espera; espera = ""; return t; };
