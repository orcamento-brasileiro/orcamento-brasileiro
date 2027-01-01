// A medida do modelo de linguagem do telefone, com as perguntas de teste: só entra na cópia montada com VITE_MEDIR=1 (main.js), roda no aparelho quando ele é aberto com "-medir ajuste,0,60" e grava medida.json.
// Guarda o que cada passo escolheu e quanto demorou; quem julga é medir.mjs, no computador, com as mesmas regras dos outros caminhos.
import { ajudante, gravarMedida, modelo as pedir } from "../../src/avisos.js";
import { arquivo, caminho } from "../../src/dados.js";
import { abrirModelo, entender } from "../../src/entende.js";
import { comModelo, confere, pedidoDeConto } from "../../src/modelo.js";
import { responder, telasPara } from "../../src/responde.js";
import { COMUNS } from "../../src/sabe.js";

export async function medir(perguntas, de = 0, ate = Infinity) {
  const [cidades, m] = [(await import("../../src/cidades.json")).default, abrirModelo((await import("../../src/ajudante.json")).default)], c = { nome: "Uberlândia", uf: "MG", ibge: 3170206, caminho: "/cidades/mg/uberlandia" };
  const achar = (qual) => { const k = cidades.find((o) => o[1] === qual || String(o[2]) === String(qual)); return k && { nome: k[0], uf: k[1], ibge: k[2], caminho: caminho(k) }; }, f = { arquivo, achar };
  const politicos = (await arquivo("busca", "brasil"))?.politicos ?? [], sabe = await ajudante(), esperto = comModelo(pedir), fora = [], salvar = (fim) => gravarMedida(JSON.stringify({ sabe, fim, fora }));
  await salvar(false);
  if (sabe.modelo !== "sim") return salvar(true);
  for (const [i, p] of [...perguntas.entries()].slice(de, ate)) {
    const lido = entender(p.q, { cidades, c, modelo: m, comuns: COMUNS, politicos }), o = { i, antes: [lido.faz, lido.tema] };
    try {
      let r = lido, t = performance.now();
      if (!["n:voto", "n:pessoa"].includes(lido.tema) && !lido.politico && lido.onde.lugar !== "duvida" && !(lido.faz === "abrir" && lido.tema.startsWith("f:"))) {
        const telas = await telasPara(lido, c, f);
        o.lista = telas.map(([, x]) => x);
        const e = await esperto.escolher(p.q, telas, lido, []);
        o.falhou = !e;
        r = e ?? lido;
      }
      o.ms = Math.round(performance.now() - t);
      o.r = { faz: r.faz, tema: r.tema, temas: r.temas.slice(0, 3), onde: r.onde, politico: !!r.politico };
      if (i % 4 === 0) {
        const resposta = await responder(r, c, f);
        if (resposta.fatos) { t = performance.now(); const s = await pedir(pedidoDeConto(p.q, resposta.fatos)).catch((e) => ({ erro: String(e) })); o.conto = { ms: Math.round(performance.now() - t), texto: s.texto, erro: s.erro, passou: !!s.texto && confere(s.texto.replace(/[*_#]+/g, ""), resposta.fatos), fatos: resposta.fatos }; }
      }
    } catch (e) { o.erro = String(e); }
    fora.push(o);
    if (i % 5 === 0) await salvar(false);
  }
  return salvar(true);
}
