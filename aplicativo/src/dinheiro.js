// "Entrar no dinheiro": os R$ 100 da prefeitura (ou do estado, ou do governo federal: lugar.js) são uma coluna, e cada área é um pedaço dela, com a altura do que vale. Tocar num pedaço entra nele. A área
// mostra em que gasta e as perguntas; tocar numa abre os quadros, uma resposta por tela (leitura, em telas.js). As frases e os números vêm prontos de
// scripts/areas.mjs, de scripts/estados.mjs (o estado e Brasília) e de scripts/federal.mjs.
import { caminhoAte, onde, sabeOnde } from "./avisos.js";
import { arquivo } from "./dados.js";
import { bandeira, desenho, desenhoDaArea, desenhoDoLugar, fundo } from "./desenhos.js";
import { bolinhas, coluna, deCadaCem, duasBarras, frase, lapis, mil, numeroGrande, pedaco, pilhas } from "./figuras.js";
import { linkDeComparar } from "./comparar.js";
import { emUf, FALAS } from "./lugar.js";
import { sumiu } from "./guardadas.js";
import { verNoMapa } from "./notas.js";
import { doBairro, naCidade, recadoDe } from "./perto.js";
import { seloDaNota } from "./pecas.js";
import { fonteDa, quadroDaPergunta } from "./perguntas.js";
import { abrirCartao, barraDoAlto, botaoVoltar, BOTAO_ENDERECO, BOTAO_FONTE, BOTAO_MANDAR, colunas, desviar, esperar, leitura, milhar, pintar, reais, semDados, SETA } from "./telas.js";
import { buscador, emCidade, escapar as x, moeda, numeroEFrase, paraBusca, simples } from "./texto.js";

const PORTE = (n) => (n >= 24 ? "g" : n >= 14 ? "m" : "");
const deCem = (a) => (a.texto ? `<span class="menos">menos de</span> ${reais(1)}` : reais(a.n));
/** A área por onde a pessoa entrou em cada lugar, para o pedaço certo crescer e encolher. */
const entrou = { cidade: "", estado: "", brasil: "" };
const faixa = (c, a, vai, cheia = true) => pedaco({ n: Math.max(a.n, 1), vale: a.vale ?? (a.texto ? 0.5 : a.n), nome: a.nome, sub: cheia && (a.n >= 14 || a.id === "outras") ? a.sub : "", valor: deCem(a), icone: desenhoDaArea(a.cod), href: `${c.raiz}${a.id === "outras" ? "outras" : `area/${a.id}`}`, classe: `area cor-${a.cod} ${PORTE(a.n)}${/\S{13}/.test(a.nome) ? " comprido" : ""}${a.id === vai ? " vai" : ""}` });

function telaPilha(d, c) {
  const por = entrou[c.lugar], vai = !por || d.areas.some((a) => a.id === por) ? por : "outras";
  const minusculo = (n) => (/^(Câmara|Assembleia|Justiça|Ministério)/.test(n) ? n.replace(/ e (Tribunal de Contas|Defensoria)$/, "") : n.charAt(0).toLowerCase() + n.slice(1)), [a, b, ...mais] = (d.outras ?? []).map((o) => minusculo(o.nome));
  const nomes = b ? (mais.length ? `${a}, ${b} e\u00a0mais\u00a0${mais.length}` : `${a} e ${b}`) : a;
  return { nome: "Para onde vai", titulo: `Para onde vai o dinheiro ${c.de}`, html: `<main class="cheia cidade">
    ${barraDoAlto(botaoVoltar(c.indice, c.noAlto), BOTAO_MANDAR)}
    <div class="topo-da-cidade">${fundo(c.lugar, c)}
      <p class="de-quem">${bandeira(c.lugar, c)}<b>${x(c.nome)}</b></p>
      <h1 tabindex="-1">De cada ${reais(100)} que ${c.lugar === "brasil" ? `<span data-na-imagem="o governo federal">ele</span>` : c.fala.quem} gastou em ${d.ano}</h1>
      ${d.aviso ? `<p class="atencao">${x(d.aviso)}</p>` : ""}
    </div>
    <div class="coluna inteira">${d.areas.map((a) => faixa(c, a.id === "outras" ? { ...a, sub: nomes } : a, vai)).join("")}</div>
    <a class="tudo" href="${c.raiz}cap/para-onde">Mais sobre para onde vai o dinheiro${SETA}</a>
  </main>` };
}

