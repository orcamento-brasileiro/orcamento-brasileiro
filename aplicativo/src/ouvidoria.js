// Para onde mandar o texto de "Apontar um problema": o e-mail, a página e o telefone da ouvidoria, com o que a própria prefeitura publica (scripts/ouvidorias.mjs).
// Sem nenhum deles, ou se algum não der certo, sobra a procura na internet.
import { escapar as x } from "./texto.js";
import { FORA } from "./telas.js";

const discar = (t) => { const n = t.replace(/\bramal.*/i, "").replace(/\D/g, ""); return /^0|^1\d\d$/.test(n) ? n : `+55${n}`; };
const host = (u) => { try { return new URL(u).hostname.replace(/^www\./, ""); } catch { return ""; } };
const dia = (d) => d.split("-").reverse().join("/");
/** O e-mail já sai com o assunto e o texto. */
export const escrever = (email, texto, assunto) => `mailto:${email}?subject=${encodeURIComponent(assunto)}&body=${encodeURIComponent(texto.replace(/\r?\n/g, "\r\n"))}`;
export const procurar = (c) => `https://www.google.com/search?q=${encodeURIComponent(c.uf === "DF" ? "ouvidoria governo do Distrito Federal" : `ouvidoria prefeitura ${c.nome} ${c.uf}`)}`;
const linha = (href, nome, dados, fora) => `<li><a href="${x(href)}"><span><b>${nome}</b><small class="quebra">${dados}</small></span>${fora ? FORA : ""}</a></li>`;

/** As linhas da lista. `o`: o arquivo da cidade, ou null. `q`: quem responde pela cidade (apontar.js). */
export function contatosDaOuvidoria(o, { c, q, texto, assunto, foto }) {
  const jeitos = o ? [
    (o.e || o.eg) && linha(escrever(o.e || o.eg, texto, assunto), o.e ? "Mandar por e-mail" : `Mandar para o e-mail ${q.da}`, `${x(o.e || o.eg)}<br>O texto já vai escrito.${foto ? " A foto você junta lá." : ""}`),
    o.p && linha(o.p, "Abrir a página da ouvidoria", `${x(host(o.p))}<br>Copie o texto antes e cole lá.`, true),
    (o.t || o.tg) && linha(`tel:${discar(o.t || o.tg)}`, o.t ? "Ligar para a ouvidoria" : `Ligar para ${q.a}`, `${x(o.t || o.tg)}${o.t ? "" : "<br>Não achamos o telefone da ouvidoria. Peça para falar com ela."}`),
  ].filter(Boolean) : [];
  if (!jeitos.length) return { lista: linha(procurar(c), "Para onde eu mando?", `Para a ouvidoria ${q.da}. Ela é obrigada a responder. Toque para procurar o endereço na internet.`, true), nota: "" };
  return { lista: jeitos.join(""), nota: `<p class="nota">São os contatos que ${q.a} publica na internet, vistos em ${dia(o.d)}. Não deu certo? <a href="${x(procurar(c))}">Procure na internet</a>.</p>` };
}
