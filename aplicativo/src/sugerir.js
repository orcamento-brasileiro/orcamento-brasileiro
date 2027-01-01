// Sugerir o orçamento: os R$ 100 da prefeitura, como ela gastou, para a pessoa dividir do jeito dela. Para pôr num assunto, tira de outro: a conta fecha sempre em R$ 100.
// Nada sai do telefone: o resultado é uma imagem, que a pessoa manda para quem quiser. Endereços: #/sugerir, #/sugerir/minha e #/sugerir/quando.
import { arquivo, guardarSugestao, sugestao } from "./dados.js";
import { desenho, desenhoDaArea } from "./desenhos.js";
import { barraDoAlto, botaoVoltar, desviar, esperar, pintar, reais, semDados, SETA } from "./telas.js";
import { aCidade, deCidade, escapar as x } from "./texto.js";

const SITE = import.meta.env?.VITE_SITE || "https://orcamento.com.br";
const SAUDE = "10", EDUCACAO = "12", APOSENTADORIAS = "09", DIVIDAS = "28", RESTO = "resto";
const SINAL = (d) => `<svg width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true"><path d="${d}"/></svg>`, MAIS = SINAL("M12 5.500v13M5.500 12h13"), MENOS = SINAL("M5.500 12h13");
const CADEADO = `<svg class="cadeado" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6.500 11h11v8.500h-11zM8.500 11V8a3.500 3.500 0 0 1 7 0v3"/></svg>`;
const PRIMEIRO = ["Mais médicos", "Remédio no posto", "Exame mais rápido", "Posto mais perto"];

/** As linhas da conta: saúde, educação, as três maiores das outras áreas, todo o resto e as aposentadorias. As dívidas ficam presas, porque já foram acertadas: quando estão
 *  entre as três maiores têm a linha delas; senão, são o mínimo (`pelo`) de todo o resto. Somam R$ 100, como as da tela da prefeitura. */
export function linhasDaConta({ areas, outras = [] }) {
  const todas = [...areas.filter((a) => a.cod !== "outras"), ...outras], de = (cod) => todas.find((a) => a.cod === cod), linha = (a, mais) => ({ cod: a.cod, nome: a.nome, n: a.n, pelo: 0, ...mais });
  const maiores = todas.filter((a) => a.n && ![SAUDE, EDUCACAO, APOSENTADORIAS].includes(a.cod)).sort((a, b) => b.n - a.n).slice(0, 3), presa = (a, sub) => linha(a, { presa: true, pelo: a.n, sub });
  const dividas = maiores.some((a) => a.cod === DIVIDAS) ? null : de(DIVIDAS), aposentadorias = de(APOSENTADORIAS);
  const l = [SAUDE, EDUCACAO].map(de).filter(Boolean).map((a) => linha(a)).concat(maiores.filter((a) => a.cod !== DIVIDAS).map((a) => linha(a)));
  const presas = [...(aposentadorias?.n ? [presa(aposentadorias, "direito de quem já se aposentou")] : []), ...maiores.filter((a) => a.cod === DIVIDAS).map((a) => presa(a, "já foram acertados"))];
  const resto = 100 - [...l, ...presas].reduce((s, a) => s + a.n, 0);
  return [...l, ...(resto ? [{ cod: RESTO, nome: "Todo o resto", n: resto, pelo: dividas?.n ?? 0, sub: dividas?.n ? `${reais(dividas.n)} ${dividas.n === 1 ? "é" : "são"} de dívidas e repasses` : "" }] : []), ...presas];
}
/** "R$ 46 milhões", "R$ 1,2 bilhão", "R$ 350 mil". Com `vezes`, quanto são tantos desses, a partir do número já arredondado e sem arredondar de novo: as pessoas somam o que leem.
 *  Três vezes R$ 450 milhões são R$ 1,35 bilhão. */
export function porExtenso(v, vezes = 1) {
  const NOMES = [["", ""], ["mil", "mil"], ["milhão", "milhões"], ["bilhão", "bilhões"]];
  let qual = v >= 999.5e6 ? 3 : v >= 999.5e3 ? 2 : v >= 1e3 ? 1 : 0;
  const n = v / 1000 ** qual, casas = qual > 1 && n < 9.95 ? 1 : 0;
  let total = (Math.round(n * 10 ** casas) * vezes) / 10 ** casas;
  if (qual && qual < 3 && total >= 1000) { total /= 1000; qual++; }
  return reais(`${new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 3 }).format(total)}${qual ? `\u00a0${NOMES[qual][total < 2 ? 0 : 1]}` : ""}`);
}