function telaOutras(d, c) {
  const soma = d.areas.find((a) => a.id === "outras").n;
  return { nome: "Outras áreas", titulo: `Outras áreas ${c.em}`, html: `<main class="cheia assunto cor-outras">
    ${barraDoAlto(botaoVoltar(`${c.raiz}dinheiro`, "Para onde vai"), BOTAO_ENDERECO)}
    <div class="cabeca">
      <div class="titulo">${desenhoDaArea("outras")}<h1 tabindex="-1">Outras áreas</h1></div>
      ${numeroGrande(reais(soma), `de cada ${reais(100)} ${c.fala.de}`)}
    </div>
    <div class="coluna solta">${d.outras.map((a) => faixa(c, { ...a, n: Math.min(a.n, 13), vale: a.texto ? 0.5 : a.n }, entrou[c.lugar], false)).join("")}</div>
    ${d.semConta ? `<p class="nota">${x(d.semConta)}</p>` : ""}
  </main>` };
}

/** A pergunta do governo federal que abre na cidade ou no estado de quem usa (scripts/federal/assuntos.mjs): "Quanto chega em Uberlândia?". Com `assunto`, a resposta é a parte
 *  dele na comparação (`juntos`). Quem não escolheu a cidade vai escolher. */
export function doMeuLugar(q, minha, juntos) {
  if (q.lugar === "estado" && minha?.uf === "DF") return null;
  if (q.df && minha?.uf === "DF") return doMeuLugar({ ...q, df: null, ...q.df }, minha, juntos);
  const em = !minha ? "" : q.lugar === "estado" ? emUf(minha.uf) : emCidade(minha.nome), p = juntos?.[q.assunto]?.p, n = p?.[0] === null ? 0 : p?.at(-1);   // sem a prefeitura, os R$ 100 não são os da cidade inteira
  if (!minha) return { p: q.p.replace(" {em}", ` ${q.lugar === "estado" ? "no meu estado" : "na minha cidade"}`), curta: "Escolha a sua cidade para ver", vai: "#/cidade" };
  return { p: q.p.replace("{em}", em), curta: !q.assunto || n ? q.curta.replace("{em}", em).replace("{n}", `${reais(n)} ${n === 1 ? "sai" : "saem"}`) : "A parte da prefeitura, do estado e do governo federal", vai: q.vai };
}
const linhaDaPergunta = (vai, { p, curta }) => `<li><a href="${vai}"><span><b>${x(p)}</b><small>${x(curta)}</small></span>${SETA}</a></li>`;

