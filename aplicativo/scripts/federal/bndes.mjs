// O BNDES, dentro de "Os empréstimos do governo": quanto empresta, para quê, para quem, com que juro e de onde vem o dinheiro. Os números são os da página /bndes (dados abertos do banco) e do orçamento.
import { repartir } from "../areas.mjs";
import { acentuar } from "../nomes.mjs";

// O cadastro do banco vem sem acento e com as siglas em minúscula. Só entram palavras que não têm outra leitura; o que não está aqui fica como veio.
const PALAVRAS = Object.fromEntries("Iguaçu Concessionária Concessionárias Marítimos Rodoviários Águas Ceará Piauí Indústria Veículos Automóveis Caminhões Máquinas Açominas Logística Portuária Paulínia Amazônia Farmoquímica Farmacêutica Elétrica Elétricos Açúcar Líquidos Aérea Boticário Comércio Renováveis Fótons Ministério Justiça Segurança Calçados Laticínios Três JSL MRS RGE WEG CBO TKS MSB TGR CRS CKBR II III XXV".split(" ").map((p) => [p.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase(), p]));
const comoSeEscreve = (nome) => {
  if (/^Instituto Brasileiro do Meio Ambiente e dos Recursos/.test(nome)) return "Ibama";
  const inteiro = nome.replace(/ S a$/, " S.A.").replace(/^((?:.* S\.A\.)|(?:Estado d[aeo] \S+))…$/, "$1").replace(/\bA\.w\. /, "A.W. ").replace(/^C\.vale /, "C.Vale ").replace(/^Equatorial para /, "Equatorial Pará ").replace(/ (Ms|Ce)(?= S\.A\.|,)/g, (p) => p.toUpperCase());   // o "…" só fica quando o nome foi mesmo cortado
  return acentuar(inteiro).replace(/[A-Za-z]+/g, (p) => PALAVRAS[p.toLowerCase()] ?? p);
};

