// As compras. O total do ano e em que foi gasto vêm das contas que o governo federal entrega ao Tesouro (data/raw/siconfi/dca-id-elementos, as mesmas linhas da barra "Compras" do Início, em
// juntos.mjs); os contratos, do resumo da página /contratos; e os remédios, da página /precos. Quem mais compra e quem mais vende só existem na busca ao vivo do site, e por isso não estão aqui.
import { readFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import { fileURLToPath } from "node:url";
import { repartir } from "../areas.mjs";
import { ELEMENTOS, empenhouEm } from "../somar.mjs";

// O que cada linha das contas compra, com os exemplos que o manual de contabilidade do Tesouro dá para ela. A linha é o fim do código: "3.3.90.30.00" é a 30.
const GRUPOS = [
  ["Serviços de empresas", "luz, aluguel, consertos", ["39"]],
  ["Materiais", "remédios, comida, combustível", ["30", "32"]],
  ["Limpeza, vigilância e apoio", "empresas que cedem trabalhadores", ["37", "34"]],
  ["Equipamentos", "veículos, aparelhos, aviões", ["52"]],
  ["Obras", "construção e reforma", ["51"]],
  ["Tecnologia", "sistemas e programas", ["40"]],
  ["Passagens, consultorias e outros", "", ["33", "35", "36"]],
];

export default async function ({ lib, ler, moedaExtenso, nf, ano, gasto, total }) {
  const P = await lib("precos"), soma = (x) => x.reduce((a, b) => a + b, 0), n0 = nf(0), bi = (v) => `R$\u00a0${nf(1).format(v / 1e9)} bi`, relativo = (v, maior) => Math.round((1000 * v) / maior) / 10;
  const mil = (n) => (n >= 1e6 ? `${nf(1).format(n / 1e6)} ${n < 2e6 ? "milhão" : "milhões"}` : n >= 1e4 ? `${n0.format(n / 1e3)} mil` : n0.format(n));

  // ---- O que o governo federal comprou no ano ----
  const caminho = new URL(`../../../data/raw/siconfi/dca-id-elementos/${ano}.json.gz`, import.meta.url), contas = JSON.parse(gunzipSync(readFileSync(fileURLToPath(caminho))))["1"];
  if (!contas) throw new Error(`faltam as contas do governo federal de ${ano}: rode scripts/natureza.py`);
  const comprou = empenhouEm("compras", contas), linhaDe = (conta) => conta.split(".")[3], valores = GRUPOS.map(([n, s, linhas]) => ({ n, s, v: soma(contas.filter((l) => ELEMENTOS.compras.includes(l.conta) && linhas.includes(linhaDe(l.conta))).map((l) => l.valor ?? 0)) }));
  if (Math.abs(soma(valores.map((x) => x.v)) - comprou) > 1 || !(comprou > 5e10)) throw new Error("os grupos de compras não somam o total");
  const outros = valores.at(-1), ordem = [...valores.slice(0, -1).sort((a, b) => b.v - a.v), outros], cem = repartir(100, ordem.map((x) => x.v)), deCem = (100 * comprou) / total;

  if (!(gasto["09"] + gasto.divida + gasto.repasses > total / 2)) throw new Error("aposentadorias, dívida e repasses não são mais a maior parte do gasto federal: reveja o texto");

  // ---- Os contratos publicados ----
  const C = ler("site/public/data/contratos/resumo.json"), federal = C.esferas["Governo federal"], esferas = [["Prefeituras", "Prefeitura"], ["Governos estaduais", "Governo estadual"], ["Governo federal", "Governo federal"]].map(([n, k]) => ({ n, q: C.esferas[k].n })).sort((a, b) => b.q - a.q);
  if (soma(esferas.map((x) => x.q)) !== C.total.n) throw new Error("os contratos dos três governos não somam o total");

  // ---- Os remédios: o preço do meio de cada um, e quantas compras custaram o dobro das parecidas ----
  const doc = P.docNacional, anoR = String(doc.anos.at(-1)), remedios = doc.remedios.filter((r) => r.anos[anoR]).map((r) => ({ ...r, a: r.anos[anoR] })).sort((a, b) => b.a.n - a.a.n), compras = remedios.flatMap((r) => r.a.compras), dobro = P.docPrecos.regras.mais_cara;
  if (dobro !== 2) throw new Error("a página dos preços não compara mais com o dobro: reveja o texto");
  const meses = compras.map((c) => c[4]).sort(), deAte = `de ${P.mesAno(meses[0]).replace(/ de \d{4}$/, "")} a ${P.mesAno(meses.at(-1))}`, POUCO = 0.2, baratos = remedios.filter((r) => r.a.mediana < POUCO).length, maisCaro = Math.max(...remedios.map((r) => r.a.mediana));
  const ESFERAS = { F: "Governo federal", E: "Governos estaduais", M: "Prefeituras" }, meio = (x) => [...x].sort((a, b) => a - b)[x.length >> 1];
  const quem = Object.entries(ESFERAS).map(([k, n]) => { const suas = compras.filter((c) => c[2] === k), caras = suas.filter((c) => c[7] >= dobro).length; return { k, n, total: suas.length, caras, parte: (100 * caras) / suas.length, tamanho: meio(suas.map((c) => c[6])) }; }).sort((a, b) => b.parte - a.parte);
  const uniao = quem.find((x) => x.k === "F"), cidades = quem.find((x) => x.k === "M"), todas = (100 * compras.filter((c) => c[7] >= dobro).length) / compras.length;
  if (quem[0] !== uniao || !(uniao.tamanho < cidades.tamanho)) throw new Error("o governo federal não é mais o que mais passa do dobro, ou não compra mais em menor quantidade: reveja o texto");
  // A faixa das compras pequenas é larga, e as federais estão no fundo dela: acima de mil unidades, o governo federal passa do dobro menos do que as prefeituras. Sem dizer isso, a lista engana.
  const MINIMA = 1000, maioresDe = (k) => compras.filter((c) => c[2] === k && c[6] > MINIMA), dobroAcima = (k) => (100 * maioresDe(k).filter((c) => c[7] >= dobro).length) / maioresDe(k).length, minimas = uniao.caras - maioresDe("F").filter((c) => c[7] >= dobro).length;
  const ateQuanto = meio(remedios.map((r) => r.a.grupos[0][0]));
  if (!(minimas > uniao.caras / 2) || !(dobroAcima("F") < dobroAcima("M"))) throw new Error("as compras federais que custam o dobro não são mais as muito pequenas: reveja o texto");
  const fonteRemedios = `Fontes: Compras.gov.br, Portal Nacional de Contratações Públicas e Tribunal de Contas do Rio Grande do Sul, preços pagos ${deAte}.`;
  const naoProva = "Preço maior não prova desperdício nem desvio. Frete, quantidade pequena, pressa na entrega e tipo de embalagem também mudam o preço.";

  // "R$ 29" não se separa no fim da linha.
  const colar = (qs) => JSON.parse(JSON.stringify(qs).replace(/R\$ (?=\d)/g, "R$\u00a0"));

  return colar([{
    id: "compras-quanto", p: "Quanto o governo federal gasta em compras?", no: "/contratos/",
    r: [`<b>${moedaExtenso(comprou)} em ${ano}</b>, em materiais, serviços, equipamentos e obras. É perto de R$ ${n0.format(deCem)} para cada R$ 100 que o governo federal gastou.`],
    b: [
      { t: "h", x: `De cada R$ 100 em compras de ${ano}, quanto foi para cada coisa` },
      { t: "partes", l: ordem.map((x, i) => ({ n: x.n, v: `R$\u00a0${cem[i]}`, p: cem[i], s: [bi(x.v), x.s].filter(Boolean).join(": ") })) },
      { t: "p", x: "A maior parte do dinheiro federal não vira compra: vai para aposentadorias, para a dívida e para os estados e as cidades, que fazem as compras deles. Veja <r #/cap/para-onde>para onde vai o dinheiro</r>." },
    ],
    m: [`É o dinheiro já reservado para pagar no ano. Estes números incluem as compras do Congresso, da Justiça e do Ministério Público. Os ${moedaExtenso(total)} do gasto federal não incluem esses três, e por isso a comparação com cada R$ 100 é aproximada. Entra também o que o fundo do Distrito Federal compra, que no Início aparece em Brasília.`, "Os exemplos de cada grupo são os do manual de contabilidade do Tesouro. “Outros” são os serviços prestados por pessoas, e não por empresas."],
    nd: ["Não entram as empresas estatais que se mantêm sozinhas, como a Petrobras e o Banco do Brasil, nem o que o governo federal repassa para outros comprarem."],
    f: `Fonte: Tesouro Nacional, Siconfi, contas anuais de ${ano} do governo federal.`,
  }, {
    id: "compras-contratos", p: "Quantos contratos o governo federal assina?", no: "/contratos/",
    r: [`<b>${mil(federal.n)} contratos em ${C.ano}</b>, que somam ${moedaExtenso(federal.valor)}.`],
    b: [
      { t: "h", x: `Contratos de ${C.ano} publicados no portal nacional` },
      { t: "lista", l: esferas.map((x) => ({ n: x.n, v: mil(x.q), p: relativo(x.q, esferas[0].q) })) },
      { t: "p", x: `O valor de um contrato não é o gasto do ano. Ele pode valer por vários anos, e num <g registro-de-preco>registro de preço</g> o governo pode comprar menos do que combinou, ou nada. O que foi gasto está em <r #/p/compras-quanto>quanto o governo federal gasta em compras</r>.` },
      { t: "p", x: "A lei manda publicar todo contrato no <g pncp>portal nacional</g>. Qualquer pessoa pode ler quem vendeu, o quê e por quanto." },
    ],
    m: ["A publicação está no artigo 94 da Lei 14.133, de 2021. O prazo é de até 20 dias úteis depois da assinatura, e por isso os contratos do fim do ano podem aparecer depois.", "Entram também os contratos do Congresso, da Justiça e do Ministério Público.", "No governo federal, os contratos de mais de R$ 5 bilhões ficam fora da soma, porque quase sempre são erro de digitação. Se um órgão publicou mais de um assim, ficam fora todos os dele."],
    nd: ["Não diz se o preço foi bom, nem se o que foi comprado foi entregue."],
    f: `Fonte: Portal Nacional de Contratações Públicas, contratos de ${C.ano}.`,
  }, {
    id: "compras-como", p: "Como o governo escolhe de quem comprar?", no: "/contratos/",
    r: ["<b>Com uma disputa aberta</b>, chamada licitação. A lei permite comprar sem ela só em alguns casos."],
    b: [
      { t: "passos", l: [
        ["Diz o que precisa", "O órgão descreve o que quer comprar e pesquisa quanto isso custa."],
        ["Abre a disputa", "As regras são publicadas no <g pncp>portal nacional</g>, para qualquer empresa ler."],
        ["As empresas dão o preço", "Para coisas comuns, como remédios, é o <g pregao>pregão</g>: elas dão lances, e ganha o menor preço."],
        ["Confere a vencedora", "Ela tem de mostrar que consegue entregar e que está em dia com os impostos."],
        ["Assina e publica", "O contrato também vai para o portal."],
      ] },
      { t: "h", x: "Quando a lei permite comprar sem disputa" },
      { t: "pontos", l: [
        "<g dispensa>Dispensa</g>: a compra é pequena, há uma emergência ou ninguém apareceu na licitação.",
        "<g inexigibilidade>Inexigibilidade</g>: não há como disputar, porque só uma empresa vende ou porque é um artista ou um especialista.",
      ] },
      { t: "p", x: "Nos dois casos, o governo ainda tem de explicar por que escolheu aquela empresa e por que o preço é justo." },
    ],
    m: ["É o que diz a Lei 14.133, de 2021, a lei de licitações, que vale para o governo federal, os estados e as cidades: a pesquisa de preço está no artigo 23; o pregão, nos artigos 6º e 29; a publicação das regras, no 54; a conferência da vencedora, nos artigos 62 a 70; a explicação da compra sem disputa, no 72; a inexigibilidade, no 74; a dispensa, no 75; a publicação do contrato, no 94.", "O valor máximo da compra pequena muda todo ano, por decreto."],
    nd: ["Não diz quanto do dinheiro federal foi gasto sem disputa. Os contratos que reunimos não trazem como cada empresa foi escolhida."],
    f: "Fonte: Lei 14.133, de 1º de abril de 2021, a lei de licitações e contratos.",
  }, {
    id: "compras-remedios", p: "Quanto o governo paga por um remédio?", no: "/precos/",
    r: [`Em ${baratos} dos ${remedios.length} remédios que comparamos, <b>menos de ${Math.round(100 * POUCO)} centavos</b> por comprimido ou cápsula, em ${anoR}.`],
    b: [
      { t: "h", x: `O preço do meio de cada remédio em ${anoR}, começando pelos mais comprados` },
      { t: "lista", l: remedios.map((r) => ({ n: r.nome, v: P.precoUnit(r.a.mediana), p: relativo(r.a.mediana, maisCaro), s: `${P.artigo(r.forma)}; metade das compras ficou entre ${P.precoUnit(r.a.faixa[0])} e ${P.precoUnit(r.a.faixa[1])}` })) },
      { t: "p", x: "O preço do meio é a <g mediana>mediana</g>: metade das compras custou mais, e metade custou menos." },
      { t: "p", x: `São ${n0.format(compras.length)} compras, e a maior parte não é do governo federal: ${n0.format(cidades.total)} são de prefeituras, ${n0.format(quem.find((x) => x.k === "E").total)} de estados e ${n0.format(uniao.total)} de órgãos federais, como os hospitais universitários e os militares.` },
    ],
    m: [`São os remédios da farmácia básica, comparados pelo código do <g catmat>catálogo federal</g>, com a mesma dose e a mesma forma. Os dados vão ${deAte}. Um remédio só aparece com pelo menos 20 compras de 10 compradores no ano.`, "Preço mais de 30 vezes acima ou abaixo do meio fica de fora: quase sempre é o preço da caixa no lugar do comprimido."],
    nd: ["Não é o preço da farmácia. É o que os governos pagam comprando muitas unidades de uma vez."],
    f: fonteRemedios,
  }, {
    id: "compras-remedio-caro", p: "Quantas compras de remédio custam o dobro?", no: "/precos/",
    r: [`De cada 100 compras de remédio de órgãos federais em ${anoR}, <b>${n0.format(uniao.parte)} custaram o dobro ou mais</b> do que as parecidas.`, `De cada 100 dessas, ${n0.format((100 * minimas) / uniao.caras)} foram compras muito pequenas, de até mil unidades.`],
    b: [
      { t: "h", x: "De cada 100 compras de cada governo, quantas custaram o dobro ou mais" },
      { t: "lista", l: quem.map((x) => ({ n: x.n, v: n0.format(x.parte), p: relativo(x.parte, quem[0].parte), s: `${n0.format(x.caras)} de ${n0.format(x.total)} compras` })) },
      { t: "p", x: `Juntando os três, foram ${n0.format(todas)} de cada 100.` },
      { t: "p", x: `A diferença está nas compras muito pequenas. Nas de mais de mil unidades, o dobro aparece em ${n0.format(dobroAcima("F"))} de cada 100 compras federais e em ${n0.format(dobroAcima("M"))} de cada 100 das prefeituras.` },
      { t: "p", x: `Quem compra pouco costuma pagar mais por unidade, e os órgãos federais compram menos de cada vez. A compra federal do meio foi de ${mil(uniao.tamanho)} unidades. A das prefeituras, de ${mil(cidades.tamanho)}.` },
      { t: "p", x: "Quem compra remédio no governo federal são hospitais universitários, hospitais militares e distritos de saúde indígena, entre outros. Cada um faz a sua compra." },
    ],
    m: [`Cada compra é comparada com a mediana das compras do mesmo remédio, no mesmo ano e em quantidade parecida (pequena, média ou grande). São os ${remedios.length} remédios da página dos preços, ${deAte}.`, `Uma unidade é um comprimido, uma cápsula ou uma ampola. A faixa das compras pequenas é larga: em metade dos remédios, vai até ${mil(ateQuanto)} unidades ou mais. Por isso separamos as de até mil, um corte nosso.`],
    nd: [naoProva, "Não inclui os remédios caros que o Ministério da Saúde compra para o país inteiro, nem as vacinas."],
    f: fonteRemedios,
  }]);
}
