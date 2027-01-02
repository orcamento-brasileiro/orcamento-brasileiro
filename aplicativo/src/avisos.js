// A ponte para a parte do aparelho (android/…/AvisosPlugin.java e ios/Orcamento/Ponte.swift): avisos, cidade escolhida e abrir o site.
// No navegador, ela não existe: as funções respondem que não há aviso, e o site abre como um link comum.
import { Capacitor, registerPlugin } from "@capacitor/core";
import { BASE } from "./dados.js";
import { LIGADO } from "./ligado.js";

// No iPhone não há Capacitor: cada pedido vai direto para o Ponte.swift, que responde.
const iphone = globalThis.webkit?.messageHandlers?.avisos;
const Avisos = Capacitor.isNativePlatform() ? registerPlugin("Avisos")
  : iphone ? new Proxy({}, { get: (_, pedido) => (dados = {}) => iphone.postMessage({ pedido, ...dados }) }) : null;

/** Pede a permissão do aparelho. Devolve true se a pessoa deixou. */
export async function pedirPermissao() {
  if (!Avisos) return false;
  return (await Avisos.pedir()).permitido;
}

/** true quando os avisos estão ligados e o aparelho deixa mostrar. */
export async function ligados() {
  return Avisos ? (await Avisos.estado()).ligado : false;
}

/** Liga ou desliga, para a cidade e os assuntos escolhidos. */
export async function configurar(cidade, escolhas) {
  await Avisos?.configurar({ base: BASE, ibge: String(cidade.ibge), emendas: escolhas.emendas, contas: escolhas.contas });
}

/** Com os avisos já ligados, passa a cidade e o endereço de agora. Quem disse "Agora não" continua sem aviso. */
export async function renovar(cidade, escolhas) {
  if (await ligados()) await configurar(cidade, escolhas);
}

/** A cidade da barra de baixo. */
export async function cidadeDaBarra(caminho) {
  await Avisos?.cidade({ caminho });
}

/** true quando o aplicativo foi aberto pelo toque num aviso. */
export async function abertoPorAviso() {
  return Avisos ? (await Avisos.aberto()).aviso : false;
}

/** Sai para o site: a página que não abriu, a que um aviso pediu, a da cidade ou o início. */
export async function abrirSite({ deNovo = false } = {}) {
  if (Avisos) await Avisos.site({ deNovo });
  else location.href = "https://orcamento.com.br/";
}