export default async function ({ lib, ler, moedaCurta, moedaExtenso, ano, linhas }) {
  const { docBndes, doAno, FAIXAS } = await lib("bndes"), { NOMES_UF } = await lib("cidades"), falta = (o) => { throw new Error(`bndes: falta ${o}`); }, d = (await docBndes()) ?? falta("o arquivo do BNDES");
  const soma = (xs) => xs.reduce((s, x) => s + x, 0), cem = (v) => `R$\u00a0${v}`, barra = (v, maior) => Math.max(1, Math.round((1000 * v) / maior) / 10), a = doAno(d.serie, ano) ?? falta(`o ano de ${ano}`), f = "Fonte: BNDES, operações contratadas e desembolsos (dados abertos).";
  if (d.ano !== ano) falta(`os clientes de ${ano}: o arquivo é de ${d.ano}`);
  const fecha = (xs, nome) => (Math.abs(soma(xs) / a.total - 1) < 1e-6 ? xs : falta(`fechar ${nome} com o total do ano`)), de = `De cada ${cem(100)} em contratos do BNDES em ${ano}`, contratado = "É o valor dos contratos fechados no ano, inteiro, mesmo que o dinheiro saia aos poucos. Inclui uma parte pequena de doação, que não volta.";

  // ---- Direto ou por outro banco, ano a ano ----
  const forma = repartir(100, fecha([a.direta, a.indireta], "as duas formas")), serie = d.serie.map((s) => [s[0], doAno(d.serie, s[0]).total]), fechados = serie.filter(([x]) => x >= 2012 && x <= ano), pico = serie.reduce((m, s) => (s[1] > m[1] ? s : m)), parcial = serie.find(([x]) => x === ano + 1);
  const MESES = "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro".split(" "), saiu = d.desembolso.find(([x]) => x === ano) ?? falta("o que foi liberado no ano");
  if (pico[0] !== 2012) falta("rever a frase sobre o ano do pico");

  // ---- Para quê, com que juro e para quem ----
  const SETOR = { infra: "Estradas, portos, energia e saneamento", industria: "Indústria", comercio: "Comércio e serviços", agro: "Agropecuária" }, setor100 = repartir(100, fecha(d.setores.map(([, , v]) => v), "os setores"));
  if (d.setores[0][0] !== "infra" || d.setores.some(([c]) => !SETOR[c])) falta("rever a frase sobre os setores");
  const FAIXA = { abaixo: ["Abaixo do de mercado", "com fundos do governo ou ajuda do Tesouro"], tlp: ["Pela TLP", "segue o juro que o próprio governo paga"], mercado: ["De mercado", "segue a Selic, a inflação ou o dólar"], doacao: ["Doação", "não volta"] }, faixa100 = repartir(100, fecha(FAIXAS.map((x) => a.faixas[x]), "as faixas de juro"));
  // Dois fundos que não estão em "abaixo", mas que o próprio governo põe na conta do custo (credito-quanto-custa).
  const custo = (re) => d.osu?.crediticios.find(([n]) => re.test(n))?.[1 + d.osu.anos.indexOf(ano)] || falta(`o custo de ${re}`), custoFat = custo(/Amparo ao Trabalhador/), custoBarcos = custo(/Marinha Mercante/);
  const programas = [...d.programas_abaixo], sobra = a.faixas.abaixo - soma(programas.map(([, v]) => v)); if (sobra < 0) falta("fechar os programas com juro menor"); if (sobra > 0) programas.push(["Outros", sobra]);
  const PARA = { "Barcos e estaleiros (Marinha Mercante)": "Fundo da Marinha Mercante", "Brasil Soberano (exportadoras)": "Brasil Soberano, para exportadoras", "Debêntures": "Título da empresa comprado pelo banco", Outros: "Outros usos" }, grandes = soma(d.maiores.map((m) => m[5]));
  const clientes = d.maiores.map(([nome, , uf, para, , valor]) => ({ n: comoSeEscreve(nome), v: moedaCurta(valor), p: barra(valor, d.maiores[0][5]), s: `${PARA[para] ?? para} · ${uf === "IE" ? "vários estados" : NOMES_UF[uf] ?? falta(`o estado ${uf}`)}` }));
  if (!d.maiores.slice(0, 4).every((m) => /Rodovias|Aeroportos/.test(m[3]))) falta("rever a frase sobre os quatro maiores clientes");

  // ---- O dinheiro do PIS/Pasep que o orçamento manda ao BNDES (ação 0158) ----
  const doPis = []; for (let x = 2014; x <= ano; x++) { const e = ler(`site/public/data/explorer/${x}.json`), i = Object.fromEntries(e.colunas.map((n, k) => [n, k])); doPis.push([x, soma(e.linhas.filter((l) => l[i.acao] === "0158").map((l) => l[i.empenhado]))]); }
  const agora = doPis.at(-1)[1]; if (doPis.some(([, v]) => !(v > 0)) || Math.abs(agora / soma(linhas.filter((l) => l.acao === "0158").map((l) => l.v)) - 1) > 1e-9) falta("o dinheiro do PIS/Pasep no orçamento");
  const lucro = d.rtn?.dividendos.BNDES?.[d.rtn.anos.indexOf(ano)] ?? falta("o lucro pago pelo BNDES");

  // Muda a leitura de todas as divisões: com ele, a agropecuária seria bem mais que os R$ 3 de cada R$ 100.
  const semRural = { t: "nota", x: `Quase todo o crédito rural para pessoas fica fora desta conta: ele não está na lista de contratos que o BNDES publica. Em ${ano}, foram ${moedaExtenso(saiu[2])} entregues a pessoas, quase todas produtores rurais.` };

  return [
    { id: "bndes-o-que-e", p: "O que é o BNDES?", no: "/bndes/",
      r: ["É um banco do governo federal que empresta para obras, fábricas e máquinas, com prazo longo. Não é dinheiro dado: volta com juros."],
      b: [{ t: "h", x: de }, { t: "partes", l: [["Direto", "o BNDES empresta ao cliente"], ["Por outro banco", "o BNDES põe o dinheiro"]].map(([n, s], k) => ({ n, v: cem(forma[k]), p: forma[k], s })) }, semRural, { t: "p", x: "Quando o empréstimo passa por outro banco, é esse banco que escolhe o cliente e fica com o risco de não receber." }, { t: "p", x: "A sigla quer dizer Banco Nacional de Desenvolvimento Econômico e Social." }],
      m: [contratado], f },
    { id: "bndes-quanto", p: "Quanto o BNDES empresta?", no: "/bndes/#quanto",
      r: [`<b>${moedaExtenso(a.total)}</b> em empréstimos fechados em ${ano}. O recorde é de ${pico[0]}: ${moedaExtenso(pico[1])}.`],
      b: [{ t: "anos", n: "Empréstimos fechados em cada ano", l: fechados.map(([x, v]) => [x, moedaCurta(v)]) }, { t: "nota", x: "Valores de cada ano, sem descontar a inflação." }, { t: "p", x: `Na época do recorde, o Tesouro emprestava ao BNDES para baixar o juro.${parcial ? ` Em ${parcial[0]}, até ${MESES[Number(d.ultima.slice(5, 7)) - 1]}, foram ${moedaExtenso(parcial[1])}.` : ""}` },
        { t: "p", x: `Fechado não é entregue. Em ${ano}, saíram de fato ${moedaExtenso(saiu[1])}, contando contratos de anos anteriores e ${moedaExtenso(saiu[2])} para pessoas, quase todas produtores rurais. Esse crédito rural quase não aparece nas colunas: ele não está na lista de contratos que o BNDES publica.` }],
      m: [contratado, `Os dados do banco começam em ${serie[0][0]}, e o recorde é o de todos esses anos, sem descontar a inflação. As colunas começam em ${fechados[0][0]}, como no site.`], nd: ["Empréstimo não é gasto: o dinheiro volta com juros. O que custa ao governo é a diferença de juro, quando ele empresta por menos do que paga."], f },
    { id: "bndes-para-que", p: "Para que serve o dinheiro do BNDES?", no: "/bndes/#para-que",
      r: [`${de}, <b>${cem(setor100[0])}</b> foram para estradas, aeroportos, portos, energia e saneamento.`],
      b: [{ t: "partes", l: d.setores.map(([c, , v], k) => ({ n: SETOR[c], v: cem(setor100[k]), p: setor100[k], s: moedaCurta(v) })) }, semRural, { t: "p", x: "Veja <r #/p/bndes-quem>quem pegou os maiores empréstimos</r>." }],
      m: [contratado, "O setor é o que o BNDES dá a cada contrato. Empréstimo a estado ou prefeitura também entra num deles."], f },
    { id: "bndes-quem", p: "Quem pega os maiores empréstimos?", no: "/bndes/#quem",
      r: [`${de}, <b>${cem(Math.round((100 * grandes) / a.total))} foram para ${d.maiores.length} clientes</b>. Os quatro maiores são concessionárias de estradas e de aeroportos.`],
      b: [{ t: "lista", l: clientes }, semRural, { t: "p", x: "Há empresas, cooperativas, estados e prefeituras. Alguns valores são doação, como os do Fundo Amazônia a órgãos do governo." }],
      m: [contratado, `São os ${d.maiores.length} maiores clientes de ${ano}, somando os contratos de cada um. Os nomes são os do cadastro do BNDES. Embaixo está para que foi a maior parte e o estado do cliente ou do projeto.`, "Pessoas e microempreendedores nunca aparecem pelo nome. Nos empréstimos por outro banco, o BNDES não publica o número inteiro da empresa, e o nome só aparece quando bate com o cadastro da Receita Federal."], nd: ["Estar na lista não quer dizer que o juro foi menor que o de mercado. Não dá para saber quanto cada empresa economizou: o governo só calcula esse custo por programa."], f: "Fontes: BNDES, operações contratadas (dados abertos), e Receita Federal, cadastro de empresas." },
    { id: "bndes-juro", p: "O juro do BNDES é mais baixo?", no: "/bndes/#juro",
      r: [`${de}, <b>${cem(faixa100[0])} saíram com juro menor</b> que o de mercado.`],
      b: [{ t: "partes", l: FAIXAS.map((x, k) => ({ n: FAIXA[x][0], v: cem(faixa100[k]), p: faixa100[k], s: FAIXA[x][1] })) }, semRural, { t: "p", x: "A <g tlp>TLP</g> não tem desconto do Tesouro, mas vem com um prazo longo, difícil de achar em outro banco." }, { t: "h", x: "Os programas com juro menor" }, { t: "lista", l: programas.map(([n, v]) => ({ n, v: moedaCurta(v), p: barra(v, programas[0][1]) })) },
        { t: "p", x: "O juro menor tem um custo para o governo. Veja <r #/p/credito-quanto-custa>quanto ele é</r>." }],
      m: [contratado, "O juro é o custo do dinheiro em cada contrato, sem a parte que o BNDES ou o outro banco cobra pelo serviço. \"Abaixo do de mercado\" é o que usa fundos do governo ou tem parte do juro paga pelo Tesouro.", "Os maiores empréstimos do Fundo da Marinha Mercante, em dólar, estão em \"De mercado\"."], nd: [`Juro fora da parte "abaixo do de mercado" não quer dizer custo zero. O governo calcula que, em ${ano}, deixou de ganhar ${moedaExtenso(custoFat)} com o dinheiro do FAT no BNDES e ${moedaExtenso(custoBarcos)} com o da Marinha Mercante, contando contratos de outros anos.`], f: "Fontes: BNDES, operações contratadas (dados abertos), e Ministério do Planejamento, Orçamento de Subsídios da União." },
    { id: "bndes-de-onde", p: "De onde vem o dinheiro do BNDES?", no: "/bndes/",
      r: [`<b>${moedaExtenso(agora)}</b> do PIS/Pasep saíram do orçamento federal para o BNDES em ${ano}. É a parte que a Constituição garante a ele.`],
      b: [{ t: "anos", n: "Do PIS/Pasep para o BNDES, em cada ano", l: doPis.map(([x, v]) => [x, moedaCurta(v)]) }, { t: "nota", x: "Valores de cada ano, sem descontar a inflação." }, { t: "p", x: `O PIS/Pasep é pago principalmente pelas empresas. Pela Constituição, de cada ${cem(100)} dele em ${ano}, pelo menos ${cem(28)} eram para o BNDES emprestar.` }, { t: "p", x: "O banco também empresta de novo o que recebe de volta dos clientes, e dinheiro de fundos do governo, como o Fundo Clima." },
        { t: "p", x: `E paga lucro ao dono. Em ${ano}, o governo federal recebeu ${moedaExtenso(lucro)} do BNDES.` }],
      m: ["A regra está no artigo 239 da Constituição, parágrafo 1º. O dinheiro é do Fundo de Amparo ao Trabalhador (FAT), que também paga o seguro-desemprego e o abono.", "O valor é o que foi reservado no orçamento de cada ano para essa finalidade, e por isso não dá a parte exata do que entrou de PIS/Pasep no mesmo ano.", "A partir de 2027, com a Emenda Constitucional 132, de 2023, uma parte da CBS entra no lugar do PIS nessa regra. A parte mínima do BNDES não mudou.", "O lucro é o que o Tesouro Nacional registrou como dividendos."], nd: ["A conta não mostra todo o dinheiro que o banco tem para emprestar, só o que o orçamento manda a cada ano."], f: "Fontes: Portal da Transparência (CGU) e Tesouro Nacional." },
  ];
}
