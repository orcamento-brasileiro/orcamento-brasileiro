// "Todos os números": as mesmas perguntas da página da cidade (do estado, do governo federal) no site, um quadro por tela, feitas aqui dentro. Também a busca em todas elas (quem a mostra é o Início), as listas
// inteiras, as emendas e os contratos um por um. Os textos e os números vêm de scripts/dados.mjs, estados.mjs e federal.mjs; o desenho de cada pedaço está em pecas.js.
import { arquivo, gosta } from "./dados.js";
import { notaNaTela, verNoMapa } from "./notas.js";
import { desenhoDaPergunta } from "./desenhos.js";
import { frase } from "./figuras.js";
import { linkDeComparar } from "./comparar.js";
import { sumiu } from "./guardadas.js";
import { abreCom, cartaoDoRepasse, comFigura, desenhar, linhaDaLista, medidas } from "./pecas.js";
import { abrirCartao, barraDoAlto, BOTAO_ENDERECO, botaoVoltar, desviar, esperar, FORA, leitura, ligarColunas, milhar, pintar, semDados, SETA } from "./telas.js";
import { buscador, curta, escapar as x, moeda, numeroEFrase, paraBusca, primeiraFrase, rico, semMarcas, simples, visivel } from "./texto.js";

const COR = { saude: "10", educacao: "12", ruas: "15", emendas: "emendas", servidores: "servidores", compras: "compras", "cuida-bem": "28", "nao-e-da-prefeitura": "06", trabalho: "11", "nota-da-cidade": "17", contas: "28", "seguranca-g": "06", uniao: "04", empresas: "11", cidades: "15",
  carga: "13", divida: "28", juros: "28", bc: "04", lei: "11", regra: "16", previsoes: "19", aposentados: "09", "bolsa-familia": "08", politicos: "01", ministerios: "04", salarios: "servidores", obras: "26", defesa: "05", credito: "23" };
/** O capítulo sem pergunta (a prefeitura não declarou quanto recebeu) só tem o aviso, e nem o nome vem. */
/** O nome curto de cada assunto, no índice e no botão de voltar; o título inteiro fica na tela dele. */
const CURTO = { imposto: "Imposto", prefeitura: "Entrou e saiu", "de-onde": "De onde vem", "para-onde": "Para onde vai", saude: "Saúde", educacao: "Educação", ruas: "Ruas, casas e água", emendas: "Emendas", servidores: "Servidores e eleitos", compras: "Compras e contratos", "cuida-bem": "Cuida bem do dinheiro?", "nao-e-da-prefeitura": "O que não é da prefeitura", trabalho: "Trabalho e empresas", "nota-da-cidade": "Nota da cidade" };
const curto = (d, cap) => cap.k ?? CURTO[cap.id] ?? nomeDo(d, cap);   // os do estado e de Brasília vêm escritos (scripts/estados.mjs)
const nomeDo = (d, cap) => cap.n || (d.perguntas[cap.q[0]]?.p ?? "Sobrou ou faltou dinheiro?");
const capituloDa = (d, id) => d.capitulos.find((k) => k.q.includes(id));
/** A pergunta que abre o capítulo tem o nome dele: na lista, ela é o resumo. */
const nomeNaLista = (d, cap, id) => (!cap.n && id === cap.q[0] ? "Em resumo" : d.perguntas[id].p);
const tudoDa = (c) => arquivo("tudo", c.ibge);
const comPerguntas = (d) => d.capitulos.filter((k) => k.q.length);
/** Diz se a tela de um texto ("#/p/emendas") existe neste lugar, com o endereço dela aqui. */
const temTela = (d, c) => (rota) => { const [, tipo, id] = rota.split("/"); return (tipo === "p" ? !!d.perguntas[id] : tipo === "cap" ? d.capitulos.some((k) => k.id === id && k.q.length) : tipo === "emendas" ? d.n[id || "emendas"] > 0 : tipo === "contratos" && d.n.contratos > 0) && rota.replace("#/", c.raiz); };
/** O endereço da pergunta no site, para mandar. As do governo federal são de muitas páginas, e cada uma traz o dela inteiro. */
const noSite = (c, q) => (c.lugar === "brasil" ? q.no : `${q.no ?? ""}#${q.id}`);
/** As listas que são outra tela, na pergunta e no assunto a que pertencem. */
const LISTAS = { emendas: ["emendas", (n) => `Ver as ${milhar(n)} emendas`, "Ver a emenda"], contratos: ["contratos", (n) => `Ver os ${milhar(n)} contratos`, "Ver o contrato"] };
const linkDaLista = (d, c, id, classe) => (LISTAS[id] && d.n[id] ? `<a class="${classe}" href="${c.raiz}${LISTAS[id][0]}">${d.n[id] === 1 ? LISTAS[id][2] : LISTAS[id][1](d.n[id])}${classe === "contorno" ? "" : SETA}</a>` : "");

