// A educação: em que o governo federal gasta, quanto vai para cada universidade, o Fundeb, a merenda e os livros, o Fies, os salários e de quem são as outras escolas. Os números são os do
// Explorer do site (/explorer/, área Educação); os nomes das universidades são os da página do ministério (/orgaos/26000/) e as matrículas, as das páginas das cidades.
import { repartir } from "../areas.mjs";

export default async function ({ lib, ler, moedaCurta, moedaExtenso, nf, ano, gasto, porAno }) {
  const reais = (v) => `R$\u00a0${v}`, soma = (xs) => xs.reduce((s, x) => s + x, 0), dito = (v) => reais(nf(0).format(v)), f = "Fonte: Portal da Transparência, da Controladoria-Geral da União (CGU).";
  const { fatorIpca } = await lib("perfis"), { contasDe, unidadesDe } = await lib("orgao-simples");
  const conta = "É o dinheiro já reservado para cada gasto no ano (o empenhado) na função Educação do orçamento federal.", hoje = `Valores em reais de ${ano}, com a inflação já descontada.`, ipca = "A inflação é a do IPCA, do IBGE, pela média de cada ano.";
  // As linhas que o gerador passa não dizem quem gastou (a universidade, o fundo): aqui elas são lidas do mesmo arquivo.
  const abre = (a) => { const d = ler(`site/public/data/explorer/${a}.json`), i = Object.fromEntries(d.colunas.map((n, k) => [n, k])); return { d, i, ls: d.linhas.filter((l) => l[i.funcao] === "12") }; };
  const simples = ({ d, i, ls }) => ls.map((l) => ({ uo: l[i.uo], quem: d.dims.uo[l[i.uo]] ?? "", acao: l[i.acao], gnd: l[i.gnd], v: l[i.empenhado] }));
  const anos = Object.keys(porAno).map(Number), doAno = abre(ano), serie = new Map(anos.map((a) => [a, simples(a === ano ? doAno : abre(a))])), linhas = serie.get(ano), total = gasto["12"], quanto = (serve, a = ano) => soma(serie.get(a).filter(serve).map((l) => l.v));
  for (const a of anos) if (Math.abs(quanto(() => true, a) / porAno[a].brasil[1]["12"] - 1) > 1e-9) throw new Error(`a educação de ${a} não fecha com a da pilha`);
  const lista = (ls) => { const maior = Math.max(...ls.map((l) => l[1])); return { t: "lista", l: ls.map(([n, v, s]) => ({ n, v: moedaCurta(v), p: Math.round((1000 * v) / maior) / 10, ...(s && { s }) })) }; };
  const fecha = (ls, v, nome) => { if (Math.abs(soma(ls.map((l) => l[1])) / v - 1) > 1e-9 || ls.some((l) => !(l[1] > 0))) throw new Error(`${nome}: a lista não fecha com o total`); return ls; };
  const deReal = (serve) => anos.map((a) => [a, quanto(serve, a) * fatorIpca(a)]), colunas = (xs, n) => ({ t: "anos", ...(n && { n }), l: xs.map(([a, v]) => [a, moedaCurta(v)]) }), acoes = (...cods) => (l) => cods.includes(l.acao);

  // ---- Em que gasta: cada linha entra no primeiro pedaço que serve. Hospital vem antes de universidade: o nome de um tem o da outra ----
  const PEDACOS = [
    ["Fundeb", acoes("00SB", "0E36"), "ajuda às escolas das cidades e dos estados"], ["Hospitais universitários", (l) => /ospital|Maternidade/.test(l.quem)], ["Universidades federais", (l) => /niversidade/.test(l.quem), "professores, funcionários e funcionamento"], ["Institutos federais", (l) => /nstituto Federal|Centro Federal|Pedro II/.test(l.quem), "ensino médio, técnico e superior"],
    ["Merenda, livros e obras de escolas", (l) => l.uo === "26298", "e transporte, dinheiro direto e outras ajudas"], ["Fies", (l) => l.uo === "74902", "empréstimo para pagar a faculdade"], ["Bolsas de mestrado e doutorado", (l) => l.uo === "26291", "e de formação de professores, pela Capes"],
  ];
  const valor = PEDACOS.map(() => 0); let resto = 0;
  for (const l of linhas) { const i = PEDACOS.findIndex(([, serve]) => serve(l)); if (i < 0) resto += l.v; else valor[i] += l.v; }
  const pedacos = fecha([...PEDACOS.map(([n, , s], i) => [n, valor[i], s]).sort((a, b) => b[1] - a[1]), ["Todo o resto", resto, "o ministério, o Enem e outras provas"]], total, "em que gasta"), v = Object.fromEntries(pedacos.map(([n, x]) => [n, x]));
  const ensino = v["Universidades federais"] + v["Institutos federais"] + v["Hospitais universitários"];
  if (pedacos[0][0] !== "Fundeb") throw new Error("o maior gasto da educação mudou: mude a frase");

  // ---- Universidade por universidade: a lista do site (nome e sigla), com a conta daqui no lugar da dele ----
  const { d, i, ls } = doAno, troca = (l) => { const n = [...l]; n[i.realizado] = l[i.empenhado]; return n; }, unidades = unidadesDe(contasDe({ ...d, linhas: ls.map(troca) }, "26000"), d, "26000"), maior = unidades.find((u) => u.tipo === "univ");
  // Os dados do governo trazem o nome antigo destas duas.
  const NOME = { Ufam: "Universidade Federal do Amazonas", Unirio: "Universidade Federal do Estado do Rio de Janeiro" };
  const ehHospital = (u) => /Ebserh|HCPA|Hospita|Maternidade/.test(`${u.titulo} ${u.sub ?? ""}`);   // à parte: a Ebserh, sozinha, é quatro vezes a maior universidade
  if (unidades.length < 120 || Math.abs(soma(unidades.map((u) => u.v)) / ensino - 1) > 1e-3) throw new Error("a lista das universidades não fecha com a educação");

  // ---- Fundeb ----
  const fundeb = deReal(acoes("00SB", "0E36")), antes = fundeb.find(([a]) => a === 2020);
  if (!(fundeb.at(-1)[1] > 1.5 * antes[1])) throw new Error("o Fundeb mudou de rumo: mude a frase");

  // ---- O que vai para a escola da cidade e do estado, fora o Fundeb ----
  const MERENDA = ["00PI", "8744"], escola = [["Merenda", quanto(acoes(...MERENDA))], ["Obras e equipamentos", quanto(acoes("20RP", "00SU")), "de escolas e creches"], ["Livros didáticos", quanto(acoes("20RQ"))], ["Dinheiro direto na escola", quanto(acoes("0515")), "para pequenos reparos e material"], ["Transporte escolar", quanto(acoes("0969", "0E53")), "e a compra de ônibus"]].sort((a, b) => b[1] - a[1]), paraEscola = soma(escola.map((e) => e[1]));
  const merenda = deReal(acoes(...MERENDA));
  if (escola.some((e) => !e[1]) || merenda.some(([, x]) => !x)) throw new Error("falta um dos programas da escola");

  // ---- Fies ----
  const fies = deReal(acoes("00IG")), pico = fies.reduce((m, x) => (x[1] > m[1] ? x : m));
  if (!(fies.at(-1)[1] < pico[1] / 2)) throw new Error("o Fies mudou de rumo: mude a frase");

  // ---- Salários ----
  const pessoal = quanto((l) => l.gnd === "1"), ondeTrabalham = [["Universidades federais", (l) => /niversidade/.test(l.quem) && !/ospital|Maternidade/.test(l.quem)], ["Institutos federais", (l) => /nstituto Federal|Centro Federal|Pedro II/.test(l.quem)], ["Hospitais universitários", (l) => /ospital|Maternidade/.test(l.quem)]].map(([n, serve]) => [n, quanto((l) => l.gnd === "1" && serve(l))]);
  const folha = fecha([...ondeTrabalham, ["Ministério, Capes e outros", pessoal - soma(ondeTrabalham.map((o) => o[1]))]], pessoal, "salários"), dePessoal = repartir(100, [pessoal, total - pessoal])[0];

  // ---- De quem são as outras escolas ----
  const censo = ler("site/public/data/indicadores/matriculas.json"), alunos = Object.values(censo.anos[ano] ?? {}), daCidade = soma(alunos.map((a) => a[0] ?? 0)), doEstado = soma(alunos.map((a) => a[1] ?? 0)), de100 = repartir(100, [daCidade, doEstado]), milhoes = (n) => `${nf(1).format(n / 1e6)} milhões`;
  if (alunos.length < 5500 || !(daCidade > doEstado)) throw new Error("as matrículas mudaram: mude a frase");

  return [
    { id: "educacao-com-o-que", p: "Em que ele gasta na educação?", no: "/explorer/",
      r: [`<b>${moedaExtenso(ensino)}</b> foram para universidades, institutos e hospitais de ensino em ${ano}. Outros ${moedaExtenso(v.Fundeb)}, para o Fundeb.`],
      b: [{ t: "h", x: `Os ${moedaExtenso(total)} da educação federal em ${ano}` }, lista(pedacos), { t: "p", x: "As universidades e os institutos federais são do governo federal. As escolas do bairro são da cidade ou do estado, e recebem ajuda." }],
      m: [conta, "Aqui a divisão é por quem gasta: entram todos os gastos de cada universidade, inclusive os benefícios dos servidores e a parte do governo na aposentadoria deles. Na divisão mais simples da área Educação, esses dois ficam em \"Institutos, merenda, livros e outros\".", "Merenda, livros e obras são do Fundo Nacional de Desenvolvimento da Educação (FNDE)."],
      nd: ["Os aposentados das universidades não estão aqui. Entram em Aposentadorias e pensões.", "O Pé-de-Meia, a poupança do ensino médio, sai de um fundo à parte (Lei 14.818, de 2024). Aqui só aparece o que o governo federal pôs nesse fundo no ano, e não o que os estudantes receberam."], f },
    { id: "educacao-universidades", p: "Quanto vai para cada universidade?", no: "/orgaos/26000/",
      r: [`<b>${moedaExtenso(maior.v)}</b> foram para a ${maior.titulo} em ${ano}, a universidade federal que mais recebeu.`],
      b: [...[["As universidades, os institutos e os colégios", false], ["Os hospitais delas", true]].flatMap(([nome, h]) => { const l = unidades.filter((u) => ehHospital(u) === h); return [{ t: "h", x: `${nome} · ${moedaExtenso(soma(l.map((u) => u.v)))}` }, lista(l.map((u) => [u.titulo, u.v, NOME[u.titulo] ?? u.sub]))]; }), { t: "p", x: "A Ebserh é a empresa do governo federal que administra os hospitais universitários. Os funcionários dela trabalham em hospitais de muitas universidades." }],
      m: [conta, `São ${unidades.length} universidades, institutos e hospitais, com salários, contas do dia a dia, obras e bolsas.`, "A página do ministério no site mostra outra conta: o dinheiro já pago no ano mais novo, com os aposentados de cada universidade. Aqui eles não entram."], nd: ["Um hospital universitário pode ter dinheiro em dois lugares: na linha dele e na da Ebserh."], f },
    { id: "educacao-fundeb", p: "Quanto ele põe no Fundeb?", no: "/explorer/",
      r: [`<b>${moedaExtenso(fundeb.at(-1)[1])}</b> em ${ano}. Em ${antes[0]} foram ${moedaExtenso(antes[1])}, já descontada a inflação.`],
      b: [colunas(fundeb), { t: "nota", x: hoje }, { t: "p", x: "O <g fundeb>Fundeb</g> junta uma parte dos impostos dos estados e das cidades e divide pelo número de alunos. O governo federal completa." }, { t: "p", x: "Até 2020, para cada R$\u00a0100 que os estados e as cidades punham no fundo, o governo federal tinha de pôr pelo menos R$\u00a010. O Congresso mudou a Constituição, e esse mínimo foi subindo até chegar a R$\u00a023 em 2026." }],
      m: [conta, "É só a complementação do governo federal. A parte dos estados e das cidades está nos repasses obrigatórios e nas contas de cada um.", "O mínimo de 10% vinha da Emenda Constitucional 53, de 2006. A mudança é a Emenda Constitucional 108, de 2020: 12% em 2021, 15% em 2022, 17% em 2023, 19% em 2024, 21% em 2025 e 23% em 2026 (artigo 212-A da Constituição e artigo 60 das disposições transitórias).", ipca], f },
    { id: "educacao-escola", p: "Quanto ele manda para a merenda e os livros?", no: "/explorer/",
      r: [`<b>${moedaExtenso(paraEscola)}</b> em ${ano}, somando merenda, livros, transporte, obras e dinheiro direto para as escolas.`],
      b: [lista(escola), colunas(merenda, "Só a merenda, ano a ano"), { t: "nota", x: hoje }, { t: "p", x: "É uma ajuda: a cidade e o estado completam a merenda e o transporte com dinheiro próprio. Os livros são comprados pelo governo federal e chegam prontos na escola." }],
      m: [conta, "São os programas de alimentação escolar (PNAE), do livro didático (PNLD), de transporte escolar (PNATE e Caminho da Escola), do Dinheiro Direto na Escola (PDDE) e de apoio a obras e equipamentos da educação básica.", `O FNDE paga também programas menores, como o de alfabetização, e a parte do Pé-de-Meia. Com eles, são ${moedaExtenso(v["Merenda, livros e obras de escolas"])}.`, ipca], nd: ["O número de alunos também mudou nesse tempo. Por isso o gasto da merenda ano a ano não diz quanto foi para cada aluno."], f },
    { id: "educacao-fies", p: "Quanto ele empresta pelo Fies?", no: "/explorer/",
      r: [`<b>${moedaExtenso(fies.at(-1)[1])}</b> em ${ano}. O ano de maior gasto desde ${anos[0]} foi ${pico[0]}: ${moedaExtenso(pico[1])}, já descontada a inflação.`],
      b: [colunas(fies), { t: "nota", x: hoje }, { t: "p", x: "O Fies empresta dinheiro para o estudante pagar uma faculdade particular. Depois de formado, o estudante paga de volta." }, { t: "p", x: "Veja também <r #/p/credito-quanto-custa>quanto custa para o governo emprestar</r>." }],
      m: [conta, `É só o dinheiro dos empréstimos do ano. Com a administração e o fundo que cobre os calotes, são ${moedaExtenso(v.Fies)}.`, ipca], nd: ["O Prouni, que dá bolsa em faculdade particular, não aparece no orçamento. Em troca das bolsas, a faculdade deixa de pagar alguns impostos (Lei 11.096, de 2005)."], f },
    { id: "educacao-salarios", p: "Quanto da educação vai para salários?", no: "/explorer/",
      r: [`<b>${reais(dePessoal)} de cada ${reais(100)}</b> da educação federal em ${ano}: ${moedaExtenso(pessoal)} para professores, médicos e outros servidores.`],
      b: [lista(folha), { t: "p", x: "O professor da escola do bairro não está aqui. Quem paga o salário dele é a cidade ou o estado, com a ajuda do Fundeb." }],
      m: [conta, "Conta os salários e a parte que o governo paga para a aposentadoria de quem está na ativa. Os empregados da Ebserh estão nos hospitais."], nd: ["Quem já se aposentou não está nesta conta. Entra em Aposentadorias e pensões."], f },
    { id: "educacao-escolas", p: "Quem cuida da escola do bairro?", no: "/cidades/",
      r: [`A cidade ou o estado. De cada 100 alunos dessas escolas em ${ano}, <b>${de100[0]} estavam nas da cidade</b> e ${de100[1]}, nas do estado.`],
      b: [{ t: "partes", l: [["Escolas das cidades", daCidade, de100[0]], ["Escolas dos estados", doEstado, de100[1]]].map(([n, q, p]) => ({ n, s: `${milhoes(q)} de alunos`, v: String(p), p })) },
        { t: "p", x: "A Constituição divide o trabalho. As cidades cuidam mais da creche, da pré-escola e do ensino fundamental. Os estados, do fundamental e do médio. O governo federal cuida das escolas e universidades federais e ajuda os outros dois." }, { t: "p", x: "Por isso a maior parte do gasto com escola está nas contas da cidade e do estado. Uma parte desse dinheiro <r #/p/repasses-obrigado>passa antes pelo governo federal</r>." }],
      m: ["São os alunos da creche ao ensino médio, no Censo Escolar. O Distrito Federal não tem prefeitura: as escolas públicas de lá contam como do estado.", "A divisão está no artigo 211 da Constituição."], nd: ["Não conta as escolas particulares nem as federais."], f: "Fonte: Censo Escolar, do Inep." },
  ];
}
