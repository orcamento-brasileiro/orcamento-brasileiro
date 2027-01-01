// O mapa do dinheiro: o país por estado, o estado por cidade e a cidade com as vizinhas, e as cinco perguntas que dá para fazer a ele. Os contornos vêm dentro do
// aplicativo (malha.js); os números, de scripts/mapas.mjs, ficam guardados no aparelho depois da primeira vez. Endereços: #/mapa/<tema>/<UF ou BR>,
// #/mapa/<tema>/<UF>/cidades, #/mapa/<tema>/<ibge>, #/mapa/<tema>/estados e #/mapa/outra.
import CIDADES from "./cidades.json";
import { arquivo } from "./dados.js";
import { desenho } from "./desenhos.js";
import { deUf } from "./lugar.js";
import { caixa, caminho, clara, corDe, cores, MEDIDA, meio, moldura, nomesDasFaixas, nomesQueCabem, pontos, SEM_COR } from "./malha.js";
import { barraDoAlto, botaoVoltar, BOTAO_FONTE, BOTAO_MANDAR, desviar, emLugar, esperar, milhar, pintar, reais, semDados, SETA, voltarPara } from "./telas.js";
import { aCidade, deCidade, emCidade, escapar as x, procurar, UFS } from "./texto.js";

const SITE = import.meta.env?.VITE_SITE || "https://orcamento.com.br";
/** O que toda tela de mapa tem: a página do site e o que assina a imagem de mandar. */
const MAPA = { site: `${SITE}/mapa/`, assina: { assina: "Mapa do dinheiro", lugar: "mapa" } };
/** Onde está cada número na linha de uma cidade (scripts/mapas.mjs). */
const DE_FORA = [0, 1, 2], PROPRIA = 3, EMPRESTIMOS = 4, OBRAS = 7;
const origem = (l) => (l?.[0] === null || !l ? null : DE_FORA.reduce((s, i) => s + l[i], 0));
/** `estados` e `cidades`: os números em que a cor muda. `ve`, o que a cidade mostra. */
const TEMAS = {
  origem: { p: "De onde vem o dinheiro das prefeituras?", icone: ["moedas", "17"], cor: "#2f8f86", estados: [60, 70, 80], cidades: [60, 80, 90], ve: origem,
    legenda: (das) => `De cada ${reais(100)}${das}, quanto vem de Brasília e do estado`, doEstado: `de cada ${reais(100)} das prefeituras vêm de Brasília e do estado`, daCidade: `de cada ${reais(100)} vêm de fora`, assunto: (n) => `De onde vem o dinheiro ${n}` },
  saude: { p: "Quanto as prefeituras usam na saúde?", icone: ["maleta", "10"], cor: "#d8663f", estados: [21, 24, 27], cidades: [21, 24, 28], ve: (l) => l?.[5] ?? null,
    legenda: (das) => `De cada ${reais(100)}${das || " das prefeituras"}, quanto vai para a saúde`, doEstado: `de cada ${reais(100)} das prefeituras foram para a saúde`, daCidade: `de cada ${reais(100)} da prefeitura foram para a saúde`, assunto: (n) => `O que vai para a saúde, ${n.replace(/^d/, "n")}` },
  educacao: { p: "Quanto as prefeituras usam na educação?", icone: ["livro", "12"], cor: "#3d7fc4", estados: [25, 30, 35], cidades: [23, 29, 36], ve: (l) => l?.[6] ?? null,
    legenda: (das) => `De cada ${reais(100)}${das || " das prefeituras"}, quanto vai para a educação`, doEstado: `de cada ${reais(100)} das prefeituras foram para a educação`, daCidade: `de cada ${reais(100)} da prefeitura foram para a educação`, assunto: (n) => `O que vai para a educação, ${n.replace(/^d/, "n")}` },
  emendas: { p: "Quem mandou mais emendas?", icone: ["carta", "emendas"], cor: "#5cb58a" },
  obras: { p: "Onde há obras paradas?", icone: ["cone", "15"], cor: "#4fa9a1" },
};
const nomeDaUf = (uf) => (uf === "BR" ? "Brasil" : UFS[uf]);
const acharCidade = (ibge) => CIDADES.find((c) => c[2] === Number(ibge));
const cidadesDe = (uf) => CIDADES.filter((c) => c[1] === uf);   // da maior para a menor

