// A ponte para a parte do Android que confere a cidade em segundo plano e avisa (android/…/Avisos*.java).
// No navegador, ela não existe: as funções respondem que não há aviso e a tela segue igual.
import { Capacitor, registerPlugin } from "@capacitor/core";
import { BASE } from "./dados.js";

const nativo = Capacitor.isNativePlatform();
const Avisos = nativo ? registerPlugin("Avisos") : null;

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
  await Avisos?.configurar({ base: BASE, ibge: String(cidade.ibge), nome: cidade.nome, emendas: escolhas.emendas, contas: escolhas.contas });
}

/** Com os avisos já ligados, passa a cidade e o endereço de agora. Quem disse "Agora não" continua sem aviso. */
export async function renovar(cidade, escolhas) {
  if (await ligados()) await configurar(cidade, escolhas);
}

/** A pessoa acabou de ver estes dados: o próximo aviso só conta o que vier depois. */
export async function visto(doc) {
  await Avisos?.visto({ doc: JSON.stringify(doc) });
}

/** Chama `abrir(rota)` quando a pessoa toca no aviso, com o aplicativo fechado ou aberto. */
export async function aoAbrir(abrir) {
  if (!Avisos) return;
  Avisos.addListener("abrir", (d) => abrir(d.rota));
  abrir((await Avisos.rota()).rota);
}