function telaArea(d, c, id, minha, juntos) {
  const a = d.abertas[id], miuda = a.partes.length > 0 && a.partes[0].n === undefined, valor = a.partes.map((p) => p.p), outra = d.outras?.some((o) => o.id === id), n = a.texto ? 0.5 : a.n;
  return { nome: a.nome, titulo: `${a.nome} ${c.em}`, fonte: () => fonteDaArea(c, d, { tipo: "area" }, id), html: `<main class="cheia assunto cor-${a.cod}">
    ${barraDoAlto(botaoVoltar(`${c.raiz}${outra ? "outras" : "dinheiro"}`, outra ? "Outras áreas" : "Para onde vai"), BOTAO_FONTE + BOTAO_MANDAR)}
    <div class="cabeca">
      <div class="titulo">${desenhoDaArea(a.cod)}<h1 tabindex="-1"${/\S{12}/.test(a.nome) ? ' class="comprido"' : ""}>${x(a.nome)}</h1></div>
      ${numeroGrande(a.texto ? `menos de ${reais(1)}` : reais(a.n), `de cada ${reais(100)} ${c.fala.de}`)}
      <span class="cem" role="img" aria-label="${n} de 100"><i style="width:${n}%"></i></span>
      <p class="no-ano">${x(a.v)} em ${d.ano}</p>
      ${d.aviso ? `<p class="atencao">${x(d.aviso)}</p>` : ""}
    </div>
    ${miuda ? `<ul class="miudas">${a.partes.map((p, i) => `<li><p><span>${x(p.nome)}</span><b>${x(p.v)}</b></p><span class="trilho solta"><i class="cheia-barra" style="width:${Math.max(1, (100 * valor[i]) / Math.max(...valor))}%"></i></span></li>`).join("")}</ul>` : a.partes.length > 1 ? coluna(a.partes) : ""}
    ${a.nota ? `<p class="nota da-area">${x(a.nota)}</p>` : ""}
    ${["saude", "educacao"].includes(id) && c.lugar !== "brasil" && c.uf !== "DF" ? verNoMapa(id, c.lugar === "cidade" ? c.ibge : c.uf) : ""}
    ${a.perguntas.length ? `<ul class="perguntas">${a.perguntas.map((q) => { if (q.tipo !== "lugar") return linhaDaPergunta(`${c.raiz}area/${id}/${q.id}`, q); const l = doMeuLugar(q, minha, juntos); return l ? linhaDaPergunta(l.vai, l) : ""; }).join("")}</ul>` : ""}
    ${["saude", "educacao"].includes(id) ? linkDeComparar(id, c, minha) : ""}
    ${a.cap ? `<a class="tudo" href="${c.raiz}cap/${a.cap}">${TODOS(a)}${SETA}</a>` : ""}
  </main>` };
}
/** O capítulo é da área ("Todos os números da saúde") ou de um assunto maior, que a inclui. */
const DO_CAPITULO = { servidores: "Mais sobre servidores e eleitos", ruas: "Mais sobre a cidade: casas, ruas, água", trabalho: "Mais sobre trabalho e empresas", "cuida-bem": "Mais sobre as contas da prefeitura", "nao-e-da-prefeitura": "O que não é da prefeitura" };
const TODOS = (a) => (a.mais ? x(a.mais) : ["10", "12"].includes(a.cod) ? `Todos os números ${x(a.de)}` : DO_CAPITULO[a.cap] ?? "Mais números");

// ---- Os quadros de uma área ----
const comprido = (nome) => (/\S{12}/.test(nome) ? "Aqui" : nome);
/** Cada sinal do resultado vira um quadro, com a pergunta dele: [a pergunta, o desenho, a pergunta da página que tem a mesma fonte]. */
const SINAIS = {
  Vacinas: ["Os bebês estão vacinados?", "seringa"], "Pré-natal": ["As grávidas fazem o pré-natal?", "bebe", "pre-natal"], "Internações": ["O posto evita a internação?", "cama"], Parto: ["Os bebês nascem perto de casa?", "casa", "parto-longe"],
  "Bebês": ["Quantos bebês morrem?", "bebe"], Vida: ["Quanto se vive aqui?", "bolo", "vida-longa"],
  Creche: ["As crianças estão na creche?", "bebe"], "1º ao 5º ano": ["Qual é a nota do 1º ao 5º ano?", "colunas", "ideb"], "6º ao 9º ano": ["Qual é a nota do 6º ao 9º ano?", "colunas", "ideb"], Atraso: ["Os alunos estão na série certa?", "caderno", "serie-certa"],
  Asfalto: ["As ruas têm asfalto?", "rua"], "Calçada": ["As ruas têm calçada?", "pessoa"], Bueiro: ["As ruas têm bueiro?", "gota"], "Árvore": ["As ruas têm árvore?", "arvore"],
  "Água": ["Quem recebe água da rede?", "gota", "saneamento"], Esgoto: ["Quem tem esgoto ligado à rede?", "torneira", "saneamento"], Casas: ["As casas são apertadas?", "casa", "casa"],
  Trajeto: ["Quem demora para chegar ao trabalho?", "onibus", "trajeto"], "Trânsito": ["Quantos morrem no trânsito?", "rua", "transito"], Lugares: ["Há lugares de cultura por perto?", "mascara", "cultura"],
  "Vegetação": ["A cidade perde vegetação?", "arvore", "ambiente"], Fogo: ["Quanto o fogo queima?", "arvore", "ambiente"], "Homicídios": ["A cidade é violenta?", "escudo", "seguranca"], Renda: ["Quantos vivem com pouco?", "coracao", "pobreza"], Emprego: ["Há emprego com carteira?", "pasta", "emprego"],
};
/** O palpite que a pessoa deu, enquanto o aplicativo está aberto: na volta, a resposta continua à vista. */
const palpites = new Map();

