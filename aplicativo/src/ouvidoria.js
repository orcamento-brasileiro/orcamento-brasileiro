// Para onde mandar o texto de "Apontar um problema": o e-mail, a página e o telefone da ouvidoria, com o que a própria prefeitura publica (scripts/ouvidorias.mjs).
// Sem nenhum deles, ou se algum não der certo, sobra a procura na internet.
import { escapar as x } from "./texto.js";

const discar = (t) => { const n = t.replace(/\bramal.*/i, "").replace(/\D/g, ""); return /^0|^1\d\d$/.test(n) ? n : `+55${n}`; };
const host = (u) => { try { return new URL(u).hostname.replace(/^www\./, ""); } catch { return ""; } };
const dia = (d) => d.split("-").reverse().join("/");
/** O e-mail já sai com o assunto e o texto. */
export const escrever = (email, texto, assunto) => `mailto:${email}?subject=${encodeURIComponent(assunto)}&body=${encodeURIComponent(texto.replace(/\r?\n/g, "\r\n"))}`;
export const procurar = (c) => `https://www.google.com/search?q=${encodeURIComponent(c.uf === "DF" ? "ouvidoria governo do Distrito Federal" : `ouvidoria prefeitura ${c.nome} ${c.uf}`)}`;

/** O que vai na folha "Agora mande para a ouvidoria". O botão é o melhor jeito que a cidade tem, e os outros ficam embaixo. O contato geral da prefeitura só vira botão quando falta o da
 *  ouvidoria. `o`: o arquivo da cidade, ou null. `q`: quem responde pela cidade (apontar.js). */
export function contatosDaOuvidoria(o, { c, q, texto, assunto, foto }) {
  const email = (e, nome, aviso = "") => e && { href: escrever(e, texto, assunto), nome, dado: e, diga: `${aviso}O texto já vai escrito.${foto ? " A foto você junta lá." : ""}` };
  const ligar = (t, nome, aviso = "") => t && { href: `tel:${discar(t)}`, nome, dado: t, diga: aviso };
  const jeitos = [
    email(o?.e, "Mandar por e-mail"),
    o?.p && { href: o.p, nome: "Abrir a página da ouvidoria", dado: host(o.p), diga: "Cole o texto lá." },
    ligar(o?.t, "Ligar para a ouvidoria"),
    email(o?.eg, `Mandar para o e-mail ${q.da}`, `É o e-mail geral ${q.da}: não achamos o da ouvidoria. `),
    ligar(o?.tg, `Ligar para ${q.a}`, `É o telefone geral ${q.da}: não achamos o da ouvidoria. Peça para falar com ela.`),
  ].filter(Boolean);
  if (!jeitos.length) return { principal: `<a class="botao" href="${x(procurar(c))}">Procurar a ouvidoria</a>`, outros: "", nota: "" };
  const [melhor, ...resto] = jeitos;
  return {
    principal: `<a class="botao" href="${x(melhor.href)}">${melhor.nome}</a><p class="do-contato"><b class="quebra">${x(melhor.dado)}</b>${melhor.diga && `<br>${melhor.diga}`}</p>`,
    outros: resto.length ? `<ul class="outros-contatos">${resto.map((j) => `<li><a href="${x(j.href)}"><span>${j.nome}</span><small class="quebra">${x(j.dado)}</small></a></li>`).join("")}</ul>` : "",
    nota: `<p class="nota">São os contatos que ${q.a} publica na internet, vistos em ${dia(o.d)}. Não deu certo? <a href="${x(procurar(c))}">Procure na internet</a>.</p>`,
  };
}