/** A divisão da pessoa: o que já tinha feito, se é desta cidade e destas contas. */
function minhaConta(d, linhas) {
  const guardada = sugestao(), serve = guardada?.ibge === d.ibge && guardada.ano === d.ano;
  return { valores: linhas.map((l) => Math.max(l.pelo, l.n + (serve && !l.presa ? guardada.mais[l.cod] ?? 0 : 0))), antes: serve ? guardada.antes ?? -1 : -1 };
}
const guardar = (d, linhas, { valores, antes }) => guardarSugestao({ ibge: d.ibge, ano: d.ano, mais: Object.fromEntries(linhas.map((l, i) => [l.cod, valores[i] - l.n]).filter(([, v]) => v)), antes });
const maiuscula = (t) => t.charAt(0).toUpperCase() + t.slice(1);
const somar = (v) => v.reduce((a, b) => a + b, 0), cor = (cod) => `cor-${cod === RESTO ? "outras" : cod}`, figura = (cod) => `<span class="${cor(cod)}">${cod === RESTO ? desenho("partes") : desenhoDaArea(cod)}</span>`;

function telaDividir(d, c) {
  const linhas = linhasDaConta(d), conta = minhaConta(d, linhas);
  return { nome: "Mudar de novo", titulo: "Sugerir o orçamento", site: `${SITE}${c.caminho}/`, html: `<main class="cheia assunto cor-geral sugerir">
    ${barraDoAlto(botaoVoltar("#/participar", "Participar"))}
    <div class="miolo">
      <h1 tabindex="-1">Como você dividiria os ${reais(100)} da prefeitura?</h1>
      <p class="sub-do-mapa">${x(maiuscula(aCidade(c.nome)))} gastou assim em ${d.ano}. Para pôr mais num assunto, tire de outro.</p>
      ${d.aviso ? `<p class="atencao">${x(d.aviso)}</p>` : ""}
      <div class="os-cem" aria-hidden="true">${linhas.map((l, i) => `<i class="${cor(l.cod)}" data-i="${i}"></i>`).join("")}</div>
      <ul class="dividir">${linhas.map((l, i) => `<li>${figura(l.cod)}<span class="qual">${x(l.nome)}${l.sub ? `<small>${x(l.sub)}</small>` : ""}</span><span class="passos-da-conta">${l.presa ? "" : `<button type="button" data-i="${i}" data-d="-1" aria-label="Menos para ${x(l.nome)}">${MENOS}</button>`}<output data-i="${i}"${l.presa ? "" : ' aria-live="polite"'}></output>${l.presa ? CADEADO : `<button type="button" data-i="${i}" data-d="1" aria-label="Mais para ${x(l.nome)}">${MAIS}</button>`}</span></li>`).join("")}</ul>
      <p class="nota">Saúde e educação têm um mínimo, garantido por lei.</p>
      <button type="button" class="simples" id="desfazer" hidden>Voltar ao que foi</button>
    </div>
    <div class="pe-da-conta"><button type="button" class="botao" id="ver" aria-live="polite"></button></div>
  </main>`, ligar(tela) {
    const ver = tela.querySelector("#ver"), desfazer = tela.querySelector("#desfazer");
    const mostrar = () => {
      const { valores } = conta, falta = 100 - somar(valores), mudou = valores.some((v, i) => v !== linhas[i].n);
      tela.querySelectorAll("output").forEach((o) => { const i = Number(o.dataset.i); o.textContent = reais(valores[i]); o.classList.toggle("mudou", valores[i] !== linhas[i].n); });
      tela.querySelectorAll(".os-cem i").forEach((f) => { f.style.flexGrow = valores[Number(f.dataset.i)]; });
      tela.querySelectorAll(".passos-da-conta button").forEach((b) => { const i = Number(b.dataset.i); b.disabled = b.dataset.d === "-1" ? valores[i] <= linhas[i].pelo : valores[i] >= 90; });
      ver.textContent = falta < 0 ? `Tire ${reais(-falta)} de outro assunto` : falta > 0 ? `Ponha ${reais(falta)} em algum assunto` : mudou ? "Ver a minha sugestão" : "Toque em + ou −";
      ver.setAttribute("aria-disabled", String(!!falta || !mudou));
      desfazer.hidden = !mudou;
    };
    tela.querySelector(".dividir").onclick = (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      conta.valores[Number(b.dataset.i)] += Number(b.dataset.d);
      guardar(d, linhas, conta);
      mostrar();
    };
    desfazer.onclick = () => { conta.valores = linhas.map((l) => l.n); conta.antes = -1; guardar(d, linhas, conta); mostrar(); tela.querySelector("h1").focus({ preventScroll: true }); };
    ver.onclick = () => { if (ver.getAttribute("aria-disabled") === "false") location.hash = "#/sugerir/minha"; };
    mostrar();
  } };
}