// ---- Uma pergunta ----
/** A primeira frase com número vira o número grande; o resto fica embaixo. Sem número, a frase é a resposta, em letra de título. */
function resposta({ p, b: blocos, r: respostas }, tem, abre) {
  const solta = !respostas.length && ["p", "portal"].includes(blocos[0]?.t), r = solta ? [blocos[0].x].filter(Boolean) : respostas, de = solta && blocos[0].t === "p" ? 1 : 0;   // sem resposta escrita, vale a primeira frase
  const primeiras = r.map(primeiraFrase), com = primeiras.slice(0, 2).findIndex((t) => numeroEFrase(t)), texto = (t) => (t ? `<p class="texto">${rico(t, tem)}</p>` : "");
  if (abre) return { topo: abre + r.map(texto).join(""), de };
  if (com >= 0) return { topo: `${frase(primeiras[com], tem)}${texto(r[com].slice(primeiras[com].length).trim())}${r.filter((_, i) => i !== com).map(texto).join("")}`, de };
  if (!r.length) return { topo: "", de };
  const repete = simples(semMarcas(primeiras[0])) === simples(p), comprida = semMarcas(primeiras[0]).length > 130;
  return { topo: comprida || repete ? r.map(texto).join("") : `${frase(primeiras[0], tem)}${texto(r[0].slice(primeiras[0].length).trim())}${r.slice(1).map(texto).join("")}`, de };
}
const listaDe = (l) => (l.length > 1 ? `<ul class="pontos">${l.map((t) => `<li>${t}</li>`).join("")}</ul>` : `<p>${l[0]}</p>`);
function corpo(d, c, q, ano) {
  const tem = temTela(d, c), { topo, de } = resposta(q, tem, abreCom(q));
  return `${q.anos ? `<label class="ano">Ano <select>${q.anos.map((a) => `<option${a === ano ? " selected" : ""}>${a}</option>`).join("")}</select></label>` : ""}<div class="corpo-da-resposta">${topo}${desenhar(comFigura(q, tem), tem, `${c.raiz}p/${q.id}`, de)}</div>
    ${linkDaLista(d, c, q.id, "contorno")}`;
}
/** De onde vem o número: como a conta é feita, o que ela não diz e a fonte. Vai na folha que o botão "?" abre. */
function metodo(d, c, q) {
  const r = (t) => rico(t, temTela(d, c));
  return `${(q.m ?? []).map((t) => `<p>${r(t)}</p>`).join("")}${q.nd ? `<h3>O que este número não diz</h3>${listaDe(q.nd.map(r))}` : ""}${q.f ? `<p class="fonte">${r(q.f)}</p>` : ""}`;
}
/** A folha "De onde vem este número": `nossa`, uma explicação daqui, e a de cada pergunta da página em `quais`. Sem nenhuma, vale como a página lê as contas. */
export async function fonteDa(c, quais, nossa = "", senao = "") {
  const d = await tudoDa(c), tem = quais.filter((id) => d?.perguntas[id]), textos = (tem.length || !senao ? tem : [senao]).map((id) => d?.perguntas[id]).filter(Boolean).map((q) => metodo(d, c, q)).join("");
  if (!textos && !d) return nossa && `<p>${x(nossa)}</p>`;
  return `${nossa ? `<p>${x(nossa)}</p>` : ""}${textos || comoLemos(d, c)}`;
}
/** Como a página inteira lê as contas. */
const comoLemos = (d, c) => d.como.map((t) => `<p>${rico(t.replace(/, ditas em “De onde vem este número”/, ""), temTela(d, c))}</p>`).join("");
/** As perguntas que na página não têm "De onde vem": a fonte delas. */
const CONTAS = (ano) => `as contas de ${ano} que a prefeitura entregou ao Tesouro Nacional (Siconfi)`, FONTE_DE = {
  ...Object.fromEntries(["prefeitura", "de-onde", "impostos", "para-onde"].map((id) => [id, (ano) => `Fonte: ${CONTAS(ano)}.`])),
  saude: (ano) => `Fonte: o gasto vem ${CONTAS(ano).replace(/^as/, "das")}. Os outros números são do Ministério da Saúde: mortes (SIM), nascimentos (SINASC), internações (SIH) e vacinas.`,
  educacao: (ano) => `Fonte: o gasto vem ${CONTAS(ano).replace(/^as/, "das")}. Os outros números são do Inep (Ideb e Censo Escolar) e do IBGE.`,
  ruas: (ano) => `Fonte: o gasto vem ${CONTAS(ano).replace(/^as/, "das")}. Os números das ruas são do Censo de 2022, do IBGE.`,
  emendas: () => "Fonte: Portal da Transparência, da Controladoria-Geral da União (CGU). Até 2024, a parte da saúde vem das planilhas do Fundo Nacional de Saúde.",
  "emendas-estaduais": () => "Fonte: as emendas que cada estado publica.",
  avisos: () => "A fonte de cada aviso está no fim dele, em “A regra e a fonte”.",
  atencao: () => "São os números das outras perguntas em que a cidade mais se afasta das parecidas. A fonte de cada um está na pergunta dele.",
};
const semMetodo = (d, c, id) => `${FONTE_DE[id] ? `<p>${x(FONTE_DE[id](d.ano))}</p>` : ""}${id === "avisos" ? "" : comoLemos(d, c)}`;
/** Uma pergunta da página da cidade como um quadro (telas.js). Também aparece dentro de uma área (dinheiro.js). */
export function quadroDaPergunta(d, c, id) {
  const q = d.perguntas[id], quadro = { rota: `${c.raiz}p/${id}`, p: q.p, icone: desenhoDaPergunta(id), site: noSite(c, q), html: corpo(d, c, q, d.ano), fonte: async () => metodo(d, c, quadro.q ?? q) || semMetodo(d, c, id), ligar: (secao) => ligarPergunta(secao, d, c, quadro, id) };
  return quadro;
}
function ligarPergunta(secao, d, c, quadro, id) {
  ligarTermos(secao);
  const ano = secao.querySelector(".ano select"), onde = secao.querySelector(".corpo-da-resposta");
  if (ano) ano.onchange = async () => {
    const pedido = ano.value, relogio = setTimeout(() => { if (ano.value === pedido) onde.innerHTML = `<p class="texto" role="status">Abrindo…</p>`; }, 300);
    const q = d.perguntas[id], anos = Number(pedido) === d.ano ? null : await arquivo("anos", c.ibge);
    clearTimeout(relogio);
    if (!onde.isConnected || ano.value !== pedido) return;   // a pessoa já saiu daqui, ou já escolheu outro ano
    const do_ = Number(pedido) === d.ano ? q : anos?.[pedido]?.[id];
    if (!do_) { onde.innerHTML = `<p class="fala">${anos ? `Não há este número para ${x(pedido)}.` : "Não deu para abrir este ano. Confira a internet e tente de novo."}</p>`; return; }
    quadro.q = { ...q, ...do_ };
    const novo = document.createElement("div");
    novo.innerHTML = corpo(d, c, quadro.q, Number(pedido));
    onde.replaceChildren(...novo.querySelector(".corpo-da-resposta").childNodes);
    onde.querySelectorAll('.contorno[href*="/lista/"]').forEach((a) => { a.href = `${a.getAttribute("href")}/${pedido}`; });
    ligarColunas(onde);
    ligarTermos(secao);
  };
}
/** Se há palavra explicada na tela, a explicação já fica à mão. */
function ligarTermos(tela) { if (tela.querySelector(".termo")) arquivo("geral", "glossario"); }
/** A palavra explicada abre uma folha embaixo da tela; dentro de uma folha, toma o lugar do texto dela, com um botão de voltar. */
export async function explicar(b) {
  const g = (await arquivo("geral", "glossario"))?.[b.dataset.termo] ?? { t: b.textContent, x: "Não deu para abrir a explicação. Confira a internet e tente de novo." }, folha = b.closest(".cartao");
  if (!folha) return abrirCartao(g.t, `<p>${x(g.x)}</p>`, b);
  const titulo = folha.querySelector("h2"), corpo = folha.querySelector(".do-cartao"), antes = titulo.textContent, texto = [...corpo.childNodes];
  titulo.textContent = g.t;
  corpo.innerHTML = `<p>${x(g.x)}</p><button type="button" class="contorno">Voltar</button>`;
  titulo.focus();
  corpo.querySelector("button").onclick = () => { titulo.textContent = antes; corpo.replaceChildren(...texto); b.focus(); };
}
/** O que a página avisa sobre o assunto inteiro ("A prefeitura não entregou as contas de 2025"). */
const avisosDe = (d, c, cap) => (cap.av ?? []).map((t) => `<p class="aviso">${rico(t, temTela(d, c))}</p>`).join("");

