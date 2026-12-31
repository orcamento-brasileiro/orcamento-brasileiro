/**
 * As duas ferramentas das emendas parlamentares por político, sobre dados/emendas/ (pipeline/…/mcp_emendas.py):
 * emendas_de_politico (o que uma pessoa mandou) e quem_mandou_emendas (o ranking, do país ou de um lugar).
 *
 * Para uma pessoa contam só as emendas individuais e Pix. As de bancada, comissão e relator são de um grupo: aparecem à
 * parte, com o nome do grupo.
 */
import type { McpServer } from "@modelcontextprotocol/server";
import { z } from "zod";
import { ehBrasil, normal, rotulo, UFS, type Linha } from "./lugares";
import { acharPolitico, carreira, casaEm, nomeCasa, rotuloPolitico, separar, type Politico } from "./politicos";
import { erro, resposta, SO_LEITURA, type Ler } from "./comum";

const SITE = "https://orcamento.com.br";
const ESTADUAIS = `${SITE}/emendas/estados/`;
const MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"];
const TIPOS = ["pix", "sem_pix"] as const;
type Tipo = (typeof TIPOS)[number];

interface Meta {
  anos: number[]; ano_fechado: number; ate_o_mes: Record<string, number>; carga: string | null;
  de_grupo: Record<string, Record<string, number>>; sem_autor: Record<string, number>;
}
/** [chave, individual, Pix] */
type Parte = [string, number, number];
interface Periodo { t: [number, number]; l?: Parte[]; u?: Parte[]; a?: Parte[]; g?: Parte[]; r?: [string, string, string, number, number][] }
type Ficha = Record<string, Periodo>;
interface NoLugar { p?: [number, number, number][]; g?: [string, string, number][]; s?: [number, number]; q?: [string, number][]; b?: number }

const PESSOA = "Só as emendas individuais e Pix, que são de uma pessoa. As de bancada, de comissão e de relator são decididas em grupo e não entram no valor de nenhum político.";
const PAGO = "É o valor pago no ano, em R$ de cada ano, sem correção pela inflação. Inclui emendas de anos anteriores pagas agora, por isso quem já saiu do Congresso ainda aparece. Pago não prova que a obra ou o serviço foi feito.";
const PARTIDO = "\"partido_hoje\" é o mais recente nos registros da Câmara e do Senado, não o da época da emenda.";
const SAUDE = "Na saúde, até 2024, o Portal mostra o Banco do Brasil como quem recebeu; nas emendas de comissão de 2022 a 2024, o destino aqui vem da lista da CGU de quem recebeu; no resto, é uma estimativa com as planilhas do Fundo Nacional de Saúde.";
const BANCO = "O Portal registra uma parte como paga ao Banco do Brasil, em Brasília. O banco costuma ser só quem repassa, e a cidade de destino não está nos dados: não diga que esse dinheiro foi para Brasília.";
const ENCARGOS = "\"Encargos especiais\" é como o orçamento classifica as emendas Pix: não diz em que área o dinheiro foi usado.";
/** As chaves de mcp_emendas.py para o que não tem lugar. */
const BB = "BB", SEM_LUGAR = "Sem lugar informado";

const valorDe = (ind: number, pix: number, tipo?: Tipo) => (tipo === "pix" ? pix : tipo === "sem_pix" ? ind : ind + pix);
const partes = (ind: number, pix: number, tipo?: Tipo) => (tipo ? {} : { individual_sem_pix: ind, pix });
const busca = (chave: "autor" | "ente", valor: string, ano?: number) => `${SITE}/emendas/buscar?${chave}=${encodeURIComponent(valor)}${ano ? `&ano=${ano}` : ""}`;