const QUADROS = {
  muito: (m, c, d) => ({ icone: desenho("moedas"), html: `${frase(m.frase)}
      ${pilhas([[comprido(c.nome), m.aqui, reais(milhar(m.aqui)), 1], ...(m.par ? [[c.fala.compara, m.par, reais(milhar(m.par)), 0]] : [])])}
      ${m.par ? "" : `<p class="nota">${x(m.nota)}</p>`}${d.aviso ? `<p class="atencao">${x(d.aviso)}</p>` : ""}` }),
  quem: (q, c, d) => ({ icone: desenho("empresas"), html: `${frase(q.frase)}${d.aviso ? `<p class="atencao">${x(d.aviso)}</p>` : ""}
      ${coluna(q.partes)}
      ${q.lista ? `<h3>${x(q.lista.titulo)}</h3>
      <ul class="lista">${q.lista.itens.map((i) => `<li><p><span>${x(i.nome)}</span><b>${moeda(i.v)}</b></p></li>`).join("")}</ul>${q.lista.nota ? `<p class="nota">${x(q.lista.nota)}</p>` : ""}` : ""}` }),
  onde: (o, c, d, id, a) => ({ icone: desenho(a.cod === "12" ? "escola" : "hospital"), html: `${frase(o.frase)}
      <a class="botao" href="${c.raiz}area/${id}/lugares">Ver ${a.cod === "12" ? "as" : "os"} do meu bairro</a>
      <ul class="lugares">${o.tipos.map((t) => `<li>${desenhoDoLugar(t.tipo)}<span>${x(t.nome)}</span><b>${milhar(t.n)}</b></li>`).join("")}</ul>
      ${o.outros ? `<p class="nota">${x(o.outros)}</p>` : ""}` }),
  mudou: (m, c, d, id, a) => ({ icone: desenho("colunas"), html: `${colunas(m.anos.map(([ano, v, t, s]) => [ano, t, v, s]), `A parte ${m.de} de cada R$ 100, ano a ano`, { junto: `para ${a.fala}` })}
      <p class="nota">${x([m.frase, m.nota].filter(Boolean).join(" "))}</p>` }),
};