// ---- Os contornos ----
let malha = null;
const aneis = new Map();
/** Os anéis de uma cidade ("3170206") ou de um estado ("MG"), lidos uma vez só. */
function aneisDe(qual) {
  if (!aneis.has(qual)) aneis.set(qual, (malha.uf[qual] ?? malha.mun[qual]?.slice(2) ?? []).map(pontos));
  return aneis.get(qual);
}
const abrirMalha = async () => { malha ??= (await import("./malha.json")).default; };
const svg = (m, rotulo, dentro) => `<svg class="mapa" viewBox="0 0 ${m.largura} ${m.altura}" role="img" aria-label="${x(rotulo)}">${dentro}</svg>`;
let pais = null;
/** O país, com o caminho e o meio de cada estado: é sempre o mesmo desenho. */
function oPais() {
  if (pais) return pais;
  const ufs = Object.keys(malha.uf), m = moldura(caixa(ufs.flatMap(aneisDe)));
  return pais = { ...m, estados: ufs.map((uf) => ({ uf, d: caminho(aneisDe(uf), m), meio: m.ponto(...meio(aneisDe(uf))) })) };
}

// ---- O país, por estado ----
const legenda = (t, texto, faixas) => `<div class="legenda-do-mapa"><p>${x(texto)}</p><ol>${cores(t.cor).map((c, i) => `<li><i style="background:${c}"></i>${nomesDasFaixas(faixas)[i]}</li>`).join("")}</ol></div>`;
const linha = (onde, nome, { sub = "", valor = "" } = {}) => `<li><a href="${onde}"><span><b>${x(nome)}</b>${sub ? `<small>${x(sub)}</small>` : ""}</span>${valor ? `<em>${x(valor)}</em>` : ""}${SETA}</a></li>`;
const numero = (nome, n, frase, parte, cor) => `<div class="cartao-do-mapa"><h2>${x(nome)}</h2><p class="grande">${n === "" ? "" : `<span class="num p">${x(n)}</span>`}<span class="ao-lado">${x(frase)}</span></p>${parte ? `<span class="cem"><i style="width:${parte}%;background:${cor}"></i></span>` : ""}</div>`;
const rosto = (fotos, nome) => `<span class="rosto">${fotos?.[nome] ? `<img src="${x(fotos[nome])}" alt="">` : x(nome.charAt(0))}</span>`;
/** Os rostos que ficariam um em cima do outro, ou em cima da divisa, vão um pouco para o lado: [x, y] em pontos da tela. */
const DESVIO = { CE: [-8, -14], RN: [13, -22], PB: [20, -8.5], PE: [-7, 2], AL: [18, 8], SE: [5, 19], PI: [-4, 4], BA: [-10, 4], ES: [16, 4], RJ: [14, 12], GO: [-8, 12], SP: [0, 2], SC: [12, 7], PR: [-6, 0], TO: [0, 4], MS: [0, 4] };
/** Os pontos das obras: um por cidade, do tamanho de quantas pararam. Um caminho só, que não atrapalha o toque. */
const bolhas = (d, m) => Object.entries(d.mun).filter(([ibge, l]) => l[OBRAS] && malha.mun[ibge]).sort((a, b) => b[1][OBRAS] - a[1][OBRAS])
  .map(([ibge, l]) => { const [cx, cy] = m.ponto(malha.mun[ibge][0], malha.mun[ibge][1]), r = Math.round((0.8 + Math.sqrt(l[OBRAS]) * 0.62) * MEDIDA); return `M${cx - r} ${cy}a${r} ${r} 0 1 0 ${2 * r} 0a${r} ${r} 0 1 0 ${-2 * r} 0`; }).join("");