/** O link da comparação. A dívida falta em muitas cidades, e a tela que não fala dela não a compara. */
const comparacao = (d, c, id, minha) => (id === "cuida-bem" && !d.perguntas.divida ? "" : linkDeComparar(id, c, minha));

/** As perguntas do assunto, uma depois da outra, começando na que a pessoa tocou. */
function telaPergunta(d, c, id, minha) {
  const cap = capituloDa(d, id), so = cap.q.length === 1, nome = so ? c.noAlto : curto(d, cap), quadros = cap.q.map((k) => quadroDaPergunta(d, c, k));
  if (so && cap.av) quadros[0].html = avisosDe(d, c, cap) + quadros[0].html;
  // O assunto de uma pergunta só não tem uma tela antes dela: a comparação fica aqui. As obras paradas e, em alguns lugares, os impostos são uma pergunta dentro de outro assunto.
  cap.q.forEach((k, i) => { quadros[i].html += comparacao(d, c, k === "obras-paradas" || (k === "impostos" && cap.id !== "de-onde") ? k : so ? cap.id : "", minha); });
  const t = leitura({ lugar: c, cor: COR[cap.id] ?? "geral", volta: so ? c.indice : `${c.raiz}cap/${cap.id}`, nomeDaVolta: nome, quadros, rota: `${c.raiz}p/${id}`, fim: so ? "Ver outros assuntos" : `Voltar para “${nomeDo(d, cap)}”` });
  return { ...t, titulo: `${t.nome} ${c.assina}` };
}