/** A figura de um sinal: cem bolinhas, mil pontos, os lápis da nota ou as duas barras. */
function figuraDoSinal(s, c) {
  if (s.de === -10) return `<div class="notas-de-dez">${lapis(s.v, `Aqui, nota ${s.t[0]} de 10`)}</div>`;
  if (s.de <= 0 || s.v > s.de) return duasBarras([[comprido(c.nome), s.v, s.t[0], 1], ...(s.par === null ? [] : [[c.fala.compara, s.par, s.t[1], 0]])]);
  if (s.de === 100 && s.v >= 100 && !numeroEFrase(s.frase)) return "";                      // o cadastro com mais gente do que a cidade: cem bolinhas diriam "todos"
  if (s.de === 100 && s.v > 0 && s.v < 1) return mil(Math.max(1, Math.round(10 * s.v)));   // 0,2 de cada 100 são 2 de cada mil
  return s.de === 1000 ? mil(Math.round(s.v)) : bolinhas(s.de === 100 ? deCadaCem(s.v) : Math.round(s.v), s.de);
}
function quadroDoSinal(s, c, r, palpitar) {
  const [pergunta, icone] = SINAIS[s.nome] ?? [s.nome, "colunas"], chave = `${c.ibge}/${s.nome}`, m = numeroEFrase(s.frase), aberto = !palpitar || !m || palpites.has(chave);
  const nota = `${s.lado ? `<span class="selo">${x(s.de === -10 ? seloDaNota(s.lado, s.v, s.par) : s.lado)}</span>` : ""}<span>${x(s.nota)}</span>`, aviso = s.nome === (r.sinais.find((o) => o.nome === "Bebês") ?? r.sinais.find((o) => o.nome === "1º ao 5º ano") ?? r.sinais[0]).nome ? r.aviso : "";
  const resposta = (disse) => `${frase(s.frase)}<p class="ao-pe">${disse ? `<b>Você disse ${disse}.</b> ` : ""}${nota}</p>`;
  return { p: pergunta, icone: desenho(icone), lado: s.nome === "Bebês" ? "" : s.lado, html: `<div class="resposta"${aberto ? "" : ' role="status" tabindex="-1"'}>${aberto ? resposta(palpites.get(chave)) : `${numeroGrande("?", x(m[1]))}<p class="ao-pe" data-na-imagem="Qual é o seu palpite?">Qual é o seu palpite? Passe o dedo nas bolinhas e solte.</p>`}</div>
      <div class="figura${aberto ? "" : " palpite"}">${aberto ? figuraDoSinal(s, c) : bolinhas(0, 100, "Cem bolinhas para o seu palpite")}</div>
      ${aberto ? "" : `<button type="button" class="contorno ver">Ver a resposta</button>`}${aviso ? `<p class="nota">${x(aviso)}</p>` : ""}`,
  ligar: aberto ? undefined : (quadro) => ligarPalpite(quadro, deCadaCem(s.v), (disse) => { palpites.set(chave, disse); quadro.querySelector(".resposta").innerHTML = resposta(disse); }) };
}
/** A pessoa pinta com o dedo quantas de cem ela acha; quando solta, as bolinhas vão até a resposta e o palpite fica marcado. */
function ligarPalpite(quadro, certo, responder) {
  const figura = quadro.querySelector(".figura"), grade = figura.querySelector(".bolinhas"), bolas = [...grade.children], ver = quadro.querySelector(".ver"), num = quadro.querySelector(".num");
  let disse = 0, pronto = false, pintando = false;
  const pintar = (n) => { disse = n; bolas.forEach((b, i) => b.classList.toggle("sim", i < n)); num.textContent = n || "?"; };
  const naGrade = (e) => { const r = grade.getBoundingClientRect(), col = Math.min(9, Math.max(0, Math.floor((10 * (e.clientX - r.left)) / r.width))), lin = Math.min(9, Math.max(0, Math.floor((10 * (e.clientY - r.top)) / r.height))); return 10 * lin + col + 1; };
  const abrir = () => {
    if (pronto) return;
    pronto = true;
    figura.classList.remove("palpite");
    bolas.forEach((b, i) => { b.style.transitionDelay = `${Math.abs(i - disse) * 6}ms`; b.classList.toggle("sim", i < certo); b.classList.toggle("disse", disse > 0 && i === disse - 1); });
    grade.setAttribute("aria-label", `${certo} de 100`);
    const resposta = quadro.querySelector(".resposta"), noBotao = document.activeElement === ver;
    responder(disse);
    if (noBotao) resposta.focus({ preventScroll: true });
    ver.remove();
    quadro.dispatchEvent(new Event("respondeu", { bubbles: true }));   // relogio.js
  };
  // O dedo pode começar ao lado das bolinhas, mas ali só vale como palpite quando chega nelas de lado: um toque que treme não é.
  let de = null;
  const chegou = (e) => { const r = grade.getBoundingClientRect(); return Math.abs(e.clientX - de.clientX) > 10 && e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom; };
  figura.onpointerdown = (e) => { if (pronto) return; de = e; pintando = grade.contains(e.target); try { figura.setPointerCapture(e.pointerId); } catch { /* sem captura, vale enquanto o dedo está em cima */ } if (pintando) pintar(naGrade(e)); };
  figura.onpointermove = (e) => { if (pronto || !de) return; pintando ||= chegou(e); if (pintando) pintar(naGrade(e)); };
  figura.onpointerup = () => { de = null; if (pintando) { pintando = false; abrir(); } };
  figura.onpointercancel = () => { de = null; pintando = false; if (!pronto) pintar(0); };
  ver.onclick = abrir;
}

