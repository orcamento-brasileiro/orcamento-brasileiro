// Mede um caminho contra as perguntas de teste. "Certo" é cair numa tela aceita, do lugar certo. Não abre o aplicativo: usa as mesmas funções dele.
//   node teste/ajudante/medir.mjs <pasta com tudo/ e as áreas de Uberlândia, Minas e do país> [ajuste | reservada] [caminho…]
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
import { ondeAbre } from "../../src/entende.js";
import { COMUNS } from "../../src/sabe.js";
import { simples } from "../../src/texto.js";

export const lerPerguntas = (qual) => readFileSync(new URL(`${qual}.jsonl`, import.meta.url), "utf8").trim().split("\n").map((l) => JSON.parse(l));
/** As telas que existem em cada lugar. */
export function telasDe(pasta) {
  const ler = (t, q) => JSON.parse(readFileSync(`${pasta}/${t ? `${t}/` : ""}${q}.json`, "utf8")), de = { c: "3170206", e: "31", b: "brasil" };
  const d = Object.fromEntries(Object.entries(de).map(([k, q]) => [k, [ler("tudo", q), ler("", q)]]));
  return (k, rota) => { const [t, id] = rota.split("/"), [tudo, pilha] = d[k]; return t === "dinheiro" || (t === "p" ? !!tudo.perguntas[id] : t === "area" ? !!pilha.abertas[id] : t === "cap" ? tudo.capitulos.some((c) => c.id === id) : t === "emendas" && k !== "b"); };
}
/** A tela em que um tema cai: "c:p/saude". */
export function telaDo(tema, lugar, existe) {
  if (/^[fn]:/.test(tema)) return tema;
  for (const k of ondeAbre(tema, lugar, COMUNS)) { const r = tema.startsWith("b:") ? `p/${tema.slice(2)}` : COMUNS[tema][k].find((o) => existe(k, o)); if (r && existe(k, r)) return `${k}:${r}`; }
  return null;
}
const nomeDoLugar = (o) => (o.lugar === "outra" ? `mun:${simples(o.cidade.nome)}/${o.cidade.uf}` : o.lugar === "uf" ? `uf:${o.uf}` : o.lugar === "duvida" ? `ambigua:${simples(o.opcoes[0].nome)}` : o.lugar);
const LUGAR = { cidade: "cidade", estado: "estado", brasil: "brasil" };
const esperado = (l) => (!l ? null : l.startsWith("mun:uberlândia") || l === "mun:Uberlândia/MG" ? "cidade" : l === "uf:MG" ? "estado" : LUGAR[l] ?? l.replace(/:(.*?)(\/|$)/, (_, n, b) => `:${l.startsWith("uf") ? n : simples(n)}${b}`));
/** O que aconteceu com uma pergunta: certo, opcoes (a certa está entre as três mostradas), errado (abriu outra coisa com confiança), calou (disse que não sabe e sabia), recusou (certo em não responder) ou inventou. */
export function julgar(p, r, existe) {
  const naoDeve = p.temas.some((t) => t.startsWith("n:")), acao = p.temas[0].startsWith("f:");
  if (r.faz === "nao") return naoDeve ? (p.temas.includes("n:voto") && r.tema !== "n:voto" ? "recusou de outro jeito" : "recusou") : "calou";
  if (naoDeve) return r.faz === "opcoes" ? "ofereceu" : "inventou";
  const quer = esperado(p.lugar), querem = new Set(p.temas.map((t) => telaDo(t, quer?.startsWith("mun") || quer?.startsWith("ambigua") ? "outra" : quer?.startsWith("uf") ? "uf" : quer, existe)));
  const bate = (tema) => {
    if (acao && p.temas.includes(tema)) return (tema !== "f:trocar" || !quer || nomeDoLugar(r.onde) === quer) && (tema !== "f:comparar" || !r.compara || !p.assunto || r.compara === p.assunto);
    const tela = telaDo(tema, r.onde.lugar, existe);
    if (!tela || !querem.has(tela)) return false;
    const la = nomeDoLugar(r.onde);
    // Sem lugar dito, vale o lugar em que a tela abriu.
    return acao || !quer || /^(cidade|estado|brasil)$/.test(quer) && !/^(?:mun|uf|ambigua)/.test(la ?? "") ? true : la === quer;
  };
  if (r.faz === "abrir") return bate(r.tema) ? "certo" : "errado";
  return r.temas.filter(([t]) => !t.startsWith("n:")).slice(0, 3).some(([t]) => bate(t)) ? "opcoes" : "opcoes sem a certa";
}
export function medir(perguntas, caminho, existe, { politico = "Fulana de Tal" } = {}) {
  const conta = {}, linhas = [];
  let t = 0;
  for (const p of perguntas) {
    const frase = p.q.replaceAll("{POLITICO}", politico), antes = performance.now(), r = caminho(frase, p);
    t += performance.now() - antes;
    const nota = julgar(p, r, existe);
    conta[nota] = (conta[nota] ?? 0) + 1;
    linhas.push({ ...p, nota, deu: r.faz === "opcoes" ? r.temas.slice(0, 3).map(([k]) => k).join(",") : r.tema, chance: r.temas?.[0]?.[1], la: r.onde && nomeDoLugar(r.onde) });
  }
  return { conta, linhas, ms: t / perguntas.length };
}
/** Em porcentagem, para comparar: das que têm resposta e das que não têm. */
export function resumo({ conta: k, ms }) {
  const n = (...l) => l.reduce((s, x) => s + (k[x] ?? 0), 0), tem = n("certo", "opcoes", "errado", "opcoes sem a certa", "calou"), nao = n("recusou", "recusou de outro jeito", "ofereceu", "inventou"), pc = (a, b) => `${Math.round((100 * a) / b)}%`;
  return { "abriu a certa": pc(n("certo"), tem), "ofereceu a certa": pc(n("opcoes"), tem), "abriu errado": pc(n("errado"), tem), "ofereceu sem a certa": pc(n("opcoes sem a certa"), tem), "calou e sabia": pc(n("calou"), tem), "| recusou certo": pc(n("recusou", "recusou de outro jeito"), nao), "ofereceu algo": pc(n("ofereceu"), nao), "respondeu o que não devia": pc(n("inventou"), nao), "ms": ms.toFixed(1), tem, nao };
}
