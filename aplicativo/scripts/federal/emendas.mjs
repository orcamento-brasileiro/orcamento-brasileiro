// As emendas dos deputados federais e senadores. O pago por ano, por tipo, por área e por quem recebeu é o da página /emendas (lib/emendas-panorama); o lugar é o das páginas
// das cidades e dos estados (indicadores/emendas.json); o que foi reservado e pago no mesmo ano é o do Explorer do site, que marca as linhas de emenda.
import { repartir, soma } from "../areas.mjs";

const RS = "R$\u00a0";

export default async function ({ lib, ler, moedaCurta, moedaExtenso, nf, ano, porAno }) {
  const { ANO, TOTAL, TIPOS, panorama: pan, porEstado, resumo, totalAno } = await lib("emendas-panorama"), { NOMES_UF, docCidades } = await lib("cidades"), { emendasDe } = await lib("indicadores");
  const { doAutor, docPoliticos, partidoDe } = await lib("politicos"), { mesExtenso } = await lib("divida-federal"), { cobertura } = await lib("emendas-apoio"), { bi, docGasto } = await lib("gasto-obrigatorio");
  const doAno = pan?.serie.find((s) => s.ano === ANO), de = (ano, tipo) => pan.serie.find((s) => s.ano === ano)[tipo];
  if (!doAno || doAno.parcial || Math.abs(totalAno(doAno) - TOTAL) > 10) throw new Error(`as emendas de ${ANO} não fecham com o total da página`);
  const fonte = "Fonte: Controladoria-Geral da União (CGU), Portal da Transparência, emendas parlamentares.", p100 = (v) => Math.round((1000 * v) / TOTAL) / 10;
  /** As partes de cada R$ 100 pagos no ano. */
  const emCem = (l) => { if (Math.abs(soma(l.map(([, v]) => v)) - TOTAL) > 10) throw new Error("uma divisão das emendas não soma o total do ano"); const n = repartir(100, l.map(([, v]) => v)); return l.map(([nome, v, s], i) => ({ n: nome, v: `${RS}${n[i]}`, p: p100(v), s: s ?? moedaCurta(v), cem: n[i] })); };
  const pecas = (l) => l.map(({ cem, ...x }) => x), valorDe = (l, nome) => l.find((x) => x.n === nome).cem;

  // ---- Quanto ----
  const [primeiro] = pan.serie, antes = pan.serie.find((s) => s.ano === 2019), aberto = pan.serie.find((s) => s.ano > ANO), pagasEm = pan.serie.find((s) => s.ano === ano), livre = docGasto?.anos.includes(ano) ? 1e9 * bi(docGasto, "escolha", ano) : 0;
  if (!pagasEm || !livre) throw new Error(`falta o orçamento de ${ano} para comparar com as emendas`);
  const parte = (todo) => `${RS}${nf(0).format((100 * totalAno(pagasEm)) / todo)} de cada ${RS}100`;   // no ano das outras telas, que pode não ser o último das emendas

  // ---- Os tipos ----
  const NOMES = { Individual: "Individuais", Pix: "Individuais, por Pix", Bancada: "De bancada", Comissão: "De comissão", Relator: "De relator" };
  const tipos = emCem(TIPOS.map((t) => [NOMES[t.id], doAno[t.id]])), cota = valorDe(tipos, NOMES.Individual) + valorDe(tipos, NOMES.Pix), obrigatorias = cota + valorDe(tipos, NOMES.Bancada);

  // ---- Para quê e para quem ----
  const AREA = { Saúde: "Saúde", "Encargos especiais": "Sem área definida", Urbanismo: "Ruas e obras nas cidades", Agricultura: "Agricultura", Educação: "Educação" }, nomeadas = pan.areas.filter(([a]) => AREA[a]);
  if (nomeadas.length !== Object.keys(AREA).length) throw new Error("mudou o nome de uma área das emendas");
  const areas = emCem([...nomeadas.map(([a, v]) => [AREA[a], v, a === "Encargos especiais" ? `${moedaCurta(v)}, quase tudo emenda Pix` : null]), ["Outras áreas", TOTAL - soma(nomeadas.map(([, v]) => v))]]);
  const QUEM = { Prefeitura: "Prefeituras", "Governo estadual": "Governos dos estados", "Entidade sem fins lucrativos": "Entidades sem fins lucrativos", Empresa: "Empresas", "Outros órgãos públicos": "Outros órgãos públicos" };
  const quem = emCem(pan.grupos.map(([g, v]) => { if (!QUEM[g]) throw new Error(`quem é "${g}" nas emendas?`); return [QUEM[g], v]; }));

  // ---- Os lugares ----
  const estados = porEstado().sort((a, b) => b.valor - a.valor), semLugar = TOTAL - soma(estados.map((e) => e.valor)), porGente = [...estados].sort((a, b) => b.porHab - a.porHab), [maisPorGente, menosPorGente] = [porGente[0], porGente.at(-1)];
  if (estados.length !== 27 || Math.abs(semLugar) > TOTAL / 200) throw new Error("as emendas dos estados não somam o total do ano");
  // A mesma conta da página da cidade (emendasDe), no ano daqui: a prefeitura e as entidades e empresas com endereço nela.
  const pagas = ler("site/public/data/indicadores/emendas.json").mun, cidades = docCidades.cidades.filter((c) => c.ibge !== 53).map((c) => { const [, prefeitura, outras] = pagas[c.ibge]?.[ANO] ?? [0, 0, 0]; return { nome: c.nome, uf: c.uf, v: prefeitura + outras, prefeitura, c }; }).sort((a, b) => b.v - a.v);
  const naPagina = emendasDe(cidades[0].c, "mun")?.serie.find((x) => x.ano === ANO);
  if (!naPagina || Math.round(1e6 * naPagina.valor) !== cidades[0].v) throw new Error(`as emendas de ${cidades[0].nome} não são as da página dela`);
  const lista = (l, nome, s) => l.map((x) => ({ n: nome(x), v: moedaCurta(x.v ?? x.valor), p: Math.round((1000 * (x.v ?? x.valor)) / (l[0].v ?? l[0].valor)) / 10, ...(s ? { s: s(x) } : {}) }));

  // ---- Quem manda ----
  const pessoas = resumo.autores.slice(0, 8).map(([autor, v]) => { const p = doAutor(autor); if (!p) throw new Error(`${autor} está entre quem mais mandou emendas e não tem página`); return { nome: p.nome, v, s: [p.cargo, partidoDe(p), NOMES_UF[p.uf]].join(" · "), p }; });
  const grupos = pan.coletivos.slice(0, 8).map(([nome, , v]) => ({ nome, v })), [maior] = pessoas, comNome = Math.round(cobertura(ANO) ?? NaN);
  if (!(comNome > 0)) throw new Error(`falta saber quem apoiou as emendas de comissão de ${ANO}`);

  // ---- O reservado e o pago no mesmo ano ----
  const noOrcamento = (ano) => { const d = ler(`site/public/data/explorer/${ano}.json`), i = Object.fromEntries(d.colunas.map((n, k) => [n, k])), l = d.linhas.filter((x) => x[i.tipo] === "eme"); return { ano, ...Object.fromEntries(["inicial", "empenhado", "realizado"].map((c) => [c, soma(l.map((x) => x[i[c]] ?? 0))])) }; };
  // Começa em 2018: em 2017 o orçamento não marcava as emendas de relator, e a parte paga sairia 21 em vez de 31.
  const caminho = pan.serie.filter((s) => s.ano >= 2018 && s.ano <= ANO).map((s) => noOrcamento(s.ano)), este = caminho.at(-1), deCem = (o) => Math.round((100 * o.realizado) / o.empenhado), anteriores = TOTAL - este.realizado;
  if (!(este.inicial > 0 && este.realizado > 0 && este.realizado < este.empenhado && anteriores > 0)) throw new Error(`o caminho das emendas de ${ANO} não fecha`);

  return [
    {
      id: "emendas-o-que-e", p: "O que é uma emenda?", no: "/emendas/#h-o-que-e",
      r: ["É um pedaço do orçamento federal que deputados e senadores escolhem para onde vai: uma cidade, um hospital, um asfalto."],
      b: [
        { t: "passos", l: [
          ["O governo federal escreve o orçamento", "Todo ano, o presidente manda ao Congresso o projeto da <g loa>lei do orçamento</g>: quanto vai gastar, e em quê."],
          ["Deputados e senadores mudam um pedaço", "Cada um indica para onde vai uma parte: uma cidade, uma entidade, uma finalidade. Essa mudança é a emenda."],
          ["O governo federal tem de pagar", "A maior parte das emendas é <g emenda-impositiva>obrigatória</g>: o governo federal não pode deixar de pagar só porque não quer."],
          ["O dinheiro chega ao lugar", "Em geral à prefeitura, que compra a ambulância, faz o asfalto ou paga o posto de saúde. Às vezes, a uma entidade ou ao governo do estado."],
        ] },
        { t: "p", x: "Aqui estão só as emendas federais, as de Brasília. Os deputados estaduais também mandam as deles, com o dinheiro de cada estado." },
      ],
      m: ["As emendas estão no artigo 166 da Constituição. A Emenda Constitucional 86, de 2015, tornou obrigatório o pagamento das individuais, e a 100, de 2019, o das de bancada, até um limite e salvo um impedimento técnico."],
      f: "Fonte: Constituição, artigo 166.",
    },
    {
      id: "emendas-quanto", p: "Quanto foi em emendas?", no: "/emendas/#h-cresceu",
      r: [`<b>${moedaExtenso(TOTAL)}</b> foram pagos em ${ANO}. Em ${antes.ano}, tinham sido ${moedaExtenso(totalAno(antes))}.`],
      b: [
        { t: "anos", n: "Emendas pagas em cada ano", l: pan.serie.map((s) => [s.ano, moedaCurta(totalAno(s)), ...(s.ano > ANO ? ["sem fechar"] : [])]) },
        ...(aberto ? [{ t: "nota", x: `A conta de ${aberto.ano} ainda não está fechada.` }] : []),
        { t: "p", x: `Em ${ano}, as emendas foram perto de ${parte(porAno[ano].brasil[0])} do orçamento federal. Elas pesam mais na parte que o governo federal <r #/p/lei-sobra>pode escolher</r>: o valor equivale a ${parte(livre)}.` },
        { t: "h", x: "O que mudou no caminho" },
        { t: "pontos", l: [
          `<b>2020:</b> começam as <g emenda-pix>emendas Pix</g>. As <g emenda-de-relator>de relator</g>, o “orçamento secreto”, passam de ${moedaExtenso(de(2019, "Relator"))} para ${moedaExtenso(de(2020, "Relator"))}.`,
          "<b>2022:</b> em dezembro, o Supremo proíbe o orçamento secreto. O Congresso aumenta a cota de cada deputado e senador.",
          `<b>2024:</b> as <g emenda-de-comissao>de comissão</g> vão de ${moedaExtenso(de(2023, "Comissão"))} para ${moedaExtenso(de(2024, "Comissão"))}.`,
        ] },
      ],
      m: [
        "É o dinheiro que saiu do caixa do governo federal em cada ano, mesmo quando a emenda foi feita num ano anterior. Os valores são os da época, sem descontar a inflação.",
        "A cota individual passou de 1,2% para 2% da receita do governo federal com a Emenda Constitucional 126, de dezembro de 2022.",
        `A comparação com o orçamento usa o gasto de ${ano} sem a dívida antiga trocada por dívida nova, que é a conta das outras telas.`,
        ...(aberto ? [`Os dados de ${aberto.ano} ainda recebem pagamentos do fim do ano.`] : []),
      ],
      nd: [`A série começa em ${primeiro.ano}. Antes disso, os dados não permitem a mesma conta.`],
      f: fonte,
    },
    {
      id: "emendas-tipos", p: "Quais são os tipos de emenda?", no: "/emendas/#h-tipos",
      r: [`De cada ${RS}100 pagos em ${ANO}, <b>${RS}${cota}</b> vieram da cota que cada deputado e cada senador tem. Quase todo o resto foi decidido em grupo.`],
      b: [
        { t: "h", x: `De cada ${RS}100 pagos em ${ANO}` },
        { t: "partes", l: pecas(tipos) },
        { t: "pontos", l: [
          "<b>Individual:</b> a cota de cada deputado e de cada senador. Metade tem de ir para a saúde.",
          "<b>Pix:</b> é um jeito de mandar a individual. O dinheiro <g emenda-pix>cai direto</g> no caixa da prefeitura ou do estado, sem um contrato que diga em que será gasto. Hoje o Supremo exige um plano de uso.",
          "<b>De bancada:</b> os deputados e senadores de um estado <g emenda-de-bancada>indicam juntos</g>, em geral para obras maiores.",
          "<b>De comissão:</b> indicadas por <g emenda-de-comissao>comissões</g> da Câmara e do Senado, como a de Saúde.",
          "<b>De relator:</b> o <g emenda-de-relator>“orçamento secreto”</g> de 2020 a 2022, quando não se sabia quem pedia. Hoje só se pagam restos antigos.",
        ] },
        { t: "p", x: `O governo federal é obrigado a pagar as individuais e as de bancada, a não ser que haja um impedimento técnico. Em ${ANO}, elas foram ${RS}${obrigatorias} de cada ${RS}100.` },
      ],
      m: ["As emendas Pix têm o nome oficial de transferências especiais e fazem parte da cota individual. Por isso as duas primeiras partes são a mesma cota, paga de dois jeitos."],
      f: fonte,
    },
    {
      id: "emendas-para-que", p: "Para onde vai o dinheiro das emendas?", no: "/emendas/#h-para-onde",
      r: [`De cada ${RS}100 pagos em ${ANO}, <b>${RS}${valorDe(areas, "Saúde")}</b> foram para a saúde. Quem mais recebe são as prefeituras.`],
      b: [
        { t: "h", x: `Para quê, de cada ${RS}100` },
        { t: "partes", l: pecas(areas) },
        { t: "p", x: "A Constituição manda que metade das emendas individuais vá para a saúde. A maior parte do dinheiro sem área definida é de <g emenda-pix>emendas Pix</g>: a prefeitura ou o estado decide depois." },
        { t: "h", x: `Para quem, de cada ${RS}100` },
        { t: "lista", l: pecas(quem) },
      ],
      m: [`Prefeituras inclui os fundos municipais de saúde. Entidades sem fins lucrativos são, por exemplo, santas casas, associações e fundações.`, "A área é a que o governo federal registrou no orçamento.", `O valor é o pago em ${ANO}, mesmo quando a emenda foi feita num ano anterior. As telas da saúde contam o dinheiro reservado no ano, e por isso o valor delas é um pouco diferente.`],
      nd: ["O dinheiro que chega a uma prefeitura pode pagar depois uma empresa ou uma entidade. A conta mostra só quem recebeu primeiro."],
      f: fonte,
    },
    {
      id: "emendas-lugares", p: "Que estados e cidades receberam mais?", no: "/emendas/#h-por-morador",
      r: [`<b>${moedaExtenso(estados[0].valor)}</b> foram para ${estados[0].nome} em ${ANO}, o estado que mais recebeu. Entre as cidades, foi ${/^Rio /.test(cidades[0].nome) ? "o " : ""}${cidades[0].nome}, com ${moedaExtenso(cidades[0].v)}.`],
      b: [
        { t: "h", x: "Os estados" },
        { t: "lista", l: lista(estados, (e) => e.nome) },
        { t: "h", x: "As 100 cidades que mais receberam" },
        { t: "lista", l: lista(cidades.slice(0, 100), (c) => c.nome, (c) => NOMES_UF[c.uf]) },
        { t: "p", x: `Na conta da cidade entram a prefeitura e as entidades e empresas com endereço nela. ${/^Rio /.test(cidades[0].nome) ? "No" : "Em"} ${cidades[0].nome}, a prefeitura recebeu ${moedaExtenso(cidades[0].prefeitura)}. O resto foi para entidades e empresas que ficam lá.` },
        { t: "p", x: `Chegou emenda a ${nf(0).format(pan.contagem.lugares)} das ${nf(0).format(docCidades.cidades.length)} cidades do país em ${ANO}.` },
        { t: "p", x: `Em geral, estado com mais gente recebe mais no total e menos para cada morador. Todo estado tem pelo menos 8 deputados e 3 senadores. Por isso ${comArtigo(maisPorGente.nome)} recebeu ${RS}${nf(0).format(maisPorGente.porHab)} por pessoa, e ${comArtigo(menosPorGente.nome)}, ${RS}${nf(0).format(menosPorGente.porHab)}.` },
      ],
      m: [
        "No estado entra tudo o que foi pago a quem fica nele: prefeituras, governo do estado, entidades e empresas.",
        "O que foi para órgãos do governo do estado e do governo federal, quase sempre na capital, fica só na conta do estado, e não na da cidade.",
        "Brasília está na lista dos estados, como Distrito Federal.",
      ],
      nd: ["Uma entidade com endereço numa cidade pode atender gente de muitas outras.", ...(semLugar >= 1e6 ? [`Em ${moedaExtenso(semLugar)}, os dados não dizem o lugar.`] : [])],
      f: fonte,
    },
    {
      id: "emendas-quem-manda", p: "Quem mais mandou?", no: "/emendas/#h-quem-manda",
      r: [`Em ${ANO}, foi um grupo: a ${grupos[0].nome}, com <b>${moedaExtenso(grupos[0].v)}</b>. Entre as pessoas, foi ${maior.p.feminino ? "a" : "o"} ${maior.p.cargo.toLowerCase()} ${maior.nome} (${partidoDe(maior.p)}, ${NOMES_UF[maior.p.uf]}), com ${moedaExtenso(maior.v)}.`],
      b: [
        { t: "h", x: "As comissões e bancadas que mais mandaram" },
        { t: "lista", l: lista(grupos, (g) => g.nome) },
        { t: "p", x: "Comissão é um grupo de deputados ou de senadores que cuida de um assunto. Bancada são os deputados e senadores de um estado. O dinheiro delas não é de uma pessoa só." },
        { t: "h", x: "Os deputados e senadores que mais mandaram" },
        { t: "lista", l: lista(pessoas, (x) => x.nome, (x) => x.s) },
        { t: "p", x: `Os senadores aparecem na frente porque a cota deles é maior. Veja também <r #/p/politicos-emendas>quanto cada um mandou</r>.` },
        { t: "p", x: `Nas emendas de comissão, o governo federal publica quem apoiou cada pedido. De cada ${RS}100 pagos nelas em ${ANO}, ${RS}${comNome} têm o nome de alguém. Nas de bancada, os dados não dizem quem pediu.` },
      ],
      m: [
        "Na lista das pessoas entram as emendas individuais, com as que foram por Pix. O valor é o pago no ano, que inclui emendas feitas em anos anteriores.",
        "Da cota individual, a Constituição dá 1,55% da receita do governo federal para os 513 deputados e 0,45% para os 81 senadores (artigo 166, parágrafo 9º-A). Cada senador fica com uma parte maior.",
        "A lista inclui quem já deixou o cargo e ainda tem emenda sendo paga.",
        `O partido é o de ${mesExtenso(docPoliticos.gerado.slice(0, 7))}.`,
      ],
      nd: ["Com vários nomes no mesmo pedido de comissão, os dados não dizem quanto cada um pediu."],
      f: fonte,
    },
    {
      id: "emendas-pago", p: "As emendas são pagas no mesmo ano?", no: "/explorer/",
      r: [`De cada ${RS}100 reservados para as emendas de ${ANO}, <b>${RS}${deCem(este)}</b> foram pagos no mesmo ano. O resto pode ser pago nos anos seguintes.`],
      b: [
        { t: "h", x: `As emendas do orçamento de ${ANO}` },
        { t: "lista", l: [["Aprovadas no orçamento", este.inicial], ["Reservadas para pagar", este.empenhado], ["Pagas no mesmo ano", este.realizado]].map(([n, v]) => ({ n, v: moedaCurta(v), p: Math.round((1000 * v) / este.inicial) / 10 })) },
        { t: "p", x: `Todo ano, o governo federal paga também emendas que ficaram para trás. Dos ${moedaExtenso(TOTAL)} pagos em ${ANO}, ${moedaExtenso(este.realizado)} eram de emendas do próprio ano, e ${moedaExtenso(anteriores)}, de anos anteriores.` },
        { t: "anos", n: `De cada ${RS}100 reservados, quanto foi pago no mesmo ano`, l: caminho.map((o) => [o.ano, `${RS}${deCem(o)}`]) },
      ],
      m: [`O reservado e o pago no mesmo ano são as linhas de emenda do orçamento federal. O pago de anos anteriores é a diferença para o total de emendas pagas em ${ANO}.`],
      nd: ["Nem tudo o que fica para depois é pago: uma reserva pode ser cancelada.", `A conta começa em ${caminho[0].ano}. Antes, o orçamento não marcava todas as emendas.`],
      f: "Fonte: Controladoria-Geral da União (CGU), Portal da Transparência, orçamento da despesa e emendas parlamentares.",
    },
  ];
}

/** "o Amapá", "São Paulo" */
function comArtigo(estado) {
  const SEM = ["Alagoas", "Goiás", "Mato Grosso", "Mato Grosso do Sul", "Minas Gerais", "Pernambuco", "Rondônia", "Roraima", "Santa Catarina", "São Paulo", "Sergipe"];
  return SEM.includes(estado) ? estado : `${["Bahia", "Paraíba"].includes(estado) ? "a" : "o"} ${estado}`;
}
