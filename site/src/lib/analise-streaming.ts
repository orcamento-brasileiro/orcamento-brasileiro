/**
 * A lei do streaming (Lei 15.616/2026): os números da página /analises/streaming.
 *
 * Vêm de analises/streaming/resultados.json, gravado por `uv run analise-streaming`
 * (pipeline/…/analise_streaming.py), que usa as funções da lei escritas em Lean. A página não refaz conta nenhuma: só
 * troca o formato.
 */
import r from "../../../analises/streaming/resultados.json";

/** "R$" com espaço que não quebra: no celular, a linha não pode terminar em "R$" e deixar o número para a outra. */
const RS = "R$\u00a0";
const num = (v: number, casas = 1) => v.toLocaleString("pt-BR", { minimumFractionDigits: 0, maximumFractionDigits: casas });
/** 12 → "12"; 5.6 → "5,60". */
const cem = (v: number) => (Number.isInteger(v) ? String(v) : v.toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 }));
/** 28800000 → "R$ 28,8 milhões"; 90000 → "R$ 90 mil"; 5200 → "R$ 5.200"; 0 → "nada". */
const reais = (v: number) => {
  if (v === 0) return "nada";
  if (v >= 1e9) return `${RS}${num(v / 1e9, 2)} ${v < 2e9 ? "bilhão" : "bilhões"}`;
  if (v >= 1e6) return `${RS}${num(v / 1e6, 2)} ${v < 2e6 ? "milhão" : "milhões"}`;
  return v % 1000 === 0 ? `${RS}${num(v / 1000)} mil` : `${RS}${num(v, 0)}`;
};
const MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"];
/** "2027-12-30" → "30 de dezembro de 2027". */
const data = (d: string) => `${Number(d.slice(8, 10))} de ${MESES[Number(d.slice(5, 7)) - 1]} de ${d.slice(0, 4)}`;

const max = r.de_cada_100.abatendo_o_maximo;
const sem = r.de_cada_100.sem_abater;
const g = r.exemplo_grande;
const f = r.fundo_2025;
const hoje = r.condecine_de_hoje.find((x) => x.ano === 2025)!;
const cota = r.cota;
const maiorCatalogo = Math.max(...r.catalogos_2025.lista.map((x) => x.de_cada_100));

export const RESPOSTA_STREAMING =
  `Depende de quanto a empresa abate. No máximo, ${RS}${cem(max.empresa)} já foram para filmes e séries brasileiros independentes, que ela mesma escolheu; ${RS}${cem(max.fundo)} vão para o fundo do audiovisual; e ${RS}${cem(max.livre)} o governo pode usar em qualquer área. Se ela não abater nada, são ${RS}${cem(sem.fundo)} para o fundo e ${RS}${cem(sem.livre)} livres.`;
export const RESUMO_STREAMING =
  "Uma lei de dezembro de 2026 cria uma cobrança sobre o que os streamings, as TVs por aplicativo e as plataformas de vídeos faturam no Brasil. Lemos a lei e os vetos, fizemos as contas e seguimos o dinheiro até quem decide cada parte.";

export const STREAMING = {
  atualizado: data(r.atualizado_em),
  lei: { ...r.lei, publicada: data(r.lei.publicada_em), vale: data(r.lei.vale_a_partir) },
  vetos: r.vetos,
  prazo: r.contagem_do_prazo,
  constituicao: r.desvinculacao,
  max: { empresa: cem(max.empresa), livre: cem(max.livre), fundo: cem(max.fundo) },
  sem: { livre: cem(sem.livre), fundo: cem(sem.fundo) },
  barras: [
    { quem: "Streaming ou TV por aplicativo que abate o máximo", ...max },
    { quem: "Quem não abate nada, e toda plataforma de vídeos de usuários", ...sem },
  ],
  grande: { receita: reais(g.receita), devida: reais(g.devida), abatido: reais(g.abatido), paga: reais(g.paga), livre: reais(g.livre), fundo: reais(g.fundo) },
  exemplos: r.exemplos.map((x) => ({
    receita: reais(x.receita),
    streaming: reais(x.streaming),
    abatendo: reais(x.streaming_abatendo),
    compartilhamento: reais(x.compartilhamento),
  })),
  cada100: cem(r.exemplos.find((x) => x.receita === g.receita)!.streaming_de_cada_100),
  salto: { em: reais(r.salto.em), antes: reais(r.salto.antes), depois: reais(r.salto.depois), aMais: reais(r.salto.a_mais) },
  entrada: { em: reais(r.entrada.em), devida: reais(r.entrada.devida) },
  assinatura: { preco: `${RS}${r.assinatura.preco}`, teto: `${RS}${cem(r.assinatura.teto)}` },
  fatias: r.fatias_do_fundo.lista.map((x) => ({ ...x, dos100: `${RS}${cem(x.dos_100)}` })),
  semMarca: r.fatias_do_fundo.sem_marca,
  cota: cota.map((x) => ({ ano: x.ano, pct: num(x.pct) })),
  cotaPrimeira: cota[0]!,
  cotaUltima: cota[cota.length - 1]!,
  hoje: { total: reais(hoje.mi * 1e6), fazenda100: cem(Math.round(hoje.fazenda_de_cada_100)) },
  ancine: { bruta: reais(f.condecine_bruta_mi * 1e6), liquida: reais(f.condecine_liquida_mi * 1e6) },
  fundo: {
    url: f.url,
    entrou: reais(Math.round(f.receita_mi) * 1e6),
    reservou: reais(Math.round(f.empenhado_mi) * 1e6),
    de100: Math.round(f.empenhado_de_cada_100),
    usos: f.empenhado.map((x) => ({ nome: x.nome, mi: reais(x.mi * 1e6), de100: cem(x.de_cada_100) })),
    nosBancos: reais(f.nos_bancos_bi * 1e9),
    comprometido100: Math.round(f.nos_bancos_comprometido_pct),
    regioes: f.contratado_por_regiao_pct.map((x) => ({ nome: x.nome, pct: cem(x.pct) })),
    editais: cem(f.editais_2025_norte_nordeste_centro_oeste_pct),
  },
  catalogos: {
    url: r.catalogos_2025.url,
    quando: r.catalogos_2025.quando,
    lista: r.catalogos_2025.lista.map((x) => ({ nome: x.nome, de100: num(x.de_cada_100), largura: (x.de_cada_100 / maiorCatalogo) * 100, contagem: `${num(x.brasileiras, 0)} de ${num(x.total, 0)} títulos` })),
  },
};
