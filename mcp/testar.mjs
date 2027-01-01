/**
 * Testa o servidor de ponta a ponta: sobe o `wrangler dev`, conecta um cliente MCP de verdade e confere as respostas,
 * inclusive contra os números que estão no ar em orcamento.com.br. Uso: npm run testar
 */
import { spawn } from "node:child_process";
import { readFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { Client, StreamableHTTPClientTransport } from "@modelcontextprotocol/client";

const aqui = path.dirname(fileURLToPath(import.meta.url));
const PORTA = Number(process.env.PORTA ?? 8799);
/** Com PORTA definida, usa o servidor que já está rodando nela. */
const jaNoAr = !!(process.env.PORTA || process.env.MCP);
/** Com MCP definido (https://mcp.orcamentobrasileiro.com.br), testa o que está publicado. */
const BASE = process.env.MCP ?? `http://localhost:${PORTA}`;
const servidor = jaNoAr ? null : spawn(path.join(aqui, "node_modules/.bin/wrangler"), ["dev", "--port", String(PORTA), "--log-level", "error"], { cwd: aqui, stdio: ["ignore", "inherit", "inherit"], env: { ...process.env, WRANGLER_SEND_METRICS: "false", CI: "1" } });
/** A página do site: a que está no ar ou, com SITE (a pasta site/dist), a que acabou de ser gerada com os mesmos dados. */
async function lerPagina(url) {
  if (process.env.SITE) return readFile(path.join(process.env.SITE, new URL(url).pathname, "index.html"), "utf8");
  const r = await fetch(url, { signal: AbortSignal.timeout(20000) });
  return r.ok ? r.text() : "";
}
/** Um arquivo público do site (site/public/data): o que está no ar ou o que acabou de ser gerado. */
const lerDado = async (nome) => (process.env.SITE ? JSON.parse(await readFile(path.join(process.env.SITE, "data", nome), "utf8")) : (await fetch(`https://orcamento.com.br/data/${nome}`, { signal: AbortSignal.timeout(20000) })).json());
const lerLocal = async (nome) => JSON.parse(await readFile(path.join(aqui, "dados", nome), "utf8"));
let falhas = 0;
const confere = (nome, ok, extra = "") => { if (!ok) falhas++; console.log(`${ok ? "ok   " : "FALHA"} ${nome}${ok ? "" : ` ${extra}`}`); };

try {
  for (let i = 0; ; i++) {
    try { if ((await fetch(`${BASE}/`, { signal: AbortSignal.timeout(2000) })).ok) break; } catch { /* ainda subindo */ }
    if (i > 200) throw new Error("o servidor não subiu");
    await new Promise((r) => setTimeout(r, 200));
  }
  const cliente = new Client({ name: "teste", version: "1" });
  await cliente.connect(new StreamableHTTPClientTransport(new URL(`${BASE}/mcp`)));
  const chamar = async (name, args) => {
    const r = await cliente.callTool({ name, arguments: args });
    const texto = r.content[0].text;
    return { erro: !!r.isError, texto, d: r.isError ? null : JSON.parse(texto) };
  };

  const { tools } = await cliente.listTools();
  confere("seis ferramentas, só de leitura", tools.length === 6 && tools.every((t) => t.annotations?.readOnlyHint), tools.map((t) => t.name).join());
  confere("instruções chegam ao cliente", !!cliente.getInstructions()?.includes("ano e a fonte"));

  // ---- achar lugares
  const acha = async (nome, ibge) => { const r = await chamar("ver_lugar", { lugar: nome }); confere(`acha "${nome}"`, r.d?.ibge === ibge, r.texto.slice(0, 200)); };
  await Promise.all([["Joinville", 4209102], ["joinville/sc", 4209102], ["Joinville - SC", 4209102], ["4209102", 4209102], ["SP", 35], ["estado de São Paulo", 35], ["São Paulo/SP", 3550308], ["Brasília", 53], ["DF", 53], ["Bom Jesus/PI", 2201903], ["governo do Ceará", 23]].map((x) => acha(...x)));
  const amb = await chamar("ver_lugar", { lugar: "Bom Jesus" });
  confere("nome repetido pede para escolher", amb.erro && (amb.texto.match(/IBGE/g) ?? []).length >= 5, amb.texto);
  const sp = await chamar("ver_lugar", { lugar: "São Paulo" });
  confere("São Paulo sem dizer se é cidade ou estado pede para escolher", sp.erro && sp.texto.includes("estado"), sp.texto);
  const typo = await chamar("buscar_lugar", { nome: "Joinvile" });
  confere("acha com erro de digitação", typo.d?.lugares.some((l) => l.ibge === 4209102), typo.texto);
  confere("lugar que não existe dá erro claro", (await chamar("ver_lugar", { lugar: "Xyzópolis do Norte" })).erro);

  // ---- assuntos
  const tudo = await chamar("ver_lugar", { lugar: "Joinville", assuntos: ["gasto", "receita_e_caixa", "divida_e_pessoal", "educacao", "saude", "seguranca", "agua_e_esgoto", "emendas", "uniao", "historico"] });
  confere("todos os assuntos de uma vez", !!tudo.d?.historico && !!tudo.d?.saude && !tudo.d?.sem_dado, tudo.texto.slice(0, 200));
  const soma = tudo.d.gasto.areas.reduce((s, a) => s + a.valor, 0);
  confere("a soma das áreas é o total", Math.abs(soma - tudo.d.gasto.total) < 50, `${soma} × ${tudo.d.gasto.total}`);
  const pequena = await chamar("ver_lugar", { lugar: "Borá/SP", assuntos: ["seguranca"] });
  confere("sem dado é dito, e não vira zero", pequena.d?.sem_dado?.includes("seguranca"), pequena.texto.slice(0, 300));

  // ---- comparar e ranking
  const comp = await chamar("comparar", { lugares: ["Joinville/SC", "Londrina/PR", "Bora/SP"] });
  confere("comparação avisa do tamanho diferente", comp.d?.comparacao.length === 9 && comp.d.observacoes?.some((o) => o.includes("tamanhos")), comp.texto.slice(0, 300));
  confere("cidade com estado avisa", (await chamar("comparar", { lugares: ["Joinville/SC", "SC"] })).d?.observacoes?.some((o) => o.includes("governo estadual")));
  confere("o mesmo lugar duas vezes dá erro", (await chamar("comparar", { lugares: ["Joinville", "Joinville/SC"] })).erro);
  const rk = (await chamar("ranking", { indicador: "saude_por_morador", posicao_de: "Joinville", so_parecidas: true })).d;
  confere("ranking entre as parecidas", rk?.posicao?.valor === tudo.d.gasto.areas.find((a) => a.area === "Saúde").por_morador && rk.quantos_lugares > 30 && rk.quantos_lugares < 80, JSON.stringify(rk).slice(0, 300));
  confere("a mediana do ranking é a da página", Math.abs(rk.mediana - tudo.d.gasto.areas.find((a) => a.area === "Saúde").mediana_por_morador_parecidas) <= 15, `${rk.mediana}`);
  const est = (await chamar("ranking", { indicador: "educacao_por_morador", tipo: "estado", quantos: 50 })).d;
  confere("ranking dos estados sem o DF", est?.quantos_lugares > 0 && est.quantos_lugares <= 26 && !est.maiores.some((x) => x.lugar.includes("Distrito Federal")), est?.quantos_lugares);
  const men = (await chamar("ranking", { indicador: "mortalidade_infantil", ordem: "menores", moradores_de: 500000 })).d;
  confere("ordem dos menores", men?.menores.every((x, i, a) => !i || a[i - 1].valor <= x.valor) && men.menores[0].posicao === 1);
  const df = await chamar("ranking", { indicador: "saude_por_morador", posicao_de: "DF", tipo: "estado" });
  confere("DF fora do ranking de propósito, sem dizer que falta a conta", df.texto.includes("de propósito") && !df.texto.includes("não entregou"), df.texto.slice(-500));
  confere("DF avisa do Fundo Constitucional", /Fundo Constitucional do DF.*aposentados e pensionistas/.test((await chamar("ver_lugar", { lugar: "DF" })).texto));
  for (const t of ["Brasil", "governo federal", "União"]) confere(`"${t}" diz que o federal está no site`, (await chamar("ver_lugar", { lugar: t })).texto.includes("publica, sim, o orçamento do governo federal"));
  // O site devolve a página inicial quando o endereço não existe: a página certa tem um título só dela.
  const titulo = (html) => html.match(/<title>([^<]*)/)?.[1];
  const inicial = titulo(await lerPagina("https://orcamento.com.br/").catch(() => ""));
  const links = [...new Set(cliente.getInstructions().match(/https:\/\/orcamento\.com\.br\/[\w\/-]+/g))];
  await Promise.all(links.map(async (u) => { const t = titulo(await lerPagina(u).catch(() => "")); confere(`o link do federal existe: ${u}`, !!inicial && !!t && t !== inicial, String(t)); }));
  confere("Brasil Novo/PA continua achável", (await chamar("ver_lugar", { lugar: "Brasil Novo/PA" })).d?.uf === "PA");
  const mar = (await chamar("ver_lugar", { lugar: "Maricá/RJ", assuntos: ["educacao"] })).d;
  confere("gasto por aluno avisa do ensino superior", mar?.educacao.gasto_por_aluno.observacao.includes("ensino superior"));
  const bj = (await chamar("ver_lugar", { lugar: "Bom Jesus/PI", assuntos: ["historico"] })).d.historico;
  const a15 = bj.anos.find((a) => a.ano === 2015);
  confere("área corrigida = valor × IPCA", Math.abs(a15.areas_corrigidas["Educação"] - a15.areas["Educação"] * bj.fator_ipca[2015]) < 2);
  confere("filtro por estado", (await chamar("ranking", { indicador: "ideb_anos_iniciais", uf: "ce" })).d?.maiores.every((x) => x.lugar.endsWith("/CE")));

  const homi = (await chamar("ranking", { indicador: "homicidios_por_100_mil", ordem: "menores", quantos: 50 })).d;
  confere("homicídios: a lista das menores deixa de fora quem não sabe a causa", homi?.menores.length > 0 && homi.menores.every((x) => !x.aviso), JSON.stringify(homi).slice(0, 300));
  const confins = await chamar("ver_lugar", { lugar: "Confins/MG", assuntos: ["receita_e_caixa"] });
  confere("receita sem origem não vira 100% própria nem falta de dinheiro", confins.d && ("propria" in confins.d.receita
    ? confins.d.receita.propria < confins.d.receita.total
    : !("receita_menos_gasto" in confins.d.receita) && confins.d.avisos.some((a) => a.includes("sem separar"))), confins.texto.slice(0, 400));
  const mariana = (await chamar("ver_lugar", { lugar: "Mariana/MG", assuntos: ["receita_e_caixa"] })).d;
  const deCem = Math.round((mariana.receita.propria / mariana.receita.total) * 100);
  const textoMariana = (await lerPagina(mariana.pagina).catch(() => "")).replace(/<[^>]+>/g, " ").replace(/\s+/g, " ");
  confere("Mariana: arrecadação própria igual à do site", textoMariana.includes(`De cada R$ 100, R$ ${deCem} ela mesma arrecadou`), `R$ ${deCem}`);

  // ---- o mesmo número do site que está no ar
  const nf = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 0 });
  await Promise.all(["Joinville/SC", "São Paulo/SP", "Fronteiras/PI", "Manaus/AM", "Borá/SP", "Maricá/RJ", "Mariana/MG", "Boa Vista/RR", "SC", "BA", "RR"].map(async (lugar) => {
    const { d } = await chamar("ver_lugar", { lugar });
    const paginas = await Promise.all((d.tipo === "cidade" ? [d.pagina] : [d.pagina, `${d.pagina}/governo`]).map((u) => lerPagina(u).catch(() => "")));
    const html = paginas.join(" ").replace(/<[^>]+>/g, " ").replace(/&nbsp;|\u00a0/g, " ");
    const quer = [d.gasto.por_morador, ...d.gasto.areas.slice(0, 3).map((a) => a.por_morador)].map((v) => `R$ ${nf.format(v)}`);
    const falta = quer.filter((q) => !html.includes(q));
    confere(`${lugar} igual ao site (${quer.join(", ")})`, !falta.length, `não achei ${falta.join(", ")} em ${d.pagina} (${html.length} letras)`);
  }));

  // ---- as emendas por político, contra as fichas que a busca de emendas do site mostra (/emendas/buscar)
  const resumoEmendas = await lerDado("emendas-explorador/resumo.json"), ANO = resumoEmendas.ano;
  const slug = (n) => n.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
  const ficha = async (caminho) => { const r = await fetch(`${resumoEmendas.fichas}/${caminho}.json`, { signal: AbortSignal.timeout(20000) }); return r.ok ? r.json() : null; };
  // O arquivo dos pagamentos muda no bucket antes de o resumo novo entrar no site: nesse intervalo, os dois ficam só parecidos.
  const mesmaCarga = (await lerLocal("emendas/meta.json").catch(() => null))?.mesma_carga_do_site === true;
  const bate = (a, b) => Math.abs(a - b) <= (mesmaCarga ? 3 : Math.max(3, Math.abs(b) * 0.1));
  const somar = (l) => l.reduce((t, x) => t + x.valor, 0);
  console.log(`      emendas: ${mesmaCarga ? "mesma carga do site, os valores têm de ser iguais" : "carga diferente da do site, aceita até 10%"}`);

  // 2. Quem mandou mais: por Casa, só Pix e por estado
  const [geral, camara, senado, pixSC] = await Promise.all([{ quantos: 100 }, { casa: "camara", quantos: 5 }, { casa: "senado", quantos: 5 }, { tipo: "pix", casa: "camara", uf_do_politico: "SC", quantos: 100 }].map(async (a) => (await chamar("quem_mandou_emendas", { ano: ANO, ...a })).d));
  confere("sem ano, o ranking é o do último ano fechado", (await chamar("quem_mandou_emendas", {})).d?.periodo === String(ANO));
  confere("ranking em ordem, com posição", geral.maiores.length === 100 && geral.maiores.every((x, i, a) => !i || (a[i - 1].valor >= x.valor && a[i - 1].posicao <= x.posicao)) && geral.maiores[0].posicao === 1);
  confere("individual + Pix = total", geral.maiores.every((x) => x.individual_sem_pix + x.pix === x.valor));
  confere("Câmara e Senado separados", camara.maiores.every((x) => x.casa === "Câmara") && senado.maiores.every((x) => x.casa === "Senado") && Math.abs(camara.total_pago_dos_politicos + senado.total_pago_dos_politicos - geral.total_pago_dos_politicos) < geral.total_pago_dos_politicos * 0.001);
  const serie = resumoEmendas.panorama.serie.find((x) => x.ano === ANO);
  confere("o total do ranking é o individual + Pix do site", bate(geral.total_pago_dos_politicos + (geral.sem_autor_informado ?? 0), serie.Individual + serie.Pix) || Math.abs(geral.total_pago_dos_politicos + geral.sem_autor_informado - serie.Individual - serie.Pix) < 2000, `${geral.total_pago_dos_politicos} + ${geral.sem_autor_informado} × ${serie.Individual + serie.Pix}`);
  confere("Pix dos deputados de SC: só SC, só Câmara e a soma da lista é o total", pixSC.maiores.length === pixSC.quantos_politicos && pixSC.maiores.every((x) => x.uf === "SC" && x.casa === "Câmara") && somar(pixSC.maiores) === pixSC.total_pago_dos_politicos);

  // 1. O que cada um mandou: o primeiro de cada Casa, os três primeiros do Pix de SC e os do meio do ranking
  const escolhidos = [...new Map([camara.maiores[0], senado.maiores[0], ...pixSC.maiores.slice(0, 3), geral.maiores[49], geral.maiores[99]].map((x) => [x.politico, x])).values()];
  await Promise.all(escolhidos.map(async (x) => {
    const { d, texto } = await chamar("emendas_de_politico", { politico: `${x.politico}/${x.uf}`, ano: ANO, quantos: 100 });
    if (!d) return confere(`${x.politico}: emendas de ${ANO}`, false, texto);
    const links = [d.emendas_no_site].flat().map((l) => new URL(typeof l === "string" ? l : l.link).searchParams.get("autor"));
    const noSite = (await Promise.all(links.map(async (n) => (await ficha(`autor/${slug(n)}`))?.[n]?.porAno[ANO]?.s))).filter(Boolean);
    const total = noSite.reduce((t, s) => t + s.valor, 0), pix = noSite.reduce((t, s) => t + (s.pix ?? 0), 0);
    confere(`${x.politico}/${x.uf} em ${ANO} igual à busca de emendas do site (R$ ${nf.format(d.total_pago)}, Pix R$ ${nf.format(d.pix)})`, noSite.length > 0 && bate(d.total_pago, total) && bate(d.pix, pix) && (x.pix === undefined ? x.valor === d.pix : x.valor === d.total_pago), `site: ${total}, Pix ${pix}; ranking: ${x.valor}`);
    if (d.quantas_cidades <= 100) confere(`${x.politico}: as cidades somam o total`, Math.abs(somar(d.cidades) + (d.pago_ao_banco_do_brasil_sem_cidade ?? 0) + (d.sem_lugar_informado ?? 0) - d.total_pago) <= d.quantas_cidades + 2);
    confere(`${x.politico}: áreas e quem recebeu`, d.areas.length > 0 && Math.abs(somar(d.quem_recebeu.por_tipo) - d.total_pago) <= 10 && d.quem_recebeu.maiores.every((r) => /^\d{14}$/.test(r.cnpj)));
    confere(`${x.politico}: fonte, ano e link`, d.fonte.includes("CGU") && d.periodo === String(ANO) && d.observacoes.some((o) => o.includes("valor pago")));
    const t = titulo(await lerPagina(d.pagina).catch(() => ""));
    confere(`${x.politico}: a página existe`, !!t && t !== inicial, `${d.pagina}: ${t}`);
  }));
  const todosOsAnos = (await chamar("emendas_de_politico", { politico: `${senado.maiores[0].politico}/${senado.maiores[0].uf}` })).d;
  confere("sem ano, mostra cada ano e a soma", todosOsAnos.por_ano.length > 1 && Math.abs(todosOsAnos.por_ano.reduce((t, a) => t + a.total, 0) - todosOsAnos.total_pago) <= todosOsAnos.por_ano.length * 2);

  // 3. Quem mandou para a cidade, e quanto cada um. A ficha da cidade no site mistura políticos e grupos: aqui eles vêm separados
  await Promise.all([["Joinville/SC", 4209102], ["Bom Jesus/PI", 2201903], ["SC", 42]].map(async ([para, codigo]) => {
    const { d, texto } = await chamar("quem_mandou_emendas", { para, ano: ANO, quantos: 100 });
    const dela = (await ficha(`lugar/${codigo}`))?.porAno[ANO];
    if (!d || !dela) return confere(`${para}: quem mandou`, false, texto.slice(0, 200));
    const meus = [...d.maiores.map((x) => x.valor), ...(d.emendas_de_grupo?.maiores.map((g) => g.valor) ?? [])];
    const falta = dela.autores.filter((a) => !meus.some((v) => bate(v, a.valor)));
    confere(`${para}: os ${dela.autores.length} maiores autores são os do site (${dela.autores[0].autor}, R$ ${nf.format(dela.autores[0].valor)})`, !falta.length, JSON.stringify(falta));
    confere(`${para}: políticos + grupos = o total do site`, bate(d.total_pago_dos_politicos + (d.emendas_de_grupo?.total ?? 0) + (d.sem_autor_informado ?? 0), dela.s.valor) || Math.abs(d.total_pago_dos_politicos + (d.emendas_de_grupo?.total ?? 0) + (d.sem_autor_informado ?? 0) - dela.s.valor) <= 500, `${d.total_pago_dos_politicos} + ${d.emendas_de_grupo?.total} × ${dela.s.valor}`);
    const segundo = d.maiores[1];
    const pos = (await chamar("quem_mandou_emendas", { para, ano: ANO, quantos: 1, posicao_de: `${segundo.politico}/${segundo.uf}` })).d;
    confere(`${para}: posição de um político`, pos?.posicao_de.valor === segundo.valor && pos.posicao_de.posicao === segundo.posicao);
  }));

  confere("cidade que a CGU escreve com o nome antigo (Serra Caiada/RN)", (await chamar("quem_mandou_emendas", { para: "Serra Caiada/RN", ano: 2025 })).d?.quantos_politicos > 0);

  // ---- quem é quem
  const homonimas = await chamar("emendas_de_politico", { politico: "Mariana Carvalho" });
  confere("nome de duas pessoas pede para escolher", homonimas.erro && homonimas.texto.includes("Mariana Carvalho/RO") && homonimas.texto.includes("Mariana Carvalho/MA"), homonimas.texto);
  const liras = await chamar("emendas_de_politico", { politico: "Átila Lira/PI" });
  const idsLira = [...liras.texto.matchAll(/use "([\w-]+)"/g)].map((m) => m[1]);
  confere("pai e filho com o mesmo nome e estado: cada um tem o seu código", liras.erro && idsLira.length === 2, liras.texto);
  const [lira1, lira2] = await Promise.all(idsLira.map((politico) => chamar("emendas_de_politico", { politico })));
  const juntosNoSite = Object.values((await ficha("autor/atila-lira"))["Atila Lira"].porAno).reduce((t, a) => t + a.s.valor, 0);
  confere("e a soma dos dois é a ficha do site, que os junta", bate(lira1.d?.total_pago + lira2.d?.total_pago, juntosNoSite) || Math.abs(lira1.d?.total_pago + lira2.d?.total_pago - juntosNoSite) < 30, `${lira1.d?.total_pago} + ${lira2.d?.total_pago} × ${juntosNoSite}`);
  const paulinho = (await chamar("emendas_de_politico", { politico: "Paulinho da Força", ano: 2023 })).d;
  confere("a mesma pessoa com dois nomes na CGU é somada, e a resposta diz", paulinho?.emendas_no_site.length === 2 && paulinho.observacoes.some((o) => o.includes("2 nomes")), JSON.stringify(paulinho?.emendas_no_site));
  confere("dinheiro pago ao Banco do Brasil não vira destino", paulinho?.pago_ao_banco_do_brasil_sem_cidade > 0 && !paulinho.quem_recebeu.maiores.some((r) => r.nome.startsWith("BANCO DO BRASIL")) && paulinho.observacoes.some((o) => o.includes("não diga que esse dinheiro foi para Brasília")));
  confere("com acento, sem acento, com o cargo e com o estado", (await Promise.all(["sergio petecao", "Senador Sérgio Petecão", "Sérgio Petecão (AC)"].map((politico) => chamar("emendas_de_politico", { politico, ano: ANO })))).every((r) => r.d?.politico === "Sérgio Petecão"));
  confere("político que não existe dá erro claro", (await chamar("emendas_de_politico", { politico: "Xyzó da Silva Qwerty" })).erro);

  // ---- grupo não é pessoa
  for (const g of ["Bancada de Santa Catarina", "Comissão de Saúde", "Relator-geral do Orçamento"]) confere(`"${g}" não é aceito como político`, (await chamar("emendas_de_politico", { politico: g })).erro);
  confere("nenhum grupo entre os políticos do ranking", ![...geral.maiores, ...pixSC.maiores].some((x) => /bancada|comiss|relator/i.test(x.politico)));
  confere("as emendas de grupo vêm à parte, sem dono", geral.emendas_de_grupo?.total > 0 && geral.emendas_de_grupo.observacao.includes("Não atribua"));
  const federais = await lerLocal("emendas/politicos.json").catch(() => []), estaduais = await lerLocal("emendas/estaduais.json").catch(() => []);
  const soEstadual = estaduais.find((e) => e[2].startsWith("Deputad") && !federais.some((p) => p[7].split("|").includes(slug(e[0]).replaceAll("-", " "))));
  if (soEstadual) { const r = await chamar("emendas_de_politico", { politico: `${soEstadual[0]}/${soEstadual[1]}` }); confere(`deputado estadual (${soEstadual[0]}): explica que é outro orçamento`, r.erro && r.texto.includes("orçamento do estado"), r.texto); }

  // ---- filtros e erros
  const semPix = (await chamar("emendas_de_politico", { politico: `${pixSC.maiores[0].politico}/SC`, ano: ANO, tipo: "sem_pix" })).d, soPix = (await chamar("emendas_de_politico", { politico: `${pixSC.maiores[0].politico}/SC`, ano: ANO, tipo: "pix" })).d;
  confere("só Pix e sem Pix", soPix?.total_pago === pixSC.maiores[0].valor && !semPix?.areas.some((a) => a.valor < 0) && !!semPix?.so);
  confere("ano sem dado, período ao contrário e sigla errada dão erro", (await Promise.all([{ ano: ANO + 20 }, { ano: ANO, ate_ano: ANO - 1 }, { uf_do_politico: "XX" }].map((a) => chamar("quem_mandou_emendas", a)))).every((r) => r.erro));
  const emCurso = (await chamar("quem_mandou_emendas", { ano: ANO + 1 }));
  confere("ano em andamento vem com aviso", emCurso.erro || emCurso.d.observacoes.some((o) => o.includes("ainda não estava fechado")));
  const respostasEmendas = [geral, pixSC, todosOsAnos, paulinho].map((d) => JSON.stringify(d)).join(" ");
  confere("nenhum CPF, e-mail ou telefone nas respostas", !/\d{3}\.\d{3}\.\d{3}-\d{2}|@|\(\d{2}\) ?\d{4}/.test(respostasEmendas));

  // ---- tamanho das respostas (o que a IA tem de ler)
  for (const [n, r] of [["resumo", await chamar("ver_lugar", { lugar: "São Paulo/SP" })], ["todos os assuntos", tudo], ["comparar", comp], ["emendas de um político", { texto: JSON.stringify(todosOsAnos) }], ["quem mandou para Joinville", await chamar("quem_mandou_emendas", { para: "Joinville/SC" })]]) console.log(`      ${n}: ${(r.texto.length / 1000).toFixed(1)} mil letras`);
  await cliente.close();
} catch (e) { falhas++; console.error(e); } finally { servidor?.kill("SIGTERM"); }
console.log(falhas ? `\n${falhas} falha(s)` : "\ntudo certo");
process.exit(falhas ? 1 : 0);
