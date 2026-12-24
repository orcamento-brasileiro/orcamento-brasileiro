// A ponte para a parte do aparelho (android/…/AvisosPlugin.java e ios/Orcamento/Ponte.swift): avisos, cidade escolhida e abrir o site.
// No navegador, ela não existe: as funções respondem que não há aviso, e o site abre como um link comum.
import { Capacitor, registerPlugin } from "@capacitor/core";
import { BASE } from "./dados.js";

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
  else location.href = "https://orcamentobrasileiro.com.br/";
}
