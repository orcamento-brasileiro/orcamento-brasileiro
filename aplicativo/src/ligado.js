// O que está pronto e ainda não foi ligado. Com `false`, nada disso aparece: nem botão, nem campo, nem pedido de microfone, nem conversa com servidor nenhum.
// Ligar é decisão do dono do projeto, e cada um precisa de uma parte fora do aplicativo (README.md, "O que está desligado").
export const LIGADO = {
  conversa: false,    // perguntar por escrito ou por voz (conversa.js); precisa do servidor que fala com a inteligência artificial
  vizinhos: false,    // o mapa dos problemas apontados pelos moradores (vizinhos.js); precisa de quem guarde e confira as fotos
};
