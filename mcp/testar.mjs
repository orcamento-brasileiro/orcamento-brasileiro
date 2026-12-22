/**
 * Testa o servidor de ponta a ponta: sobe o `wrangler dev`, conecta um cliente MCP de verdade e confere as respostas,
 * inclusive contra os números que estão no ar em orcamentobrasileiro.com.br. Uso: npm run testar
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
  confere("quatro ferramentas, só de leitura", tools.length === 4 && tools.every((t) => t.annotations?.readOnlyHint), tools.map((t) => t.name).join());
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
  for (const t of ["Brasil", "governo federal", "União"]) confere(`"${t}" diz que o federal está no site`, (await chamar("ver_lugar", { lugar: t })).texto.includes("publica, sim, o orçamento do governo federal"));
  // O site devolve a página inicial quando o endereço não existe: a página certa tem um título só dela.
  const titulo = (html) => html.match(/<title>([^<]*)/)?.[1];
  const inicial = titulo(await lerPagina("https://orcamentobrasileiro.com.br/").catch(() => ""));
  const links = [...new Set(cliente.getInstructions().match(/https:\/\/orcamentobrasileiro\.com\.br\/[\w\/-]+/g))];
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
  const textoMariana = (await lerPagina(`${mariana.pagina}/prefeitura`).catch(() => "")).replace(/<[^>]+>/g, " ").replace(/\s+/g, " ");
  confere("Mariana: arrecadação própria igual à do site", textoMariana.includes(`De cada R$ 100, R$ ${deCem} ela mesma arrecadou`), `R$ ${deCem}`);

  // ---- o mesmo número do site que está no ar
  const nf = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 0 });
  await Promise.all(["Joinville/SC", "São Paulo/SP", "Fronteiras/PI", "Manaus/AM", "Borá/SP", "Maricá/RJ", "Mariana/MG", "Boa Vista/RR", "SC", "BA", "RR"].map(async (lugar) => {
    const { d } = await chamar("ver_lugar", { lugar });
    const paginas = await Promise.all([d.pagina, `${d.pagina}/${d.tipo === "cidade" ? "prefeitura" : "governo"}`].map((u) => lerPagina(u).catch(() => "")));
    const html = paginas.join(" ").replace(/<[^>]+>/g, " ").replace(/&nbsp;|\u00a0/g, " ");
    const quer = [d.gasto.por_morador, ...d.gasto.areas.slice(0, 3).map((a) => a.por_morador)].map((v) => `R$ ${nf.format(v)}`);
    const falta = quer.filter((q) => !html.includes(q));
    confere(`${lugar} igual ao site (${quer.join(", ")})`, !falta.length, `não achei ${falta.join(", ")} em ${d.pagina} (${html.length} letras)`);
  }));

  // ---- tamanho das respostas (o que a IA tem de ler)
  for (const [n, r] of [["resumo", await chamar("ver_lugar", { lugar: "São Paulo/SP" })], ["todos os assuntos", tudo], ["comparar", comp]]) console.log(`      ${n}: ${(r.texto.length / 1000).toFixed(1)} mil letras`);
  await cliente.close();
} catch (e) { falhas++; console.error(e); } finally { servidor?.kill("SIGTERM"); }
console.log(falhas ? `\n${falhas} falha(s)` : "\ntudo certo");
process.exit(falhas ? 1 : 0);