/** De onde vem o número de um quadro da área: a explicação dele e a fonte escrita na pergunta da página que usa os mesmos dados. */
const FONTES = { area: ["receitas", "areas"], muito: ["receitas"], mudou: ["receitas"], quem: { 10: "destino-saude", 12: "destino-educacao" }, onde: { 10: "postos", 12: "escolas" } };
async function fonteDaArea(c, d, q, area) {
  const a = d.abertas[area], qual = q.sinal ? [SINAIS[q.sinal.nome]?.[2] ?? "ibdm"] : [c.fala === FALAS.cidade ? FONTES[q.tipo] : "areas"].flat().map((f) => (typeof f === "object" ? f[a.cod] : f));
  const nossa = { area: `Do que ${c.fala.todos} em ${d.ano}, ${a.texto ?? reais(a.n)} de cada ${reais(100)} foram para ${a.fala}. As partes têm os nomes da conta oficial em palavras comuns.`, muito: q.nota, mudou: `É a parte ${a.de} em cada ${reais(100)} daquele ano. O gasto total também muda de um ano para o outro.` }[q.tipo] ?? "";
  return fonteDa(c, qual, nossa, q.sinal ? "ibdm" : "");
}

/** O endereço de cada sinal diz qual ele é, e não em que lugar da fila está: a fila muda quando a cidade ganha ou perde um número. Só "resultado" é o primeiro. */
const doSinal = (s) => `resultado-${simples(s.nome).replaceAll(" ", "-")}`, oSinal = (q, id) => (id === "resultado" ? q.sinais[0] : q.sinais.find((s) => doSinal(s) === id));
async function telaPergunta(d, c, area, id) {
  const a = d.abertas[area], daPagina = a.perguntas.some((q) => q.tipo === "pagina") ? await arquivo("tudo", c.ibge) : null, volta = `${c.raiz}area/${area}`;
  let palpitar = true;   // um palpite por área: no primeiro número que é de cada cem
  const quadros = a.perguntas.filter((q) => q.tipo !== "lugar").flatMap((q) => {
    const rota = `${volta}/${q.id}`;
    if (q.tipo === "pagina") return daPagina?.perguntas[q.id] ? [{ ...quadroDaPergunta(daPagina, c, q.id), guarda: `${c.raiz}p/${q.id}`, rota, p: q.p }] : q.id === id ? [null] : [];
    if (q.tipo !== "resultado") return [{ rota, p: q.p, fonte: () => fonteDaArea(c, d, q, area), ...QUADROS[q.tipo](q, c, d, area, a) }];
    if (id === q.id) id = doSinal(q.sinais[0]);
    return q.sinais.map((s) => {
      const podeSer = palpitar && s.de === 100 && s.v >= 1 && !!numeroEFrase(s.frase);
      if (podeSer) palpitar = false;
      return { rota: `${volta}/${doSinal(s)}`, fonte: () => fonteDaArea(c, d, { sinal: s }, area), ...quadroDoSinal(s, c, q, podeSer) };
    });
  });
  if (quadros.includes(null)) return null;
  const t = leitura({ lugar: c, cor: a.cod, volta, nomeDaVolta: a.nome, quadros, rota: `${volta}/${id}`, fim: `Voltar para ${a.fala}` });
  return { ...t, html: t.html.replace("<main ", `<main data-assunto="${x(a.nome)}" `), titulo: `${t.nome} ${a.nome} ${c.em}` };
}

