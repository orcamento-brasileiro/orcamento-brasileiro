// O Bolsa Família, o BPC e os outros benefícios da assistência: quanto custa cada um, quantas famílias recebem, quem tem direito e o que mudou. Os números são os do Explorer do site (/explorer/,
// área Assistência social) e do mapa (/mapa/). As famílias são as parcelas de cada mês que já entram na conta do mapa (pipeline/referencia/beneficios).
import { readFileSync } from "node:fs";
import { repartir } from "../areas.mjs";

export default async function ({ lib, ler, moedaCurta, moedaExtenso, nf, ano, linhas, gasto, porAno }) {
  const reais = (v) => `R$\u00a0${v}`, soma = (xs) => xs.reduce((s, x) => s + x, 0), f = "Fonte: Portal da Transparência, da Controladoria-Geral da União (CGU).", { fatorIpca } = await lib("perfis"), { bi, docGasto } = await lib("gasto-obrigatorio");
  const conta = "É o dinheiro já reservado para cada gasto no ano (o empenhado) na função Assistência Social do orçamento federal.", area = linhas.filter((l) => l.area === "08"), total = gasto["08"], quanto = (...cods) => soma(area.filter((l) => cods.includes(l.acao)).map((l) => l.v));
  const lista = (ls) => { const maior = Math.max(...ls.map((l) => l[1])); return { t: "lista", l: ls.map(([n, v, s]) => ({ n, v: moedaCurta(v), p: Math.round((1000 * v) / maior) / 10, ...(s && { s }) })) }; };

  // ---- Quanto custa cada um ----
  const bolsa = quanto("8442"), bpc = quanto("00IN", "00H5"), itens = [["Bolsa Família", bolsa], ["BPC de pessoas com deficiência", quanto("00IN")], ["BPC de idosos", quanto("00H5"), "65 anos ou mais"], ["Ajuda às cidades e aos estados", quanto("219E", "219F", "219G", "217M", "00US"), "centros de assistência (CRAS e CREAS), abrigos e o cadastro das famílias"], ["Auxílio gás", quanto("21DV")], ["Alimentos da agricultura familiar", quanto("2798"), "comprados de pequenos produtores e doados"]];
  const resto = total - soma(itens.map((i) => i[1])), dois = repartir(100, [bolsa + bpc, total - bolsa - bpc])[0];
  if (itens.some((i) => !(i[1] > 0)) || !(resto > 0 && resto < total / 50)) throw new Error("os gastos da assistência mudaram de forma");

  // ---- Os anos: o Bolsa Família, que de 2021 a 2023 se chamou Auxílio Brasil, e o auxílio da pandemia ----
  const anos = Object.keys(porAno).map(Number), doAno = new Map(anos.map((a) => { const d = ler(`site/public/data/explorer/${a}.json`), i = Object.fromEntries(d.colunas.map((n, k) => [n, k])); return [a, (...cods) => soma(d.linhas.filter((l) => l[i.funcao] === "08" && cods.includes(l[i.acao])).map((l) => l[i.empenhado]))]; }));
  const BOLSA = ["8442", "21DP"], real = anos.map((a) => [a, doAno.get(a)(...BOLSA) * fatorIpca(a)]), emergencial = [2020, 2021].map((a) => doAno.get(a)("00S4", "00SF", "00SI")), bolsa2019 = doAno.get(2019)(...BOLSA), vezes = Math.round(emergencial[0] / bolsa2019);
  if (Math.abs(real.at(-1)[1] / bolsa - 1) > 1e-9 || real.some(([, v]) => !v) || !(emergencial[0] > 2e11 && emergencial[1] > 5e10)) throw new Error("falta um ano do Bolsa Família ou o auxílio emergencial");

  // ---- Quantas famílias: [código da cidade; valor; parcelas] de cada mês ----
  const MES = ["jan.", "fev.", "mar.", "abr.", "maio", "jun.", "jul.", "ago.", "set.", "out.", "nov.", "dez."];
  const meses = MES.map((n, k) => { const ls = readFileSync(new URL(`../../../pipeline/referencia/beneficios/novo-bolsa-familia-${ano}${String(k + 1).padStart(2, "0")}.csv`, import.meta.url), "utf8").trim().split("\n").map((l) => l.split(";").map(Number)); return { n, valor: soma(ls.map((l) => l[1])), familias: soma(ls.map((l) => l[2])) }; });
  const fim = meses.at(-1), comeco = meses[0], maisFamilias = Math.max(...meses.map((m) => m.familias)), medio = fim.valor / fim.familias, milhoes = (n) => nf(1).format(n / 1e6);
  if (meses.some((m) => !(m.familias > 1e7 && m.familias < 3e7)) || !(medio > 500 && medio < 900) || !(fim.familias < comeco.familias)) throw new Error("as famílias do Bolsa Família mudaram: confira e mude a frase");

  // ---- Estado por estado: as cidades do mapa somadas pelos dois primeiros números do código ----
  const mapa = ler(`site/public/data/mapa/federal-${ano}.json`), col = mapa.colunas.indexOf("bolsa_familia"), { NOMES_UF } = await lib("cidades"), sigla = Object.fromEntries(ler("site/public/data/cidades/estados.json").cidades.map((e) => [String(e.ibge), e.uf])), doEstado = {};
  for (const [ibge, m] of Object.entries(mapa.mun)) { const uf = sigla[ibge.slice(0, 2)]; doEstado[uf] = (doEstado[uf] ?? 0) + m[col]; }
  const estados = Object.entries(doEstado).sort((a, b) => b[1] - a[1]), pago = soma(estados.map((e) => e[1])), nordeste = Math.round((100 * soma(["AL", "BA", "CE", "MA", "PB", "PE", "PI", "RN", "SE"].map((uf) => doEstado[uf]))) / pago);
  if (estados.length !== 27 || estados.some(([uf, v]) => !NOMES_UF[uf] || !v) || Math.abs(pago / bolsa - 1) > 0.02) throw new Error("o Bolsa Família por estado não fecha");

  // ---- O BPC ----
  const deficiencia = repartir(100, [quanto("00IN"), quanto("00H5")]), antes = ((d) => repartir(100, [d("00IN"), d("00H5")]))(doAno.get(2015));
  if (!(deficiencia[0] > deficiencia[1] && antes[0] > 0)) throw new Error("o BPC mudou: mude a frase");

  // ---- Quem tem direito: os valores da lei, corrigidos por decreto (em vigor desde outubro de 2026). Mudam por decreto: confira aqui quando sair outro ----
  const VALE = { renda: 218, pessoa: 164, minimo: 691, pequeno: 173, maior: 58 }, tres = 3 * VALE.pessoa;
  if (tres >= VALE.minimo) throw new Error("o exemplo do Bolsa Família não serve mais: mude a frase");

  // ---- O Bolsa Família desde o ano mais alto ----
  const alto = real.reduce((m, x) => (x[1] > m[1] ? x : m));
  if (alto[0] !== 2023 || !real.filter(([a]) => a > 2023).every(([, v], i, xs) => v < (i ? xs[i - 1][1] : alto[1]))) throw new Error("o Bolsa Família mudou de rumo: mude a frase");

  return [
    { id: "assistencia-quanto", p: "Quanto custa cada benefício?", no: "/explorer/",
      r: [`<b>${reais(dois)} de cada ${reais(100)}</b> da assistência social em ${ano} foram para dois benefícios: o Bolsa Família e o BPC.`],
      b: [{ t: "h", x: `Os ${moedaExtenso(total)} da assistência federal em ${ano}` }, lista([...itens.sort((a, b) => b[1] - a[1]), ["Todo o resto", resto, "cisternas, cestas de alimentos, o sistema do Cadastro Único e administração"]]), { t: "p", x: "O <g bpc>BPC</g> paga um salário mínimo por mês a idosos e a pessoas com deficiência de baixa renda. Veja <r #/p/lei-bpc>quem tem direito</r>." }],
      m: [conta, `Na conta do Tesouro o BPC de ${ano} é maior, ${moedaExtenso(bi(docGasto, "bpc", ano) * 1e9)}: ela soma também ${moedaExtenso(bi(docGasto, "bpc_justica", ano) * 1e9)} pagos por decisão da Justiça, que no orçamento ficam em outra área.`], f },
    { id: "assistencia-familias", p: "Quantas famílias recebem o Bolsa Família?", no: "/mapa/",
      r: [`<b>${milhoes(fim.familias)} milhões de famílias</b> em dezembro de ${ano}. Cada uma recebeu ${reais(nf(0).format(medio))} no mês, em média.`],
      b: [{ t: "anos", n: `Famílias em cada mês de ${ano}, em milhões`, l: meses.map((m) => [m.n, milhoes(m.familias), null, Math.round((1000 * m.familias) / maisFamilias) / 10]) }, { t: "p", x: `Em janeiro eram ${milhoes(comeco.familias)} milhões. O número muda todo mês, porque umas famílias entram e outras saem.` }, { t: "p", x: "O valor depende do tamanho da família e da idade dos filhos, e subiu em outubro de 2026. Veja <r #/p/assistencia-direito>quem tem direito e quanto recebe hoje</r>." }],
      m: ["São os pagamentos de cada mês, somados de todas as cidades. Cada família recebe um pagamento por mês.", "O valor médio é o total pago no mês dividido pelo número de pagamentos. O que o ministério anuncia a cada mês é outra conta e costuma dar um pouco mais."], nd: ["O número é de famílias, e não de pessoas: uma família pode ter uma pessoa só ou muitas."], f },
    { id: "assistencia-direito", p: "Quem tem direito ao Bolsa Família?", no: "/orgaos/55000/",
      r: [`A lei diz: a família inscrita no Cadastro Único com renda de até <b>${reais(VALE.renda)} por pessoa</b> por mês.`],
      b: [{ t: "tabela", c: ["O que a família recebe", "Por mês"], l: [["Por pessoa da família", reais(VALE.pessoa)], ["O mínimo por família", reais(VALE.minimo)], ["A mais, por criança de até 6 anos", reais(VALE.pequeno)], ["A mais, por gestante, mãe que amamenta ou filho de 7 a 17 anos", reais(VALE.maior)]] }, { t: "nota", x: "Valores desde outubro de 2026." },
        { t: "p", x: `Um exemplo: uma mãe com um filho de 3 anos e outro de 10. Três pessoas dariam ${reais(tres)}, menos que o mínimo. Então ela recebe ${reais(VALE.minimo)}, mais ${reais(VALE.pequeno)} pelo menor e ${reais(VALE.maior)} pelo maior: ${reais(VALE.minimo + VALE.pequeno + VALE.maior)} por mês.` }, { t: "p", x: "Em troca, a família leva as crianças para vacinar e as mantém na escola. A gestante faz o pré-natal." }, { t: "p", x: "Quando a renda sobe um pouco acima do limite, a família pode continuar por um tempo com metade do valor." }],
      m: ["É a Lei 14.601, de 2023: a renda está no artigo 5º, a metade do valor no 6º, os benefícios no 7º e o que a família precisa fazer no 10.", "A lei deixa o governo mudar os valores por decreto, mas não diminuir. Os de hoje são os do Decreto 13.120, de setembro de 2026, que corrigiu os da lei pela inflação (INPC) de março de 2023 a agosto de 2026. O limite de renda continuou o mesmo. Os textos foram conferidos em janeiro de 2027."], f: "Fontes: Lei 14.601, de 2023, e Decreto 13.120, de 2026." },
    { id: "assistencia-anos", p: "O Bolsa Família cresceu?", no: "/explorer/",
      r: [`Sim. Foram <b>${moedaExtenso(real.at(-1)[1])}</b> em ${ano}. Em ${real[0][0]}, ${moedaExtenso(real[0][1])}, já descontada a inflação.`],
      b: [{ t: "anos", l: real.map(([a, v]) => [a, moedaCurta(v)]) }, { t: "nota", x: `Valores em reais de ${ano}, com a inflação já descontada.` }, { t: "p", x: `O salto foi em 2022 e 2023. Depois o gasto diminuiu: de ${moedaExtenso(alto[1])} em ${alto[0]} para ${moedaExtenso(real.at(-1)[1])} em ${ano}.` }, { t: "p", x: "No fim de 2021, o mínimo por família passou a R$\u00a0400. Em agosto de 2022, a R$\u00a0600. Em 2023 uma lei manteve esse mínimo e criou o valor a mais por criança." }, { t: "p", x: "Em 2020 e 2021 muitas famílias receberam <r #/p/assistencia-emergencial>o auxílio da pandemia</r> no lugar do Bolsa Família." }],
      m: [conta, "De novembro de 2021 a fevereiro de 2023 o programa se chamou Auxílio Brasil. Os dois nomes estão somados.", "A inflação é a do IPCA, do IBGE, pela média de cada ano.", "Os valores mínimos são da Medida Provisória 1.076, de 2021, da Lei 14.342, de 2022, da Emenda Constitucional 123, de 2022, e da Lei 14.601, de 2023."], f },
    { id: "assistencia-estados", p: "Quanto do Bolsa Família vai para cada estado?", no: "/mapa/",
      r: [`O estado que mais recebeu em ${ano} foi ${({ BA: "a Bahia", SP: "São Paulo" })[estados[0][0]] ?? NOMES_UF[estados[0][0]]}: <b>${moedaExtenso(estados[0][1])}</b>.`],
      b: [lista(estados.map(([uf, v]) => [NOMES_UF[uf], v])), { t: "p", x: `Os nove estados do Nordeste receberam ${reais(nordeste)} de cada ${reais(100)}.` }, { t: "p", x: "O dinheiro não é dividido entre os estados. Vai direto para a conta de cada família que tem direito, more onde morar." }],
      m: [`É o que foi pago de janeiro a dezembro às famílias de cada estado: ${moedaExtenso(pago)}. O gasto do ano, ${moedaExtenso(bolsa)}, é o que foi reservado e por isso é um pouco maior.`], nd: ["Estado com mais gente tende a receber mais. Esta lista não diz em qual deles uma parte maior da população recebe."], f },
    { id: "assistencia-bpc", p: "O BPC vai mais para quem?", no: "/explorer/",
      r: [`Para pessoas com deficiência: <b>${reais(deficiencia[0])} de cada ${reais(100)}</b> do BPC em ${ano}.`],
      b: [{ t: "partes", l: [["Pessoas com deficiência", quanto("00IN")], ["Idosos de 65 anos ou mais", quanto("00H5")]].map(([n, v], i) => ({ n, s: moedaCurta(v), v: reais(deficiencia[i]), p: deficiencia[i] })) }, { t: "p", x: `Em 2015 eram ${reais(antes[0])} para pessoas com deficiência e ${reais(antes[1])} para idosos.` }, { t: "p", x: "O valor é o mesmo para todos: um salário mínimo por mês. Veja <r #/p/lei-bpc>quantos recebem e quanto o BPC cresceu</r>." }],
      m: [conta, "Inclui a Renda Mensal Vitalícia, um benefício antigo que o BPC substituiu em 1996 e que ainda é pago a quem já recebia."], f },
    { id: "assistencia-emergencial", p: "Quanto foi o auxílio da pandemia?", no: "/explorer/",
      r: [`O auxílio emergencial custou <b>${moedaExtenso(emergencial[0])}</b> em 2020 e mais ${moedaExtenso(emergencial[1])} em 2021.`],
      b: [lista([["Auxílio emergencial em 2020", emergencial[0]], ["Auxílio emergencial em 2021", emergencial[1]], ["Bolsa Família em 2019", bolsa2019, "o ano antes da pandemia"]]), { t: "nota", x: "Valores de cada ano, sem descontar a inflação." }, { t: "p", x: `Só em 2020, foram ${vezes === 9 ? "nove" : nf(0).format(vezes)} vezes o que o Bolsa Família custou no ano anterior.` }, { t: "p", x: "Era para trabalhadores sem carteira assinada, desempregados e famílias de baixa renda, na pandemia de Covid-19. Começou com R$\u00a0600 por mês em abril de 2020 e caiu para R$\u00a0300 em setembro. Em 2021, o valor foi de R$\u00a0150 a R$\u00a0375." }],
      m: [conta, "As regras estão na Lei 13.982, de 2020, e nas Medidas Provisórias 1.000, de 2020, e 1.039, de 2021."], nd: ["Não conta o benefício pago a quem teve o salário ou a jornada reduzidos na pandemia, que era outro programa."], f },
  ];
}