// ---- O que o telefone faz além dos avisos ----
let comBarra;
/** Mostra ou esconde a barra de baixo. Quando ela muda, devolve o que esperar: a tela muda de altura, e quem vai desenhar outra espera por isso (telas.js). */
export function barraDeBaixo(sim) {
  if (sim === comBarra) return;
  comBarra = sim;
  if (!Avisos) return;
  const mudou = new Promise((pronto) => { addEventListener("resize", () => requestAnimationFrame(pronto), { once: true }); setTimeout(pronto, 150); });   // sem barra na hora (o teclado aberto, as boas-vindas), a altura não muda
  return Promise.all([Avisos.barra({ sim }), mudou]).catch(() => {});
}
/** O leitor de tela (TalkBack, VoiceOver) está ligado? */
export async function leitorDeTela() {
  try { return !!Avisos && (await Avisos.leitor()).ligado; } catch { return false; }
}
/** O botão "Conversar" está no centro da barra de baixo, e os Ajustes, ao lado dele. Só no iPhone, e só com o ajudante ligado (ligado.js). */
export const comConversar = LIGADO.ajudante && !!iphone;
/** Começa a ouvir, e pede a permissão se precisar: "ouvindo", "negado", "sem" (este telefone não sabe) ou "parou" (a pessoa desistiu antes). O que ela fala chega por ouvir.js. `ditando`: ela pode parar um pouco para pensar. */
export async function ouvir(ditando = false) { try { return (await Avisos.ouvir({ ditando })).o; } catch { return "sem"; } }
/** A pessoa terminou de falar: as últimas palavras ainda chegam. */
export const parar = () => void Avisos?.parar().catch(() => {});
/** Ela desistiu: nada mais chega. */
export const calar = () => void Avisos?.calar().catch(() => {});
/** O iPhone lê em voz alta (fala.js). */
export const falaNoAparelho = !!iphone;
export const dizerNoAparelho = (texto) => void Avisos.dizer({ texto }).catch(() => {});
export const calarFala = () => void Avisos.calarFala().catch(() => {});
/** O ajudante (desligado em ligado.js): mostra o botão "Conversar" e diz o que o aparelho sabe fazer: {voz, modelo: "sim" ou por que não}. */
export async function ajudante() { try { return (await Avisos?.ajudante?.()) ?? {}; } catch { return {}; } }
/** O pedido ao modelo de linguagem do próprio aparelho (modelo.js). */
export const modelo = (pedido) => Avisos.modelo(pedido);
/** Só na cópia de teste: guarda o resultado de uma medida. */
export const gravarMedida = (texto) => Avisos?.gravar({ texto });
/** Dá para perguntar ao aparelho onde a pessoa está? No navegador, não: ele não diz o nome do bairro. */
export const sabeOnde = !!Avisos;
/** O bairro, o CEP, a cidade e o estado de onde a pessoa está: {bairro, cep, cidade, estado}, {negado: true}, {desligado: true} ou {}. A posição em si não chega aqui. */
export async function onde() {
  try { return await Avisos.onde(); } catch { return {}; }
}
/** O ponto do mapa em que a pessoa está: {lng, lat, erro: em metros}, {negado: true}, {desligado: true} ou {}. Só para o mapa de "Apontar um problema" (folha.js), que não manda o ponto a ninguém.
 *  `soSeDeixou`: quem ainda não deu a permissão não vê pergunta nenhuma, e a resposta é {semPermissao: true}. */
export async function posicao({ soSeDeixou = false } = {}) {
  try { return await Avisos.posicao({ soSeDeixou }); } catch { return {}; }
}
/** No Android, a câmera grava a foto inteira, com o lugar e a hora, numa pasta do aplicativo, e ninguém a apaga. No iPhone, o próprio sistema apaga. */
export async function apagarOriginal() { if (!iphone) try { await Avisos?.apagarFotos(); } catch { /* versão antiga: apaga ao abrir */ } }
/** Abre a janela de mandar do aparelho, com a foto (um arquivo JPEG, se houver) e o texto. Diz false quando o navegador não sabe fazer isso. */
export async function mandarFoto(foto, texto) {
  if (Avisos) return void (await Avisos.mandar({ imagem: foto ? await emTexto(foto) : "", foto: true, texto }));
  const arquivos = foto ? { files: [new File([foto], "foto.jpg", { type: "image/jpeg" })] } : {};
  if (!navigator.canShare?.({ ...arquivos, text: texto })) return false;
  try { await navigator.share({ ...arquivos, text: texto }); } catch { /* a pessoa desistiu */ }
}
const emTexto = (arquivo) => new Promise((certo, erro) => { const l = new FileReader(); l.onload = () => certo(l.result.split(",")[1]); l.onerror = () => erro(l.error); l.readAsDataURL(arquivo); });
/** Abre a janela de mandar do aparelho, com a imagem (um canvas) e o texto. */
export async function figura(quadro, texto) {
  if (Avisos) return void (await Avisos.mandar({ imagem: quadro.toDataURL("image/png").split(",")[1], texto }));
  const arquivo = new File([await new Promise((r) => quadro.toBlob(r, "image/png"))], "orcamento-brasileiro.png", { type: "image/png" });
  if (navigator.canShare?.({ files: [arquivo] })) { try { await navigator.share({ files: [arquivo], text: texto }); } catch { /* a pessoa desistiu */ } return; }
  const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(arquivo), download: arquivo.name });
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
/** O endereço do caminho até um lugar, no aplicativo de mapas do aparelho. */
export const caminhoAte = (destino) => `${iphone ? "https://maps.apple.com/?daddr=" : "https://www.google.com/maps/dir/?api=1&destination="}${encodeURIComponent(destino)}`;
