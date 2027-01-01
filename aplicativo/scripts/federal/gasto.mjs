// "Para onde vai o dinheiro": o gasto do ano inteiro visto de outros jeitos, e os repasses que a lei manda fazer. Os números são os da pilha (scripts/federal.mjs), do Explorer do site.
import { repartir } from "../areas.mjs";
import { AREAS, FUNDO_DO_DF } from "./assuntos.mjs";

export default async function ({ ler, moedaCurta, moedaExtenso, ano, linhas, gasto, total, nf }) {
  const soma = (xs) => xs.reduce((s, l) => s + l.v, 0), cem = (v) => `R$\u00a0${v}`, f = "Fonte: Portal da Transparência, da Controladoria-Geral da União (CGU).";
  const conta = "É o dinheiro já reservado para cada gasto no ano (o empenhado), sem a dívida antiga trocada por dívida nova. O Congresso, a Justiça e o Ministério Público não estão na conta.";

  // ---- Com o que ele gasta: cada linha entra numa parte só ----
  const PARTES = [
    ["Aposentadorias e pensões", "do INSS", (l) => l.area === "09" && l.gnd !== "1"], ["A dívida", "juros e parcelas", (l) => l.area === "divida"], ["Estados e cidades", "o que ele repassa", (l) => l.area === "repasses" && l.gnd !== "1"],
    ["Servidores e militares", "na ativa, aposentados e pensionistas", (l) => l.gnd === "1"], ["Outros benefícios", "Bolsa Família, BPC, seguro-desemprego e abono", (l) => ["8442", "00IN", "00H5", "00H4", "0581"].includes(l.acao)], ["Obras e equipamentos", "dele e dos que recebem dele", (l) => l.gnd === "4"], ["Empréstimos", "e compra de participações", (l) => l.gnd === "5"],
  ];
  const valor = PARTES.map(() => 0); let resto = 0;
  for (const l of linhas) { const i = PARTES.findIndex(([, , serve]) => serve(l)); if (i < 0) resto += l.v; else valor[i] += l.v; }
  const todas = [...PARTES.map(([n, s], i) => ({ n, s, v: valor[i] })), { n: "Todo o resto", s: "SUS, Banco Central, serviços e mais", v: resto }], de100 = repartir(100, todas.map((p) => p.v));
  if (Math.abs(todas.reduce((s, p) => s + p.v, 0) / total - 1) > 1e-9 || de100.includes(0)) throw new Error("as partes do gasto não fecham com o total");
  if (todas[0].v !== Math.max(...todas.map((p) => p.v))) throw new Error("as aposentadorias do INSS já não são a maior parte: mude a frase");
  const pessoas = todas.map((p, i) => ({ n: p.n, s: p.s, v: cem(de100[i]), p: de100[i] })).sort((a, b) => b.p - a.p), pessoal = pessoas.find((p) => p.n === "Servidores e militares");

  // ---- As áreas, uma por uma ----
  const areas = Object.entries(gasto).filter(([, v]) => v > 0).sort((a, b) => b[1] - a[1]).map(([cod, v], _, l) => ({ n: AREAS[cod].nome, v: moedaCurta(v), p: Math.round((1000 * v) / l[0][1]) / 10 }));

  // ---- Obras e equipamentos, ano a ano ----
  const obras = []; for (let a = 2014; a <= ano; a++) { const d = ler(`site/public/data/explorer/${a}.json`), i = Object.fromEntries(d.colunas.map((n, k) => [n, k])); obras.push([a, d.linhas.reduce((s, l) => s + (l[i.gnd] === "4" ? l[i.empenhado] : 0), 0)]); }
  const agora = obras.at(-1)[1];
  if (Math.abs(agora / soma(linhas.filter((l) => l.gnd === "4")) - 1) > 1e-9) throw new Error("as obras e equipamentos do ano não batem com as linhas");

  // ---- Os repasses que a lei manda fazer ----
  const doRepasse = linhas.filter((l) => l.area === "repasses"), fundos = soma(doRepasse.filter((l) => ["0045", "0044"].includes(l.acao))), educacao = soma(doRepasse.filter((l) => l.subfuncao === "847")), petroleo = soma(doRepasse.filter((l) => ["0A53", "0547", "0546", "0223"].includes(l.acao)));
  const brasilia = soma(doRepasse.filter((l) => FUNDO_DO_DF.includes(l.acao))), menores = soma(doRepasse.filter((l) => ["0046", "006M", "0999", "00SE"].includes(l.acao)));
  const manda = [["Fundos das cidades e dos estados", fundos, "a maior parte dos 47% do imposto de renda e do IPI que são deles; um quinto vai direto para o Fundeb, na linha de baixo"], ["Educação básica", educacao, "a parte de estados e cidades no Fundeb e no salário-educação"], ["Petróleo e minérios", petroleo, "a parte de quem tem a produção, ou a água das usinas"], ["Fundo do Distrito Federal", brasilia, "a polícia, os bombeiros, a saúde e as escolas de Brasília"], ["Exportações, terra e combustíveis", menores, "partes menores de outros impostos e a compensação pela perda do ICMS nas exportações"]], outros = soma(doRepasse) - soma(manda.map(([, v]) => ({ v })));
  if (manda.some(([, v]) => !(v > 0)) || !(outros > 0)) throw new Error("um dos repasses obrigatórios não tem gasto: reveja as ações");
  const quase = repartir(100, [...manda.map(([, v]) => v), outros]), [ultimo] = quase.slice(-1);
  if (100 - ultimo < 85) throw new Error("os repasses escritos na Constituição já não são quase todos: mude a frase");

  return [
    { id: "gasto-areas", p: "Quanto vai para cada área?", no: "/explorer/",
      r: [`<b>${moedaExtenso(total)}</b> foi o gasto do governo federal em ${ano}, somando todas as áreas.`],
      b: [{ t: "lista", l: areas }], m: [conta], f },
    { id: "gasto-com-o-que", p: "Com o que ele gasta?", no: "/explorer/",
      r: [`<b>${pessoas[0].v} de cada ${cem(100)}</b> pagam aposentadorias e pensões do INSS. É a maior parte. Os servidores e militares, na ativa ou aposentados, ficam com ${pessoal.v}.`],
      b: [{ t: "partes", l: pessoas }, { t: "p", x: `Obras e equipamentos levam ${cem(pessoas.find((p) => p.n === "Obras e equipamentos").p)}. Veja também <r #/p/lei-quanto>quanto já vem decidido por lei</r>.` }],
      m: [conta, "É a mesma conta da primeira tela, dividida pelo tipo de gasto e não pela área. Por isso alguns números são diferentes: aqui os aposentados do serviço público estão com os servidores, e a polícia, os médicos e os professores que ele paga em Brasília também.", "Os empréstimos são os de todas as áreas somadas."], f },
    { id: "gasto-obras", p: "Quanto vai para obras e equipamentos?", no: "/explorer/",
      r: [`<b>${moedaExtenso(agora)}</b> em ${ano}, ou ${cem(nf(2).format((100 * agora) / total))} de cada ${cem(100)} do gasto federal.`],
      b: [{ t: "anos", n: "Ano a ano", l: obras.map(([a, v]) => [a, moedaCurta(v)]) }, { t: "p", x: "É o dinheiro para construir, reformar e comprar máquinas, aviões e computadores. Conta também o que estados e cidades recebem para as obras deles." }, { t: "nota", x: "Valores de cada ano, sem descontar a inflação." }],
      m: [conta, "É o que o orçamento chama de investimento."], f },
    { id: "repasses-obrigado", p: "Ele é obrigado a repassar?", no: "/explorer/",
      r: [`Quase sempre. <b>${cem(100 - ultimo)} de cada ${cem(100)}</b> que o governo federal repassou em ${ano} são de fundos e divisões que a Constituição ou uma lei manda pagar.`],
      b: [{ t: "lista", l: [...manda.map(([n, v, s]) => ({ n, v: moedaCurta(v), s, p: Math.round((1000 * v) / manda[0][1]) / 10 })), { n: "Outros repasses", v: moedaCurta(outros), s: "como as emendas Pix e o dinheiro da cultura", p: Math.round((1000 * outros) / manda[0][1]) / 10 }] },
        { t: "p", x: "A Constituição divide alguns impostos entre os três governos. O federal arrecada, e uma parte já é das cidades e dos estados." }, { t: "p", x: "O dinheiro do SUS e as emendas para hospitais estão dentro de Saúde." }],
      m: [conta, "A parte do imposto de renda e do IPI está no artigo 159 da Constituição: 21,5% para o fundo dos estados e 25,5% para o das cidades. Outros 3% vão para financiar empresas do Norte, do Nordeste e do Centro-Oeste, e não entram aqui.", "O Fundeb está no artigo 212-A, e a parte de quem produz petróleo, minérios e energia, no artigo 20. O do Distrito Federal, no artigo 21 e na Lei 10.633, de 2002. A compensação pelas exportações é da Lei Complementar 176, de 2020.", "A maior parte das emendas Pix também é de pagamento obrigatório. Aqui elas estão em outros repasses porque quem escolhe para onde vão é cada político."], f },
  ];
}
