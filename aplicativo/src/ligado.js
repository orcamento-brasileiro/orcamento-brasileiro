// O que está pronto e ainda não foi ligado. Com `false`, nada disso aparece: nem botão, nem campo, nem pedido de microfone, nem conversa com servidor nenhum.
// Ligar é decisão do dono do projeto, e cada um precisa de uma parte fora do aplicativo (README.md, "O que está desligado").
// Para experimentar sem mexer aqui: VITE_LIGAR="conversa,vizinhos" numa cópia de teste. Sem isso, tudo fica desligado (teste/ligado.test.js).
const TESTE = (import.meta.env?.VITE_LIGAR ?? "").split(",");
export const LIGADO = {
  conversa: TESTE.includes("conversa"),    // perguntar por escrito ou por voz (conversa.js); precisa do servidor que fala com a inteligência artificial
  vizinhos: TESTE.includes("vizinhos"),    // o mapa dos problemas apontados pelos moradores (vizinhos.js); precisa de quem guarde e confira as fotos
};
