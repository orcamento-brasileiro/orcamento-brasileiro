/**
 * O explorador das emendas, no mesmo desenho do explorador de gastos e do de receitas (mapa de blocos, lista,
 * barras por ano, trilha e "dividir por"): cada clique filtra e desce um nível. Os dados são os pagamentos da CGU,
 * consultados no navegador com o DuckDB direto no Parquet do bucket (o mesmo da busca de /emendas), então todas
 * as listas são inteiras: todos os deputados e senadores, todas as comissões e bancadas, todas as cidades.
 * A primeira tela não espera por eles: a série e a divisão por quem manda saem do resumo que já vem na página.
 * O estado fica na URL (?ano=, ?f=dim:código,…, ?por=, ?vista=), como nos outros exploradores.
 */
import { batch, createEffect, createMemo, createSignal, For, on, onCleanup, onMount, Show } from "solid-js";
import Treemap from "../explorer/Treemap";
import Tabela from "../explorer/Tabela";
import BarrasAno, { type Ponto } from "../explorer/BarrasAno";
import Degraus, { Voltar, type Degrau } from "../explorer/Degraus";
import type { Item, Rotulos, Valores } from "../../lib/dados";
import { SAUDE_ATE_2024 } from "../../lib/emendas-destino";
import type { Panorama } from "../../lib/emendas-panorama";
import { moedaCurta, moedaExtenso, pct } from "../../lib/formato";
import "../explorer/explorer.css";
import "./explorer-emendas.css";

type Dim = "autoria" | "tipo" | "autor" | "uf" | "mun" | "grupo" | "favorecido" | "area";
interface Filtro { dim: Dim; cod: string }
/** vista null: automática (mapa, ou lista quando há muitos itens). */
interface Estado { ano: number; filtros: Filtro[]; por: Dim | null; vista: "mapa" | "lista" | null }
/** O pago num ano por um tipo de emenda. */
interface Parte { ano: number; tipo: string; v: number }
interface Props { parquet: string; ano: number; anos: number[]; serie?: Panorama["serie"] }

const UF_NOME: Record<string, string> = {
  AC: "Acre", AL: "Alagoas", AM: "Amazonas", AP: "Amapá", BA: "Bahia", CE: "Ceará", DF: "Distrito Federal", ES: "Espírito Santo",
  GO: "Goiás", MA: "Maranhão", MG: "Minas Gerais", MS: "Mato Grosso do Sul", MT: "Mato Grosso", PA: "Pará", PB: "Paraíba",
  PE: "Pernambuco", PI: "Piauí", PR: "Paraná", RJ: "Rio de Janeiro", RN: "Rio Grande do Norte", RO: "Rondônia", RR: "Roraima",
  RS: "Rio Grande do Sul", SC: "Santa Catarina", SE: "Sergipe", SP: "São Paulo", TO: "Tocantins",
};
const UF_CODIGO: Record<string, string> = {
  RO: "11", AC: "12", AM: "13", RR: "14", PA: "15", AP: "16", TO: "17", MA: "21", PI: "22", CE: "23", RN: "24", PB: "25", PE: "26",
  AL: "27", SE: "28", BA: "29", MG: "31", ES: "32", RJ: "33", SP: "35", PR: "41", SC: "42", RS: "43", MS: "50", MT: "51", GO: "52", DF: "53",
};
const AUTORIA: Record<string, string> = { parlamentares: "Deputados e senadores", bancadas: "Bancadas estaduais", comissoes: "Comissões do Congresso", relator: "Relator-geral do orçamento" };
/** Quem manda em cada tipo de emenda; o que não está aqui é do relator. */
const QUEM_MANDA: Record<string, string> = { Individual: "parlamentares", Pix: "parlamentares", Bancada: "bancadas", "Comissão": "comissoes" };
const TIPO: Record<string, string> = { Individual: "Individuais", Pix: "Emendas Pix", Bancada: "De bancada", "Comissão": "De comissão", Relator: "De relator" };
const GRUPO: Record<string, string> = {
  "Prefeitura": "Prefeituras", "Governo estadual": "Governos estaduais", "Entidade sem fins lucrativos": "Entidades sem fins lucrativos",
  "Empresa": "Empresas", "Outros órgãos públicos": "Outros órgãos públicos",
};
const AREA: Record<string, string> = { "Encargos especiais": "Sem área definida (emendas Pix)", "Múltiplo": "Várias áreas", "Desporto e lazer": "Esporte e lazer" };
const pequenas = new Set(["de", "da", "do", "das", "dos", "e", "em", "a", "o"]);
const titulo = (s: string) => (s && s === s.toUpperCase() && /[A-Z]{3}/.test(s)
  ? s.toLowerCase().split(/\s+/).map((p, i) => (i > 0 && pequenas.has(p) ? p : p.charAt(0).toUpperCase() + p.slice(1))).join(" ") : s);

