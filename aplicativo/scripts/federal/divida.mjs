// "Quanto ele deve?": os dois números da dívida no fim do ano, que são duas contas. A página /divida mostra a do Tesouro, sem descontar nada; o Início mostra a do Banco
// Central, com o desconto (scripts/uniao.py), porque é a mesma conta das cidades e dos estados.
export default async function ({ lib, ler, moedaExtenso, ano }) {
  const { docDivida: d, mesExtenso } = await lib("divida-federal"), i = d.meses.indexOf(`${ano}-12`), { divida: descontada } = ler(`data/raw/aplicativo/uniao-${ano}.json`);
  if (i < 0 || !d.dpf[i]) throw new Error(`a dívida do Tesouro não tem dezembro de ${ano}`);
  const inteira = d.dpf[i] * 1e9, agora = d.meses.at(-1), tri = (v) => moedaExtenso(v);
  if (!(inteira > descontada)) throw new Error("a dívida com desconto deu maior do que a inteira");
  return [{
    id: "divida-conta", p: "Quanto ele deve?", no: "/divida/",
    r: [`<b>${tri(descontada)}</b> no fim de ${ano}, já descontado o que o governo federal tem guardado e a receber.`],
    b: [
      { t: "lista", l: [{ n: "Sem descontar nada", v: tri(inteira), p: 100 }, { n: "Descontando o que ele tem", v: tri(descontada), p: Math.round((1000 * descontada) / inteira) / 10, aqui: 1 }] },
      { t: "p", x: "A primeira conta é do Tesouro. A segunda é do Banco Central e inclui a dívida do próprio banco. É a mesma que usamos para as cidades e os estados." },
      ...(agora > `${ano}-12` ? [{ t: "p", x: `Em ${mesExtenso(agora)}, sem descontar nada, a dívida estava em ${tri(d.dpf.at(-1) * 1e9)}.` }] : []),
    ],
    f: "Fonte: Tesouro Nacional, Relatório Mensal da Dívida, e Banco Central, dívida líquida do governo federal e do Banco Central (série 4468).",
  }];
}