// ---- Um assunto e o índice ----
const linhaDePergunta = (d, c, cap, id) => `<li><a href="${c.raiz}p/${id}">${desenhoDaPergunta(id)}<span><b>${x(nomeNaLista(d, cap, id))}</b><small>${x(curta(d.perguntas[id]))}</small></span>${SETA}</a></li>`;
/** Na saúde e na educação da cidade, a nota do assunto; e o caminho para ele no mapa, nos assuntos que o mapa tem. */
const NO_MAPA = { saude: "saude", educacao: "educacao", emendas: "emendas", "de-onde": "origem", obras: "obras", "nota-da-cidade": "nota" };
const notaEMapa = (d, c, id) => { const qual = c.lugar === "cidade" ? c.ibge : c.lugar === "estado" ? c.uf : "BR", notas = gosta().notas !== false, tema = NO_MAPA[id]; return `${notas ? notaNaTela(d, c, id) : ""}${tema && (notas || tema !== "nota") && !(c.uf === "DF" && /saude|educacao|origem/.test(tema)) ? verNoMapa(tema, qual) : ""}`; };
function telaCapitulo(d, c, cap, minha) {
  return { nome: nomeDo(d, cap), titulo: `${nomeDo(d, cap)} ${c.assina}`, site: cap.a ?? `#${cap.id}`, html: `<main class="cheia assunto cor-${COR[cap.id] ?? "geral"}">
    ${barraDoAlto(botaoVoltar(c.indice, c.noAlto), BOTAO_ENDERECO)}
    <div class="cabeca">
      <div class="titulo">${desenhoDaPergunta(cap.id)}<h1 tabindex="-1">${x(nomeDo(d, cap))}</h1></div>
      ${cap.s ? `<p class="no-ano">${rico(cap.s, temTela(d, c))}</p>` : ""}
      ${avisosDe(d, c, cap)}
      ${comparacao(d, c, cap.id, minha)}
    </div>
    ${notaEMapa(d, c, cap.id)}
    <ul class="perguntas com-desenho">${cap.q.map((id) => linhaDePergunta(d, c, cap, id)).join("")}</ul>
    ${linkDaLista(d, c, { emendas: "emendas", compras: "contratos" }[cap.id], "tudo")}
  </main>` };
}
/** Palavras que as pessoas usam e a pergunta não diz. */
const TAMBEM = {
  transporte: "estrada rodovia asfalto ônibus metrô trem", cidadania: "presídio cadeia preso", justica: "juiz fórum tribunal", promotores: "promotor defensor público", assembleia: "deputado",
  ruas: "asfalto buraco calçada poste luz iluminação praça lixo coleta limpeza obra", trajeto: "ônibus metrô trânsito trem condução", saneamento: "água esgoto torneira banheiro", casa: "moradia aluguel", internet: "wifi celular computador",
  postos: "UBS UPA SAMU médico hospital remédio ambulância", saude: "SUS médico hospital remédio", "pre-natal": "grávida gravidez vacina", "parto-longe": "maternidade bebê", internacoes: "vacina leito", escolas: "creche colégio vaga", ideb: "nota da escola ensino",
  educacao: "creche colégio professor merenda vaga", "dentro-educacao": "transporte ônibus escolar", salarios: "salário prefeito vereador secretário quanto ganha", pessoal: "funcionário servidor folha", previdencia: "aposentado aposentadoria", transparencia: "portal", impostos: "IPTU ISS taxa", receitas: "FPM ICMS IPVA repasse",
  emendas: "deputado senador Pix", "emendas-apoio": "deputado senador quem pediu quem mandou", contratos: "licitação compra empresa fornecedor", pagamentos: "fornecedor empresa quem recebeu", precos: "remédio preço", divida: "empréstimo devendo", seguranca: "polícia roubo assassinato homicídio crime", teto: "juiz promotor supersalário penduricalho", capag: "empréstimo", evolucao: "inflação aumento", areas: "todas as áreas", "obras-paradas": "obra parada", ir: "imposto de renda leão", cidades: "município prefeitura", transito: "acidente moto carro", beneficios: "Bolsa Família BPC", emprego: "trabalho vaga carteira", pobreza: "pobre renda",
};
/** As do governo federal: na cidade, "Ibama" e "Bolsa Família" levariam à área da prefeitura. */
const TAMBEM_NO_FEDERAL = {
  aposentadorias: "INSS aposentado pensão previdência", divida: "juros Selic Tesouro Direto título empréstimo devendo", repasses: "FPM FPE Fundeb royalties município prefeitura", assistencia: "Bolsa Família BPC LOAS auxílio gás", "banco-central": "prejuízo dólar Selic", emprestimos: "BNDES financiamento casa própria Minha Casa Minha Vida", defesa: "Exército Marinha Aeronáutica militar", terra: "assentamento Incra", exterior: "embaixada diplomata Itamaraty", ambiente: "floresta Amazônia Ibama queimada", ciencia: "pesquisa bolsa universidade", agricultura: "safra fazenda Plano Safra",
};
const tambem = (c, id) => (c.lugar === "brasil" && TAMBEM_NO_FEDERAL[id]) || TAMBEM[id] || "";
/** O nome das partes da área acha a área também, menos os que toda área tem. */
const comAsPartes = (a, [nome, resposta, resto]) => [nome, [resposta, ...a.partes.map((p) => p.nome).filter((n) => !/^(Administração|Outros gastos)$/.test(n))].join(" "), resto];
/** Os assuntos do lugar, para o índice (inicio.js): {id, nome, onde}. O que tem uma pergunta só abre nela. */
export const assuntosDe = (d, c) => comPerguntas(d).map((k) => ({ id: k.id, nome: curto(d, k), onde: `${c.raiz}${k.q.length === 1 ? `p/${k.q[0]}` : `cap/${k.id}`}` }));
/** O aviso do assunto que ficou sem nenhuma pergunta: sem tela, é no índice que ele aparece. */
export const avisosDoLugar = (d, c) => d.capitulos.filter((k) => !k.q.length).map((k) => avisosDe(d, c, k)).join("");
/** A busca nos assuntos de um lugar. `pilha`: as áreas dos R$ 100, que entram nela. Devolve uma função: o texto → [as linhas com a palavra no nome, as com ela na resposta, as com ela
 *  nos números e nas listas], cada linha {onde, nome, sub}. */
