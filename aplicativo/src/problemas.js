// Os problemas que dá para apontar: o que aparece nos botões, o que cada um vira no texto e de que área do gasto ele é. Quem cuida muda com o lugar: só a rua da cidade e o
// lixo são sempre da prefeitura, e nos outros a tela diz que ela sabe dizer quem é.
import { reais } from "./telas.js";

/** casos: [o que a pessoa toca, como fica no texto]. `area`: o código do gasto que aparece na tela; sem ele, não há número (no ônibus, o do transporte é quase todo de estradas). `pede`: o que o texto pede. */
export const TIPOS = {
  rua: { nome: "Rua e calçada", icone: ["rua", "15"], area: "15", dela: "Rua da cidade é com", geral: ["Problema na rua ou na calçada", "Há um problema na rua ou na calçada"], pede: "o conserto", nota: "Se for uma rodovia, ela pode ser do estado ou do governo federal.",
    casos: [["Buraco na rua", "Há um buraco na rua"], ["Calçada quebrada", "A calçada está quebrada"], ["Rua que alaga", "A rua fica alagada quando chove"], ["Falta sinalização", "Falta sinalização na rua"]] },
  luz: { nome: "Luz na rua", icone: ["luz", "servidores"], geral: ["Problema na luz da rua", "Há um problema na iluminação da rua"], pede: "o conserto", nota: "Em algumas cidades, quem troca a lâmpada é uma empresa contratada.",
    casos: [["Luz queimada", "A luz da rua está queimada"], ["Acesa de dia", "A luz da rua fica acesa de dia"], ["Rua sem luz", "A rua não tem iluminação"], ["Poste torto", "Há um poste torto"]] },
  lixo: { nome: "Lixo", icone: ["lixo", "20"], dela: "O lixo da cidade é com", geral: ["Lixo na rua", "Há um problema com o lixo"], pede: "uma solução",
    casos: [["Lixo acumulado", "Há lixo acumulado"], ["A coleta não passa", "A coleta de lixo não está passando"], ["Entulho na rua", "Há entulho na rua"], ["Mato alto", "O mato está alto"]] },
  agua: { nome: "Água e esgoto", icone: ["gota", "17"], area: "17", geral: ["Problema de água ou esgoto", "Há um problema de água ou de esgoto"], pede: "uma solução", nota: "Muda de cidade para cidade: pode ser a prefeitura, o estado ou uma empresa.",
    casos: [["Vazamento", "Há um vazamento de água"], ["Esgoto na rua", "Há esgoto correndo na rua"], ["Falta de água", "Está faltando água"], ["Bueiro entupido", "Há um bueiro entupido"]] },
  posto: { nome: "Posto de saúde", icone: ["maleta", "10"], area: "10", geral: ["Problema no posto de saúde", "Há um problema no posto de saúde"], pede: "uma solução", nota: "O posto costuma ser da prefeitura. Hospital pode ser do estado ou do governo federal.",
    casos: [["Falta médico", "Falta médico no posto de saúde"], ["Falta remédio", "Falta remédio no posto de saúde"], ["Está fechado", "O posto de saúde está fechado"], ["Prédio ruim", "O prédio do posto de saúde precisa de conserto"]] },
  escola: { nome: "Escola", icone: ["escola", "12"], area: "12", geral: ["Problema na escola", "Há um problema na escola"], pede: "uma solução", nota: "A escola pode ser da prefeitura ou do estado.",
    casos: [["Falta professor", "Falta professor na escola"], ["Falta vaga", "Falta vaga na escola"], ["Falta merenda", "Falta merenda na escola"], ["Prédio ruim", "O prédio da escola precisa de conserto"]] },
  onibus: { nome: "Ônibus", icone: ["onibus", "26"], geral: ["Problema no ônibus", "Há um problema com o ônibus"], pede: "uma solução", nota: "O ônibus que vai de uma cidade a outra costuma ser com o estado.",
    casos: [["Atrasa ou não passa", "O ônibus atrasa ou não passa"], ["Ponto sem abrigo", "O ponto de ônibus não tem abrigo"], ["Vai lotado", "O ônibus vai lotado"], ["Sem acesso", "O ônibus não tem acesso para cadeira de rodas"]] },
  obra: { nome: "Obra parada", icone: ["cone", "15"], geral: ["Obra parada", "Há uma obra parada"], pede: "a volta da obra", nota: "A obra pode ser da prefeitura, do estado ou do governo federal.", casos: [] },
  outra: { nome: "Outra coisa", icone: ["atencao", "geral"], geral: ["Um problema", "Há um problema"], pede: "uma solução", casos: [] },
};

/** O endereço do ponto no mapa, para quem recebe o texto abrir. */
export const noMapa = ([lng, lat]) => `https://maps.google.com/?q=${lat.toFixed(6)},${lng.toFixed(6)}`;
/** O que o texto ainda não diz: a pessoa completa na hora de mandar. */
export const falta = ({ tipo, ponto, endereco, escrito }) => [...(tipo === "outra" && !escrito ? ["o que você viu"] : []), ...(ponto || endereco ? [] : ["o endereço"])];
const AQUI = "(escreva aqui)";
/** O texto para a ouvidoria. `caso` é a posição em `casos` (-1: nenhum); `obra`, o nome da que a pessoa escolheu na lista; `endereco` e `escrito`, o que ela escreveu; o que falta fica marcado para ela escrever. */
export function textoPronto({ tipo, caso = -1, obra = "", ponto, rua = "", foto, endereco = "", escrito = "" }) {
  const t = TIPOS[tipo], [, frase] = t.casos[caso] ?? t.geral, oQue = obra ? `A obra "${obra}" está parada` : frase;
  return `${oQue}${ponto ? `, no lugar marcado no mapa${rua ? `, perto de: ${rua}` : ""}` : ""}. ${foto ? "A foto vai junto. " : ""}Peço ${t.pede} e uma resposta no prazo da Lei 13.460, de 2017.\n\n${tipo === "outra" ? `O que eu vi: ${escrito ? `${escrito}.` : AQUI}\n\n` : ""}${ponto ? `O lugar no mapa: ${noMapa(ponto)}` : `O endereço é: ${endereco ? `${endereco}.` : AQUI}`}`;
}
export const nomeDoCaso = ({ tipo, caso = -1, obra = "" }) => obra || (TIPOS[tipo].casos[caso] ?? TIPOS[tipo].geral)[0];
/** O que a cidade gastou na área do problema: {n, v, fala, ano}, ou null quando não há área certa ou ela não chega a R$ 1 de cada R$ 100. */
export function gastoDaArea(tipo, d) {
  const cod = TIPOS[tipo].area, a = cod && [...(d?.areas ?? []), ...(d?.outras ?? [])].find((k) => k.cod === cod), aberta = a && d.abertas?.[a.id];
  return a?.n ? { n: a.n, v: aberta?.v ?? a.v ?? "", fala: aberta?.fala ?? a.nome.toLowerCase(), ano: d.ano } : null;
}
export const dinheiroDaArea = (g, de) => [reais(g.n), `de cada ${reais(100)} ${de} ${g.n === 1 ? "foi" : "foram"} para ${g.fala}`];
