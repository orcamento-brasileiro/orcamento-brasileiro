// "De onde vem o dinheiro": o que entra no governo federal e com quem fica cada imposto. Os números são os das páginas /receitas (Portal da Transparência) e /impostos (Tesouro e estados).
import { repartir } from "../areas.mjs";

export default async function ({ lib, ler, moedaCurta, moedaExtenso, nf, ano }) {
  const { agruparR, creditoSemRefin, refinanciamento } = await lib("receitas"), { docCaminho, rotas, partesInteiras } = await lib("caminho-impostos"), { fatorIpca, resumo } = await lib("perfis"), { docContas } = await lib("contas-federal"), { docBndes } = await lib("bndes");
  const doc = ler("site/public/data/receitas/uniao.json"), doAno = (a) => doc.anos.find((x) => x.ano === a) ?? falta(`as receitas de ${a}`), cem = (v) => `R$\u00a0${v}`, soma = (xs) => xs.reduce((s, x) => s + x, 0);
  function falta(o) { throw new Error(`receita: falta ${o}`); }
  const portal = "Fonte: Portal da Transparência, da Controladoria-Geral da União (CGU).", caminho = "Fonte: Tesouro Nacional e as contas declaradas por estados e prefeituras.";
  const noAno = ler(`site/public/data/explorer/${ano}.json`), col = (n) => noAno.colunas.indexOf(n), trocaPaga = soma(noAno.linhas.filter((l) => ["841", "842"].includes(l[col("subfuncao")])).map((l) => l[col("realizado")]));
  const deFora = `Fora da conta está o que entrou só para trocar dívida que venceu por dívida nova: ${moedaExtenso(refinanciamento(doc, doAno(ano), []))} em títulos. A troca paga no ano foi menor, de ${moedaExtenso(trocaPaga)}.`;

  // ---- O que entrou, em sete partes: cada receita entra numa só ----
  const entrou = (a, origem, por = "item") => agruparR(doc, doAno(a), origem ? [{ dim: "origem", cod: origem }] : [], por, true);
  const tributos = ["impostos", "contribuicoes"].flatMap((o) => entrou(ano, o).itens.map((i) => ({ n: i.nome, v: i.valores.realizado }))), total = entrou(ano, null).total.realizado, divida = creditoSemRefin(doc, doAno(ano));
  const queSao = (re) => soma(tributos.filter((i) => re.test(i.n)).map((i) => i.v)), renda = queSao(/^Imposto de renda/), inss = queSao(/\bINSS\b/), cofins = queSao(/cofins|\bpis\b/i), deImposto = soma(tributos.map((i) => i.v));
  // O mesmo nome aparece em mais de um código: soma por nome.
  const porNome = (por) => { const t = {}; for (const i of entrou(ano, null, por).itens) t[i.nome] = (t[i.nome] ?? 0) + i.valores.realizado; return (n) => t[n] ?? falta(`a receita "${n}"`); }, esp = porNome("especie"), item = porNome("item");
  const guardado = esp("Remuneração das Disponibilidades do Tesouro") + item("Rendimento de depósitos bancários"), semImposto = total - deImposto - divida;
  const PARTES = [["Imposto de renda", renda, "de pessoas e de empresas"], ["Contribuição ao INSS", inss, "de trabalhadores e de empresas"], ["Cofins e PIS", cofins, "estão no preço do que se compra"], ["Outros impostos e contribuições", deImposto - renda - inss - cofins, "sobre lucro, importação, empréstimo e mais"], ["Dívida nova", divida, "dinheiro emprestado"], ["O que rende o dinheiro guardado", guardado, "a maior parte no Banco Central"], ["Todo o resto", semImposto - guardado, "petróleo, estatais, multas e mais"]];
  const de100 = repartir(100, PARTES.map(([, v]) => v)), impostos100 = soma(de100.slice(0, 4));
  if (de100.some((v) => v < 1) || Math.abs(impostos100 - (100 * deImposto) / total) > 1) falta("fechar os R$ 100 do que entrou");

  // ---- Os impostos federais, e quem paga cada um ----
  if (docCaminho?.ano !== ano) falta(`o caminho dos impostos de ${ano}`);
  const QUEM = { ir: ["Imposto de renda", "quem tem salário ou outra renda, e as empresas com lucro"], inss: ["Contribuição ao INSS", "trabalhadores e empresas, sobre o salário"], cofins: ["Cofins e PIS", "as empresas, sobre o que vendem; vai embutido no preço"], csll: ["Contribuição sobre o lucro (CSLL)", "as empresas que têm lucro"], importacao: ["Imposto de importação", "quem traz produto de outro país"], ipi: ["IPI", "as fábricas e os importadores; vai embutido no preço"], iof: ["IOF", "quem faz empréstimo, câmbio, seguro ou certas aplicações"], "outros-federais": ["Outros", "como o salário-educação, pago pelas empresas, e o imposto das terras rurais"] };
  const federais = docCaminho.fluxos.filter((x) => x.tipo === "imposto" && x.para === "c-uniao" && x.chave !== "royalties").map((x) => ({ id: x.chave, v: x.valor * 1e9 })).sort((a, b) => (a.id === "outros-federais") - (b.id === "outros-federais") || b.v - a.v), somaF = soma(federais.map((x) => x.v));
  if (federais.length !== Object.keys(QUEM).length || federais.some((x) => !QUEM[x.id])) falta("o nome de um imposto federal");
  const doImposto = partesInteiras(federais.map((x) => x.v)), rota = (id) => rotas(docCaminho).find((r) => r.imposto === id) ?? falta(`o caminho do imposto ${id}`);
  if (["inss", "cofins", "csll"].some((id) => rota(id).destinos.length !== 1)) falta("conferir com quem ficam as contribuições");

  // ---- O imposto de renda: quem paga e com quem fica ----
  const PAGAM = [["Empresas, sobre o lucro", "Imposto de renda das empresas (IRPJ)"], ["Descontado do salário", "Imposto de renda descontado do salário"], ["Aplicações financeiras", "Imposto de renda sobre aplicações financeiras"], ["Dinheiro enviado ao exterior", "Imposto de renda sobre dinheiro enviado ao exterior"], ["Pessoas, na declaração", "Imposto de renda das pessoas físicas (declaração)"], ["Outros pagamentos", "Imposto de renda descontado de outros rendimentos"]].map(([n, i]) => [n, item(i)]);
  if (Math.abs(soma(PAGAM.map(([, v]) => v)) / renda - 1) > 0.001) falta("uma parte do imposto de renda");
  const pagam = repartir(100, PAGAM.map(([, v]) => v)), ESFERA = { uniao: "Governo federal", estados: "Estados", prefeituras: "Prefeituras", fundos: "Empréstimos no Norte, Nordeste e Centro-Oeste" }, rendaVai = rota("ir").destinos, rendaFica = partesInteiras(rendaVai.map((d) => d.valor));

  // ---- Quem cobra e quem fica ----
  const g = docCaminho.governos, fundos = soma(docCaminho.fluxos.filter((x) => x.para === "f-fundos").map((x) => x.valor)), cobrou = partesInteiras([g.uniao.cobra, g.estados.cobra, g.prefeituras.cobra]), ficou = partesInteiras([g.uniao.fica, g.estados.fica, g.prefeituras.fica, fundos]);

  // A conta do total de impostos do país (carga-quanto-paga) põe o imposto de renda dos servidores de estados e cidades na parte federal: é a nota 2 da tabela 3 do boletim do Tesouro. Aqui ele fica com quem descontou.
  const { carga } = ler("site/public/data/federal/impostos-renuncias.json"), irFederal = federais.find((x) => x.id === "ir").v;
  if (carga.ano !== ano || carga.impostos.find(([n]) => n === "Imposto de renda")[2] * 1e9 < irFederal || carga.esferas.find(([e]) => e === "federal")[2] / carga.total[1] < g.uniao.cobra / (g.uniao.cobra + g.estados.cobra + g.prefeituras.cobra)) falta("rever as frases sobre a conta do total de impostos do país");

  // ---- O que não é imposto nem dívida ----
  const petroleo = esp("Exploração de recursos naturais") + esp("Receita da indústria extrativa mineral"), estatais = item("Dividendos das estatais") + item("Juros sobre capital próprio das estatais");
  const OUTRAS = [["Rendimento do dinheiro guardado", guardado, "a maior parte paga pelo Banco Central"], ["Petróleo, minérios e água", petroleo, "royalties e venda do petróleo que é do governo federal"], ["Empréstimos devolvidos", esp("Serviços e Atividades Financeiras") + esp("Amortizacao de emprestimos"), "parcelas e juros do que foi emprestado ao BNDES, a estados e a outros"], ["Lucro das estatais", estatais, "como o BNDES, a Petrobras e a Caixa"], ["Lucro do Banco Central", esp("Resultado do Banco Central do Brasil"), `o de ${ano - 1}, pago no ano seguinte`], ["Venda de bens e direitos", entrou(ano, "alienacao").total.realizado, "quase tudo em direitos, como os de petróleo"], ["Multas", esp("Multas administrativas, contratuais e judiciais"), ""]];
  OUTRAS.push(["Todo o resto", semImposto - soma(OUTRAS.map(([, v]) => v)), "concessões, aluguéis, loterias, tarifas e mais"]);
  if (OUTRAS.at(-1)[1] < 0 || OUTRAS.at(-1)[1] > 0.2 * semImposto) falta("conferir as receitas que não são imposto");
  // As empresas que vivem do orçamento: a mesma conta da página /bndes.
  const { rtn, sest } = await docBndes(), i = sest.anos.indexOf(ano), dependentes = sest.empresas.filter((e) => e[2] === true && e[3 + i] > 0), recebem = soma(dependentes.map((e) => e[3 + i])), deHospitalEPesquisa = soma(dependentes.filter((e) => ["EBSERH", "CONCEIÇÃO", "HCPA", "EMBRAPA"].includes(e[0])).map((e) => e[3 + i]));
  if (i < 0 || Math.abs(rtn.dividendos.total[rtn.anos.indexOf(ano)] / estatais - 1) > 0.01) falta("bater o lucro das estatais com o da página do BNDES");
  if (deHospitalEPesquisa < 0.6 * recebem || guardado + petroleo < 0.5 * semImposto) falta("rever as frases que dizem para onde vai a maior parte");
  if (esp("Alienação de bens intangíveis") < 0.9 * entrou(ano, "alienacao").total.realizado) falta("rever a frase sobre a venda de bens e direitos");

  // ---- Ano a ano ----
  const anos = []; for (let a = 2014; a <= ano; a++) anos.push({ a, divida: creditoSemRefin(doc, doAno(a)), v: entrou(a, "impostos").total.realizado + entrou(a, "contribuicoes").total.realizado });
  if (resumo?.ipca?.base !== ano) falta(`a inflação com base em ${ano}`);
  const real = anos.map((x) => x.v * fatorIpca(x.a)), subiu = Math.round(100 * (real.at(-1) / real[0] - 1)), doPais = (a) => (100 * anos.find((x) => x.a === a).v) / 1e9 / (docContas?.pib[docContas.anos.indexOf(a)] ?? falta(`o tamanho da economia em ${a}`)), maiorDivida = anos.reduce((m, x) => (x.divida > m.divida ? x : m));
  if (subiu < 5 || maiorDivida.a !== 2020) falta("rever as frases sobre o que mudou desde 2014");

  return [
    { id: "receita-de-onde", p: "De onde vem cada R$\u00a0100 que entra?", no: "/receitas/",
      r: [`De cada ${cem(100)} que entraram no governo federal em ${ano}, <b>${cem(impostos100)} vieram de impostos e contribuições</b>, e ${cem(de100[4])} de dívida nova.`],
      b: [{ t: "partes", l: PARTES.map(([n, , s], k) => ({ n, v: cem(de100[k]), p: de100[k], s })) }, { t: "p", x: `Ao todo, entraram ${moedaExtenso(total)}. Veja <r #/p/receita-impostos>quem paga cada imposto</r> e <r #/p/receita-sem-imposto>o que entra sem ser imposto</r>.` }],
      m: ["É o dinheiro que entrou de fato no ano, já sem o que foi devolvido a quem pagou a mais.", deFora, "Nas contribuições está também a parte que o governo federal põe, como patrão, na previdência dos servidores."], f: portal },
    { id: "receita-impostos", p: "Quais são os maiores impostos dele?", no: "/impostos/",
      r: [`De cada ${cem(100)} de imposto federal em ${ano}, <b>${cem(doImposto[0])} foram de ${QUEM[federais[0].id][0].toLowerCase()}</b> e ${cem(doImposto[1])} de contribuição ao INSS.`],
      b: [{ t: "h", x: "Quanto rendeu cada um, e quem paga" }, { t: "lista", l: federais.map((x) => ({ n: QUEM[x.id][0], v: moedaCurta(x.v), p: Math.round((1000 * x.v) / federais[0].v) / 10, s: QUEM[x.id][1] })) },
        { t: "p", x: "Pela Constituição, a partir de 2027 um imposto novo, a CBS, entra no lugar do PIS e da Cofins." }, { t: "p", x: "Alguns setores e empresas pagam menos do que a regra geral. Veja <r #/p/carga-quanto-abre-mao>quanto o governo deixa de receber</r>." }],
      m: [`Os valores são os do Tesouro Nacional, e somam ${moedaExtenso(somaF)}. Contribuição também entra, porque é obrigatória como o imposto. O Portal da Transparência separa alguns deles de outro jeito, e os números mudam um pouco.`, "Na conta do total de impostos do país, o imposto de renda aparece maior: o Tesouro soma ali o que estados e prefeituras descontam dos servidores deles, e que fica com eles.", "A troca do PIS e da Cofins pela CBS está na Emenda Constitucional 132, de 2023 (artigo 126 das disposições transitórias da Constituição)."], f: "Fonte: Tesouro Nacional, Resultado do Tesouro Nacional." },
    { id: "receita-imposto-de-renda", p: "Quem paga o imposto de renda?", no: "/receitas/",
      r: [`De cada ${cem(100)} de imposto de renda em ${ano}, <b>${cem(pagam[0])} vieram das empresas</b>, sobre o lucro, e ${cem(pagam[1])} foram descontados do salário.`],
      b: [{ t: "partes", l: PAGAM.map(([n], k) => ({ n, v: cem(pagam[k]), p: pagam[k] })) }, { t: "h", x: `Com quem fica cada ${cem(100)}` }, { t: "partes", l: rendaVai.map((d, k) => ({ n: ESFERA[d.esfera], v: cem(rendaFica[k]), p: rendaFica[k] })) },
        { t: "p", x: "A Constituição manda o governo federal dividir esse imposto com estados e cidades. Outra parte vira empréstimo para empresas e produtores de três regiões." }],
      m: [`Quem paga: ${moedaExtenso(renda)}, pelo Portal da Transparência, que separa o imposto por quem pagou. O Tesouro conta de outro jeito e chega a ${moedaExtenso(irFederal)}. Com quem fica: conta da página dos impostos, que soma o imposto descontado do salário dos servidores de estados e cidades. Esse desconto fica inteiro com o estado ou a cidade.`, "A divisão está nos artigos 157, 158 e 159 da Constituição."],
      nd: ["O desconto no salário é feito pelo patrão, mas o dinheiro é do trabalhador. Na declaração, a pessoa paga a diferença ou recebe de volta: o que foi devolvido já está descontado."], f: "Fontes: Portal da Transparência (CGU) e Tesouro Nacional." },
    { id: "receita-quem-fica", p: "Com quem fica cada R$\u00a0100 de imposto?", no: "/impostos/",
      r: [`De cada ${cem(100)} de imposto pagos no país em ${ano}, <b>${cem(ficou[0])} ficaram com o governo federal</b>, ${cem(ficou[2])} com as prefeituras e ${cem(ficou[1])} com os estados.`],
      b: [{ t: "tabela", c: ["Governo", "Cobrou", "Ficou"], l: [["Federal", cem(cobrou[0]), cem(ficou[0])], ["Estados", cem(cobrou[1]), cem(ficou[1])], ["Prefeituras", cem(cobrou[2]), cem(ficou[2])], ["Fundos regionais", "nada", cem(ficou[3])]] },
        { t: "p", x: "Quem cobra não fica com tudo. O governo federal divide o imposto de renda e o IPI. Os estados passam às prefeituras um quarto do ICMS e metade do IPVA." }, { t: "p", x: "Já a contribuição ao INSS, a Cofins, o PIS e a contribuição sobre o lucro não são divididos com estados e cidades." }, { t: "p", x: `Os fundos regionais emprestam a empresas e produtores do Norte, do Nordeste e do Centro-Oeste. Veja também <r #/p/repasses-obrigado>se o governo federal é obrigado a repassar</r>.` }],
      m: ["A conta junta os impostos dos três governos e segue cada repasse até quem gasta. Entram também o dinheiro do SUS e de outros programas mandado a estados e cidades, e os royalties do petróleo e dos minérios, que não são imposto, mas são divididos do mesmo jeito.", "Na conta do total de impostos do país, a parte que o governo federal cobra é um pouco maior. O Tesouro põe nela o imposto de renda que estados e prefeituras descontam dos servidores deles. Aqui esse imposto está com quem descontou.", "Estados e prefeituras são os que entregaram as contas ao Tesouro. Brasília está com os estados."], f: caminho },
    { id: "receita-sem-imposto", p: "O que entra sem ser imposto?", no: "/receitas/",
      r: [`<b>${moedaExtenso(semImposto)}</b> entraram em ${ano} sem ser imposto nem dívida nova. A maior parte é rendimento do dinheiro guardado, petróleo e minérios.`],
      b: [{ t: "lista", l: OUTRAS.map(([n, v, s]) => ({ n, v: moedaCurta(v), p: Math.round((1000 * v) / OUTRAS[0][1]) / 10, ...(s ? { s } : {}) })) },
        { t: "p", x: `Nem toda estatal dá lucro ao governo federal. Em ${ano}, ${dependentes.length} delas receberam ${moedaExtenso(recebem)} dele para funcionar. A maior parte foi para hospitais públicos e pesquisa.` }, { t: "p", x: "O Banco Central paga juro sobre o dinheiro do governo que está lá. Veja <r #/p/bc-conta-unica>onde o dinheiro fica guardado</r>." }],
      m: [`É o que entrou de fato no ano, já sem o que foi devolvido. ${deFora}`, "Está aqui o rendimento registrado como receita no ano, que não é igual ao juro que o Banco Central calcula sobre o saldo.", "O lucro das estatais é o que elas pagaram ao governo federal como dono: dividendos e juros sobre capital próprio. O que as outras receberam dele vem do Ministério da Gestão, e as contas são dos balanços delas."], nd: ["Uma estatal não paga a outra. Hospital e pesquisa não são feitos para dar lucro, e o lucro das que dão muda muito de um ano para o outro."], f: "Fontes: Portal da Transparência (CGU) e Ministério da Gestão (estatais)." },
    { id: "receita-divida-nova", p: "Quanto ele pega emprestado?", no: "/receitas/",
      r: [`<b>${moedaExtenso(divida)}</b> entraram de dívida nova em ${ano}. São ${cem(de100[4])} de cada ${cem(100)} que entraram no ano.`],
      b: [{ t: "anos", n: "Dívida nova de cada ano", l: anos.map((x) => [x.a, moedaCurta(x.divida)]) }, { t: "nota", x: "Valores de cada ano, sem descontar a inflação." },
        { t: "p", x: "O governo federal vende títulos a bancos, fundos e pessoas, e usa o dinheiro para cobrir o que faltou e outras despesas. Esse dinheiro tem de ser devolvido, com juros." }, { t: "p", x: `O maior valor foi em ${maiorDivida.a}, o ano da pandemia. Veja <r #/p/divida-quem-empresta-ao-governo>quem empresta ao governo</r> e <r #/p/divida-por-que-a-divida-cresce>por que a dívida cresce</r>.` }],
      m: [deFora, "A dívida também cresce com os juros que não são pagos e se somam a ela. Essa parte não é dinheiro que entra, e não está aqui.", "Este valor também não é quanto a dívida aumentou com a venda de títulos: no mesmo ano, o governo federal paga títulos antigos com outro dinheiro."], f: portal },
    { id: "receita-mudou", p: "Ele arrecada mais do que em 2014?", no: "/receitas/",
      r: [`Em ${ano}, o governo federal recebeu <b>${subiu}% a mais</b> em impostos e contribuições do que em 2014, já descontada a inflação.`],
      b: [{ t: "anos", n: `Impostos e contribuições, em dinheiro de ${ano}`, l: anos.map((x, k) => [x.a, `${cem(nf(2).format(real[k] / 1e12))} tri`]) },
        { t: "p", x: `O país também cresceu. De cada ${cem(100)} que ele produziu, ${cem(nf(2).format(doPais(2014)))} foram para o governo federal em impostos e contribuições em 2014, e ${cem(nf(2).format(doPais(ano)))} em ${ano}.` }, { t: "p", x: "A dívida nova não está nesta conta. Veja <r #/p/carga-quanto-paga>quanto o país inteiro paga de imposto</r>." }],
      m: ["Os valores de cada ano foram corrigidos pelo IPCA, a inflação oficial, pela média do ano.", "O tamanho da economia é o PIB, do IBGE, como o Banco Central publica. Na conta do total de impostos do país, a parte do governo federal é maior: o Tesouro põe nela também, entre outras coisas, o imposto de renda que estados e prefeituras descontam dos servidores deles."], f: "Fontes: Portal da Transparência (CGU), IBGE e Banco Central." },
  ];
}