export function buscaNosAssuntos(d, c, pilha) {
  const naResposta = (q) => (q ? [q.r.map(semMarcas).join(" "), visivel(q.b)] : ["", ""]);
  const areas = Object.entries(pilha?.abertas ?? {}).flatMap(([id, a]) => [{ onde: `${c.raiz}area/${id}`, nome: a.nome, sub: `${a.texto ?? `R$\u00a0${a.n}`} de cada R$\u00a0100 ${c.fala.de}`, t: comAsPartes(a, [`${a.nome} ${tambem(c, id)}`, ...naResposta(d.perguntas[id])]) },
    ...a.perguntas.filter((q) => q.sinais).map((q) => { const nomes = q.sinais.map((s) => s.nome).join(", "); return { onde: `${c.raiz}area/${id}/${q.id}`, nome: `${a.nome}: ${q.prox}`, sub: nomes, t: [nomes, "", ""] }; })]);
  const perguntas = d.capitulos.flatMap((cap) => cap.q.filter((id) => !pilha?.abertas[id]).map((id) => { const q = d.perguntas[id]; return { onde: `${c.raiz}p/${id}`, nome: q.p, sub: curta(q), t: [`${nomeDo(d, cap)} ${q.p} ${tambem(c, id)}`, ...naResposta(q)] }; }));
  const textos = [...areas, ...perguntas].map((o) => ({ ...o, t: o.t.map((_, k) => paraBusca(o.t.slice(0, k + 1).join(" "))) }));
  return (texto) => { const tem = buscador(texto), onde = textos.map(({ t }) => (tem ? t.findIndex(tem) : -1)); return [0, 1, 2].map((k) => textos.filter((_, i) => onde[i] === k)); };
}
/** `embaixo`: o que vem depois do nome, já em HTML (a nota do assunto, no Início). */
export const linhaDoIndice = (onde, nome, sub, id = "", embaixo = "") => `<li><a href="${onde}"${id ? ` class="cor-${COR[id] ?? "geral"}"` : ""}>${id ? desenhoDaPergunta(id) : ""}<span><b>${x(nome)}</b>${sub ? `<small>${sub}</small>` : ""}${embaixo}</span>${SETA}</a></li>`;