/** O mapa do país é a tela do botão Mapa, sem voltar. Aberto pela busca do Início ("?busca"), tem. */
const daBusca = () => (location.hash.endsWith("?busca") ? "?busca" : "");
/** O que se lê embaixo do mapa, do estado tocado (ou do país inteiro). */
function doLugar(tema, d, uf, c, fotos) {
  const t = TEMAS[tema], e = d.uf[uf], nome = nomeDaUf(uf), estados = `#/mapa/${tema}/estados`, daPessoa = c?.uf === uf;
  const escolher = linha(estados, uf === "BR" ? "Escolher o estado pelo nome" : "Escolher outro estado pelo nome");
  if (tema === "emendas") return `<p class="fala">${x(nome)} recebeu <b>${x(e.emendas)}</b></p>
    ${e.quem.length ? `<h2 class="rotulo">Quem mandou mais, sozinho</h2><ul class="quem-mandou">${e.quem.map(([n, v]) => `<li>${rosto(fotos, n)}<span>${x(n)}</span><b>${x(v)}</b></li>`).join("")}</ul>` : `<p class="texto${uf === "BR" ? " fora-da-imagem" : ""}">${uf === "BR" ? "Toque num estado para ver quem mandou mais." : "Brasília fica fora da lista de quem mandou mais: muitos órgãos e entidades que recebem emendas têm sede lá."}</p>`}
    <ul class="perguntas menores">${escolher}</ul>`;
  if (tema === "obras") {
    const n = daPessoa ? d.mun[c.ibge]?.[OBRAS] ?? 0 : 0;
    return `${numero(nome, e.obras ? milhar(e.obras) : "", e.obras === 1 ? "obra com dinheiro federal está parada" : e.obras ? "obras com dinheiro federal estão paradas" : "Nenhuma obra na lista do TCU", 0)}
    <ul class="perguntas menores">${n && c.uf !== "DF" ? linha("#/p/obras-paradas", `E ${emCidade(c.nome)}?`, { valor: n === 1 ? "1 obra" : `${n} obras` }) : ""}${escolher}</ul>`;
  }
  return `${e[tema] === undefined ? numero(nome, "", "Brasília não tem prefeitura: o governo do Distrito Federal faz o trabalho dela e o do estado", 0) : numero(nome, reais(e[tema]), t.doEstado, e[tema], t.cor)}
    <ul class="perguntas menores">${uf === "BR" || uf === "DF" ? "" : linha(`#/mapa/${tema}/${uf}/cidades`, `Ver as ${milhar(e.n)} cidades`)}${escolher}</ul>`;
}
function telaDoPais(tema, d, uf, c, fotos) {
  const t = TEMAS[tema], m = oPais(), emendas = tema === "emendas", obras = tema === "obras", por = (e) => m.estados.find((k) => k.uf === e)?.d ?? "";
  const cor = (e) => (emendas ? clara(t.cor, 0.72) : obras ? "#efebe2" : corDe(t.cor, d.uf[e][tema], t.estados));
  return { nome: "Brasil", titulo: t.p, ...MAPA, tituloDaFonte: "Como fizemos o mapa", fonte: () => comoFizemos(tema, d), html: `<main class="cheia assunto com-mapa cor-${t.icone[1]}">
    ${barraDoAlto(daBusca() ? botaoVoltar("#/inicio", "Início") : "<span></span>", BOTAO_FONTE + BOTAO_MANDAR)}
    <div class="miolo">
      <h1 tabindex="-1">${t.p}</h1>
      <a class="outra-coisa fora-da-imagem" href="#/mapa/outra">Ver outra coisa no mapa</a>
      <div class="quadro-do-mapa">${svg(m, "Mapa do Brasil por estado", `${m.estados.map((e) => `<path data-uf="${e.uf}" d="${e.d}" fill="${cor(e.uf)}"/>`).join("")}${obras ? `<path class="bolhas" fill-opacity=".8" d="${bolhas(d, m)}"/>` : ""}<path class="aqui" d="${por(uf)}"/>`)}${emendas ? m.estados.filter((e) => d.uf[e.uf].quem.length).map((e) => { const [dx, dy] = DESVIO[e.uf] ?? [0, 0]; return `<span class="no-mapa" data-uf="${e.uf}" style="left:${((100 * (e.meio[0] + dx * MEDIDA)) / m.largura).toFixed(2)}%;top:${((100 * (e.meio[1] + dy * MEDIDA)) / m.altura).toFixed(2)}%">${rosto(fotos, d.uf[e.uf].quem[0][0])}</span>`; }).join("") : ""}</div>
      ${emendas ? `<p class="nota">O rosto é de quem mandou mais dinheiro para cada estado em ${d.emendas}.</p>` : obras ? `<p class="nota">Cada ponto é uma cidade. Ponto maior, mais obras paradas.</p>` : legenda(t, t.legenda(""), t.estados)}
      <div id="do-lugar" class="do-lugar" aria-live="polite">${doLugar(tema, d, uf, c, fotos)}</div>
      ${emendas ? `<p class="nota">O total soma também as emendas de bancada e de comissão.</p>` : obras ? `<p class="nota">Lista do TCU de ${d.obras.em}: ${milhar(d.obras.total)} no país. Em ${milhar(d.obras.semCidade)} delas falta a cidade.</p>` : ""}
    </div>
  </main>`, ligar(tela) {
    tela.querySelector(".quadro-do-mapa").onclick = (e) => {
      const novo = e.target.closest("[data-uf]")?.dataset.uf;
      if (!novo) return;
      uf = novo;
      tela.querySelector(".aqui").setAttribute("d", por(uf));
      tela.querySelector("#do-lugar").innerHTML = doLugar(tema, d, uf, c, fotos);
      // Em telefone pequeno, a resposta fica embaixo do que se vê.
      tela.querySelector("#do-lugar > :first-child").scrollIntoView({ block: "nearest", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
      emLugar(`#/mapa/${tema}/${uf}${daBusca()}`);
    };
  } };
}

// ---- As cidades de um estado ----
const valorDe = (t, l) => { const v = t.ve(l); return v === null ? "sem o número" : v === 0 ? `menos de ${reais(1)}` : reais(v); };
function telaDoEstado(tema, d, uf, c) {
  const t = TEMAS[tema], todas = cidadesDe(uf), desenhadas = todas.filter(([, , ibge]) => malha.mun[ibge]), m = moldura(caixa(aneisDe(uf))), minha = c?.uf === uf ? todas.find(([, , ibge]) => ibge === c.ibge) : null, nome = UFS[uf];
  const linhaDa = (k, sub = "") => linha(`#/mapa/${tema}/${k[2]}`, k[0], { sub, valor: valorDe(t, d.mun[k[2]]) }), comeco = minha ? linhaDa(minha, "a sua cidade") : linhaDa(todas[0], "a maior cidade do estado");
  const resumo = { origem: "são", saude: "a saúde fica com", educacao: "a educação fica com" }[tema];
  return { nome, titulo: `${t.p} ${nome}`, ...MAPA, tituloDaFonte: "Como fizemos o mapa", fonte: () => comoFizemos(tema, d), html: `<main class="cheia assunto com-mapa cor-${t.icone[1]}">
    ${barraDoAlto(botaoVoltar(`#/mapa/${tema}/${uf}`, "Brasil"), BOTAO_FONTE + BOTAO_MANDAR)}
    <div class="miolo">
      <h1 tabindex="-1">${x(nome)}</h1>
      <p class="sub-do-mapa">${t.assunto(`das ${milhar(todas.length)} prefeituras`)}</p>
      <div class="quadro-do-mapa muitas">${svg(m, `Mapa das cidades ${deUf(uf)}`, `${desenhadas.map(([, , ibge]) => `<path data-ibge="${ibge}" d="${caminho(aneisDe(ibge), m)}" fill="${corDe(t.cor, t.ve(d.mun[ibge]), t.cidades)}"/>`).join("")}${minha && malha.mun[c.ibge] ? `<path class="aqui" d="${caminho(aneisDe(c.ibge), m)}"/>` : ""}`)}</div>
      ${legenda(t, t.legenda(" da prefeitura"), t.cidades)}
      <input class="busca fora-da-imagem" type="search" autocomplete="off" autocapitalize="words" spellcheck="false" placeholder="Procurar uma cidade" aria-label="Procurar uma cidade" enterkeyhint="search">
      <p class="nota" role="status"></p>
      <ul class="perguntas menores" id="lista">${comeco}</ul>
      <p class="nota">Em metade das cidades ${x(deUf(uf))}, ${resumo} ${reais(d.uf[uf].meio[tema])} ou mais.</p>
    </div>
  </main>`, ligar(tela) {
    const campo = tela.querySelector(".busca"), lista = tela.querySelector("#lista"), aviso = tela.querySelector("[role=status]");
    campo.oninput = () => {
      const achadas = procurar(todas, campo.value, 8), tem = campo.value.trim();
      lista.innerHTML = tem ? achadas.map((k) => linhaDa(k, k === minha ? "a sua cidade" : "")).join("") : comeco;
      aviso.textContent = tem && !achadas.length ? `Não achamos essa cidade ${deUf(uf).replace(/^d/, "n").replace(/^ne /, "em ")}.` : "";
    };
    tela.querySelector(".quadro-do-mapa").onclick = (e) => { const ibge = e.target.closest("[data-ibge]")?.dataset.ibge; if (ibge) location.hash = `#/mapa/${tema}/${ibge}`; };
  } };
}

// ---- Uma cidade com as vizinhas ----
/** As cidades que aparecem na moldura da cidade e, primeiro, as que encostam nela. */
function emVolta(ibge, m, uf) {
  const dela = new Set(aneisDe(ibge).flatMap((a) => { const p = []; for (let i = 0; i < a.length; i += 2) p.push(a[i] * 1e6 + a[i + 1]); return p; })), perto = new Set([uf]);
  // Só os estados que entram na moldura: ler as cidades do país inteiro demoraria.
  for (const e of Object.keys(malha.uf)) { const c = caixa(aneisDe(e)), [x0, y0] = m.ponto(c[0], c[1]), [x1, y1] = m.ponto(c[2], c[3]); if (x1 > 0 && y1 > 0 && x0 < m.largura && y0 < m.altura) perto.add(e); }
  return CIDADES.filter(([, e, k]) => perto.has(e) && malha.mun[k]).map((k) => {
    const as = aneisDe(k[2]), d = caminho(as, m);
    let juntos = 0;
    if (d && k[2] !== ibge) for (const a of as) for (let i = 0; i < a.length; i += 2) if (dela.has(a[i] * 1e6 + a[i + 1])) juntos++;
    return { cidade: k, d, encosta: juntos > 1 };
  }).filter((k) => k.d);
}
function telaDaCidade(tema, d, k) {
  const t = TEMAS[tema], [nome, uf, ibge] = k, l = d.mun[ibge], v = t.ve(l), tem = malha.mun[ibge], m = tem ? moldura(caixa(aneisDe(ibge)), { cheio: 0.34, alto: 290 }) : null, volta = m ? emVolta(ibge, m, uf) : [];
  const nomes = m ? nomesQueCabem([[nome, ...m.ponto(tem[0], tem[1]), 15], ...volta.filter((o) => o.encosta).map(({ cidade: [n, , i] }) => [n, ...m.ponto(malha.mun[i][0], malha.mun[i][1]), 12])], m) : [];
  const partes = l && v !== null ? [[`Do governo ${deUf(uf)}`, l[0], t.cor], ["De Brasília", l[1], clara(t.cor, 0.28)], ["Do fundo das escolas", l[2], clara(t.cor, 0.55)], ["Da própria cidade", l[PROPRIA], "var(--resto)"], ["De empréstimos", l[EMPRESTIMOS], "var(--outro)"]].filter(([, n], i) => n || i === PROPRIA) : [];
  const corpo = uf === "DF" ? `<p class="fala">Brasília não tem prefeitura. O governo do Distrito Federal faz o trabalho dela e o do estado.</p>`
    : v === null ? `<p class="fala">${d.duvida.includes(ibge) ? `As contas de ${d.ano} que a prefeitura entregou podem ter erro. Por isso, ${x(aCidade(nome))} não entra neste mapa.` : `Não temos este número ${x(deCidade(nome))}: as contas de ${d.ano} não estão completas.`}</p>`
      : `<p class="grande"><span class="num p">${v === 0 ? `menos de ${reais(1)}` : reais(v)}</span><span class="ao-lado">${t.daCidade}</span></p>
      ${tema === "origem" ? `<span class="em-partes" aria-hidden="true">${partes.map(([, n, cor]) => `<i style="flex:${n};background:${cor}"></i>`).join("")}</span><ul class="partes-do-mapa">${partes.map(([n, r, cor]) => `<li><i style="background:${cor}"></i><span>${x(n)}</span><b>${reais(r)}</b></li>`).join("")}</ul>` : `<span class="cem"><i style="width:${Math.max(v, 0.5)}%;background:${t.cor}"></i></span>`}`;
  return { nome, titulo: `${t.p} ${nome}`, ...MAPA, tituloDaFonte: "Como fizemos o mapa", fonte: () => comoFizemos(tema, d), html: `<main class="cheia assunto com-mapa cor-${t.icone[1]}">
    ${barraDoAlto(botaoVoltar(uf === "DF" ? `#/mapa/${tema}/DF` : `#/mapa/${tema}/${uf}/cidades`, uf === "DF" ? "Brasil" : UFS[uf]), BOTAO_FONTE + BOTAO_MANDAR)}
    <div class="miolo">
      <h1 tabindex="-1">${x(nome)}</h1>
      ${m ? `<div class="quadro-do-mapa de-perto">${svg(m, `${nome} e as cidades vizinhas`, `<rect width="${m.largura}" height="${m.altura}" fill="${SEM_COR}"/>${volta.map(({ cidade: [, , i], d: o }) => `<path data-ibge="${i}" d="${o}" fill="${corDe(t.cor, t.ve(d.mun[i]), t.cidades)}"/>`).join("")}<path class="aqui" d="${caminho(aneisDe(ibge), m)}"/>${nomes.map((n) => `<text text-anchor="middle" paint-order="stroke" font-weight="600" font-family="sans-serif" font-size="${n.letra * MEDIDA}" x="${n.x}" y="${n.y}">${n.linhas.map((s, i) => `<tspan x="${n.x}" dy="${((i ? 1.1 : 0.35 - 0.55 * (n.linhas.length - 1)) * n.letra * MEDIDA).toFixed(1)}">${x(s)}</tspan>`).join("")}</text>`).join("")}`)}</div>` : ""}
      ${corpo}
      <a class="contorno" href="#/de/${ibge}/tudo">Abrir ${x(nome)}</a>
      <p class="nota">${volta.length > 1 ? `<span class="fora-da-imagem">Toque numa cidade vizinha para comparar. </span>` : ""}${tema === "origem" ? "Receita" : "Gasto"} de ${d.ano}.</p>
    </div>
  </main>`, ligar(tela) {
    const mapa = tela.querySelector(".quadro-do-mapa");
    if (mapa) mapa.onclick = (e) => { const outra = e.target.closest("[data-ibge]")?.dataset.ibge; if (outra && Number(outra) !== ibge) desviar(`#/mapa/${tema}/${outra}`); };
  } };
}

