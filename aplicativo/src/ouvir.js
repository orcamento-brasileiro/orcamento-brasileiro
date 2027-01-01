// O que o botão de perguntar do telefone fez (ios/Orcamento/Tela.swift): começou a escutar, ouviu mais uma palavra, acabou. A conversa (ajudante.js) pode nem ter aberto ainda quando a
// pessoa já está com o dedo no botão: por isso o último recado fica guardado aqui. E a pergunta escrita no Início espera aqui até a conversa abrir.
const agora = { o: "", texto: "" };
let quem = null, espera = "", quando = 0;   // `quando`: a hora do último recado que ninguém ouviu, ou 0
addEventListener("voz", ({ detail }) => { Object.assign(agora, detail); quando = quem ? 0 : Date.now(); quem?.(agora); });
/** `f` recebe {o: "ouvindo" | "texto" | "fim" | "pode" | "negado" | "sem", texto} a cada recado, e já o último, se a pessoa ainda está falando ou se soltou o botão antes de a conversa abrir. */
export function escutar(f) { quem = f; if (agora.o === "ouvindo" || agora.o === "texto" || Date.now() - quando < 10000) f(agora); quando = 0; return () => { if (quem === f) quem = null; }; }
export const deixarPergunta = (texto) => { espera = texto; };
export const pegarPergunta = () => { const t = espera; espera = ""; return t; };