/** Cada dimensão: o rótulo, a expressão SQL do código e, quando o nome não sai de um dicionário, a do nome. */
const DIMS: Record<Dim, { aba: string; rotulo: string; cod: string; nome?: string; dic?: Record<string, string>; fmt?: (s: string) => string }> = {
  autoria: { aba: "Quem manda", rotulo: "Quem manda", dic: AUTORIA,
    cod: `CASE ${Object.entries(QUEM_MANDA).map(([t, q]) => `WHEN tipo = '${t}' THEN '${q}'`).join(" ")} ELSE 'relator' END` },
  autor: { aba: "Quem mandou", rotulo: "Quem mandou", cod: "autor" },
  tipo: { aba: "Tipo de emenda", rotulo: "Tipo de emenda", cod: "tipo", dic: TIPO },
  uf: { aba: "Estado", rotulo: "Estado", cod: "coalesce(nullif(uf, ''), '—')", dic: { ...UF_NOME, "—": "Sem estado" } },
  mun: { aba: "Cidade", rotulo: "Cidade", cod: "coalesce(nullif(ibge, ''), '—')", nome: "CASE WHEN ibge <> '' THEN municipio || ' (' || uf || ')' ELSE 'Sem cidade' END" },
  grupo: { aba: "Tipo de recebedor", rotulo: "Tipo de recebedor", cod: "grupo", dic: GRUPO },
  favorecido: { aba: "Quem recebeu", rotulo: "Quem recebeu", cod: "coalesce(nullif(codigo, ''), favorecido)", nome: "favorecido", fmt: titulo },
  area: { aba: "Área", rotulo: "Área", cod: "coalesce(nullif(area, ''), 'Sem área')", fmt: (s) => AREA[s] ?? s },
};
/** Nos degraus, de quem é a fatia do passo seguinte: "40% do que mandou". */
const DE: Record<Dim, string> = {
  autoria: "do grupo", autor: "do que mandou", tipo: "do tipo", uf: "do estado", mun: "da cidade",
  grupo: "do grupo", favorecido: "do que recebeu", area: "da área",
};
const ORDEM: Dim[] = ["autoria", "autor", "tipo", "uf", "mun", "grupo", "favorecido", "area"];
/** Depois de escolher algo numa dimensão, a próxima mais útil. */
const SUGESTAO: Record<Dim, Dim[]> = {
  autoria: ["autor"], tipo: ["autor"], autor: ["mun", "uf", "favorecido"], uf: ["mun", "autor"], mun: ["favorecido", "autor"],
  grupo: ["favorecido", "autor"], favorecido: ["autor", "area"], area: ["autor", "mun"],
};
const ehDim = (s: string | null): s is Dim => !!s && s in DIMS;
const livres = (f: Filtro[]) => ORDEM.filter((d) => !f.some((x) => x.dim === d));
const proxima = (f: Filtro[]): Dim | null => {
  const l = livres(f);
  const ultima = f.at(-1)?.dim;
  return (ultima ? SUGESTAO[ultima] : ["autoria" as Dim]).find((d) => l.includes(d)) ?? l[0] ?? null;
};
const ROTULOS: Rotulos = { atualizado: "", empenhado: null, realizado: "Pago", taxa: "", colTrilho: "Pago", colTaxa: "", codigo: false, soRealizado: true };
const valores = (v: number): Valores => ({ inicial: 0, atualizado: 0, empenhado: 0, realizado: v });
const MAX_MAPA = 30;
/** As divisões que sempre têm mais de 12 itens: enquanto o motor liga, o campo de procurar já aparece nelas. */
const MAIS_DE_12: Dim[] = ["autor", "uf", "mun", "favorecido", "area"];
const sem = (s: string) => s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();

