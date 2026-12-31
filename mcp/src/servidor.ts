/**
 * O servidor MCP do Orçamento Brasileiro: seis ferramentas, todas só de leitura, sobre os arquivos de dados/ (gerados por
 * gerar.mjs com as contas do site e por pipeline/…/mcp_emendas.py). Quatro são dos lugares, aqui; as duas das emendas por
 * político estão em emendas.ts. Não sabe de onde os arquivos vêm: recebe a função `ler`.
 */
import { McpServer } from "@modelcontextprotocol/server";
import { z } from "zod";
import { erro, resposta, SO_LEITURA, type Ler } from "./comum";
import { registrarEmendas } from "./emendas";
import { IDS, INDICADORES, indicador, type IdIndicador } from "./indicadores";
import { achar, ehBrasil, pagina, rotulo, type Linha, type Tipo } from "./lugares";

const ASSUNTOS = {
  gasto: ["gasto"],
  receita_e_caixa: ["receita", "caixa", "ano_em_andamento"],
  divida_e_pessoal: ["divida", "pessoal", "nota_do_tesouro"],
  educacao: ["educacao"],
  saude: ["saude"],
  seguranca: ["seguranca"],
  agua_e_esgoto: ["agua_e_esgoto"],
  emendas: ["emendas_parlamentares"],
  uniao: ["uniao_e_o_lugar"],
  historico: ["historico"],
} as const;
type Assunto = keyof typeof ASSUNTOS;
const NOMES_ASSUNTOS = Object.keys(ASSUNTOS) as [Assunto, ...Assunto[]];

/** O site tem o orçamento federal; só esta conexão não tem. Sem dizer isso primeiro, a IA conclui que o projeto não publica esses dados. */
const FEDERAL = `O Orçamento Brasileiro publica, sim, o orçamento do governo federal, mas no site, não nesta conexão, que só traz prefeituras, governos estaduais, o Distrito Federal e as emendas parlamentares de deputados federais e senadores. Se perguntarem do governo federal ou do Brasil inteiro, não diga que o Orçamento Brasileiro não tem esses dados: diga que eles estão no site e dê o link da página certa:
- gasto de cada ministério: https://orcamento.com.br/orgaos/ (Ministério da Saúde: https://orcamento.com.br/orgaos/36000/)
- se as contas fecham: https://orcamento.com.br/contas/
- dívida: https://orcamento.com.br/divida/
- impostos: https://orcamento.com.br/impostos/
- outros assuntos: https://orcamento.com.br/
Não estime nem some estados ou cidades para chegar a um total do país.`;

const INSTRUCOES = `Dados públicos do Orçamento Brasileiro (orcamento.com.br), projeto independente, sem vínculo com o governo: receita, gasto, dívida e resultados das 5.569 prefeituras, dos 26 estados e do Distrito Federal; e as emendas parlamentares pagas desde 2014, por deputado federal e senador.

${FEDERAL}

Emendas parlamentares:
- O que um político mandou: emendas_de_politico. Quem mais mandou, no país ou para uma cidade ou estado: quem_mandou_emendas.
- O valor é o pago. Diga isso, com o ano e a fonte (CGU, Portal da Transparência).
- Só as emendas individuais e Pix são de uma pessoa. As de bancada, comissão e relator são de um grupo: nunca diga que um político mandou esse dinheiro.
- Se o nome servir para mais de uma pessoa, a ferramenta devolve os candidatos: pergunte qual é, não escolha.
- O partido é o de hoje, não o da época da emenda.
- As emendas dos deputados estaduais saem do orçamento de cada estado, não estão aqui e não se somam a estas: https://orcamento.com.br/emendas/estados/
- O que cada emenda prometia pagar também não está aqui: https://orcamento.com.br/emendas/buscar/

Ao responder:
- Diga o ano e a fonte de cada número e dê o link do campo "pagina".
- Use só os números devolvidos. Campo ausente quer dizer que não há o dado, não que o valor é zero.
- Compare por morador e com lugares parecidos (campos "mediana_…_parecidas"), não pelo total. Mediana é o valor do meio: metade gasta mais, metade gasta menos. Explique assim, sem usar a palavra.
- Os números mostram quanto se gastou, não por quê. Não afirme causa, desperdício nem irregularidade a partir deles.
- Leia "avisos" e "observacao" e repita os que mudam a leitura do número.
- As contas de uma cidade são só da prefeitura: o estado e a União também gastam lá.
- "de_cada_100_reais" serve para explicar em palavras simples: "de cada R$ 100, R$ 29 vão para a saúde".
- Valores de anos diferentes só se comparam corrigidos pela inflação ("gasto_total_corrigido" e "fator_ipca" no histórico).`;