function telaLugares(d, c, area) {
  const q = d.abertas[area].perguntas.find((p) => p.id === "onde");
  return { nome: "Procurar", titulo: `${q.p} ${c.nome}`, fonte: () => fonteDaArea(c, d, q, area), html: `<main class="cheia assunto cor-${d.abertas[area].cod}">
    ${barraDoAlto(botaoVoltar(`${c.raiz}area/${area}/onde`, q.p), BOTAO_FONTE)}
    <div class="miolo">
      <h1 tabindex="-1">Qual é o seu bairro?</h1>
      ${sabeOnde ? `<button type="button" class="contorno perto">${ALFINETE}<span>Usar onde estou</span></button>` : ""}
      <input class="busca" type="search" autocomplete="off" autocapitalize="words" spellcheck="false" placeholder="${x(q.busca)}" aria-label="${x(q.busca)}" enterkeyhint="search">
      <p class="recado" role="status"></p>
      <ul class="lista-lugares"></ul>
      <p class="nota" role="status"></p>
    </div>
  </main>`, ligar: (tela) => ligarBusca(tela, q.lista, c) };
}
const VISTOS = 40;
const ALFINETE = `<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linejoin="round" aria-hidden="true"><path d="M12 21.500s7-6.700 7-12a7 7 0 0 0-14 0c0 5.300 7 12 7 12z"/><circle cx="12" cy="9.500" r="2.600"/></svg>`;
/** `lista`: [nome, tipo, bairro, endereço, telefone, CEP]; as escolas só têm os três primeiros. */
function ligarBusca(tela, lista, c) {
  const campo = tela.querySelector(".busca"), perto = tela.querySelector(".perto"), recado = tela.querySelector(".recado"), ul = tela.querySelector(".lista-lugares");
  const certos = lista.map((l) => [paraBusca(`${l[2]} ${l[0]}`), l]).sort((a, b) => a[1][2].localeCompare(b[1][2], "pt-BR"));
  let vistos = [];
  const listar = (so) => {
    const tem = buscador(campo.value), achados = so ?? (tem ? certos.filter(([t]) => tem(t)) : certos).map(([, l]) => l);
    vistos = achados.slice(0, VISTOS);
    ul.innerHTML = vistos.map(([nome, tipo, bairro, rua, telefone]) => { const t = `<span><b>${x(nome)}</b><small>${x([tipo, bairro].filter(Boolean).join(" · "))}</small></span>`; return `<li>${rua || telefone ? `<button type="button">${t}${SETA}</button>` : t}</li>`; }).join("");
    tela.querySelector(".nota").textContent = !achados.length ? "Não achamos esse nome. Tente só o começo, ou o bairro vizinho." : achados.length > VISTOS ? `E mais ${milhar(achados.length - VISTOS)}. Escreva o bairro para achar o seu.` : "";
  };
  campo.oninput = () => { recado.textContent = ""; listar(); };
  ul.onclick = (e) => { const b = e.target.closest("button"); if (b) abrirCartao(vistos[[...ul.children].indexOf(b.parentElement)][0], doLugar(vistos[[...ul.children].indexOf(b.parentElement)], c), b); };
  if (perto) perto.onclick = async () => {
    const texto = perto.querySelector("span");
    if (perto.getAttribute("aria-disabled")) return;
    const antes = campo.value;
    perto.setAttribute("aria-disabled", "true");
    texto.textContent = "Procurando…";
    const aqui = await onde();
    perto.removeAttribute("aria-disabled");
    texto.textContent = "Usar onde estou";
    if (!perto.isConnected || campo.value !== antes) return;   // a pessoa saiu daqui, ou preferiu escrever
    const achados = naCidade(aqui, c) ? doBairro(lista, aqui) : { lugares: [], como: "" };
    recado.textContent = recadoDe(aqui, c, achados);
    if (!achados.lugares.length) return;   // o que ela tinha escrito continua lá
    campo.value = achados.como === "bairro" ? achados.lugares[0][2] : "";
    listar(achados.lugares);
  };
  listar();
}
/** O endereço e o telefone de um lugar, com os botões de ligar e de ver o caminho. */
function doLugar([nome, tipo, bairro, rua, telefone, cep], c) {
  const numero = (telefone ?? "").replace(/\D/g, ""), destino = [/\d$/.test(rua ?? "") ? "" : nome, rua, bairro, `${c.nome} - ${c.uf}`].filter(Boolean).join(", ");
  return `<p>${x(tipo)}</p>${rua ? `<p>${x([rua, bairro].filter(Boolean).join(", "))}${cep ? `<br>CEP ${x(cep.replace(/^(\d{5})/, "$1-"))}` : ""}</p>` : ""}
    <div class="dois">${numero ? `<a class="contorno" href="tel:${numero.startsWith("0") ? numero : `+55${numero}`}">Ligar<small>${x(telefone)}</small></a>` : ""}${rua ? `<a class="contorno" href="${x(caminhoAte(destino))}">Ver o caminho<small>no mapa do celular</small></a>` : ""}</div>
    <p class="fonte">O endereço e o telefone são do cadastro do Ministério da Saúde e podem ter mudado.</p>`;
}

