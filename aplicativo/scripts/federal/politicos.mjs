// Os deputados federais e senadores: quanto custa o mandato, em que vai a cota e quanto cada um mandou em emendas. Tudo sai de lib/politicos, os mesmos dados da página de cada um
// (/politicos/sp/…); aqui a conta é a média da Casa. O orçamento do Congresso inteiro não está no site e fica de fora.
import { repartir, soma } from "../areas.mjs";

const RS = "R$\u00a0";
/** As cadeiras de cada estado na Câmara, as da eleição de 2022, com os limites da Lei Complementar 78/1993; onde não diz, são 8. No Senado, são três por estado. */
const CADEIRAS = { SP: 70, MG: 53, RJ: 46, BA: 39, RS: 31, PR: 30, PE: 25, CE: 22, MA: 18, GO: 17, PA: 17, SC: 16, PB: 12, ES: 10, PI: 10, AL: 9 };

export default async function ({ lib, moedaCurta, moedaExtenso, nf, ano }) {
  const { anoInteiro, docPoliticos: doc, partidoDe } = await lib("politicos"), { NOMES_UF } = await lib("cidades"), { mesExtenso } = await lib("divida-federal"), { panorama, resumo } = await lib("emendas-panorama");
  const mes = doc.gerado.slice(0, 7), hoje = mesExtenso(mes), media = (l) => soma(l) / l.length, mil = (n) => `${RS}${nf(0).format(n)} mil`, ufs = Object.keys(NOMES_UF);
  const federais = doc.politicos.filter((p) => p.casa === "camara" || p.casa === "senado"), vagas = { camara: (uf) => CADEIRAS[uf] ?? 8, senado: () => 3 }, deputados = soma(ufs.map(vagas.camara)), senadores = soma(ufs.map(vagas.senado));
  if (deputados !== 513 || senadores !== 81) throw new Error("as cadeiras do Congresso não somam 513 e 81");

  // ---- Quem está no cargo ----
  // É quem tem gabinete aberto com assessores. Três gabinetes não foram ligados à pessoa, porque a Casa escreve o nome de outro jeito: na cadeira que falta, vale quem usou a cota em mais meses do ano.
  const agora = ["camara", "senado"].flatMap((casa) => ufs.flatMap((uf) => {
    const daqui = federais.filter((p) => p.casa === casa && p.uf === uf && p.atual !== false), com = daqui.filter((p) => p.assessores !== null), faltam = vagas[casa](uf) - com.length, meses = (p) => p.anos[mes.slice(0, 4)]?.cota?.meses ?? 0;
    const sem = daqui.filter((p) => p.assessores === null && meses(p)).sort((a, b) => meses(b) - meses(a)).slice(0, Math.max(0, faltam));
    if (faltam < 0 || sem.length !== faltam) throw new Error(`não sei quem está nas ${vagas[casa](uf)} cadeiras de ${uf} (${casa})`);
    return [...com, ...sem];
  }));
  if (agora.filter((p) => p.assessores === null).length > 6) throw new Error("muita gente no cargo sem gabinete: confira os dados dos políticos");
  const assessores = (casa) => media(agora.filter((p) => p.casa === casa && p.assessores !== null).map((p) => p.assessores));

  // ---- Quanto custa: a média de quem ficou o ano inteiro ----
  const noAno = (casa) => federais.filter((p) => p.casa === casa && p.anos[ano]).map((p) => p.anos[ano]), cheio = (a) => a.cota?.meses === 12 || anoInteiro(String(ano), a);
  const dCheios = noAno("camara").filter((a) => cheio(a) && a.gabinete?.meses === 12), sCheios = noAno("senado").filter(cheio);
  if (dCheios.length < 400 || sCheios.length < 60) throw new Error(`pouca gente com o ano de ${ano} inteiro: ${dCheios.length} deputados e ${sCheios.length} senadores`);
  const custo = (l, partes) => { const v = partes.map(([, , de]) => media(l.map(de))), total = soma(v), porMes = Math.round(total / 12e3), em = repartir(porMes, v); return { total, porMes, partes: partes.map(([n, s], i) => ({ n, v: mil(em[i]), p: Math.round((1000 * v[i]) / total) / 10, s })), v }; };
  const SALARIO = ["Salário", "com o 13º e o adicional de férias", (a) => a.salario], COTA = ["Gastos do mandato", "viagens, escritório, divulgação", (a) => a.cota.total];
  const d = custo(dCheios, [["Assessores", `até ${doc.maxSecretarios} pessoas`, (a) => a.gabinete.gasto], SALARIO, COTA]), s = custo(sCheios, [SALARIO, COTA]);
  const [desde, salario] = doc.subsidio.at(-1), nosAnos = doc.subsidio.map(([m, v]) => [`${mesExtenso(m).slice(0, 3)}/${m.slice(0, 4)}`, `${RS}${nf(2).format(v)}`]), anoCheio = Math.max(...dCheios.map((a) => a.salario));

  // ---- A cota ----
  const tetos = federais.filter((p) => p.casa === "camara" && p.anos[ano]?.cota?.meses === 12 && p.anos[ano].cota.teto).map((p) => [p.anos[ano].cota.teto / 12e3, p.uf]).sort((a, b) => a[0] - b[0]), [menorTeto, maiorTeto] = [tetos[0], tetos.at(-1)].map(([v, uf]) => `${RS}${nf(1).format(v)} mil (${NOMES_UF[uf]})`);
  const daCota = (casa) => { const por = {}; for (const a of noAno(casa)) for (const [n, v] of a.cota?.categorias ?? []) por[n] = (por[n] ?? 0) + v; return Object.entries(por).sort((a, b) => b[1] - a[1]); };
  const cota = daCota("camara"), totalCota = soma(cota.map(([, v]) => v)), doSenado = daCota("senado"), totalSenado = soma(doSenado.map(([, v]) => v)), vistas = cota.slice(0, 5), sobra = totalCota - soma(vistas.map(([, v]) => v));
  if (Math.abs(totalCota / soma(noAno("camara").map((a) => a.cota?.total ?? 0)) - 1) > 0.001 || vistas.some(([n]) => n === "Outros")) throw new Error("os tipos de gasto da cota não somam o total dela");
  const emCem = repartir(100, [...vistas.map(([, v]) => v), sobra]), partesDaCota = [...vistas, ["Outros gastos", sobra]].map(([n, v], i) => ({ n, v: `${RS}${emCem[i]}`, p: Math.round((1000 * v) / totalCota) / 10, s: moedaCurta(v) }));

  // ---- As emendas de cada um ----
  const mandou = (p) => p.anos[ano]?.emendas?.total ?? 0, lista = [...agora].sort((a, b) => mandou(b) - mandou(a) || a.nome.localeCompare(b.nome, "pt-BR")), [maior] = lista, semNada = lista.filter((p) => !mandou(p)), deles = soma(lista.map(mandou));
  const doMeio = (casa) => { const v = lista.filter((p) => p.casa === casa).map(mandou); return v[(v.length - 1) / 2]; };   // as cadeiras são 513 e 81: há um no meio
  const semGabinete = agora.filter((p) => p.assessores === null).length;
  const doAno = panorama.serie.find((x) => x.ano === ano), individuais = doAno.Individual + doAno.Pix, [primeiro] = resumo.ano === ano ? resumo.autores : [[null, mandou(maior)]];
  if (primeiro[1] !== mandou(maior) || deles > individuais) throw new Error(`as emendas dos políticos em ${ano} não batem com as da página das emendas`);

  if (semNada.filter((p) => p.anos[ano]?.cota).length > semNada.length / 2) throw new Error("quem não teve emenda paga estava no cargo: mude a frase");

  const fonte = "Fonte: dados abertos da Câmara dos Deputados e do Senado Federal.";
  return [
    {
      id: "politicos-deputado", p: "Quanto custa um deputado federal?", no: "/politicos/",
      r: [`Em ${ano}, a média foi de <b>${mil(d.porMes)} por mês</b>, somando assessores, salário e gastos do mandato. No ano, são ${moedaExtenso(d.total)}.`],
      b: [
        { t: "h", x: `Por mês, em ${ano}` },
        { t: "partes", l: d.partes },
        { t: "p", x: `A maior parte paga os <g verba-de-gabinete>assessores</g>, que cada deputado escolhe. Esse dinheiro não vai para o bolso do deputado: é a folha de pagamento do gabinete.` },
        { t: "p", x: `Os gastos do mandato saem da <g cota-parlamentar>cota parlamentar</g>. O deputado gasta, mostra a nota fiscal e a Câmara devolve.` },
        { t: "p", x: `São ${deputados} deputados. Nessa média, todos juntos custam perto de ${moedaExtenso(d.total * deputados)} por ano.` },
        { t: "nota", x: "Ficam de fora o apartamento ou o auxílio-moradia, o plano de saúde e a estrutura da Câmara." },
      ],
      m: [
        `É a média dos ${nf(0).format(dCheios.length)} deputados que tiveram gasto nos 12 meses de ${ano}. A página de cada um no site mostra os valores dele.`,
        "O salário do ano é calculado com o valor mensal fixado em lei, mais o 13º e um terço de férias. Por isso ele aparece maior do que o salário de um mês.",
        `O valor de todos juntos é a média multiplicada pelas ${deputados} cadeiras.`,
      ],
      f: fonte,
    },
    {
      id: "politicos-senador", p: "Quanto custa um senador?", no: "/politicos/",
      r: [`Em ${ano}, a média foi de <b>${mil(s.porMes)} por mês</b> de salário e gastos do mandato. Os assessores ficam de fora, porque o Senado não publica quanto cada gabinete gasta com eles.`],
      c: `${mil(s.porMes)} por mês em ${ano}, sem contar os assessores: o Senado não publica quanto cada gabinete gasta com eles`,
      b: [
        { t: "h", x: `Por mês, em ${ano}, sem os assessores` },
        { t: "partes", l: s.partes },
        { t: "p", x: `O Senado publica só quantos são os assessores. Em ${hoje}, cada senador tinha em média ${nf(0).format(assessores("senado"))}, no gabinete e nos escritórios de apoio. Cada deputado tinha ${nf(0).format(assessores("camara"))}.` },
        { t: "p", x: `Por isso o valor do senador não se compara com o do deputado: falta uma parte da conta.` },
        { t: "nota", x: "Ficam de fora também o apartamento ou o auxílio-moradia, o plano de saúde e a estrutura do Senado." },
      ],
      m: [`É a média dos ${sCheios.length} senadores que tiveram gasto nos 12 meses de ${ano} ou que ficaram o ano inteiro no cargo sem pedir reembolso nenhum.`, "O salário do ano é calculado com o valor mensal fixado em lei, mais o 13º e um terço de férias."],
      f: fonte,
    },
    {
      id: "politicos-salario", p: "Quanto ganha um deputado ou senador?", no: "/politicos/",
      r: [`<b>${RS}${nf(2).format(salario)}</b> por mês, desde ${mesExtenso(desde)}. É igual para todos os deputados federais e senadores.`],
      b: [
        { t: "tabela", c: ["Desde", "Por mês"], l: nosAnos },
        { t: "p", x: `Há ainda o 13º e o adicional de férias. Em ${ano}, quem ficou os 12 meses no cargo recebeu perto de ${moedaExtenso(anoCheio)}, antes dos descontos.` },
        { t: "p", x: "A Constituição diz que quem decide o valor é o próprio Congresso, e que ele tem de ser igual para deputado e senador. O valor de hoje foi votado em dezembro de 2022." },
        { t: "p", x: "É o mesmo valor do <g teto-constitucional>teto do serviço público</g>, que é o salário de um ministro do Supremo Tribunal Federal." },
      ],
      m: ["O valor está no Decreto Legislativo 172, de 2022, que já marcou os aumentos até fevereiro de 2025. A regra é do artigo 49, inciso VII, da Constituição.", `O total de ${ano} é uma conta: os 12 salários, o 13º e um terço de férias.`],
      f: "Fonte: Decreto Legislativo 172/2022, do Congresso Nacional.",
    },
    {
      id: "politicos-cota", p: "Em que os deputados gastam a cota?", no: "/politicos/",
      r: [`De cada ${RS}100 da cota em ${ano}, <b>${RS}${emCem[0]}</b> foram para ${vistas[0][0].toLowerCase()}. Ao todo, os deputados usaram ${moedaExtenso(totalCota)}.`],
      b: [
        { t: "h", x: `De cada ${RS}100 da cota dos deputados em ${ano}` },
        { t: "partes", l: partesDaCota },
        { t: "p", x: "A <g cota-parlamentar>cota parlamentar</g> paga os gastos do mandato. Divulgação é o que o deputado paga para contar o que faz." },
        { t: "p", x: `Há um limite por mês, que muda com o estado. Em ${ano}, ia de ${menorTeto} a ${maiorTeto}. Um dos motivos é a passagem, que custa mais de longe.` },
        { t: "p", x: `No Senado, a cota somou ${moedaExtenso(totalSenado)} em ${ano}. O maior gasto foi com ${doSenado[0][0].toLowerCase()}: ${RS}${Math.round((100 * doSenado[0][1]) / totalSenado)} de cada ${RS}100.` },
      ],
      m: [`É a soma do que a Câmara devolveu a todos os que foram deputados em ${ano}, contando os suplentes que assumiram.`, "O gasto de cada um, com as empresas que mais receberam, está na página dele no site."],
      f: fonte,
    },
    {
      id: "politicos-emendas", p: "Quanto cada um mandou em emendas?", no: "/emendas/#h-quem-manda",
      r: [`<b>${moedaExtenso(doMeio("camara"))}</b> ou mais foi o que metade dos deputados mandou em ${ano}. Metade dos senadores mandou <b>${moedaExtenso(doMeio("senado"))}</b> ou mais. A cota do senador é maior.`],
      b: [
        { t: "h", x: `Os ${deputados + senadores} no cargo em ${hoje}, pelo valor pago em ${ano}` },
        { t: "lista", l: lista.map((p) => ({ n: p.nome, v: mandou(p) ? moedaCurta(mandou(p)) : "nenhuma", ...(mandou(p) ? { p: Math.round((1000 * mandou(p)) / mandou(maior)) / 10 } : {}), s: [p.cargo, partidoDe(p), NOMES_UF[p.uf]].filter(Boolean).join(" · ") })) },
        { t: "p", x: "São as emendas individuais, a cota que cada um tem para indicar. As que foram por <g emenda-pix>Pix</g> estão na conta." },
        { t: "p", x: `Juntos, os ${lista.length} tiveram ${moedaExtenso(deles)} pagos em ${ano}. O resto das emendas individuais do ano, ${moedaExtenso(individuais - deles)}, é de quem já deixou o cargo ou está afastado dele.` },
        { t: "p", x: `Dos ${lista.length}, ${semNada.length} não tiveram emenda paga no ano. Em geral, é quem não estava no cargo em ${ano}.` },
        { t: "p", x: "Para saber quem mandou dinheiro para a sua cidade, abra a cidade e toque em Emendas. O salário do prefeito e dos vereadores, quando a cidade publica, está em Servidores e eleitos." },
      ],
      m: [
        `A lista é de quem estava no cargo em ${hoje}, com o partido daquele mês. O valor é o pago no ano, que inclui emendas feitas em anos anteriores.`,
        `Está no cargo quem tem gabinete com assessores na Câmara ou no Senado.${semGabinete ? ` Em ${semGabinete} das ${deputados + senadores} cadeiras, os dados não ligam o gabinete ao político, e vale quem usou a cota em mais meses de ${mes.slice(0, 4)}.` : ""}`,
      ],
      nd: ["As emendas de comissão e de bancada não entram: o dinheiro delas não é de uma pessoa só.", ...(mes < "2027-02" ? ["A lista muda em fevereiro de 2027, quando tomam posse os eleitos em outubro de 2026."] : [])],
      f: "Fonte: Controladoria-Geral da União (CGU), Portal da Transparência, emendas parlamentares; Câmara dos Deputados e Senado Federal.",
    },
    {
      id: "politicos-quantos", p: "Quantos são os deputados e senadores?", no: "/politicos/",
      r: [`São <b>${deputados} deputados federais</b>, de 8 a 70 por estado, e ${senadores} senadores, três por estado.`],
      b: [
        { t: "h", x: "Deputados federais de cada estado" },
        { t: "lista", l: ufs.map((uf) => [NOMES_UF[uf], vagas.camara(uf)]).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0], "pt-BR")).map(([n, v]) => ({ n, v: `${v}`, p: Math.round((1000 * v) / 70) / 10 })) },
        { t: "p", x: "Em geral, estado com mais gente tem mais deputados. A Constituição não deixa nenhum ter menos de 8 nem mais de 70. No Senado, todos têm o mesmo número." },
        { t: "p", x: "O mandato de deputado dura quatro anos, e o de senador, oito. Quando alguém sai do cargo ou se licencia, assume um suplente." },
      ],
      m: ["Os limites estão nos artigos 45 e 46 da Constituição. A Lei Complementar 78, de 1993, diz que os deputados são no máximo 513, e o Tribunal Superior Eleitoral informa quantas vagas cada estado tem. O Distrito Federal entra como um estado."],
      f: "Fonte: Constituição, artigos 45 e 46, e Lei Complementar 78/1993.",
    },
  ];
}
