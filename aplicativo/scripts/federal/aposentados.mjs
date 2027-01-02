// Os aposentados: o INSS, os servidores e os militares lado a lado (quanto custam e quantos são), a idade da aposentadoria, o campo e a devolução dos descontos.
// Os números são os de /defesa/#comparacao, /gastos-obrigatorios/, da análise da folha (/analises/folha-ministerios/) e do Explorer. Quem recebe do INSS, a contribuição e os servidores já estão em "O que a lei obriga"; a folha de cada ministério, em ministerios.mjs.
import { repartir } from "../areas.mjs";

export default async function ({ lib, ler, moedaCurta, moedaExtenso, nf, ano }) {
  const reais = (v) => `R$\u00a0${v}`, soma = (xs) => xs.reduce((s, x) => s + x, 0), MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"];
  // Acima de R$ 1 trilhão, com duas casas, como na página do site: R$ 1,03 trilhão, e não R$ 1 trilhão.
  const extenso = (v) => (v >= 1e12 ? `${reais(nf(2).format(v / 1e12))} trilhão` : moedaExtenso(v)), curto = (v) => (v >= 1e12 ? `${reais(nf(2).format(v / 1e12))} tri` : moedaCurta(v));
  const mes = (m) => `${MESES[Number(m.slice(5, 7)) - 1]} de ${m.slice(0, 4)}`, gente = (n) => (n >= 1e6 ? `${nf(1).format(n / 1e6)} milhões` : `${nf(0).format(Math.round(n / 1000))} mil`);
  const { docDefesa } = await lib("defesa"), { docGasto, bi } = await lib("gasto-obrigatorio"), { pessoas } = ler("analises/folha-ministerios/resultados.json");

  // ---- Quanto custa cada grupo: a conta do Tesouro que está na página da Defesa ----
  const c = docDefesa?.protecao.comparacao;
  if (!c || c.ano !== ano || !pessoas) throw new Error("falta a conta das aposentadorias do ano");
  const custo = [["INSS", c.inss.beneficios * 1e9, "trabalhadores de empresas, do campo e por conta própria"], ["Servidores civis", c.civis.beneficios * 1e9, "do governo, do Congresso e da Justiça"], ["Militares", c.militares.beneficios * 1e9, "quem está na reserva e os pensionistas"]], todos = soma(custo.map((x) => x[1])), de100 = repartir(100, custo.map((x) => x[1]));

  // ---- Quantos são, no mesmo mês ----
  const doInss = docGasto.previdencia.serie.find(([m]) => m === pessoas.mes), civis = pessoas.aposentados.civis + pessoas.pensionistas.civis, militares = pessoas.aposentados.militares + pessoas.pensionistas.militares;
  if (!doInss || pessoas.mes !== `${ano}-12`) throw new Error("os três grupos têm de ser do mesmo mês");
  const quantos = [["INSS", doInss[2]], ["Servidores civis", civis], ["Militares", militares]], parte = repartir(100, quantos.map((q) => q[1]));
  if (parte[1] + parte[2] !== 3) throw new Error("servidores e militares já não são 3 de cada 100: confira a frase");

  // ---- O campo ----
  const rural = bi(docGasto, "inss_rural", ano) * 1e9, urbano = bi(docGasto, "inss_urbano", ano) * 1e9, doCampo = repartir(100, [rural, urbano])[0], { rurais, rurais_um: umMinimo, mes: mesBoletim } = docGasto.previdencia;
  if (!(rural > 0 && urbano > rural && rurais > umMinimo)) throw new Error("falta a conta do INSS do campo");

  // ---- A devolução dos descontos: a linha própria que ela tem no orçamento ----
  const devolucao = (a) => { const d = ler(`site/public/data/explorer/${a}.json`), i = Object.fromEntries(d.colunas.map((n, k) => [n, k])), ls = d.linhas.filter((l) => l[i.acao] === "00XK"); return { ate: d.gerado_em.slice(0, 10).split("-").reverse().join("/"), separado: soma(ls.map((l) => l[i.empenhado])), pago: soma(ls.map((l) => l[i.realizado])) }; };
  const d1 = devolucao(ano), d2 = devolucao(ano + 1);
  if (!(d1.pago > 0 && d2.pago > 0 && d1.pago <= d1.separado)) throw new Error("falta a linha da devolução dos descontos do INSS");

  return [
    { id: "aposentados-quanto", p: "Quanto custa a aposentadoria de cada grupo?", no: "/defesa/#comparacao",
      r: [`<b>${reais(de100[0])} de cada ${reais(100)}</b> pagos em aposentadorias, pensões e auxílios federais em ${ano} foram do INSS: ${extenso(custo[0][1])}.`],
      b: [{ t: "partes", l: custo.map(([n, v, s], i) => ({ n, s: `${curto(v)}: ${s}`, v: reais(de100[i]), p: de100[i] })) }, { t: "p", x: "São três sistemas separados, cada um com a sua regra e a sua contribuição. Nos militares, a reserva faz o papel da aposentadoria." }, { t: "p", x: "Veja <r #/p/defesa-comparacao>quanto a contribuição paga em cada um</r>." }],
      m: [`É a conta do Tesouro Nacional para o ano inteiro, com os três poderes. Juntos, os três grupos custaram ${extenso(todos)}.`, "No INSS entram também os auxílios, como o de quem ficou doente. O BPC não está aqui: é pago pelo INSS, mas não é aposentadoria.", "Na divisão do orçamento por área, a reserva dos militares está dentro da Defesa, e o Congresso e a Justiça não estão na conta. Por isso lá os números são outros."],
      f: `Fonte: Tesouro Nacional, Relatório Resumido da Execução Orçamentária da União de dezembro de ${ano}.` },
    { id: "aposentados-quantos", p: "Quantos recebem em cada grupo?", no: "/gastos-obrigatorios/#inss",
      r: [`O INSS pagava <b>${gente(doInss[2])} de aposentadorias, pensões e auxílios</b> em ${mes(pessoas.mes)}.`],
      b: [{ t: "lista", l: quantos.map(([n, q], i) => ({ n, v: gente(q), p: Math.round((1000 * q) / quantos[0][1]) / 10, ...(i && { s: "aposentados e pensionistas" }) })) },
        { t: "p", x: `Servidores e militares são cerca de ${parte[1] + parte[2]} de cada 100. Ficam com ${reais(de100[1] + de100[2])} de cada ${reais(100)} pagos aos três grupos, porque o valor médio deles é mais alto.` }, { t: "p", x: "Para os servidores a regra mudou. Desde 2013, quem entra no serviço público federal tem na aposentadoria o mesmo limite do INSS. Para receber mais, contribui para um fundo à parte." }, { t: "p", x: "Veja <r #/p/lei-inss>de quanto são os benefícios do INSS</r> e <r #/p/defesa-quantos>quantos são os militares</r>." }],
      m: [`Os três números são de ${mes(pessoas.mes)}. Nos servidores e militares, são pessoas na folha do Poder Executivo federal. No INSS, são benefícios: quem recebe aposentadoria e pensão conta duas vezes.`, "O limite igual ao do INSS está na Lei 12.618, de 2012. Não vale para os militares."], nd: ["Não conta os aposentados do Congresso, da Justiça e do Ministério Público, que são uma parte pequena do total. O dinheiro deles está nos R$\u00a0100."],
      f: "Fontes: Boletim Estatístico da Previdência Social, do Ministério da Previdência, e Portal da Transparência, da Controladoria-Geral da União (CGU)." },
    { id: "aposentados-idade", p: "Com que idade a pessoa se aposenta?", no: "/gastos-obrigatorios/#ja-mudou",
      r: ["No INSS e no serviço público federal, <b>65 anos</b> para os homens e <b>62</b> para as mulheres, pela Constituição."],
      b: [{ t: "tabela", c: ["", "Homem", "Mulher"], l: [["INSS", "65 anos", "62 anos"], ["Servidor federal", "65 anos", "62 anos"], ["Professor de escola", "60 anos", "57 anos"], ["Quem trabalha no campo", "60 anos", "55 anos"]] },
        { t: "p", x: "Para os militares, a lei não pede uma idade mínima. Pede 35 anos de serviço." }, { t: "p", x: "Além da idade, é preciso ter contribuído por um tempo mínimo. Quem já contribuía antes da reforma de 2019 tem regras de passagem, e pode se aposentar antes." }],
      m: ["As idades são da Emenda Constitucional 103, de 2019, para quem entrou depois dela: artigos 40 e 201 da Constituição, e 10 e 19 da Emenda. Para se aposentar mais cedo, o professor precisa ter trabalhado só na educação infantil, no ensino fundamental e no médio.", "No INSS, quem começou depois da reforma precisa de 15 anos de contribuição, se mulher, e de 20, se homem. O servidor federal precisa de 25 anos.", "Os 35 anos dos militares estão na Lei 13.954, de 2019."], nd: ["Servidores de estados e cidades podem ter outras idades: cada estado e cada cidade faz a sua regra."],
      f: "Fonte: Constituição Federal, Emenda Constitucional 103, de 2019, e Lei 13.954, de 2019." },
    { id: "aposentados-campo", p: "Quanto vai para quem trabalhou no campo?", no: "/gastos-obrigatorios/#contribuicao",
      r: [`<b>${reais(doCampo)} de cada ${reais(100)}</b> que o INSS pagou em ${ano}: ${moedaExtenso(rural)}.`],
      b: [{ t: "partes", l: [["Cidade", urbano, 100 - doCampo], ["Campo", rural, doCampo]].map(([n, v, p]) => ({ n, s: moedaCurta(v), v: reais(p), p })) }, { t: "p", x: `Quase todos recebem o mínimo. Em ${mes(mesBoletim)}, de cada 100 benefícios do campo, ${Math.round((100 * umMinimo) / rurais)} eram de um salário mínimo.` }, { t: "p", x: "A Constituição tem uma regra própria para a família que planta ou pesca para viver. A contribuição é uma parte do que ela vende, e não um valor por mês." }],
      m: ["É a divisão do Tesouro Nacional entre os benefícios urbanos e os rurais do INSS. Não inclui o BPC.", "A contribuição sobre a venda está no artigo 195 da Constituição, parágrafo 8º."], f: "Fontes: Tesouro Nacional, Resultado do Tesouro Nacional, e Boletim Estatístico da Previdência Social, do Ministério da Previdência." },
    { id: "aposentados-descontos", p: "Quanto ele devolveu dos descontos indevidos do INSS?", no: "/explorer/",
      r: [`<b>${moedaExtenso(d1.pago + d2.pago)}</b> em ${ano} e ${ano + 1}, a aposentados e pensionistas que tiveram desconto indevido.`],
      b: [{ t: "numeros", l: [{ n: `Reservado em ${ano}`, v: moedaCurta(d1.separado) }, { n: `Pago em ${ano}`, v: moedaCurta(d1.pago) }, { n: `Reservado em ${ano + 1}`, v: moedaCurta(d2.separado) }, { n: `Pago em ${ano + 1}`, v: moedaCurta(d2.pago) }] },
        { t: "p", x: "Segundo a investigação da Polícia Federal e da CGU, muitas mensalidades de associações foram descontadas do benefício sem a pessoa autorizar." }, { t: "p", x: "Um acordo aprovado pelo Supremo em 2025 devolve o que foi descontado sem autorização de março de 2020 a março de 2025, corrigido pela inflação." }, { t: "p", x: "O dinheiro saiu do orçamento federal. Por ter sido aberto como gasto de emergência, não entrou no limite de gasto." }],
      m: ["É a linha \"Ressarcimento aos Beneficiários do Regime Geral de Previdência Social por Descontos Indevidos\". O dinheiro foi aberto pela Medida Provisória 1.306, de 2025, e, no ano seguinte, pela Medida Provisória 1.378.", "Os dois são créditos extraordinários, que ficam fora do limite de gasto (Lei Complementar 200, de 2023, artigo 3º).", "O acordo foi aprovado pelo Supremo em julho de 2025 (ADPF 1.236). O período e a correção são os que o INSS informa.", `Os valores de ${ano + 1} são os publicados até ${d2.ate}.`], nd: ["O número não diz quanto foi descontado ao todo, nem quanto as associações vão devolver ao governo.", `O que foi pago em ${ano + 1} com dinheiro reservado em ${ano} não aparece aqui.`],
      f: "Fontes: Portal da Transparência, da Controladoria-Geral da União (CGU), e INSS." },
  ];
}