// ---- As listas inteiras ----
const PASSO = 40;
/** Uma lista comprida, com busca, quarenta de cada vez. `itens`: [texto para procurar, HTML], ou uma função que os dá para cada escolha de
 *  `filtro` ({nome, opcoes: [[valor, texto]]}); `topo`, o que vem antes da lista em cada escolha. */
function telaLista({ nome, titulo, volta, nomeDaVolta, cor, itens, dica, filtro, topo, fim = "", classe = "lista", site }) {
  const de = typeof itens === "function" ? itens : () => itens, primeiros = de(filtro?.opcoes[0][0]);
  return { nome, titulo, site, html: `<main class="cheia assunto cor-${cor}">
    ${barraDoAlto(botaoVoltar(volta, nomeDaVolta), BOTAO_ENDERECO)}
    <div class="miolo">
      <h1 tabindex="-1">${x(nome)}</h1>
      ${filtro && filtro.opcoes.length > 1 ? `<label class="ano">${filtro.nome} <select id="filtro">${filtro.opcoes.map(([v, t]) => `<option value="${x(v)}">${x(t)}</option>`).join("")}</select></label>` : ""}
      <div id="resumo"></div>
      ${primeiros.length > 12 ? `<input class="busca" type="search" autocomplete="off" spellcheck="false" placeholder="${x(dica)}" aria-label="${x(dica)}" enterkeyhint="search">` : ""}
      <p class="nota" role="status"></p>
      <ul class="${classe}" id="lista"></ul>
      <button type="button" class="contorno" id="mais">Mostrar mais</button>
      ${fim ? `<p class="nota">${x(fim)}</p>` : ""}
    </div>
  </main>`, ligar(tela) {
    const campo = tela.querySelector(".busca"), escolha = tela.querySelector("#filtro"), lista = tela.querySelector("#lista"), mais = tela.querySelector("#mais");
    let todos = [], textos = [], achados = [], ja = 0;
    const juntar = () => { lista.insertAdjacentHTML("beforeend", achados.slice(ja, ja + PASSO).map((i) => todos[i][1]()).join("")); ja += PASSO; mais.hidden = ja >= achados.length; };
    const procurar = () => {
      const tem = buscador(campo?.value ?? "");
      achados = textos.flatMap((t, i) => (!tem || tem(t) ? [i] : []));
      lista.innerHTML = ""; ja = 0; juntar();
      tela.querySelector(".nota").textContent = !achados.length ? "Não achamos esse nome. Tente só o começo dele." : tem ? (achados.length === 1 ? "1 encontrado." : `${milhar(achados.length)} encontrados.`) : "";
    };
    const escolher = () => {
      const qual = escolha?.value ?? filtro?.opcoes[0][0];
      todos = qual === filtro?.opcoes[0][0] ? primeiros : de(qual);
      textos = todos.map(([t]) => paraBusca(t));
      tela.querySelector("#resumo").innerHTML = topo?.(qual) ?? "";
      procurar();
    };
    if (campo) campo.oninput = procurar;
    if (escolha) escolha.onchange = escolher;
    mais.onclick = juntar;
    escolher();
  } };
}
async function telaListaDaPergunta(d, c, id, k, ano) {
  const q = ano ? (await arquivo("anos", c.ibge))?.[ano]?.[id] : d.perguntas[id], b = q?.b[k];
  if (b?.t !== "lista") return null;
  const antes = q.b.slice(0, k).reverse().find((o) => o.t === "h"), tem = temTela(d, c), p = d.perguntas[id].p, nome = antes?.x ?? p;
  return telaLista({ nome, titulo: `${nome} ${c.assina}`, volta: `${c.raiz}p/${id}`, nomeDaVolta: p, cor: COR[capituloDa(d, id).id] ?? "geral", dica: "Escreva um nome", site: noSite(c, d.perguntas[id]),
    itens: medidas(b).map((l) => [semMarcas([l.n, l.s, ...(l.x ?? []), l.g?.[1]].filter(Boolean).join(" ")), () => linhaDaLista(l, (t) => rico(t, tem))]) });
}
/** Para que é a emenda. A que tem vários fins vem com quanto foi para cada um. */
const paraQue = (t) => (Array.isArray(t) ? `<details><summary>${milhar(t.length)} usos diferentes</summary><ul>${t.map(([p, v]) => `<li><b>${x(v)}</b> ${x(p)}</li>`).join("")}</ul></details>`
  : t.length > 140 ? `<details><summary>${x(t.slice(0, 110).replace(/[\s,.;]+\S*$/, ""))}…</summary><p>${x(t)}</p></details>` : t ? `<small>${x(t)}</small>` : "");