interface Lugar {
  ibge: number; nome: string; uf: string; tipo: Tipo; moradores: number; pagina: string; parecidas: string; avisos?: string[];
  gasto: { ano: number; total: number; por_morador: number; mediana_por_morador_parecidas?: number; areas: { area: string; valor: number; por_morador: number; de_cada_100_reais: number; mediana_por_morador_parecidas?: number; maiores_partes: unknown }[]; fonte: string; observacao: string };
  receita?: { ano: number; total: number; por_morador: number };
  indicadores: Partial<Record<IdIndicador, [number, number | string, string?]>>;
  [secao: string]: unknown;
}
interface Meta { contas_de: number; faixas: string[]; fora_dos_rankings_de_contas: { ano: number; suspeito: number } }

const ficha = (l: Linha) => ({ ibge: l[0], lugar: rotulo(l), tipo: l[3], moradores: l[4] });

const meio = (v: number[]) => (v.length ? (v.length % 2 ? v[v.length >> 1] : (v[(v.length >> 1) - 1] + v[v.length >> 1]) / 2) : null);

export function criarServidor(ler: Ler): McpServer {
  const s = new McpServer({ name: "orcamento-brasileiro", title: "Orçamento Brasileiro", version: "0.2.0", websiteUrl: "https://orcamento.com.br" }, { instructions: INSTRUCOES });

  const lista = async () => (await ler<Linha[]>("lugares.json"))!;
  /** O lugar, ou a mensagem que explica à IA por que não deu e o que tentar. */
  async function resolver(texto: string, tipo?: Tipo): Promise<Linha | string> {
    if (ehBrasil(texto)) return FEDERAL;
    const r = achar(await lista(), texto, tipo);
    if ("lugar" in r) return r.lugar;
    if (!r.candidatos.length) return `Não achei "${texto}". Escreva o nome da cidade com a sigla do estado ("Joinville/SC"), a sigla de um estado ("SC") ou o código do IBGE.`;
    const nomes = r.candidatos.map((l) => `${rotulo(l)}, IBGE ${l[0]}, ${l[4].toLocaleString("pt-BR")} moradores`).join("; ");
    return `${r.exatos ? `Há mais de um lugar chamado "${texto}"` : `Não há um lugar chamado exatamente "${texto}"`}. Repita com o código do IBGE de um destes, ou pergunte à pessoa qual é: ${nomes}.`;
  }
  const abrir = (l: Linha) => ler<Lugar>(`lugar/${l[0]}.json`);

  s.registerTool("buscar_lugar", {
    title: "Buscar cidade ou estado",
    description: "Acha cidades e estados pelo nome e devolve o código do IBGE. Use quando o nome pode ter mais de um lugar ou estar escrito errado; as outras ferramentas já aceitam o nome direto (\"Joinville/SC\").",
    inputSchema: z.object({
      nome: z.string().min(1).max(100).describe("Nome da cidade ou do estado, com ou sem a sigla do estado"),
      tipo: z.enum(["cidade", "estado"]).optional(),
    }),
    annotations: SO_LEITURA,
  }, async ({ nome, tipo }) => {
    if (ehBrasil(nome)) return erro(FEDERAL);
    const r = achar(await lista(), nome, tipo);
    const achados = "lugar" in r ? [r.lugar] : r.candidatos;
    return achados.length ? resposta({ lugares: achados.map(ficha) }) : erro(`Não achei nenhum lugar parecido com "${nome}".`);
  });

  s.registerTool("ver_lugar", {
    title: "Ver as contas e os resultados de um lugar",
    description: "Números de uma cidade (prefeitura) ou de um estado (governo estadual). Sem \"assuntos\", devolve um resumo: gasto por área, receita e indicadores. Com \"assuntos\", o detalhe de cada um: gasto (áreas e subáreas), receita_e_caixa (inclui o ano em andamento), divida_e_pessoal (com os limites da lei), educacao (Ideb, gasto por aluno), saude (mortalidade infantil, internações), seguranca (homicídios), agua_e_esgoto, emendas (parlamentares, o total e as áreas; para quem mandou e quanto cada um, use quem_mandou_emendas), uniao (imposto federal que sai e dinheiro que volta), historico (gasto por área desde 2013, também corrigido pela inflação). O orçamento do governo federal não vem por aqui, mas está no site do Orçamento Brasileiro: https://orcamento.com.br/orgaos/",
    inputSchema: z.object({
      lugar: z.string().min(1).max(100).describe("\"Joinville/SC\", \"SC\" ou \"estado de Santa Catarina\" para o governo do estado, ou o código do IBGE"),
      assuntos: z.array(z.enum(NOMES_ASSUNTOS)).max(NOMES_ASSUNTOS.length).optional(),
    }),
    annotations: SO_LEITURA,
  }, async ({ lugar, assuntos }) => {
    const l = await resolver(lugar);
    if (typeof l === "string") return erro(l);
    const d = await abrir(l);
    if (!d) return erro(`Não há dados de ${rotulo(l)}.`);
    const { ibge, nome, uf, tipo, capital, moradores, moradores_fonte, de_quem_sao_as_contas, parecidas, pagina, avisos } = d;
    const cabeca = { ibge, nome, uf, tipo, capital, moradores, moradores_fonte, de_quem_sao_as_contas, parecidas, pagina, avisos };
    if (assuntos?.length) {
      const chaves = assuntos.flatMap((a) => ASSUNTOS[a] as readonly string[]);
      const falta = assuntos.filter((a) => !ASSUNTOS[a].some((k) => d[k]));
      return resposta({ ...cabeca, ...Object.fromEntries(chaves.filter((k) => d[k]).map((k) => [k, d[k]])), ...(falta.length ? { sem_dado: falta } : {}) });
    }
    const { areas, ...gasto } = d.gasto;
    return resposta({
      ...cabeca,
      gasto: { ano: gasto.ano, total: gasto.total, por_morador: gasto.por_morador, mediana_por_morador_parecidas: gasto.mediana_por_morador_parecidas, areas: areas.slice(0, 8).map(({ maiores_partes: _, ...a }) => a), fonte: gasto.fonte, observacao: gasto.observacao },
      receita: d.receita,
      indicadores: Object.entries(d.indicadores).map(([id, [valor, ano, aviso]]) => ({ id, nome: indicador(id as IdIndicador).nome, valor, unidade: indicador(id as IdIndicador).unidade, ano, aviso })),
      mais_detalhe: `Chame de novo com assuntos: ${NOMES_ASSUNTOS.filter((a) => ASSUNTOS[a].some((k) => d[k])).join(", ")}.`,
    });
  });

  const PADRAO: IdIndicador[] = ["gasto_por_morador", "receita_por_morador", "saude_por_morador", "educacao_por_morador", "investimento_por_morador", "divida_pct_da_receita", "pessoal_pct_da_receita", "ideb_anos_iniciais", "mortalidade_infantil"];
  const catalogo = INDICADORES.map((i) => `${i.id} (${i.nome})`).join("; ");

  s.registerTool("comparar", {
    title: "Comparar lugares",
    description: `Põe de 2 a 10 lugares lado a lado, com números que dá para comparar (por morador, em % ou nota). Compare cidade com cidade e estado com estado: os dois cuidam de coisas diferentes. Indicadores: ${catalogo}.`,
    inputSchema: z.object({
      lugares: z.array(z.string().min(1).max(100)).min(2).max(10).describe("Ex.: [\"Joinville/SC\", \"Londrina/PR\"]"),
      indicadores: z.array(z.enum(IDS)).min(1).max(IDS.length).optional().describe("Sem isto, um conjunto geral"),
    }),
    annotations: SO_LEITURA,
  }, async ({ lugares, indicadores }) => {
    const ls = await Promise.all(lugares.map((x) => resolver(x)));
    const ruins = ls.filter((x) => typeof x === "string");
    if (ruins.length) return erro(ruins.join("\n"));
    const unicos = [...new Map((ls as Linha[]).map((l) => [l[0], l])).values()];
    if (unicos.length < 2) return erro("São o mesmo lugar. Dê pelo menos dois lugares diferentes.");
    const ds = (await Promise.all(unicos.map(abrir))) as Lugar[];
    const observacoes: string[] = [];
    if (new Set(unicos.map((l) => l[3])).size > 1) observacoes.push("Há cidade e estado juntos: prefeitura e governo estadual cuidam de coisas diferentes, então o gasto por morador não é comparável.");
    if (unicos.some((l) => l[0] === 53)) observacoes.push("O Distrito Federal faz o papel de estado e de prefeitura: o gasto por morador dele é maior por isso.");
    const cidades = unicos.filter((l) => l[3] === "cidade");
    if (new Set(cidades.map((l) => l[5])).size > 1) observacoes.push(`As cidades têm tamanhos diferentes.${cidades.some((l) => l[4] < 20000) ? " As muito pequenas costumam gastar mais por morador, porque os custos fixos se dividem por menos gente." : ""}`);
    const linhas = (indicadores ?? PADRAO).map((id) => {
      const i = indicador(id);
      const valores = unicos.map((l, k) => { const v = ds[k].indicadores[id]; return v ? { lugar: rotulo(l), valor: v[0], ano: v[1], aviso: v[2] } : { lugar: rotulo(l), sem_dado: true }; });
      const anos = new Set(valores.flatMap((v) => ("ano" in v ? [v.ano] : [])));
      return { indicador: id, nome: i.nome, unidade: i.unidade, fonte: i.fonte, valores, ...(anos.size > 1 ? { observacao: "Os anos são diferentes." } : {}) };
    });
    return resposta({
      lugares: ds.map((d, k) => ({ lugar: rotulo(unicos[k]), moradores: d.moradores, parecidas: d.parecidas, pagina: d.pagina, avisos: d.avisos })),
      comparacao: linhas, ...(observacoes.length ? { observacoes } : {}),
    });
  });

  s.registerTool("ranking", {
    title: "Ranking de cidades ou estados",
    description: `Ordena todas as cidades ou os 26 governos estaduais (o Distrito Federal fica de fora, porque também faz o papel de prefeitura) por um indicador, com a mediana e, se pedir, a posição de um lugar. Dá para limitar a um estado ou ao mesmo tamanho de cidade. Indicadores: ${catalogo}.`,
    inputSchema: z.object({
      indicador: z.enum(IDS),
      tipo: z.enum(["cidade", "estado"]).default("cidade"),
      ordem: z.enum(["maiores", "menores"]).default("maiores"),
      quantos: z.number().int().min(1).max(50).default(10),
      uf: z.string().length(2).optional().describe("Só as cidades deste estado (sigla)"),
      moradores_de: z.number().int().min(0).optional().describe("Só lugares com pelo menos tantos moradores"),
      moradores_ate: z.number().int().min(1).optional().describe("Só lugares com no máximo tantos moradores"),
      posicao_de: z.string().max(100).optional().describe("Um lugar para saber a posição dele (\"Joinville/SC\")"),
      so_parecidas: z.boolean().default(false).describe("Com posicao_de: só cidades da mesma faixa de população dele"),
    }),
    annotations: SO_LEITURA,
  }, async ({ indicador: id, tipo, ordem, quantos, uf, moradores_de, moradores_ate, posicao_de, so_parecidas }) => {
    const i = indicador(id);
    const [todos, meta, ls] = await Promise.all([ler<[number, number, string?][]>(`ranking/${tipo === "cidade" ? "mun" : "uf"}/${id}.json`), ler<Meta>("meta.json"), lista()]);
    if (!todos) return erro(`Não há "${i.nome}" para ${tipo === "cidade" ? "cidades" : "estados"}.`);
    let alvo: Linha | null = null;
    if (posicao_de) {
      const r = await resolver(posicao_de, tipo);
      if (typeof r === "string") return erro(r);
      alvo = r;
      if (alvo[3] !== tipo) return erro(`${rotulo(alvo)} não é ${tipo}.`);
    }
    const ehDF = alvo?.[0] === 53;
    if (so_parecidas && !alvo) return erro("so_parecidas precisa de posicao_de.");
    const por = new Map(ls.map((l) => [l[0], l]));
    const UF = uf?.toUpperCase();
    // Sem saber a causa de muitas mortes, uma taxa de homicídios baixa não prova nada: fora da lista das menores.
    const semCausa = id === "homicidios_por_100_mil" && ordem === "menores";
    let fora = 0;
    const entram = todos.filter(([ibge, , aviso]) => {
      const l = por.get(ibge)!;
      const serve = (!UF || l[2] === UF) && (moradores_de === undefined || l[4] >= moradores_de) && (moradores_ate === undefined || l[4] <= moradores_ate) && (!so_parecidas || l[5] === alvo![5]);
      if (serve && semCausa && aviso) { fora++; return false; }
      return serve;
    });
    if (!entram.length) return erro("Nenhum lugar com esse filtro tem o dado.");
    const ordenados = ordem === "maiores" ? entram : [...entram].reverse();
    const posicao = (v: number) => 1 + entram.filter(([, x]) => (ordem === "maiores" ? x > v : x < v)).length;
    const doAlvo = alvo && entram.find(([ibge]) => ibge === alvo![0]);
    const observacoes: string[] = [];
    if (i.contas && tipo === "cidade") observacoes.push(`Contas de ${meta!.contas_de}. Ficam de fora do ranking nacional ${meta!.fora_dos_rankings_de_contas.ano} cidades que ainda não entregaram esse ano e ${meta!.fora_dos_rankings_de_contas.suspeito} com valor que parece erro de declaração; "quantos_lugares" já não conta com elas.`);
    if (tipo === "cidade" && /_por_morador$/.test(id) && !so_parecidas && moradores_de === undefined) observacoes.push("Cidades muito pequenas dominam as pontas dos rankings por morador, porque poucos moradores dividem a conta. Para comparar de forma justa, use so_parecidas ou moradores_de.");
    if (tipo === "cidade" && id === "mortalidade_infantil") observacoes.push("Em cidades pequenas a taxa varia muito de um ano para o outro com uma ou duas mortes.");
    if (fora) observacoes.push(`${fora} cidades ficaram fora desta lista porque têm mais mortes violentas sem causa definida do que homicídios: a taxa baixa delas não é confiável.`);
    if (id === "homicidios_por_100_mil") observacoes.push("Mede só homicídios: não diz nada sobre roubos e furtos. Não chame uma cidade de \"a mais segura\" só por isto.");
    if (tipo === "estado" && i.contas) observacoes.push("É só o governo do estado: as prefeituras também gastam nessas áreas e não estão somadas.");
    if (ehDF) observacoes.push("O Distrito Federal fica fora do ranking de propósito, porque faz o papel de estado e de prefeitura e gasta mais por isso. O número dele existe: use ver_lugar ou comparar.");
    else if (alvo && !doAlvo) observacoes.push(`${rotulo(alvo)} não está neste ranking: não tem o dado, não entregou as contas do ano, tem valor que parece erro ou ficou fora do filtro. Use ver_lugar para saber qual é o caso.`);
    const anoDoAlvo = doAlvo ? (await abrir(alvo!))?.indicadores[id]?.[1] : (await abrir(por.get(ordenados[0][0])!))?.indicadores[id]?.[1];
    return resposta({
      indicador: i.nome, unidade: i.unidade, ano: anoDoAlvo, fonte: i.fonte,
      entre: [tipo === "cidade" ? "cidades" : "estados", UF && `de ${UF}`, so_parecidas && `com ${meta!.faixas[alvo![5]]}`, moradores_de !== undefined && `com ${moradores_de.toLocaleString("pt-BR")} moradores ou mais`, moradores_ate !== undefined && `com até ${moradores_ate.toLocaleString("pt-BR")} moradores`].filter(Boolean).join(" "),
      quantos_lugares: entram.length, mediana: meio(entram.map(([, v]) => v)),
      ...(alvo && doAlvo ? { posicao: { lugar: rotulo(alvo), posicao: posicao(doAlvo[1]), de: entram.length, valor: doAlvo[1], aviso: doAlvo[2], contando_dos: ordem, pagina: pagina(alvo) } } : {}),
      [ordem]: ordenados.slice(0, quantos).map(([ibge, valor, aviso]) => ({ posicao: posicao(valor), lugar: rotulo(por.get(ibge)!), moradores: por.get(ibge)![4], valor, aviso, pagina: pagina(por.get(ibge)!) })),
      ...(observacoes.length ? { observacoes } : {})
    });
  });

  registrarEmendas(s, ler, resolver);
  return s;
}