/** Os assuntos que não têm faixa nesta cidade abrem no capítulo. */
const SEM_FAIXA = { ruas: "ruas", saude: "saude", educacao: "educacao" };
/** Abre a coluna (dinheiro), as outras áreas (outras), uma área (area/saude) ou uma pergunta dela (area/saude/quem). */
export async function abrir([nome, area, id], c, mostrar, site, minha) {
  const aqui = location.hash, juntos = c.lugar === "brasil" && area && minha ? arquivo("juntos", minha.ibge) : null, pilha = arquivo("", c.ibge), outros = arquivo("tudo", c.ibge), d = await esperar(pilha, mostrar);   // os dois juntos: com a rede parada, a espera é uma só
  if (location.hash !== aqui) return;   // a pessoa já foi para outra tela
  if (!d) {
    const tudo = await esperar(outros, mostrar);
    if (location.hash !== aqui) return;
    if (tudo?.sempilha) sumiu();
    // A cidade que não entregou as contas tem os outros números; sem internet, a tela diz isso.
    return tudo?.sempilha ? desviar(nome === "area" && SEM_FAIXA[area] ? `${c.raiz}cap/${SEM_FAIXA[area]}` : c.indice) : semDados(c, mostrar);
  }
  if (nome === "outras" && !d.outras) return desviar(`${c.raiz}dinheiro`);
  const a = nome === "area" ? d.abertas[area] : null;
  const pergunta = id && a?.perguntas.find((q) => q.tipo !== "lugar" && q.id === (id === "lugares" ? "onde" : id.replace(/^(resultado)-.+$/, "$1")));
  if (id && !(pergunta?.tipo === "resultado" ? oSinal(pergunta, id) : pergunta)) { sumiu(); if (a) return desviar(`${c.raiz}area/${area}`); }
  if (nome === "area" && !a) return desviar(`${c.raiz}${c.fala === FALAS.cidade && SEM_FAIXA[area] ? `cap/${SEM_FAIXA[area]}` : "dinheiro"}`);
  const t = nome === "dinheiro" ? telaPilha(d, c) : nome === "outras" ? telaOutras(d, c) : !id ? telaArea(d, c, area, minha, await Promise.race([juntos, new Promise((r) => setTimeout(r, 1500))])) : id === "lugares" ? telaLugares(d, c, area) : await esperar(telaPergunta(d, c, area, id), mostrar);
  if (location.hash !== aqui) return;
  if (!t) return semDados(c, mostrar);
  if (nome !== "dinheiro") {
    entrou[c.lugar] = area ?? "outras";
    document.querySelectorAll(".pedaco.area").forEach((f) => f.classList.toggle("vai", f.getAttribute("href") === `${c.raiz}${area ? `area/${area}` : "outras"}`));
  }
  pintar({ ...t, site: area ? new URL(a.a ?? `#${a.cap ?? "para-onde"}`, site).href : site }, mostrar);
}