const soma = (v) => v.reduce((s, x) => s + x, 0);
/** De [nome, R$] para as linhas com a barra. */
const maiores = (l, quantos) => { const por = new Map(); for (const [n, v] of l) por.set(n, (por.get(n) ?? 0) + v); const m = [...por].sort((a, b) => b[1] - a[1]).slice(0, quantos); return m.map(([n, v]) => linhaDaLista({ n, v: moeda(v), p: (100 * v) / m[0][1] }, x)).join(""); };
/** O valor de cada emenda no ano escolhido, ou em todos. */
const noAno = (e, ano) => e.l.flatMap((l) => { const v = 1000 * (ano === "todos" ? soma(Object.values(l[3])) : l[3][ano] ?? 0); return v > 0 ? [[l, v]] : []; }).sort((a, b) => b[1] - a[1]);
const quemMandou = (n) => (/^sem informa/i.test(n) ? "Autor não informado" : n);
const periodo = (anos) => { const k = Object.keys(anos); return k.length > 1 ? `${k[0]}–${k.at(-1)}` : k[0]; };
const EMENDAS = {
  "": { nome: "Emenda por emenda", dica: "Deputado, área, empresa",
    filtro: (e) => { const anos = [...new Set(e.l.flatMap((l) => Object.keys(l[3])))].sort().reverse(); return { nome: "Ano", opcoes: [["todos", "Todos"], ...anos.map((a) => [a, a])] }; },
    topo: (e) => (ano) => { const l = noAno(e, ano), quem = new Set(l.map(([k]) => k[1])).size, anos = e.l.flatMap((k) => Object.keys(k[3])).sort(); return `<p class="texto"><b>${moeda(soma(l.map(([, v]) => v)))}</b> ${ano === "todos" ? `de ${anos[0]} a ${anos.at(-1)}` : `em ${ano}`}.${e.sede ? " A lista inclui o que foi para órgãos do estado e do governo federal que ficam aqui. O total da cidade não conta esse dinheiro." : ""}</p>${quem > 3 ? `<h3>Quem mais mandou</h3><ul class="lista">${maiores(l.map(([k, v]) => [quemMandou(k[1]), v]), 5)}</ul><h3>Uma por uma</h3>` : ""}`; },
    de: (e) => (ano) => noAno(e, ano).map(([[n, autor, tipo, anos, quem, area, texto], v]) => [[autor, tipo, Object.keys(anos).join(" "), quem, area, visivel(texto), n].join(" "), () => `<li class="emenda"><p><span>${x(quemMandou(autor))}</span><b>${moeda(v)}</b></p><small>${x([tipo, periodo(anos), area].filter(Boolean).join(" · "))}</small><small>Para: ${x(quem)}</small>${paraQue(texto)}${/^\d+$/.test(n) ? `<small>Número ${n}</small>` : ""}</li>`]) },
  empresas: { nome: "Quem recebeu das emendas", volta: "emendas-pagou", dica: "Nome da empresa ou CNPJ", de: (e) => e.empresas.map((l) => [`${l.n} ${l.s} ${l.s.replace(/\D/g, "")}`, () => linhaDaLista(l, x)]) },
  com: { nome: "Emendas Pix com nota ou contrato", volta: "emendas-notas", dica: "Deputado, obra ou empresa", classe: "repasses", de: (e) => e.com.map(doRepasse) },
  sem: { nome: "Emendas Pix sem nota", volta: "emendas-notas", dica: "Deputado ou obra", classe: "repasses", de: (e) => e.sem.map(doRepasse) },
};
const doRepasse = (l) => [[l.n, l.q, ...(l.l ?? []).map(([n]) => n)].join(" "), () => cartaoDoRepasse(l)];
async function telaEmendas(d, c, qual) {
  const t = EMENDAS[qual], e = await arquivo("emendas", c.ibge), cap = capituloDa(d, "emendas") ?? capituloDa(d, "emendas-pagou") ?? capituloDa(d, "emendas-notas"), volta = d.perguntas[t.volta];
  return e && telaLista({ ...t, filtro: t.filtro?.(e), topo: t.topo?.(e), titulo: `${t.nome} ${c.assina}`, volta: volta ? `${c.raiz}p/${t.volta}` : cap ? `${c.raiz}cap/${cap.id}` : c.indice, nomeDaVolta: volta ? volta.p : cap ? curto(d, cap) : c.noAlto, cor: "emendas", itens: t.de(e), site: "#emendas" });
}

