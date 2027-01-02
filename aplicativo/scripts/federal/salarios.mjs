// Os salários. Quanto custa e quantos recebem vêm da análise /analises/folha-ministerios (analises/folha-ministerios/resultados.json); quem ganha acima do teto, da página
// /supersalarios (lib/supersalarios.ts), com as mesmas somas dela. Só há totais por órgão: nenhuma pessoa.
import { repartir } from "../areas.mjs";

export default async function ({ lib, ler, moedaCurta, moedaExtenso, nf, ano }) {
  const S = await lib("supersalarios"), { biTexto, rs, pessoas, porExtenso } = await lib("analise-folha");
  const soma = (x) => x.reduce((a, b) => a + b, 0), n0 = nf(0), pct = (v) => `${n0.format(100 * v)}%`, mil = (v) => `R$\u00a0${nf(1).format(v / 1000)} mil`.replace(",0 mil", " mil"), maiuscula = (t) => t[0].toUpperCase() + t.slice(1);
  const relativo = (v, maior) => Math.round((1000 * v) / maior) / 10, de100 = (valores) => repartir(100, valores).map((n) => ({ v: `R$\u00a0${n}`, p: n }));

  // ---- Quanto custa e quantos recebem ----
  const folha = ler("analises/folha-ministerios/resultados.json"), { painel: p, pessoas: q } = folha, fcdf = folha.contas.find((x) => x.id === "fcdf"), primeiro = folha.serie[0], lei = ler("site/public/data/federal/gasto-obrigatorio.json"), comTodos = lei.bi.pessoal[lei.anos.indexOf(ano)];
  if (folha.ano !== ano || q?.mes !== `${ano}-12`) throw new Error(`a análise da folha não é de ${ano}`);
  const ativos = q.ativa.civis + q.ativa.militares, aposentados = q.aposentados.civis + q.aposentados.militares, pensionistas = q.pensionistas.civis + q.pensionistas.militares, fora = aposentados + pensionistas, trio = de100([1 - p.fora, p.apos, p.pens]);
  if (!(p.fora > 0.45 && p.fora < 0.5)) throw new Error(`quem já saiu ficou com ${p.fora} do dinheiro de pessoal: reveja o texto`);
  const portal = "Controladoria-Geral da União, Portal da Transparência", fonteFolha = `Fonte: ${portal}, orçamento da despesa de ${ano} e folha de dezembro de ${ano}. Conta nossa, com o método publicado na análise do site.`;

  // ---- O Executivo federal: servidores civis na ativa ----
  const { docFederal } = S, orgaos = S.linhasFederal(), t = S.totalFederal(orgaos), [soSalario, eventuais, honorarios, tudo] = t.camadas, periodo = S.periodoFederal(), excessoExecutivo = tudo.excessoMes * t.meses, teto = `R$ ${nf(2).format(S.tetoAtual())}`;
  if (docFederal.grupos.map(([g]) => g).join() !== "base,eventuais,honorarios,indenizacoes") throw new Error("os grupos do Executivo federal mudaram: reveja o texto");
  const pagoNoMes = (ls) => soma(ls.map((l) => l.pago / l.meses)), media = pagoNoMes(orgaos) / t.servidores, GRANDE = 1000;
  // Universidades e institutos são mais de cem órgãos parecidos: aparecem juntos. Os outros, um a um, se têm pelo menos mil servidores. Quem só foi emprestado a outro governo fica no resto.
  const FAMILIAS = [["Universidades federais", /Universidade|^Univ/], ["Institutos federais e escolas técnicas", /^Instituto Federal|^Centro Federal de Educação|^Colégio Pedro II/]], familiaDe = (l) => FAMILIAS.find(([, re]) => re.test(l.nome))?.[0];
  const NOMES = {
    "Ministério da Gestão e da Inovação em Serviços Públicos": "Ministério da Gestão", "Ministério da Justiça e Segurança Pública": "Ministério da Justiça", "Instituto Nacional do Seguro Social": "INSS", "Ministério da Previdência Social": "Ministério da Previdência",
    "Fundação Instituto Brasileiro de Geografia e Estatística": "IBGE", "Instituto Brasileiro do Meio Ambiente e Recursos Naturais Renováveis": "Ibama", "Instituto Chico Mendes de Conservação da Biodiversidade": "ICMBio (parques)", "Instituto Nacional de Colonização e Reforma Agrária": "Incra",
    "Fundação Nacional do Índio": "Funai", "Fundação Oswaldo Cruz": "Fiocruz", "Agência Nacional de Vigilância Sanitária": "Anvisa", "Agência Nacional de Telecomunicações": "Anatel", "Agência Nacional de Aviação Civil": "Anac", "Agência Nacional de Mineração": "Agência de Mineração",
    "Departamento Nacional de Infraestrutura de Transportes": "DNIT (estradas)", "Empresa Brasileira de Serviços Hospitalares": "Ebserh (hospitais universitários)", "Instituto do Patrimônio Histórico e Artístico Nacional": "Iphan", "Comissão Nacional de Energia Nuclear": "Energia Nuclear (CNEN)",
    "Instituto Nacional da Propriedade Industrial": "INPI (marcas e patentes)", "Ministério da Ciência, Tecnologia, Inovações e Comunicações": "Ministério da Ciência e Tecnologia", "Ministério da Agricultura e Pecuária": "Ministério da Agricultura", "Ministério do Trabalho e Emprego": "Ministério do Trabalho",
    "Controladoria-Geral da União": "Controladoria-Geral (CGU)", "Advocacia-Geral da União": "Advocacia-Geral (AGU)", "Ministério da Defesa": "Ministério da Defesa (civis)", "Comando da Aeronáutica": "Aeronáutica (civis)", "Comando do Exército": "Exército (civis)", "Comando da Marinha": "Marinha (civis)",
    "Governo do Ex-Território Federal do Amapá": "Antigo território do Amapá", "Governo do Ex-Território Federal de Rondônia": "Antigo território de Rondônia", "Governo do Ex-Território Federal de Roraima": "Antigo território de Roraima",
  }, nome = (l) => NOMES[l.nome] ?? l.nome.replace(/ - [A-Z]{2}$/, "");
  const juntos = [...FAMILIAS.map(([n]) => [n, orgaos.filter((l) => familiaDe(l) === n)]), ...orgaos.filter((l) => !familiaDe(l) && l.servidores >= GRANDE && !/^Estados \//.test(l.nome)).map((l) => [nome(l), [l]])], resto = orgaos.filter((l) => !juntos.some(([, ls]) => ls.includes(l)));
  const ganham = juntos.map(([n, ls]) => ({ n, servidores: soma(ls.map((l) => l.servidores)), media: pagoNoMes(ls) / soma(ls.map((l) => l.servidores)) })).sort((a, b) => b.media - a.media), doResto = pagoNoMes(resto) / soma(resto.map((l) => l.servidores));
  const juntar = (x) => new Intl.ListFormat("pt-BR").format(x), maiores = [...FAMILIAS.map(([n]) => n), "Ministério da Saúde"].map((n) => ganham.find((x) => x.n === n)), agu = orgaos.find((l) => l.nome === "Advocacia-Geral da União");
  if (!agu || ganham[0].n !== nome(agu)) throw new Error("a AGU não é mais o órgão de maior média: reveja o texto");
  if (new Set(ganham.map((x) => x.n)).size !== ganham.length) throw new Error("dois órgãos com o mesmo nome na lista de salários");

  // ---- Quem passa do teto, em cada poder: as somas do alto da página ----
  const d = S.docSuper, [pa, pb] = d.periodos, juizes = S.total(S.linhas(pa.id)), imposto = S.imposto(pa.id), [antes, depois] = S.nosDois(pa.id, pb.id).map(S.total);
  if (pa.id !== String(ano)) throw new Error(`o período cheio do Judiciário é ${pa.id}`);
  const legislativo = S.linhasLegislativo().filter((o) => o.resumo.acima >= 5), doLeg = { acima: soma(legislativo.map((o) => o.resumo.acima)), vinculos: soma(legislativo.map((o) => o.resumo.vinculos)), excesso: soma(legislativo.map((o) => o.resumo.excesso ?? 0)) };
  const periodoLeg = `de ${S.mesExtenso(legislativo[0].de)} a ${S.mesExtenso(legislativo[0].ate)}`;
  if (!legislativo.every((o) => o.de === legislativo[0].de && o.ate === legislativo[0].ate)) throw new Error("a Câmara, o Senado e o TCU estão em períodos diferentes");
  const todosEstados = S.estadosComExecutivo().filter((x) => x.e.acima >= 5), estados = todosEstados.filter((x) => !x.e.sem_corte), doEstado = soma(estados.map((x) => x.e.excesso));
  const poderes = [
    { n: "Juízes e promotores do país", v: juizes.excesso, s: `${n0.format(juizes.acima)} de ${n0.format(juizes.membros)} pessoas, em ${ano}` },
    { n: "Ministérios, autarquias e universidades federais", v: excessoExecutivo, s: `${n0.format(tudo.acima)} de ${n0.format(t.servidores)}, até ${S.mesExtenso(docFederal.ate)}` },
    { n: `Governos de ${estados.length} estados`, v: doEstado, s: `${n0.format(soma(estados.map((x) => x.e.acima)))} de ${n0.format(soma(estados.map((x) => x.e.vinculos)))}, em até 12 meses` },
    { n: "Câmara, Senado e TCU", v: doLeg.excesso, s: `${n0.format(doLeg.acima)} de ${n0.format(doLeg.vinculos)}, até ${S.mesExtenso(legislativo[0].ate)}` },
  ].sort((a, b) => b.v - a.v), passou = soma(poderes.map((x) => x.v)), cem = de100(poderes.map((x) => x.v));
  const bi = (v) => `R$\u00a0${nf(2).format(v / 1e9)} ${v < 2e9 ? "bilhão" : "bilhões"}`;
  if (Math.abs(imposto.estado.excesso + imposto.uniao.excesso - juizes.excesso) > 1e6) throw new Error("os estados e a União não somam o que passou do teto na Justiça");
  const daUniao = imposto.uniao.excesso + excessoExecutivo + doLeg.excesso, emReais = repartir(Math.round(daUniao / 1e7), [imposto.uniao.excesso, excessoExecutivo, doLeg.excesso]).map((v) => v * 1e7);   // com duas casas, e a soma certa
  if (!/^Juízes/.test(poderes[0].n) || cem[0].p < 60) throw new Error("os juízes e promotores não são mais a maior parte do que passa do teto: reveja o texto");
  const fonteTeto = { juizes: `DadosJusBr, com os contracheques enviados ao Conselho Nacional de Justiça e publicados pelos Ministérios Públicos, ${ano}`, executivo: `${portal}, remuneração dos servidores civis do governo federal, ${periodo}`, leg: `Câmara dos Deputados, Senado Federal e Tribunal de Contas da União, folhas ${periodoLeg}` };
  const mesTipico = "“Num mês típico” quer dizer o mês do meio: em metade dos meses foi mais gente, em metade foi menos.", semExtras = "Ficam de fora o 13º e o adicional de férias.", naoIlegal = "Não diz que é ilegal. Quase tudo o que passa do teto tem uma lei, uma resolução ou uma decisão que tira esse pagamento da conta.";
  const faltam = "Faltam os policiais federais e rodoviários federais, o Banco Central e quase todos os empregados de empresas públicas, como a dos hospitais universitários: os salários deles não estão no arquivo que usamos.";
  if (orgaos.some((l) => /pol[ií]cia|banco central/i.test(l.nome))) throw new Error("a polícia ou o Banco Central entraram na folha: reveja o que o número não diz");
  const degraus = (camadas, nomes, valor) => ({ t: "anos", l: camadas.map((c, i) => [nomes[i], valor(c), null, Math.round(1000 * c.parte) / 10]) });
  if (!(juizes.camadas[0].parte < 0.01)) throw new Error("o salário dos juízes passou a furar o teto sozinho: reveja o texto");
  if (antes && depois && depois.parte < antes.parte) throw new Error("a parte dos juízes acima do teto caiu: reveja o texto");
  const comNome = orgaos.filter(S.MOSTRA_NOME), mostra = comNome.slice(0, 12), honorariosSo = honorarios.acima - eventuais.acima;
  const grupoDe = (o, re) => Object.values(o.grupos_funcionais).find((g) => re.test(g.nome)), deputados = grupoDe(legislativo.find((o) => o.id === "camara"), /^Deputados$/), senadores = grupoDe(legislativo.find((o) => o.id === "senado"), /^Senadores$/);
  const deCarreira = soma(legislativo.map((o) => grupoDe(o, /efetivo|servidores$/i)?.acima ?? 0));
  if (!(deCarreira > 0.9 * doLeg.acima)) throw new Error("os servidores de carreira não são mais quase todos os que passam do teto no Congresso: reveja o texto");
  if (!deputados || !senadores) throw new Error("falta o grupo dos deputados ou o dos senadores");

  // "R$ 29" não se separa no fim da linha.
  const colar = (qs) => JSON.parse(JSON.stringify(qs).replace(/R\$ (?=\d)/g, "R$\u00a0"));

  return colar([{
    id: "salarios-quanto", p: "Quanto custam os servidores federais?", no: "/analises/folha-ministerios/",
    r: [`<b>${biTexto(p.pessoal_bi)} em ${ano}</b>. Pouco mais da metade foi para quem trabalha. O resto foi para quem já se aposentou e para pensionistas.`], c: `${biTexto(p.pessoal_bi)} em ${ano}, sem contar o Congresso e a Justiça`,
    b: [
      { t: "h", x: `Para quem foram R$ 100 pagos com pessoal em ${ano}` },
      { t: "partes", l: [["Quem trabalha hoje", biTexto(p.ativa_bi)], ["Aposentados e militares da reserva", biTexto(p.apos_bi)], ["Pensionistas", biTexto(p.pens_bi)]].map(([n, s], i) => ({ n, ...trio[i], s })) },
      { t: "nota", x: `O Congresso, a Justiça e o Ministério Público não entram aqui. A conta com eles é a de <r #/p/lei-servidores>O gasto com servidores cresceu?</r>, ${biTexto(Math.round(comTodos))}.` },
      { t: "p", x: `Entram os ministérios, as universidades e as Forças Armadas. De cada R$ 100 que o governo federal pagou no ano, fora os juros e as parcelas da dívida, R$ ${n0.format(100 * p.peso_pessoal)} foram para pessoal.` },
      { t: "p", x: `A parte de quem já saiu quase não muda: era de ${rs(primeiro.fora)} de cada R$ 100 em ${primeiro.ano} e foi de ${rs(p.fora)} em ${ano}.` },
      { t: "p", x: `O total inclui ${biTexto(fcdf.total_bi)} da polícia, dos bombeiros, da saúde e da educação de Brasília, que a Constituição manda o governo federal pagar ou ajudar a pagar.` },
    ],
    m: [`É o que foi pago em ${ano}. Não entram ${biTexto(p.patronal_bi)} que o governo paga a si mesmo como contribuição de empregador, nem o Congresso, a Justiça e o Ministério Público. Com os três poderes, a conta é maior: está em <r #/p/lei-servidores>O gasto com servidores cresceu?</r> O número dos salários no Início é outro: só conta quem trabalha e soma o país inteiro.`, "O artigo 21 da Constituição, inciso XIV, manda o governo federal pagar a polícia e os bombeiros do Distrito Federal e ajudar nos serviços públicos de lá. A Lei 10.633, de 2002, diz que a ajuda é para a saúde e a educação."],
    f: fonteFolha,
  }, {
    id: "salarios-quantas-pessoas", p: "Quantas pessoas recebem do governo federal?", no: "/analises/folha-ministerios/",
    r: [`<b>${pessoas(ativos)} pessoas trabalhando</b> e ${pessoas(fora)} que já se aposentaram ou recebem pensão, em dezembro de ${ano}.`],
    b: [
      { t: "numeros", l: [["Servidores civis trabalhando", q.ativa.civis], ["Militares na ativa", q.ativa.militares], ["Aposentados e militares da reserva", aposentados], ["Pensionistas", pensionistas]].map(([n, v]) => ({ n, v: pessoas(v) })) },
      { t: "p", x: "Pensionistas são as pessoas da família de quem trabalhou e morreu. Os aposentados do INSS não entram aqui: a maior parte deles trabalhou no setor privado." },
      { t: "p", x: `O número de quem trabalha é menor que o real. Os policiais federais e rodoviários federais na ativa não aparecem na folha publicada, e outras ${pessoas(q.ativa.sem_pagamento)} pessoas estão no cadastro sem salário publicado. Quase todas são de empresas públicas, como a dos hospitais universitários.` },
    ],
    m: [`Só os ministérios, as autarquias, as universidades e as Forças Armadas, sem o Congresso, a Justiça e o Ministério Público. Em <r #/p/defesa-quantos>Quantos são os militares?</r>, o número é de outro mês, e por isso um pouco diferente.`, `Em <r #/p/salarios-quanto-ganha>Quanto ganha um servidor federal?</r>, os servidores civis são ${n0.format(t.servidores)}. Lá entram também os médicos residentes e os do Mais Médicos, que recebem bolsa e não salário, e a conta é a média de ${t.meses} meses.`],
    f: fonteFolha,
  }, {
    id: "salarios-quanto-ganha", p: "Quanto ganha um servidor federal?", no: "/supersalarios/#federal",
    r: [`<b>${mil(media)} por mês</b>, em média, antes dos descontos, ${periodo}.`, "A média muda muito de um órgão para outro."],
    b: [
      { t: "h", x: "A média por mês em cada órgão" },
      { t: "lista", l: [...ganham.map((x) => ({ n: x.n, v: mil(x.media), p: relativo(x.media, ganham[0].media), s: `${n0.format(x.servidores)} servidores` })), { n: "Todos os outros órgãos", v: mil(doResto), p: relativo(doResto, ganham[0].media), s: `${n0.format(soma(resto.map((l) => l.servidores)))} servidores` }] },
      { t: "p", x: `De cada 100 servidores, ${n0.format((100 * soma(maiores.map((x) => x.servidores))) / t.servidores)} estão nas universidades, nos institutos federais ou no Ministério da Saúde. A média neles é de ${juntar(maiores.map((x) => mil(x.media)))}.` },
      { t: "p", x: "Entram também os contratos temporários, comuns no IBGE, e os médicos que recebem bolsa, como os residentes e os do Mais Médicos." },
      { t: "p", x: `Na AGU, no alto da lista, os advogados públicos recebem também <r #/p/salarios-teto-executivo>honorários</r>: R$ ${n0.format((100 * agu.grupos.honorarios) / agu.pago)} de cada R$ 100 que ela pagou.` },
      { t: "p", x: `A conta é de ${n0.format(t.servidores)} servidores civis, que trabalham nos ministérios, nas autarquias e nas universidades. Os militares estão em <r #/p/defesa-quanto-ganha>Quanto ganha um militar?</r>` },
    ],
    m: [`Somamos tudo o que foi pago em ${t.meses} meses (salário, gratificações, honorários e auxílios, já com o corte do teto) e dividimos pelos meses e pelos servidores. ${semExtras}`, `Aparecem pelo nome os órgãos com pelo menos mil servidores. As universidades e os institutos federais estão somados.`],
    nd: ["A média não diz quanto cada um ganha. No mesmo órgão há quem ganhe muito menos e muito mais, e quem trabalha meio período também entra na conta.", faltam],
    f: `Fonte: ${fonteTeto.executivo}.`,
  }, {
    id: "salarios-teto", p: "Quem ganha acima do teto?", no: "/supersalarios/",
    r: [`De cada R$ 100 acima do teto que deu para contar em um ano, <b>R$ ${cem[0].p} foram para juízes e promotores</b>.`, `Os ministérios e as universidades federais ficaram com R$ ${cem[poderes.findIndex((x) => /^Ministérios/.test(x.n))].p}.`],
    b: [
      { t: "partes", l: poderes.map((x, i) => ({ n: x.n, ...cem[i], s: x.s })) },
      { t: "nota", x: "Faltam nesta conta as prefeituras, as Assembleias, os Tribunais de Contas dos estados, os tribunais superiores e a maioria dos governos estaduais." },
      { t: "p", x: `O <g teto-constitucional>teto</g> é o salário de um ministro do Supremo: ${teto} por mês. Em um ano, pelo menos ${moedaExtenso(passou)} foram pagos além dele.` },
      { t: "h", x: `De onde saíram os ${moedaExtenso(passou)}` },
      { t: "lista", l: [["Do dinheiro dos estados", passou - daUniao], ["Do dinheiro federal", daUniao]].map(([n, v]) => ({ n, v: bi(v), p: relativo(v, passou - daUniao) })) },
      { t: "p", x: `Dos ${bi(daUniao)} federais, ${bi(emReais[0])} foram para juízes e promotores pagos pelo governo federal, ${bi(emReais[1])} para os ministérios, as autarquias e as universidades e ${bi(emReais[2])} para o Congresso e o TCU.` },
    ],
    m: [`Os períodos não são os mesmos: juízes e promotores em ${ano}; governo federal ${periodo}; Congresso e TCU ${periodoLeg}; estados, até 12 meses. As quantidades de pessoas são de um mês típico. ${mesTipico} ${semExtras}`, `“Pelo menos” porque faltam as Assembleias, os Tribunais de Contas dos estados, as prefeituras, os tribunais superiores e a maioria dos governos estaduais. ${maiuscula(porExtenso(todosEstados.length - estados.length))} estados publicam só o salário antes do corte e ficaram fora da soma. O Distrito Federal conta como um estado.`],
    nd: [naoIlegal],
    f: `Fontes: ${fonteTeto.juizes}; ${fonteTeto.executivo}; ${fonteTeto.leg}; folhas publicadas por ${estados.length} governos estaduais.`,
  }, {
    id: "salarios-teto-executivo", p: "Quem passa do teto nos ministérios?", no: "/supersalarios/#federal",
    r: [`<b>${n0.format(tudo.acima)} dos ${n0.format(t.servidores)} servidores civis</b> passam do teto num mês típico, ${periodo}. São ${n0.format((100 * tudo.acima) / t.servidores)} em cada 100.`],
    b: [
      { t: "h", x: "Quantos passam do teto, somando um pagamento por vez" },
      { t: "anos", l: [["Só o salário", soSalario], ["+ eventuais", eventuais], ["+ honorários", honorarios], ["+ auxílios", tudo]].map(([n, c]) => [n, n0.format(c.acima), null, relativo(c.acima, tudo.acima)]) },
      { t: "p", x: `O salário sozinho quase nunca passa: o contracheque corta a diferença. Mais ${n0.format(honorariosSo)} passam quando entram os honorários, o dinheiro que quem perde um processo contra o governo federal paga e que é dividido entre os advogados públicos.` },
      { t: "h", x: `O que passou do teto em ${t.meses} meses, nos ${mostra.length} órgãos com mais dinheiro` },
      { t: "lista", l: mostra.map((l) => ({ n: nome(l), v: moedaCurta(l.excesso), p: relativo(l.excesso, mostra[0].excesso), s: `${n0.format(l.acima)} de ${n0.format(l.servidores)} servidores${(l.eventuaisParte ?? 0) >= S.EXTRA_EVENTUAL ? ", a maior parte em pagamentos eventuais" : ""}` })) },
      { t: "p", x: `No total, passaram do teto ${moedaExtenso(excessoExecutivo)} em ${t.meses} meses, dos quais ${moedaExtenso(soma(mostra.map((l) => l.excesso)))} nos órgãos desta lista. Na Fazenda estão os procuradores que cobram as dívidas com o governo federal.` },
      { t: "p", x: "Pagamentos eventuais não vêm todo mês. O Portal da Transparência não diz o que são: pode ser um atrasado, uma decisão da Justiça ou um bônus. Por isso o valor pode ser alto com pouca gente." },
    ],
    m: [`Só servidores civis na ativa, sem os militares e os aposentados. ${mesTipico} ${semExtras}`, "O Supremo decidiu em 2020 (ADI 6053) que o salário somado aos honorários tem de respeitar o teto. O arquivo do Portal da Transparência mostra os honorários sem corte. Pode haver um limite aplicado fora dele, que o Portal não mostra."],
    nd: [naoIlegal, faltam],
    f: `Fonte: ${fonteTeto.executivo}.`,
  }, {
    id: "salarios-teto-juizes", p: "Como um juiz ganha mais que o teto?", no: "/supersalarios/#escada",
    r: [`<b>${pct(juizes.parte)} dos juízes e promotores</b> do país receberam acima do teto num mês típico de ${ano}.`, "Quase nunca é pelo salário. É pelo que vem por cima dele."],
    b: [
      { t: "h", x: "De cada 100 juízes e promotores, quantos passam do teto, somando um pagamento por vez" },
      degraus(juizes.camadas, ["Só o salário", "+ tempo de serviço", "+ acúmulo e plantão", "+ férias vendidas", "+ atrasados", "+ auxílios"], (c) => (c.parte < 0.01 ? "menos de 1" : n0.format(100 * c.parte))),
      { t: "p", x: `São ${n0.format(juizes.acima)} de ${n0.format(juizes.membros)} pessoas. Muitos desses pagamentos são chamados de <g verba-indenizatoria>indenização</g>, e por isso ficam fora do teto. Um exemplo é a <g licenca-compensatoria>folga que vira dinheiro</g>.` },
      ...(antes && depois ? [{ t: "p", x: `Em março de 2026, o Supremo limitou o que vem por cima do salário a 70% do teto. Nos ${depois.orgaos} tribunais e Ministérios Públicos que dá para comparar, o que passa do teto caiu de ${moedaExtenso(antes.excessoMes)} por mês em ${ano} para ${moedaExtenso(depois.excessoMes)} por mês ${pb.rotulo}. A parte das pessoas que passam não caiu: era de ${pct(antes.parte)} e ficou em ${pct(depois.parte)}.` }] : []),
      { t: "p", x: `A maior parte sai dos estados: ${moedaExtenso(imposto.estado.excesso)} acima do teto em ${ano}. Do governo federal, que paga a Justiça Federal, a do Trabalho, a do Distrito Federal e o Ministério Público da União, foram ${moedaExtenso(imposto.uniao.excesso)}.` },
    ],
    m: [`São ${juizes.orgaos} tribunais e Ministérios Públicos, sem os tribunais superiores e sem os outros servidores da Justiça. ${mesTipico} ${semExtras}`, "A decisão do Supremo é de 25 de março de 2026 e apareceu nos pagamentos de maio."],
    nd: [naoIlegal],
    f: `Fonte: ${fonteTeto.juizes}${antes && depois ? ` e ${pb.de.slice(0, 4)}` : ""}.`,
  }, {
    id: "salarios-teto-congresso", p: "Quem passa do teto na Câmara e no Senado?", no: "/supersalarios/#legislativo",
    r: [`<b>${n0.format(doLeg.acima)} das ${n0.format(doLeg.vinculos)} pessoas</b> da Câmara, do Senado e do TCU passam do teto num mês típico, ${periodoLeg}.`, `Quase todas são servidores de carreira: ${n0.format(deCarreira)}.`],
    b: [
      { t: "h", x: `Quantos passam do teto em cada um, ${periodoLeg}` },
      { t: "lista", l: legislativo.map((o) => ({ n: o.nome, v: pct(o.resumo.acima / o.resumo.vinculos), p: relativo(o.resumo.acima, o.resumo.vinculos), s: `${n0.format(o.resumo.acima)} de ${n0.format(o.resumo.vinculos)} pessoas, ${moedaExtenso(o.resumo.excesso)} acima do teto` })).sort((a, b) => b.p - a.p) },
      { t: "p", x: `Dos deputados, passaram ${n0.format(deputados.acima)} de ${n0.format(deputados.vinculos)}. Dos senadores, ${n0.format(senadores.acima)} de ${n0.format(senadores.vinculos)}. O salário deles é do tamanho do teto, e quem passa é pelos auxílios.` },
      { t: "p", x: `Nos três juntos, foram ${moedaExtenso(doLeg.excesso)} acima do teto em 12 meses.` },
    ],
    m: [`O TCU é o Tribunal de Contas da União, que ajuda o Congresso a fiscalizar o governo. O número de deputados e senadores é o de quem recebeu em cada mês, e não o de cadeiras, que são 513 e 81. ${mesTipico} ${semExtras}`],
    nd: [naoIlegal],
    f: `Fontes: ${fonteTeto.leg}.`,
  }]);
}