export function registrarEmendas(s: McpServer, ler: Ler, resolverLugar: (texto: string) => Promise<Linha | string>) {
  const lerMeta = async () => (await ler<Meta>("emendas/meta.json"))!;
  const lerPoliticos = async () => (await ler<Politico[]>("emendas/politicos.json"))!;

  const fonte = (m: Meta) => `CGU, Portal da Transparência: emendas parlamentares pagas${m.carga ? ` (dados baixados em ${m.carga.split("-").reverse().join("/")})` : ""}`;
  const emAndamento = (m: Meta, ate: number) => (ate > m.ano_fechado ? [`${ate} ainda não estava fechado nesta carga: há pagamentos registrados até ${MESES[m.ate_o_mes[ate] - 1]}, e o valor ainda pode mudar.`] : []);
  const foraDosAnos = (m: Meta, ano: number) => `Não há emendas pagas de ${ano} nestes dados. Os anos são de ${m.anos[0]} a ${m.anos.at(-1)}.`;

  /** O político, ou a mensagem que explica por que não deu e o que tentar. */
  async function resolverPolitico(texto: string): Promise<Politico | string> {
    const r = acharPolitico(await lerPoliticos(), texto);
    if ("politico" in r) return r.politico;
    if (r.candidatos.length) {
      const rotulos = r.candidatos.map(rotuloPolitico);
      const nomes = r.candidatos.map((p, i) => {
        const repetido = rotulos.filter((x) => x === rotulos[i]).length > 1;
        return `${rotulos[i]} (${[carreira(p), p[4] && `partido hoje: ${p[4]}`, repetido && `use "${p[0]}"`, !p[6].length && "sem emenda paga"].filter(Boolean).join(", ")})`;
      });
      return `Não dá para saber de quem se trata só por "${texto}". Repita com um destes, com a sigla do estado, ou pergunte à pessoa qual é: ${nomes.join("; ")}.`;
    }
    const [n, uf] = separar(texto);
    const estadual = ((await ler<[string, string, string, string][]>("emendas/estaduais.json")) ?? []).filter((e) => normal(e[0]) === n && (!uf || e[1] === uf));
    if (estadual.length) {
      return `${estadual.map((e) => `${e[0]} é ${e[2].toLowerCase()} (${e[1]}): ${SITE}${e[3]}`).join("; ")}. Esta conexão só tem as emendas de deputados federais e senadores, que saem do orçamento da União. As dos deputados estaduais saem do orçamento do estado, não se somam a estas e estão em ${ESTADUAIS}`;
    }
    return `Não achei "${texto}" entre os deputados federais e senadores com emendas desde 2014. Escreva o nome que a pessoa usa no Congresso, se puder com a sigla do estado ("Fulano de Tal/SP"). Deputado estadual não está aqui: ${ESTADUAIS}`;
  }

  /** O nome de um lugar pelo código do IBGE, como a lista de lugares do MCP o escreve. */
  async function nomesDosLugares(): Promise<(chave: string) => string> {
    const por = new Map((await ler<Linha[]>("lugares.json"))!.map((l) => [String(l[0]), rotulo(l)]));
    return (k) => (k === "5300108" || k === "53" ? "Brasília/DF" : por.get(k) ?? k);
  }

  s.registerTool("emendas_de_politico", {
    title: "Emendas que um deputado federal ou senador mandou",
    description: "O que um deputado federal ou senador mandou em emendas parlamentares, desde 2014: total pago, por ano, quanto por Pix, para quais cidades e estados, para que áreas e quem recebeu. Sem \"ano\", soma todos os anos e mostra cada um. Conta só as emendas individuais e Pix, que são de uma pessoa; as de bancada e comissão são de grupo. Não tem deputado estadual. Para saber quanto ele mandou para um lugar, use quem_mandou_emendas com \"posicao_de\".",
    inputSchema: z.object({
      politico: z.string().min(1).max(100).describe("O nome usado no Congresso, se puder com o estado: \"Fulano de Tal/SP\""),
      ano: z.number().int().min(2014).max(2100).optional().describe("Só os pagamentos deste ano. Sem isto, todos os anos"),
      tipo: z.enum(TIPOS).optional().describe("pix: só emendas Pix (transferência direta à prefeitura ou ao estado); sem_pix: só as individuais com destino definido. Sem isto, as duas"),
      quantos: z.number().int().min(1).max(100).default(10).describe("Quantas cidades listar (e quem recebeu, até 30)"),
    }),
    annotations: SO_LEITURA,
  }, async ({ politico, ano, tipo, quantos }) => {
    const [p, m] = await Promise.all([resolverPolitico(politico), lerMeta()]);
    if (typeof p === "string") return erro(p);
    if (ano && !m.anos.includes(ano)) return erro(foraDosAnos(m, ano));
    const quem = { politico: p[1], uf: p[2] ?? undefined, casa: carreira(p), partido_hoje: p[4] ?? undefined, pagina: p[5] ? SITE + p[5] : undefined };
    const f = p[6].length ? await ler<Ficha>(`emendas/politico/${p[0]}.json`) : null;
    if (!f) return erro(`${rotuloPolitico(p)} está nos registros do Congresso, mas não há emenda individual ou Pix paga com o nome desta pessoa nestes dados.${p[5] ? ` Página: ${SITE}${p[5]}` : ""}`);
    const anosDele = Object.keys(f).filter((a) => a !== "todos").map(Number).sort();
    const d = f[ano ?? "todos"];
    if (!d) return erro(`Nenhuma emenda de ${rotuloPolitico(p)} foi paga em ${ano}. Há pagamentos em: ${anosDele.join(", ")}.`);
    const nome = await nomesDosLugares();
    const ordenar = <T extends { valor: number }>(l: T[]) => l.filter((x) => x.valor !== 0).sort((a, b) => b.valor - a.valor);
    const lista = (l: Parte[] | undefined, campo: string, rot = (k: string) => k) => ordenar((l ?? []).map(([k, i, x]) => ({ [campo]: rot(k), valor: valorDe(i, x, tipo) }) as { valor: number }));
    const semLugar = (k: string) => (d.l ?? []).filter((x) => x[0] === k).reduce((t, [, i, x]) => t + valorDe(i, x, tipo), 0);
    const banco = semLugar(BB), solto = semLugar(SEM_LUGAR);
    const comLugar = (l?: Parte[]) => l?.filter(([k]) => k !== BB && k !== SEM_LUGAR);
    const estados = lista(comLugar(d.u), "uf"), areas = lista(d.a, "area");
    const cidades = lista(comLugar(d.l), "cidade", nome), recebeu = ordenar((d.r ?? []).map(([n, cnpj, onde, i, x]) => ({ nome: n, cnpj, onde: nome(onde), valor: valorDe(i, x, tipo) })));
    const [ind, pix] = d.t;
    return resposta({
      ...quem,
      periodo: ano ? String(ano) : `${anosDele[0]} a ${anosDele.at(-1)}`, ...(tipo ? { so: tipo === "pix" ? "emendas Pix" : "emendas individuais, sem as Pix" } : {}),
      total_pago: valorDe(ind, pix, tipo), ...partes(ind, pix, tipo),
      ...(ano ? {} : { por_ano: anosDele.map((a) => ({ ano: a, total: valorDe(...f[a].t, tipo), ...partes(...f[a].t, tipo) })).filter((x) => x.total) }),
      quantas_cidades: cidades.length, cidades: cidades.slice(0, quantos),
      quantos_estados: estados.length, estados: estados.slice(0, 10),
      ...(banco ? { pago_ao_banco_do_brasil_sem_cidade: banco } : {}), ...(solto ? { sem_lugar_informado: solto } : {}),
      areas: areas.slice(0, 10),
      quem_recebeu: { por_tipo: lista(d.g, "tipo", (k) => (k === BB ? "Banco do Brasil (só repassa)" : k)), maiores: recebeu.slice(0, Math.min(quantos, 30)) },
      emendas_no_site: p[6].length === 1 ? busca("autor", p[6][0], ano) : p[6].map((n) => ({ nome_na_cgu: n, link: busca("autor", n, ano) })),
      fonte: fonte(m),
      observacoes: [
        PESSOA, PAGO, ...emAndamento(m, ano ?? anosDele.at(-1)!), ...(p[4] ? [PARTIDO] : []), ...((ano ?? anosDele[0]) <= 2024 ? [SAUDE] : []),
        ...(banco ? [BANCO] : []), ...(areas.some((a) => "area" in a && a.area === "Encargos especiais") ? [ENCARGOS] : []), ...(valorDe(ind, pix, tipo) ? [] : ["Nenhum pagamento deste tipo no período."]),
        ...(p[6].length > 1 ? [`A CGU registra as emendas desta pessoa com ${p[6].length} nomes (${p[6].join("; ")}). Aqui eles estão somados; no site, cada nome tem a sua ficha, e a página do político mostra só um deles.`] : []),
        "Em \"maiores\", só entra o nome de órgão, entidade ou sociedade. Pessoa física e firma que pode levar o nome do dono contam só na soma por tipo.",
      ],
    });
  });

  s.registerTool("quem_mandou_emendas", {
    title: "Quem mandou emendas: ranking de deputados federais e senadores",
    description: "Ordena os deputados federais e senadores pelo valor pago em emendas parlamentares num ano: no país todo ou só o que foi para uma cidade ou estado (\"para\"). Responde \"quem mais mandou\", \"ranking de Pix dos deputados de SC\", \"quem mandou emendas para Joinville e quanto cada um\" e \"quanto o Fulano mandou para lá\" (\"posicao_de\"). Dá para separar Câmara e Senado, só Pix e o estado que elegeu o político. As emendas de bancada, comissão e relator, que são de grupo, vêm à parte. Não tem deputado estadual.",
    inputSchema: z.object({
      para: z.string().min(1).max(100).optional().describe("Só o que foi para quem fica neste lugar: \"Joinville/SC\", \"SC\" ou o código do IBGE. Sem isto, o país todo"),
      ano: z.number().int().min(2014).max(2100).optional().describe("Sem isto, o último ano fechado"),
      ate_ano: z.number().int().min(2014).max(2100).optional().describe("Soma de \"ano\" até este ano, inclusive"),
      tipo: z.enum(TIPOS).optional().describe("pix: só emendas Pix; sem_pix: só as individuais com destino definido. Sem isto, as duas"),
      casa: z.enum(["camara", "senado"]).optional().describe("Só deputados federais ou só senadores"),
      uf_do_politico: z.string().length(2).optional().describe("Só os políticos eleitos por este estado (sigla). É diferente de \"para\", que é o destino do dinheiro"),
      quantos: z.number().int().min(1).max(100).default(10),
      posicao_de: z.string().max(100).optional().describe("Um político, para saber a posição e o valor dele nesta lista"),
    }),
    annotations: SO_LEITURA,
  }, async ({ para, ano, ate_ano, tipo, casa, uf_do_politico, quantos, posicao_de }) => {
    const [m, lista] = await Promise.all([lerMeta(), lerPoliticos()]);
    const de = ano ?? (ate_ano && ate_ano < m.ano_fechado ? ate_ano : m.ano_fechado), ate = ate_ano ?? de;
    for (const a of [de, ate]) if (!m.anos.includes(a)) return erro(foraDosAnos(m, a));
    if (ate < de) return erro("\"ate_ano\" tem de ser igual ou maior que \"ano\".");
    const UF = uf_do_politico?.toUpperCase();
    if (UF && !UFS.has(UF)) return erro(`"${uf_do_politico}" não é a sigla de um estado.`);
    let alvo: Politico | null = null;
    if (posicao_de) {
      const r = await resolverPolitico(posicao_de);
      if (typeof r === "string") return erro(r);
      alvo = r;
    }
    let lugar: Linha | null = null;
    if (para && !ehBrasil(para)) {
      const r = await resolverLugar(para);
      if (typeof r === "string") return erro(r);
      lugar = r;
    }

    const anos = m.anos.filter((a) => a >= de && a <= ate);
    const soma = new Map<number, [number, number]>();
    const juntar = (l: [number, number, number][] | undefined) => { for (const [i, ind, pix] of l ?? []) { const x = soma.get(i) ?? [0, 0]; soma.set(i, [x[0] + ind, x[1] + pix]); } };
    const grupos = new Map<string, { nome: string; tipo: string; valor: number }>(), recebeu = new Map<string, number>();
    let semAutor = 0, banco = 0;
    const doLugar = lugar ? (await ler<Record<string, Record<string, NoLugar>>>(`emendas/lugar/${String(lugar[0]).slice(0, 4)}.json`))?.[lugar[0]] : null;
    if (lugar) {
      for (const a of anos) {
        const x = doLugar?.[a];
        juntar(x?.p);
        semAutor += valorDe(...(x?.s ?? [0, 0]), tipo);
        banco += x?.b ?? 0;
        for (const [nome, t, valor] of x?.g ?? []) { const g = grupos.get(nome + t) ?? { nome, tipo: t, valor: 0 }; g.valor += valor; grupos.set(nome + t, g); }
        for (const [q, valor] of x?.q ?? []) recebeu.set(q, (recebeu.get(q) ?? 0) + valor);
      }
    } else {
      for (const l of await Promise.all(anos.map((a) => ler<[number, number, number][]>(`emendas/ano/${a}.json`)))) juntar(l ?? undefined);
      for (const a of anos) {
        semAutor += tipo ? 0 : m.sem_autor[a] ?? 0;
        for (const [t, valor] of Object.entries(m.de_grupo[a] ?? {})) { const g = grupos.get(t) ?? { nome: `Todas as de ${t.toLowerCase()}`, tipo: t, valor: 0 }; g.valor += valor; grupos.set(t, g); }
      }
    }

    const letra = casa && (casa === "camara" ? "C" : "S");
    const entram = [...soma].map(([i, [ind, pix]]) => ({ p: lista[i], ind, pix, valor: valorDe(ind, pix, tipo) }))
      .filter((x) => x.valor > 0 && (!letra || casaEm(x.p, ate) === letra) && (!UF || x.p[2] === UF)).sort((a, b) => b.valor - a.valor);
    const posicao = (v: number) => 1 + entram.filter((x) => x.valor > v).length;
    const linha = (x: (typeof entram)[number]) => ({
      posicao: posicao(x.valor), politico: x.p[1], uf: x.p[2] ?? undefined, casa: nomeCasa(casaEm(x.p, ate)), partido_hoje: x.p[4] ?? undefined,
      valor: x.valor, ...partes(x.ind, x.pix, tipo), pagina: x.p[5] ? SITE + x.p[5] : busca("autor", x.p[6][0], ate),
    });
    const doAlvo = alvo && entram.find((x) => x.p === alvo);
    const filtrado = !!(letra || UF || tipo);
    const deGrupo = [...grupos.values()].sort((a, b) => b.valor - a.valor);
    const quando = de === ate ? String(de) : `${de} a ${ate}`;
    const nomeLugar = lugar ? rotulo(lugar) : "todo o país";
    if (!entram.length && (filtrado || !deGrupo.length)) return erro(`Nenhuma emenda paga para ${nomeLugar} em ${quando}${filtrado ? " com esse filtro" : ""}.`);
    return resposta({
      para: nomeLugar, periodo: quando,
      quem_entra: [casa === "camara" ? "deputados federais" : casa === "senado" ? "senadores" : "deputados federais e senadores", UF && `eleitos por ${UF}`].filter(Boolean).join(" "),
      ...(tipo ? { so: tipo === "pix" ? "emendas Pix" : "emendas individuais, sem as Pix" } : {}),
      total_pago_dos_politicos: entram.reduce((t, x) => t + x.valor, 0), quantos_politicos: entram.length,
      ...(alvo ? { posicao_de: doAlvo ? { ...linha(doAlvo), de: entram.length } : { politico: rotuloPolitico(alvo), valor: 0, observacao: "Nenhuma emenda individual ou Pix paga com estes filtros." } } : {}),
      maiores: entram.slice(0, quantos).map(linha),
      ...(!filtrado && deGrupo.length ? { emendas_de_grupo: { total: deGrupo.reduce((t, g) => t + g.valor, 0), quantos_grupos: lugar ? deGrupo.length : undefined, maiores: deGrupo.slice(0, 10), observacao: "De bancada, comissão ou relator: decididas em grupo. Não atribua a nenhum político." } } : {}),
      ...(!letra && !UF && semAutor ? { sem_autor_informado: semAutor } : {}),
      ...(lugar && !filtrado ? { quem_recebeu_la: [...recebeu].sort((a, b) => b[1] - a[1]).map(([t, valor]) => ({ tipo: t, valor })) } : {}),
      pagina: lugar ? busca("ente", String(lugar[0]), de === ate ? de : undefined) : `${SITE}/emendas/`,
      fonte: fonte(m),
      observacoes: [
        PESSOA, PAGO, ...emAndamento(m, ate), PARTIDO,
        ...(lugar ? [lugar[3] === "cidade"
          ? "Conta tudo o que foi pago a quem fica na cidade: prefeitura, entidades, empresas e órgãos do estado e da União com sede lá. ver_lugar deixa os órgãos do estado e da União de fora, por isso o total de lá pode ser menor."
          : "Conta tudo o que foi pago a quem fica no estado: prefeituras, governo estadual, entidades e empresas."] : []),
        ...(lugar && de <= 2024 ? [SAUDE] : []),
        ...(banco ? [`Ficaram de fora R$ ${banco.toLocaleString("pt-BR")} (somando todos os tipos de emenda) que o Portal registra como pagos ao Banco do Brasil, em Brasília: o banco costuma ser só quem repassa, e a cidade de destino não está nos dados.`] : []),
        ...(letra ? [`A Casa é a de ${ate}; para quem já tinha saído do Congresso, a última.`] : []),
        ...(!lugar && !casa ? ["Desde o orçamento de 2023, cada senador tem direito a um valor maior que cada deputado (Emenda Constitucional 126, de 2022), então os primeiros lugares costumam ser do Senado. Para comparar, use \"casa\"."] : []),
      ],
    });
  });
}