// ----- O DuckDB: ligado uma vez, na primeira consulta, por public/explorador/motor.js (o mesmo da busca de /emendas). -----
interface Motor { conn: any; consulta: (sql: string, v?: unknown[]) => Promise<any[]>; fechar: () => void }
let ligado: Promise<Motor> | null = null;
function ligar(parquet: string) {
  return (ligado ??= (async () => {
    // Fora do bundle, servido como está; o endereço completo evita que o Vite tente resolvê-lo.
    const { abrirMotor } = await import(/* @vite-ignore */ new URL("/explorador/motor.js", location.origin).href);
    const m: Motor = await abrirMotor();
    try { await m.conn.query(`CREATE VIEW p AS SELECT * FROM read_parquet('${parquet}')`); } catch (e) { m.fechar(); throw e; }
    return m;
  })());
}
/** Depois de uma falha, o motor não serve mais (ver motor.js): fecha esse, e a próxima consulta liga outro. */
function desligar(qual: Promise<Motor>) {
  if (ligado === qual) ligado = null;
  qual.then((m) => m.fechar(), () => {});
}
/** A partir de quanto tempo esperando a página avisa que a conexão está lenta. */
const DEMORA = 12_000;

/** Soma as partes por uma chave (o ano, o tipo, quem manda). */
function somar<C>(partes: Parte[], chave: (p: Parte) => C) {
  const soma = new Map<C, number>();
  for (const p of partes) soma.set(chave(p), (soma.get(chave(p)) ?? 0) + p.v);
  return [...soma];
}