/** Os contratos: [o que foi comprado, de quem, R$, mês, tipo, endereço no portal, ressalva (scripts/contratos.py)]. */
const TETO = 1, PESSOA = 2, ERRADO = 4, MESES = ["", "jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];
async function telaContratos(d, c) {
  const e = await arquivo("contratos", c.ibge), q = d.perguntas.contratos;
  if (!e) return null;
  const doTipo = (k) => (k === "todos" ? e.l : e.l.filter((l) => l[4] === Number(k))), certos = (l) => l.filter((k) => !(k[6] & ERRADO)), quando = (m) => { const [mes, ano] = m.split("/"); return m ? `${MESES[mes]}/${ano}` : ""; };
  return telaLista({ nome: "Contrato por contrato", titulo: `Contratos ${c.assina}`, volta: q ? `${c.raiz}p/contratos` : c.indice, nomeDaVolta: q ? q.p : c.noAlto, cor: "compras", dica: "Obra, remédio, empresa", site: "#contratos",
    filtro: { nome: "Tipo", opcoes: [["todos", "Todos"], ...e.tipos.map((t, i) => [String(i), t])] },
    topo: (k) => { const l = doTipo(k), bons = certos(l), fora = l.length - bons.length, empresas = bons.filter((i) => i[1] && !(i[6] & PESSOA)).map((i) => [i[1], i[2]]); return `<p class="texto"><b>${moeda(soma(bons.map((i) => i[2])))}</b> em ${bons.length === 1 ? "1 contrato assinado" : `${milhar(bons.length)} contratos assinados`} em ${e.ano}.${fora ? ` ${fora === 1 ? "Outro ficou" : `Outros ${fora} ficaram`} fora da soma, no fim da lista, porque o valor publicado não pode estar certo.` : ""}</p>${new Set(empresas.map(([n]) => n)).size > 5 ? `<h3>Quem tem os maiores valores</h3><ul class="lista">${maiores(empresas, 5)}</ul><h3>Um por um</h3>` : ""}`; },
    itens: (k) => doTipo(k).map(([oque, quem, v, mes, tipo, url, r]) => [`${oque} ${quem} ${e.tipos[tipo]}`, () => `<li class="emenda"><p><span>${x(quem || (r & PESSOA ? "Uma pessoa" : "Sem nome"))}${quem && r & PESSOA ? "<small>pessoa física</small>" : ""}</span><b>${moeda(v)}</b></p>${paraQue(oque || "Sem descrição")}<small>${x([quando(mes), e.tipos[tipo]].filter(Boolean).join(" · "))}</small>${r & TETO ? "<small>Valor máximo estimado</small>" : ""}${r & ERRADO ? "<small>O valor publicado não pode estar certo: fica fora da soma.</small>" : ""}${/^\d{14}\/\d{4}\/\d+$/.test(url) ? `<a class="fora" href="https://pncp.gov.br/app/contratos/${url}">Ver o contrato${FORA}</a>` : ""}</li>`]),
    fim: "Fonte: Portal Nacional de Contratações Públicas (PNCP). O valor é o do contrato inteiro, não o que já foi pago." });
}

/** Abre um assunto (cap/saude), uma pergunta (p/postos), uma lista dela (p/postos/lista/4), as emendas (emendas/empresas) ou os contratos. */
export async function abrir([nome, id, , k, ano], c, mostrar, site, minha) {
  const aqui = location.hash, d = await esperar(tudoDa(c), mostrar);
  if (location.hash !== aqui) return;
  if (!d) return semDados(c, mostrar);
  // A pergunta que a cidade não tem (a que não entregou as contas) abre no assunto dela, que diz por quê.
  if (nome === "p" && !d.perguntas[id]) sumiu();
  const cap = nome === "cap" || (nome === "p" && !d.perguntas[id]) ? d.capitulos.find((q) => q.id === id && (q.q.length || q.av?.length)) : null, lista = nome === "emendas" || nome === "contratos";
  if (cap?.q.length === 1) return desviar(`${c.raiz}p/${cap.q[0]}`);
  if (lista && !temTela(d, c)(id ? `#/${nome}/${id}` : `#/${nome}`)) return desviar(cap ? `${c.raiz}cap/${cap.id}` : c.indice);
  const t = await esperar(cap ? telaCapitulo(d, c, cap, minha) : nome === "emendas" ? telaEmendas(d, c, id ?? "") : nome === "contratos" ? telaContratos(d, c)
    : nome === "p" && d.perguntas[id] ? (k !== undefined ? telaListaDaPergunta(d, c, id, Number(k), ano) : telaPergunta(d, c, id, minha)) : null, mostrar);
  if (location.hash !== aqui) return;
  if (!t) return lista ? semDados(c, mostrar, "Não deu para abrir a lista") : desviar(id === "impostos" && d.capitulos.some((q) => q.id === "prefeitura") ? `${c.raiz}p/prefeitura` : c.indice);   // ali se diz por que falta o que ela recebeu
  pintar({ ...t, site: new URL(t.site ?? "", site).href }, mostrar);
}