// ---- Escolher a pergunta e o estado ----
let daVez = "origem";
function telaOutra() {
  return { nome: "Mapa", titulo: "O que você quer ver no mapa?", ...MAPA, html: `<main class="cheia assunto cor-geral">
    ${barraDoAlto(botaoVoltar(`#/mapa/${daVez}`, "Mapa"))}
    <div class="cabeca"><h1 tabindex="-1">O que você quer ver no mapa?</h1></div>
    <ul class="perguntas menores com-desenho">${Object.entries(TEMAS).map(([id, t]) => `<li class="cor-${t.icone[1]}"><a href="#/mapa/${id}"${id === daVez ? ' aria-current="true"' : ""}>${desenho(t.icone[0])}<span><b>${t.p}</b></span>${SETA}</a></li>`).join("")}</ul>
  </main>`, ligar(tela) {
    // A escolha fica no lugar desta tela: voltar leva ao mapa de antes, e não à lista.
    tela.querySelectorAll(".perguntas a").forEach((a) => { a.onclick = (e) => { e.preventDefault(); desviar(a.getAttribute("href")); }; });
  } };
}
function telaEstados(tema, uf) {
  const ufs = Object.keys(UFS).sort((a, b) => UFS[a].localeCompare(UFS[b], "pt-BR"));
  return { nome: "Estados", titulo: "Escolha um estado", ...MAPA, html: `<main class="cheia assunto cor-geral">
    ${barraDoAlto(botaoVoltar(`#/mapa/${tema}`, "Mapa"))}
    <div class="miolo"><h1 tabindex="-1">Escolha um estado</h1>
    <ul class="estados">${["BR", ...ufs].map((e) => `<li><button type="button" data-uf="${e}"${e === uf ? ' aria-current="true"' : ""}>${e === "BR" ? "Brasil inteiro" : x(UFS[e])}</button></li>`).join("")}</ul></div>
  </main>`, ligar(tela) { tela.querySelectorAll("[data-uf]").forEach((b) => { b.onclick = () => voltarPara(`#/mapa/${tema}`, `#/mapa/${tema}/${b.dataset.uf}`); }); } };
}

// ---- De onde vêm os números ----
function comoFizemos(tema, d) {
  const textos = {
    origem: [["De onde vêm os números", "Cada prefeitura conta ao Tesouro Nacional o que recebeu e o que gastou. Somamos todas as de cada estado."], ["O que é o dinheiro de fora", "É o que o governo federal e o do estado passam para a prefeitura, mais o fundo das escolas, o Fundeb."]],
    saude: [["De onde vêm os números", "Cada prefeitura conta ao Tesouro Nacional quanto gastou em cada área. Somamos todas as de cada estado."], ["De onde sai esse dinheiro", "Uma parte é da prefeitura, e outra chega do governo federal e do estado. Aqui, as duas contam juntas."]],
    emendas: [["De onde vêm os números", `O Portal da Transparência, do governo federal, diz quem mandou cada emenda e quem recebeu. Somamos o que foi pago em ${d.emendas}.`], ["De quem é o rosto", "É de quem mandou mais dinheiro sozinho. As emendas de bancada e de comissão são de muitos políticos juntos, e por isso não têm rosto."], ["As fotos", "São da Câmara dos Deputados e do Senado Federal."]],
    obras: [["De onde vêm os números", `O Tribunal de Contas da União, o TCU, junta as obras paradas que recebem dinheiro do governo federal. A lista é de ${d.obras.em}.`], ["O que fica de fora", "As obras só com dinheiro da prefeitura ou do estado não estão nesta lista."]],
  };
  const contas = [["Quantas cidades entraram", `${milhar(d.cidades[tema])}. As que faltam não tinham os números completos de ${d.ano}, ou eles podem ter erro.`]];
  return [...(textos[tema] ?? textos.saude), ...(TEMAS[tema].ve ? contas : [])].map(([t, s]) => `<h3>${t}</h3><p>${x(s)}</p>`).join("");
}

/** Abre uma tela do mapa. `c`, a cidade escolhida, pode não existir. */
export async function abrir([, tema = "", onde = "", cidades], c, mostrar) {
  if (tema === "outra") return pintar(telaOutra(), mostrar);
  if (!TEMAS[tema]) return desviar("#/mapa/origem");
  const aqui = location.hash, t = TEMAS[tema];
  daVez = tema;
  const [d, fotos] = await esperar(Promise.all([arquivo("mapa", "brasil"), tema === "emendas" ? arquivo("rostos", "brasil") : null, abrirMalha()]), mostrar);
  if (location.hash !== aqui) return;
  if (!d) return semDados({ de: "do mapa" }, mostrar, "Não deu para abrir o mapa");
  const meu = !c || (c.uf === "DF" && t.ve) ? "BR" : c.uf;   // sem prefeitura, Brasília não tem o que mostrar: começa pelo país
  if (onde === "estados") return pintar(telaEstados(tema, meu), mostrar);
  const cidade = /^\d{7}$/.test(onde) && t.ve ? acharCidade(onde) : null;
  if (cidade) return pintar(telaDaCidade(tema, d, cidade), mostrar);
  if (onde && !d.uf[onde]) return desviar(`#/mapa/${tema}`);
  if (cidades === "cidades" && t.ve && !["BR", "DF"].includes(onde)) return pintar(telaDoEstado(tema, d, onde, c), mostrar);
  pintar(telaDoPais(tema, d, onde || meu, c, fotos), mostrar);
}