export default function ExplorerEmendas(props: Props) {
  const lerUrl = (): Estado => {
    const p = new URLSearchParams(location.search);
    const ano = Number(p.get("ano"));
    const filtros = (p.get("f") ?? "").split("|").map((x) => [x.slice(0, x.indexOf(":")), x.slice(x.indexOf(":") + 1)])
      .filter(([d, c]) => ehDim(d) && c).map(([d, c]) => ({ dim: d as Dim, cod: c }));
    const por = p.get("por");
    return {
      ano: props.anos.includes(ano) ? ano : props.ano, filtros,
      por: ehDim(por) && !filtros.some((f) => f.dim === por) ? por : proxima(filtros),
      vista: p.get("vista") === "lista" ? "lista" : p.get("vista") === "mapa" ? "mapa" : null,
    };
  };
  const [estado, setEstado] = createSignal<Estado>(lerUrl());
  const urlDe = (e: Estado) => {
    const p = new URLSearchParams(location.search);
    for (const k of ["ano", "f", "por", "vista"]) p.delete(k);
    if (e.ano !== props.ano) p.set("ano", String(e.ano));
    if (e.filtros.length) p.set("f", e.filtros.map((f) => `${f.dim}:${f.cod}`).join("|"));
    if (e.por && e.por !== proxima(e.filtros)) p.set("por", e.por);
    if (e.vista) p.set("vista", e.vista);
    return `${location.pathname}${p.size ? `?${p}` : ""}${location.hash}`;
  };
  const mudar = (parcial: Partial<Estado>, push = false) => {
    const e = { ...estado(), ...parcial };
    setEstado(e);
    const url = urlDe(e);
    if (push) history.pushState(null, "", url); else history.replaceState(null, "", url);
  };
  onMount(() => {
    const voltar = () => setEstado(lerUrl());
    addEventListener("popstate", voltar);
    onCleanup(() => removeEventListener("popstate", voltar));
  });

  const [itens, setItens] = createSignal<Item[] | null>(null);
  const [total, setTotal] = createSignal(0);
  const [totalAno, setTotalAno] = createSignal(0);
  const [serie, setSerie] = createSignal<Ponto[] | null>(null);
  const [nomes, setNomes] = createSignal<Record<string, string>>({});
  const [totaisTrilha, setTotaisTrilha] = createSignal<number[]>([]);
  const [erro, setErro] = createSignal(false);
  const [lento, setLento] = createSignal(false);
  const [tentativa, setTentativa] = createSignal(0);
  const [carregando, setCarregando] = createSignal(true);
  const [primeira, setPrimeira] = createSignal(true);
  const [busca, setBusca] = createSignal("");

  // Todas as emendas, ano por ano e tipo por tipo: vem do resumo da página, sem pedir nada ao Parquet. Dali saem o total e a
  // série da visão sem filtro e as divisões por quem manda e por tipo. O resto (estado, cidade, autor…) é com o DuckDB.
  const [partes, setPartes] = createSignal<Parte[] | null>(
    props.serie?.flatMap(({ ano, parcial, meses, ...tipos }) => Object.entries(tipos).map(([tipo, v]) => ({ ano, tipo, v }))) ?? null);
  const doResumo = createMemo(() => (estado().filtros.length ? null : partes()));
  /** O motor já respondeu uma vez. Antes disso, o que se espera é ele ligar, e não só a consulta. */
  let ligou = false;
  // Com a primeira tela pronta, o motor liga por trás e lê as colunas que quase todo clique usa: o primeiro clique não espera
  // por isso. A leitura também confere o resumo: o Parquet do bucket muda alguns dias antes de o resumo novo entrar no site, e
  // aí valem os números do Parquet, os mesmos que aparecem depois do clique. Se falhar, nada muda na tela, e o clique tenta de novo.
  let adiantado = false;
  const adiantar = async () => {
    if (adiantado) return;
    adiantado = true;
    const motor = ligar(props.parquet);
    try {
      const lidas: Parte[] = await (await motor).consulta(`SELECT ano, tipo, sum(valor) AS v FROM p WHERE ano >= ${props.anos[0]} GROUP BY ALL`);
      ligou = true;
      const chave = (p: Parte) => `${p.ano} ${p.tipo}`;
      const tinha = new Map(somar(partes() ?? [], chave));
      if (lidas.some((p) => Math.abs(p.v - (tinha.get(chave(p)) ?? 0)) >= 1)) setPartes(lidas);
    } catch (e) {
      adiantado = ligou = false;
      desligar(motor);
      console.warn("explorador de emendas:", e);
    }
  };

  const onde = (f: Filtro[]) => ({ sql: f.map((x) => `${DIMS[x.dim].cod} = ?`), v: f.map((x) => x.cod) });
  const nomeDe = (d: Dim, cod: string, nomeSql?: string) => DIMS[d].dic?.[cod] ?? DIMS[d].fmt?.(nomeSql ?? cod) ?? nomeSql ?? cod;

  // Cada mudança de ano, filtro ou divisão refaz as consultas; uma consulta velha que chega tarde é jogada fora.
  let vez = 0;
  let relogio: ReturnType<typeof setTimeout> | undefined;
  onCleanup(() => clearTimeout(relogio));
  // Só refaz quando o que se pergunta muda (trocar mapa por lista, não).
  const pergunta = createMemo(() => JSON.stringify([estado().ano, estado().filtros, estado().por, tentativa()]));
  // O nível cujo nome e total o clique já deixou na tela (irPara e descer).
  let sabido = "";
  const nivel = (ano: number, filtros: Filtro[]) => JSON.stringify([ano, filtros]);
  createEffect(on([pergunta, doResumo], async ([, resumo]) => {
    const { ano, filtros, por } = estado();
    const minha = ++vez;
    clearTimeout(relogio);
    const pronta = !!resumo && (por === "autoria" || por === "tipo");
    batch(() => {
      setCarregando(!pronta); setErro(false); setLento(false); setBusca("");
      if (resumo) {
        const porAno = somar(resumo, (p) => p.ano).sort(([a], [b]) => a - b);
        const doAno = porAno.find(([a]) => a === ano)?.[1] ?? 0;
        setTotal(doAno); setTotalAno(doAno); setNomes({}); setTotaisTrilha([]); setPrimeira(false);
        setSerie(porAno.map(([a, v]) => ({ ano: a, valores: valores(v) })));
        if (pronta) setItens(somar(resumo.filter((p) => p.ano === ano), (p) => (por === "tipo" ? p.tipo : QUEM_MANDA[p.tipo] ?? "relator"))
          .filter(([, v]) => v > 0).map(([cod, v]) => ({ codigo: cod, nome: nomeDe(por, cod), valores: valores(v) })));
      }
      // O motor ainda está ligando, e isso pode demorar: o painel diz isso, no lugar do mapa e da série do nível de antes.
      if (!pronta && !ligou) {
        setItens(null);
        if (filtros.length) setSerie(null);
        if (filtros.length && sabido !== nivel(ano, filtros)) { setPrimeira(true); setTotaisTrilha([]); }
      }
    });
    if (pronta) { void adiantar(); return; }
    relogio = setTimeout(() => setLento(true), DEMORA);
    const calcular = async ({ consulta }: Motor) => {
      const w = onde(filtros);
      const where = (extra: string[]) => { const t = [...extra, ...w.sql]; return t.length ? `WHERE ${t.join(" AND ")}` : ""; };
      const d = por ? DIMS[por] : null;
      const lista = d ? await consulta(
        `SELECT ${d.cod} AS cod, ${d.nome ? `mode(${d.nome})` : "NULL"} AS nome, sum(valor) AS v FROM p ${where(["ano = ?"])} GROUP BY 1 HAVING sum(valor) > 0`, [ano, ...w.v]) : [];
      const [t] = await consulta(`SELECT coalesce(sum(valor), 0) AS v FROM p ${where(["ano = ?"])}`, [ano, ...w.v]);
      const [tAno] = await consulta(`SELECT coalesce(sum(valor), 0) AS v FROM p WHERE ano = ?`, [ano]);
      const s = await consulta(`SELECT ano, sum(valor) AS v FROM p ${where([`ano >= ${props.anos[0]}`])} GROUP BY ano ORDER BY ano`, w.v);
      const n: Record<string, string> = {};
      for (const f of filtros) {
        const dd = DIMS[f.dim];
        if (dd.nome) { const [x] = await consulta(`SELECT mode(${dd.nome}) AS nome FROM p WHERE ${dd.cod} = ?`, [f.cod]); n[`${f.dim}:${f.cod}`] = nomeDe(f.dim, f.cod, x?.nome); }
        else n[`${f.dim}:${f.cod}`] = nomeDe(f.dim, f.cod);
      }
      // O total de cada passo da trilha, para os degraus.
      const tt: number[] = [];
      for (let i = 0; i < filtros.length - 1; i++) {
        const wi = onde(filtros.slice(0, i + 1));
        const [x] = await consulta(`SELECT coalesce(sum(valor), 0) AS v FROM p WHERE ano = ? AND ${wi.sql.join(" AND ")}`, [ano, ...wi.v]);
        tt.push(x.v);
      }
      if (filtros.length) tt.push(t.v);
      ligou = true;
      if (minha !== vez) return;
      batch(() => {
      setItens(por ? lista.map((x: any) => ({ codigo: String(x.cod), nome: nomeDe(por, String(x.cod), x.nome ?? undefined), valores: valores(x.v) })) : []);
      setTotal(t.v); setTotalAno(tAno.v); setNomes(n); setTotaisTrilha(tt);
      setSerie(s.map((x: any) => ({ ano: x.ano, valores: valores(x.v) })));
      setCarregando(false); setPrimeira(false);
      });
    };
    // Se falhar, uma segunda vez, com um motor novo. Se falhar de novo, a página diz que não deu e volta ao estado de antes da
    // primeira resposta ("…"): os números que estavam na tela são de outra pergunta.
    for (let i = 1; minha === vez; i++) {
      const motor = ligar(props.parquet);
      try { await calcular(await motor); break; } catch (e) {
        desligar(motor);
        ligou = false;
        if (minha !== vez) return;
        console.warn("explorador de emendas:", e);
        if (i === 2) { batch(() => { setErro(true); setCarregando(false); setPrimeira(true); setItens(null); setSerie(null); setTotaisTrilha([]); }); break; }
      }
    }
    if (minha === vez) { clearTimeout(relogio); setLento(false); }
  }));

  const trilha = () => estado().filtros.map((f, i) => ({ ...f, nome: nomes()[`${f.dim}:${f.cod}`] ?? "…", filtros: estado().filtros.slice(0, i + 1) }));
  const ultimo = () => trilha().at(-1);
  // O nome e o valor do nível para onde se vai já são conhecidos (o bloco clicado ou um degrau anterior): entram na
  // hora, para o título, a frase e os degraus não piscarem com "…" e números velhos enquanto a consulta não volta.
  const irPara = (filtros: Filtro[]) => {
    const e = estado();
    const tt = totaisTrilha();
    if (filtros.length <= e.filtros.length && filtros.every((f, i) => f.dim === e.filtros[i]?.dim && f.cod === e.filtros[i]?.cod)) {
      batch(() => { setTotaisTrilha(tt.slice(0, filtros.length)); setTotal(filtros.length ? tt[filtros.length - 1] ?? total() : totalAno()); });
    }
    sabido = nivel(e.ano, filtros);
    mudar({ filtros, por: proxima(filtros), vista: null }, true);
  };
  const podeDescer = () => livres(estado().filtros).length > 1;
  const descer = (it: Item) => {
    const e = estado(); if (!e.por) return;
    const f = { dim: e.por, cod: it.codigo };
    batch(() => {
      setNomes({ ...nomes(), [`${f.dim}:${f.cod}`]: it.nome });
      setTotaisTrilha([...totaisTrilha().slice(0, e.filtros.length), it.valores.realizado]);
      setTotal(it.valores.realizado);
      sabido = nivel(e.ano, [...e.filtros, f]);
      mudar({ filtros: [...e.filtros, f], por: proxima([...e.filtros, f]), vista: null }, true);
    });
  };
  const filtrados = createMemo(() => {
    const t = sem(busca().trim());
    const l = itens() ?? [];
    return t ? l.filter((i) => sem(i.nome).includes(t)) : l;
  });
  /** No mapa, uma lista longa mostra só os maiores (o resto vira poeira); por isso ela abre como lista. */
  const noMapa = createMemo(() => [...filtrados()].sort((a, b) => b.valores.realizado - a.valores.realizado).slice(0, MAX_MAPA));
  // Sem vista escolhida, a lista longa abre como lista. Enquanto a consulta não volta, fica a vista que está na tela:
  // senão o mapa virava a lista dos itens velhos e voltava a ser mapa quando os novos chegassem.
  const vista = createMemo<"mapa" | "lista">((antes) =>
    estado().vista ?? (carregando() && !primeira() ? antes : (itens()?.length ?? 0) > MAX_MAPA ? "lista" : "mapa"), "mapa");
  const subir = () => irPara(estado().filtros.slice(0, -1));
  const pai = () => (trilha().length > 1 ? trilha().at(-2)!.nome : `todas as emendas de ${estado().ano}`);
  /** O caminho para as emendas uma a uma, no explorador de busca. */
  const detalhe = () => {
    const u = ultimo(); const a = estado().ano;
    if (!u) return null;
    if (u.dim === "autor") return { href: `/emendas/buscar?autor=${encodeURIComponent(u.cod)}&ano=${a}`, texto: "Ver as emendas uma a uma: para onde, para quem e o plano das Pix" };
    if (u.dim === "mun" && u.cod !== "—") return { href: `/emendas/buscar?ente=${u.cod}&ano=${a}`, texto: "Ver quem recebeu na cidade, emenda por emenda" };
    if (u.dim === "uf" && UF_CODIGO[u.cod]) return { href: `/emendas/buscar?ente=${UF_CODIGO[u.cod]}&ano=${a}`, texto: "Ver quem recebeu no estado, emenda por emenda" };
    if (u.dim === "favorecido" && /^\d{14}$/.test(u.cod)) return { href: `/emendas/buscar?entidade=${u.cod}`, texto: "Ver todos os anos e o que foi feito" };
    return null;
  };
  const baixarCsv = () => {
    const d = estado().por; if (!d) return;
    const cel = (x: string) => (/[";\n]/.test(x) ? `"${x.replace(/"/g, '""')}"` : x);
    const csv = "﻿" + [["codigo", DIMS[d].rotulo.toLowerCase(), "pago"].join(";"), ...(itens() ?? []).sort((a, b) => b.valores.realizado - a.valores.realizado)
      .map((i) => [i.codigo, cel(i.nome), String(Math.round(i.valores.realizado))].join(";"))].join("\n");
    const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" })), download: `emendas-${estado().ano}-${d}.csv` });
    a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  };
  // O ano ainda aberto vem dos dados, e não do calendário: os pagamentos de dezembro continuam chegando à CGU em janeiro.
  const anoCorrente = props.serie?.find((p) => p.parcial)?.ano ?? new Date().getFullYear();
  // Os degraus: todas as emendas do ano e cada passo da trilha, com o valor pago e a fatia no passo anterior.
  const degraus = createMemo<Degrau[]>(() => {
    const e = estado();
    const tt = totaisTrilha();
    const em = (filtros: Filtro[]) => ({ href: urlDe({ ...e, filtros, por: proxima(filtros), vista: null }), ir: () => irPara(filtros) });
    const passos: Degrau[] = [{ tipo: `Emendas ${e.ano}`, nome: "Todas as emendas", valor: primeira() ? "…" : moedaCurta(totalAno()), ...em([]) }];
    let antes = totalAno();
    trilha().forEach((t, i) => {
      const v = tt[i];
      const anterior = trilha()[i - 1];
      passos.push({
        tipo: DIMS[t.dim].rotulo, nome: t.nome, valor: v == null ? undefined : moedaCurta(v),
        fatia: v != null && antes > 0 ? Math.min(1, v / antes) : null, de: anterior ? DE[anterior.dim] : "das emendas do ano",
        ...em(t.filtros),
      });
      antes = v ?? 0;
    });
    return passos;
  });

  return (
    <div class="exp exp-emendas">
      {/* Em cima, o ano, que muda a ficha toda; os degraus ficam junto das vistas, mais abaixo (como no Explorer). */}
      <div class="exp-barra-topo">
        <div class="exp-controles">
          <label class="exp-ano">
            <span class="visually-hidden">Ano</span>
            <select onChange={(e) => mudar({ ano: Number(e.currentTarget.value) })}>
              <For each={[...props.anos].reverse()}>{(a) => <option value={a} selected={a === estado().ano}>{a}{a === anoCorrente ? " (até agora)" : ""}</option>}</For>
            </select>
          </label>
        </div>
      </div>

      <section class="exp-topo">
        <div class="exp-titulo">
          <span class="sobretitulo">{ultimo() ? DIMS[ultimo()!.dim].rotulo : "Emendas parlamentares pagas"}</span>
          {/* Nomes longos (entidades, comissões) com letra menor: cabem em duas linhas e não empurram o mapa. */}
          <h1 classList={{ "exp-h1-longo": (ultimo()?.nome.length ?? 0) > 28, "exp-h1-muito": (ultimo()?.nome.length ?? 0) > 60 }}>{ultimo()?.nome ?? `Todas as emendas de ${estado().ano}`}</h1>
          {/* A frase já ocupa o seu lugar enquanto o motor liga, com "…" no lugar dos números. */}
          <p class="exp-lede" classList={{ "exp-lede-espera": carregando() }}>
            <Show when={ultimo()} fallback={<>Foram pagos <strong class="marca">{primeira() ? "R$ … bilhões" : moedaExtenso(total())}</strong> em emendas em {estado().ano}{estado().ano === anoCorrente ? ", até agora" : ""}.</>}>
              <strong class="marca">{primeira() ? "R$ … milhões" : moedaExtenso(total())}</strong> pagos em {estado().ano}, {primeira() ? "…%" : pct(total() / Math.max(1, totalAno()))} de todas as emendas do ano.
            </Show>
          </p>
          {/* A linha do link para as emendas uma a uma existe em todo nível (vazia quando não há link): o título não sobe. */}
          <p class="exp-lede exp-detalhe"><Show when={detalhe()}>{(d) => <a href={d().href}><strong>{d().texto} →</strong></a>}</Show></p>
        </div>
        <figure class="exp-serie">
          <figcaption>Pago por ano{ultimo() ? `: ${ultimo()!.nome}` : ""}</figcaption>
          <Show when={!erro()}>
            <BarrasAno serie={serie()} metrica="realizado" anoSelecionado={estado().ano} anoCorrente={anoCorrente} altura={120} rotulos="extremos"
              rotuloMetrica="Pago" rotuloCorrente="até agora" onAno={(a) => mudar({ ano: a }, true)} />
          </Show>
        </figure>
      </section>

      {/* Os degraus logo acima das vistas: clicar no mapa ou na lista muda o degrau sem rolar a página. Aparecem já no
          início, só com "Todas as emendas", para o mapa não descer no primeiro clique. */}
      <div class="exp-degraus">
        <Degraus passos={degraus()} sempre dicaInicio="Clique num bloco do mapa para descer um nível"
          voltar={<Show when={ultimo()}><Voltar para={pai()} onClick={subir} /></Show>} />
      </div>

      <div class="exp-abas">
        <span class="muted">Dividir por</span>
        <div class="exp-abas-dims" role="tablist" aria-label="Dividir por">
          <For each={livres(estado().filtros)}>
            {(d) => <button type="button" role="tab" aria-selected={d === estado().por} onClick={() => mudar({ por: d })}>{DIMS[d].aba}</button>}
          </For>
        </div>
        <span class="exp-abas-espaco" />
        <div class="exp-vistas">
          <button type="button" aria-pressed={vista() === "mapa"} onClick={() => mudar({ vista: "mapa" })}>Mapa</button>
          <span aria-hidden="true">|</span>
          <button type="button" aria-pressed={vista() === "lista"} onClick={() => mudar({ vista: "lista" })}>Lista</button>
          <span aria-hidden="true">|</span>
          <button type="button" disabled={!itens()?.length} onClick={baixarCsv}>Baixar CSV</button>
        </div>
      </div>

      {/* Procurar na lista e o aviso dos 30 maiores numa linha de altura fixa, presente em todos os níveis (vazia quando a
          lista é curta): o mapa fica sempre no mesmo lugar, do início ao último degrau. */}
      <div class="exp-lista-barra">
        <Show when={lento()}><p class="exp-aviso" role="status"><strong>A conexão com os dados está lenta.</strong> Pode levar mais um minuto.</p></Show>
        <Show when={itens() ? itens()!.length > 12 : MAIS_DE_12.includes(estado().por!)}>
          <label class="exp-filtrar">
            <span class="visually-hidden">Procurar na lista{!itens() ? "" : ` de ${itens()!.length.toLocaleString("pt-BR")}`}</span>
            <input type="search" value={busca()} disabled={!itens()} onInput={(e) => { setBusca(e.currentTarget.value); if (e.currentTarget.value) mudar({ vista: "lista" }); }}
              placeholder={!itens() ? "Procurar na lista" : `Procurar entre ${itens()!.length.toLocaleString("pt-BR")}: ${estado().por === "autor" ? "um deputado ou uma comissão" : estado().por === "mun" ? "a sua cidade" : "um nome"}`} />
          </label>
        </Show>
        <Show when={itens() && vista() === "mapa" && !busca() && filtrados().length > MAX_MAPA}>
          <p class="exp-aviso">O mapa mostra os {MAX_MAPA} maiores de {filtrados().length.toLocaleString("pt-BR")}. <button type="button" class="link" onClick={() => mudar({ vista: "lista" })}>Ver a lista inteira</button></p>
        </Show>
      </div>

      <div class="exp-resultado" classList={{ "exp-ocupado": carregando() && !!itens(), "exp-ligando": !itens() }}>
        <Show when={itens()} fallback={
          <Show when={!erro()} fallback={
            <div class="exp-carregando" role="alert"><p>Não deu para carregar as emendas. A conexão pode ter falhado no meio do caminho.</p>
              <button type="button" class="botao" onClick={() => setTentativa(tentativa() + 1)}>Tentar de novo</button></div>
          }>
            <div class="exp-carregando" aria-busy="true"><p><strong>Preparando o motor de consulta…</strong></p><p class="muted">O motor roda no seu navegador e leva alguns segundos para ligar; enquanto você fica nesta página, cada clique é rápido.</p></div>
          </Show>
        }>
          <Show when={filtrados().length > 0} fallback={
            <div class="exp-carregando"><p>{busca() ? `Nada com “${busca()}” nesta lista.` : `Nenhuma emenda paga neste caminho em ${estado().ano}.`}</p>
              <Show when={!busca()}><button type="button" class="botao" onClick={() => irPara([])}>Voltar ao início</button></Show></div>
          }>
            <Show when={vista() === "mapa" && !busca()} fallback={
              <Tabela itens={filtrados()} metrica="realizado" total={Math.max(1, total())} rotulos={ROTULOS}
                rotuloNome={estado().por ? DIMS[estado().por!].rotulo : "Nome"} podeDescer={podeDescer()} onEscolher={descer} />
            }>
              <Treemap itens={noMapa()} metrica="realizado" total={Math.max(1, total())} rotulos={ROTULOS} podeDescer={podeDescer()} onEscolher={descer} />
            </Show>
          </Show>
        </Show>
      </div>

      <p class="exp-nota">
        <Show when={vista() === "mapa"}>Cada bloco é proporcional ao valor pago; clique para detalhar. </Show>
        Valores pagos no ano, inclusive emendas indicadas em anos anteriores, pelo lugar de quem recebeu. {anoCorrente}: até agora.
        {" "}{SAUDE_ATE_2024}{" "}
        Fonte: Controladoria-Geral da União, Portal da Transparência.
      </p>
    </div>
  );
}