function telaMinha(d, c) {
  const linhas = linhasDaConta(d), conta = minhaConta(d, linhas), mudancas = linhas.map((l, i) => ({ ...l, novo: conta.valores[i], mais: conta.valores[i] - l.n })).filter((l) => l.mais).sort((a, b) => b.mais - a.mais);
  if (somar(conta.valores) !== 100 || !mudancas.length) return null;
  const naSaude = mudancas.some((l) => l.cod === SAUDE && l.mais > 0), um = d.total / 100, nome = (l) => (l.cod === RESTO ? "todo o resto" : l.nome);
  const frase = (l) => `${l.mais > 0 ? "mais" : "menos"} ${reais(Math.abs(l.mais))} para ${nome(l)}`, todas = mudancas.map(frase);
  return { nome: "A sua sugestão", titulo: "A sua sugestão", site: `${SITE}${c.caminho}/`, assina: { texto: `A minha sugestão para os ${reais(100)} da prefeitura ${deCidade(c.nome)}: ${todas.slice(0, -1).join(", ")} e ${todas.at(-1)}.` }, html: `<main class="cheia assunto cor-geral sugerir">
    ${barraDoAlto(botaoVoltar("#/sugerir", "Mudar de novo"))}
    <div class="miolo">
      <h1 tabindex="-1" data-na-imagem="A minha sugestão para ${x(aCidade(c.nome))}">A sua sugestão para ${x(aCidade(c.nome))}</h1>
      <p class="sub-do-mapa">${d.total ? `De cada ${reais(100)} da prefeitura. Cada ${reais(1)} ${/milhões|bilhões|mil$/.test(porExtenso(um)) ? "são" : "é"} ${porExtenso(um)} por ano.` : `De cada ${reais(100)} da prefeitura.`}</p>
      <ul class="mudancas">${mudancas.map((l) => `<li>${figura(l.cod)}<span>${x(l.nome)}<small>de ${reais(l.n)} para ${reais(l.novo)}</small></span><b>${l.mais > 0 ? "+" : "−"}\u00a0${reais(Math.abs(l.mais))}${d.total ? `<small>${porExtenso(um, Math.abs(l.mais))}</small>` : ""}</b></li>`).join("")}</ul>
      ${naSaude ? `<p class="texto so-na-imagem"></p><h2 class="fora-da-imagem">Na saúde, o que vem primeiro?</h2>
      <div class="escolher fora-da-imagem" role="group" aria-label="Na saúde, o que vem primeiro?">${PRIMEIRO.map((p, i) => `<button type="button" data-i="${i}" aria-pressed="${i === conta.antes}">${p}</button>`).join("")}</div>` : ""}
      <button type="button" class="botao" data-mandar>Mandar a minha em imagem</button>
      <ul class="perguntas menores"><li><a href="#/sugerir/quando"><span><b>Quando a sua opinião conta?</b><small>Antes da votação do orçamento, a lei pede que a população seja ouvida</small></span>${SETA}</a></li></ul>
      <p class="nota fora-da-imagem">A sua sugestão fica só no seu telefone até você mandar.</p>
    </div>
  </main>`, ligar(tela) {
    const grupo = tela.querySelector(".escolher"), dito = tela.querySelector(".so-na-imagem");
    if (!grupo) return;
    const mostrar = () => { grupo.querySelectorAll("button").forEach((b, i) => b.setAttribute("aria-pressed", String(i === conta.antes))); dito.textContent = PRIMEIRO[conta.antes] ? `Na saúde, primeiro: ${PRIMEIRO[conta.antes].toLowerCase()}` : ""; };
    grupo.onclick = (e) => { const b = e.target.closest("button"); if (!b) return; conta.antes = conta.antes === Number(b.dataset.i) ? -1 : Number(b.dataset.i); guardar(d, linhas, conta); mostrar(); };
    mostrar();
  } };
}

const PASSOS = [["A prefeitura escreve", "Ela propõe quanto cada assunto vai ter no ano seguinte."], ["A população é ouvida", "A lei pede audiência pública, aberta a qualquer pessoa. É aqui que a sua sugestão pode ser levada."], ["Os vereadores votam", "Eles podem mudar a proposta, com emendas. Depois disso, vira a lei do orçamento."]];
const telaQuando = () => ({ nome: "Quando a sua opinião conta", titulo: "Quando a sua opinião conta?", html: `<main class="cheia assunto cor-geral">
    ${barraDoAlto(botaoVoltar("#/sugerir", "Sugerir"))}
    <div class="miolo">
      <h1 tabindex="-1">Quando a sua opinião conta?</h1>
      <p class="texto">Todo ano, antes de o orçamento ser votado:</p>
      <ol class="em-passos">${PASSOS.map(([t, s], i) => `<li><i>${i + 1}</i><span><b>${t}</b>${s}</span></li>`).join("")}</ol>
      <p class="nota">Lei de Responsabilidade Fiscal, artigo 48, e Estatuto da Cidade, artigo 44. As datas mudam de cidade para cidade.</p>
    </div>
  </main>` });

export async function abrir([, parte], c, mostrar) {
  if (!c || c.uf === "DF") return desviar("#/participar");   // Brasília não tem prefeitura
  if (parte === "quando") return pintar(telaQuando(), mostrar);
  const aqui = location.hash, d = await esperar(arquivo("", c.ibge), mostrar);
  if (location.hash !== aqui) return;
  if (!d?.areas) return semDados({ de: deCidade(c.nome) }, mostrar);
  const t = parte === "minha" ? telaMinha(d, c) : telaDividir(d, c);
  return t ? pintar(t, mostrar) : desviar("#/sugerir");
}
