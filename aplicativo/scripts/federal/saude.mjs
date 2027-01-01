// A saúde: em que o governo federal gasta, quanto vai para as cidades e os estados, remédios, vacinas, salários e emendas. Os números são os do Explorer do site (/explorer/,
// área Saúde), do mapa (/mapa/, o que chega a cada lugar) e da análise das emendas (/analises/emendas-saude/).
import { repartir } from "../areas.mjs";

export default async function ({ lib, ler, moedaCurta, moedaExtenso, nf, ano, gasto, porAno }) {
  const reais = (v) => `R$\u00a0${v}`, soma = (xs) => xs.reduce((s, x) => s + x, 0), dito = (v) => reais(nf(0).format(v)), f = "Fonte: Portal da Transparência, da Controladoria-Geral da União (CGU).", { fatorIpca } = await lib("perfis");
  const conta = "É o dinheiro já reservado para cada gasto no ano (o empenhado) na função Saúde do orçamento federal.", hoje = `Valores em reais de ${ano}, com a inflação já descontada.`, ipca = "A inflação é a do IPCA, do IBGE, pela média de cada ano.";
  // As linhas que o gerador passa não dizem o que é emenda: aqui elas são lidas do mesmo arquivo, com o tipo.
  const daSaude = (a) => { const d = ler(`site/public/data/explorer/${a}.json`), i = Object.fromEntries(d.colunas.map((n, k) => [n, k])); return d.linhas.filter((l) => l[i.funcao] === "10").map((l) => ({ sub: l[i.subfuncao], acao: l[i.acao], emenda: l[i.tipo] === "eme", v: l[i.empenhado] })); };
  const anos = Object.keys(porAno).map(Number), serie = new Map(anos.map((a) => [a, daSaude(a)])), linhas = serie.get(ano), total = gasto["10"], quanto = (serve, a = ano) => soma(serie.get(a).filter(serve).map((l) => l.v));
  for (const a of anos) if (Math.abs(quanto(() => true, a) / porAno[a].brasil[1]["10"] - 1) > 1e-9) throw new Error(`a saúde de ${a} não fecha com a da pilha`);
  const lista = (ls) => { const maior = Math.max(...ls.map((l) => l[1])); return { t: "lista", l: ls.map(([n, v, s]) => ({ n, v: moedaCurta(v), p: Math.round((1000 * v) / maior) / 10, ...(s && { s }) })) }; };
  const fecha = (ls, v, nome) => { if (Math.abs(soma(ls.map((l) => l[1])) / v - 1) > 1e-9 || ls.some((l) => !(l[1] > 0))) throw new Error(`${nome}: a lista não fecha com o total`); return ls; };
  const deReal = (serve) => anos.map((a) => [a, quanto(serve, a) * fatorIpca(a)]), colunas = (xs) => ({ t: "anos", l: xs.map(([a, v]) => [a, moedaCurta(v)]) });

  // ---- Em que gasta: cada linha entra no primeiro pedaço que serve ----
  const PEDACOS = [
    ["Emendas de deputados e senadores", (l) => l.emenda, "quase tudo para hospitais e postos"], ["Agentes de saúde", (l) => ["00UC", "00UB"].includes(l.acao), "os que visitam as casas e os que combatem a dengue"], ["Piso da enfermagem", (l) => l.acao === "00UW", "ajuda a estados, cidades e hospitais"],
    ["Hospitais, exames e especialistas", (l) => l.sub === "302"], ["Postos de saúde", (l) => l.sub === "301"], ["Remédios", (l) => l.sub === "303"], ["Vacinas e combate a doenças", (l) => l.sub === "305"],
  ];
  const valor = PEDACOS.map(() => 0); let resto = 0;
  for (const l of linhas) { const i = PEDACOS.findIndex(([, serve]) => serve(l)); if (i < 0) resto += l.v; else valor[i] += l.v; }
  const pedacos = fecha([...PEDACOS.map(([n, , s], i) => [n, valor[i], s]).sort((a, b) => b[1] - a[1]), ["Todo o resto", resto, "servidores, saúde indígena, formação de médicos, pesquisa e administração"]], total, "em que gasta");
  if (pedacos[0][0] !== "Hospitais, exames e especialistas") throw new Error("o maior gasto da saúde mudou: mude a frase");

  // ---- O que vai direto para as cidades e os estados ----
  const mapa = ler(`site/public/data/mapa/federal-${ano}.json`), col = mapa.colunas.indexOf("saude"), cidades = soma(Object.values(mapa.mun).map((m) => m[col])), estados = soma(Object.values(mapa.uf).map((u) => u.saude ?? 0)), proprio = total - cidades - estados;
  if (Object.keys(mapa.uf).length !== 27 || !(cidades > estados && proprio > 0)) throw new Error("os repasses da saúde mudaram de forma");
  const de100 = repartir(100, [cidades, estados, proprio]);

  // ---- Remédios ----
  const acao = (...cods) => quanto((l) => l.sub === "303" && cods.includes(l.acao)), remedios = quanto((l) => l.sub === "303");
  const tipos = [["Remédios de alto custo", acao("4705"), "como os de artrite, esclerose múltipla e transplante"], ["Farmácia Popular", acao("20YR", "20YS"), "remédio retirado na farmácia comum"], ["Remédios do posto de saúde", acao("20AE"), "como os de pressão e diabetes"],
    ["HIV, hepatites e outras infecções", acao("4370")], ["Hemofilia e outras doenças do sangue", acao("4295", "6516")]];
  const listaRemedios = fecha([...tipos, ["Outros", remedios - soma(tipos.map((t) => t[1])), "tuberculose, malária, fábricas públicas e a organização das farmácias"]], remedios, "remédios");

  // ---- O que mudou com os anos ----
  const geral = deReal(() => true), vacinas = deReal((l) => l.acao === "20YE"), [primeiro] = geral[0], dobro = vacinas.filter(([a]) => a === 2021 || a === 2022).every(([, v]) => v > 1.5 * vacinas.at(-1)[1]);
  if (!(geral.at(-1)[1] > geral[0][1]) || !dobro) throw new Error("a saúde ou as vacinas mudaram de rumo: mude as frases");
  // A parte de cada R$ 100: a tela da área diz "quase o mesmo desde 2014", e as duas têm de combinar.
  const de100Em = (a) => (100 * porAno[a].brasil[1]["10"]) / porAno[a].brasil[0], fatia = [primeiro, ano].map((a) => reais(nf(2).format(de100Em(a))));
  if (Math.abs(de100Em(ano) - de100Em(primeiro)) >= 1) throw new Error("a parte da saúde no gasto mudou: mude a frase");

  // ---- Salários que ele ajuda a pagar ----
  const salarios = [["Agentes comunitários de saúde", quanto((l) => l.acao === "00UC"), "visitam as famílias em casa"], ["Piso da enfermagem", quanto((l) => l.acao === "00UW"), "enfermeiros, técnicos, auxiliares e parteiras"], ["Agentes de combate às endemias", quanto((l) => l.acao === "00UB"), "procuram foco de dengue e de outras doenças"]], folha = soma(salarios.map((s) => s[1]));

  // ---- Emendas ----
  const emenda = quanto((l) => l.emenda), parte = anos.map((a) => [a, (100 * quanto((l) => l.emenda, a)) / quanto(() => true, a)]), { EMENDAS_SAUDE: analise } = await lib("analises");

  return [
    { id: "saude-com-o-que", p: "Em que ele gasta na saúde?", no: "/explorer/",
      r: [`<b>${moedaExtenso(pedacos[0][1])}</b> foram para hospitais, exames e especialistas em ${ano}. É o maior gasto da saúde.`],
      b: [{ t: "h", x: `Os ${moedaExtenso(total)} da saúde federal em ${ano}` }, lista(pedacos), { t: "p", x: "Quem cuida do hospital e do posto, em quase todo lugar, é a cidade ou o estado. O governo federal manda uma parte do dinheiro." }],
      m: [conta, "As emendas e os agentes de saúde estão separados aqui. Na divisão mais simples da área Saúde, eles estão dentro de \"Hospitais e exames\", de \"Postos de saúde\" e de \"Vacinas, administração e outros\"."], f },
    { id: "saude-antes", p: "A saúde recebe mais do que antes?", no: "/explorer/",
      r: [`Sim. Foram <b>${moedaExtenso(total)}</b> em ${ano}. Em ${primeiro}, ${moedaExtenso(geral[0][1])}, já descontada a inflação.`],
      b: [colunas(geral), { t: "nota", x: hoje }, { t: "p", x: `O gasto do governo federal inteiro também cresceu. Por isso, de cada ${reais(100)} dele, a saúde leva quase o mesmo: eram ${fatia[0]} em ${primeiro} e foram ${fatia[1]} em ${ano}.` }, { t: "p", x: "Em 2020 e 2021 entra o dinheiro do combate à pandemia de Covid-19." }, { t: "p", x: "A Constituição manda pôr na saúde pelo menos 15% da receita do governo federal. Veja <r #/p/lei-sobra>como funcionam os mínimos</r>." }],
      m: [conta, ipca, "O mínimo da saúde está no artigo 198 da Constituição. A receita dessa conta é a receita corrente líquida."], f },
    { id: "saude-repasses", p: "Quanto da saúde vai para cidades e estados?", no: "/mapa/",
      r: [`<b>${reais(de100[0] + de100[1])} de cada ${reais(100)}</b> da saúde federal em ${ano}: ${moedaExtenso(cidades)} para as cidades e ${moedaExtenso(estados)} para os estados.`],
      b: [{ t: "partes", l: [["Cidades", "para postos, hospitais e agentes de saúde"], ["Estados e Distrito Federal", "para hospitais e remédios de alto custo"], ["O próprio governo federal", "vacinas, remédios, hospitais federais, servidores e o que ficou para pagar depois"]].map(([n, s], i) => ({ n, s, v: reais(de100[i]), p: de100[i] })) },
        { t: "p", x: "O SUS é dos três governos. O federal manda uma parte do dinheiro. A cidade e o estado completam com os próprios impostos." }, { t: "p", x: "O dinheiro cai na conta da saúde da cidade ou do estado e só pode ser usado em saúde." }],
      m: ["O total da saúde é o dinheiro reservado no ano (o empenhado). O que foi para as cidades e os estados é o que foi pago no ano, inclusive contas de anos anteriores. Por isso a divisão é aproximada.", "O dinheiro do SUS vai do Fundo Nacional de Saúde para o fundo de saúde de cada cidade e estado (Lei 8.142, de 1990, e Lei Complementar 141, de 2012)."], nd: ["Não conta o que o governo federal paga direto a hospitais e entidades sem passar pela cidade nem pelo estado: isso está na parte do próprio governo federal."], f },
    { id: "saude-remedios", p: "Quanto ele gasta com remédios?", no: "/explorer/",
      r: [`<b>${moedaExtenso(remedios)}</b> em ${ano}. De cada ${reais(100)}, ${dito((100 * tipos[0][1]) / remedios)} pagaram remédios de alto custo.`],
      b: [lista(listaRemedios), { t: "p", x: "O governo federal compra uma parte e entrega. Outra parte vai em dinheiro, para o estado ou a cidade comprar. Na Farmácia Popular, a farmácia entrega o remédio e recebe do governo." }],
      m: [conta, "É a parte do orçamento chamada de suporte profilático e terapêutico. Os de alto custo são o que o SUS chama de componente especializado."], nd: ["Remédio e material usados dentro do hospital não estão aqui. Entram no dinheiro dos hospitais."], f },
    { id: "saude-vacinas", p: "Quanto ele gasta com vacinas?", no: "/explorer/",
      r: [`<b>${moedaExtenso(vacinas.at(-1)[1])}</b> em ${ano}, com vacinas, soros e outros produtos para prevenir doenças.`],
      b: [colunas(vacinas), { t: "nota", x: hoje }, { t: "p", x: "Em 2021 e 2022 o governo federal comprou também as vacinas contra a Covid-19." }, { t: "p", x: "O governo federal compra as vacinas. Os estados distribuem e as cidades aplicam." }],
      m: [conta, "É a ação 20YE do orçamento, de compra e distribuição de imunobiológicos e insumos para prevenção e controle de doenças.", ipca], nd: ["Outros gastos com a pandemia, em 2020 e 2021, saíram de uma conta separada e não estão aqui."], f },
    { id: "saude-salarios", p: "Que salários das cidades ele ajuda a pagar?", no: "/explorer/",
      r: [`Os dos agentes de saúde e uma parte dos da enfermagem: <b>${moedaExtenso(folha)}</b> em ${ano}.`],
      b: [lista(salarios), { t: "p", x: "A Constituição diz que o salário dos agentes é pago com dinheiro do governo federal e não pode ser menor que dois salários mínimos." }, { t: "p", x: "Também manda o governo federal ajudar estados, cidades e hospitais que atendem pelo SUS a pagar o piso da enfermagem, que é o menor salário permitido para a profissão." }, { t: "p", x: "Em geral, os outros salários do posto e do hospital são pagos pela cidade ou pelo estado. Os médicos do Mais Médicos, pelo governo federal." }],
      m: [conta, "Os agentes estão no artigo 198 da Constituição, parágrafos 7º a 9º (Emenda 120, de 2022). O piso da enfermagem, nos parágrafos 14 e 15 (Emenda 127, de 2022). Os hospitais que recebem a ajuda são os filantrópicos e os que têm pelo menos 60% dos pacientes pelo SUS."], f },
    { id: "saude-emendas", p: "Quanto da saúde é emenda de deputado e senador?", no: "/analises/emendas-saude/",
      r: [`<b>${dito(parte.at(-1)[1])} de cada ${reais(100)}</b> da saúde federal em ${ano}. São ${moedaExtenso(emenda)} com o destino escolhido por deputados e senadores.`],
      b: [{ t: "anos", n: `De cada ${reais(100)} da saúde federal, quanto foi emenda`, l: parte.map(([a, v]) => [a, dito(v), null, Math.round((1000 * v) / Math.max(...parte.map((p) => p[1]))) / 10]) },
        { t: "p", x: "A Constituição manda: metade do valor das emendas individuais, as de cada deputado e senador, tem de ir para a saúde." }, { t: "p", x: `Em ${analise.ultimoAno}, de cada ${reais(100)} de emenda de saúde, ${reais(analise.custeioUltimo)} foram para manter o que já existe. Em ${analise.primeiroAno}, eram ${reais(analise.custeioPrimeiro)}. Quase todo o resto foi para equipamento e obra.` }, { t: "p", x: "Veja também <r #/cap/emendas>quem manda as emendas e para onde</r>." }],
      m: [conta, "São todas as emendas: as individuais, as de bancada, as de comissão e, até 2022, as de relator. A regra da metade está no artigo 166 da Constituição, parágrafo 9º.", "No assunto das emendas, o valor é o que foi pago no ano. Aqui é o que foi reservado. Por isso os dois números são um pouco diferentes.", `A divisão entre manter e equipar é da análise do site, com as emendas que o Fundo Nacional de Saúde pagou de ${analise.primeiroAno} a ${analise.ultimoAno}.`], f: "Fontes: Portal da Transparência, da Controladoria-Geral da União (CGU), e Fundo Nacional de Saúde." },
  ];
}
