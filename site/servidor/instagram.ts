/**
 * Busca de cidade pela DM do Instagram: a pessoa escreve o nome da cidade e recebe o link da página dela
 * e, se já houver, o Reel da série "Sua Cidade". Aqui fica o que não depende da Cloudflare (ler o aviso
 * da Meta, achar a cidade, montar a resposta); a função que recebe o aviso é functions/api/instagram.ts.
 * Como ligar: docs/dm-instagram.md.
 *
 * Este arquivo não importa nada, de propósito: assim o teste roda direto no Node
 * (`node --test servidor/`), sem montar o site.
 */

export const SITE = "https://orcamentobrasileiro.com.br";

/** Uma linha de /cidades/lista.json: [nome, UF, caminho, população, código do IBGE]. */
export type Item = [string, string, string, number, number];
export interface Cidade { nome: string; uf: string; caminho: string; pop: number; ibge: number; n: string }
export interface Indice { cidades: Cidade[]; porNome: Map<string, Cidade[]>; porIbge: Map<number, Cidade>; maiorNome: number }

/** Sem acento, sem maiúscula, sem apóstrofo; o resto da pontuação vira espaço. "D'Oeste" → "doeste". */
export const norm = (s: string) =>
  s.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase().replace(/['’`´]/g, "").replace(/[^a-z0-9]+/g, " ").trim();

const ESTADOS: Record<string, string> = {
  AC: "Acre", AL: "Alagoas", AP: "Amapá", AM: "Amazonas", BA: "Bahia", CE: "Ceará", DF: "Distrito Federal",
  ES: "Espírito Santo", GO: "Goiás", MA: "Maranhão", MT: "Mato Grosso", MS: "Mato Grosso do Sul", MG: "Minas Gerais",
  PA: "Pará", PB: "Paraíba", PR: "Paraná", PE: "Pernambuco", PI: "Piauí", RJ: "Rio de Janeiro",
  RN: "Rio Grande do Norte", RS: "Rio Grande do Sul", RO: "Rondônia", RR: "Roraima", SC: "Santa Catarina",
  SP: "São Paulo", SE: "Sergipe", TO: "Tocantins",
};
/** "sp" → SP, "sao paulo" → SP. */
const UF_DE = new Map<string, string>(Object.entries(ESTADOS).flatMap(([uf, nome]) => [[uf.toLowerCase(), uf], [norm(nome), uf]]));

/** Apelidos que muita gente usa no lugar do nome: [apelido, nome da cidade, UF]. */
const APELIDOS: [string, string, string][] = [
  ["rio", "rio de janeiro", "RJ"], ["bh", "belo horizonte", "MG"], ["sampa", "sao paulo", "SP"],
  ["floripa", "florianopolis", "SC"], ["poa", "porto alegre", "RS"],
];

export function montarIndice(itens: Item[]): Indice {
  const cidades: Cidade[] = itens.map(([nome, uf, caminho, pop, ibge]) => {
    const curto = nome.replace(" (Distrito Federal)", "");
    return { nome: curto, uf, caminho, pop, ibge, n: norm(curto) };
  });
  const porNome = new Map<string, Cidade[]>();
  const guardar = (chave: string, c: Cidade) => {
    const lista = porNome.get(chave);
    if (!lista) porNome.set(chave, [c]);
    else if (!lista.includes(c)) lista.push(c);
  };
  for (const c of cidades) {
    guardar(c.n, c);
    // "Pau D'Arco" também como "pau d arco", para quem troca o apóstrofo por espaço.
    if (/['’]/.test(c.nome)) guardar(norm(c.nome.replace(/['’]/g, " ")), c);
  }
  for (const [apelido, nome, uf] of APELIDOS) {
    const c = porNome.get(nome)?.find((x) => x.uf === uf);
    if (c) guardar(apelido, c);
  }
  for (const lista of porNome.values()) lista.sort((a, b) => b.pop - a.pop);
  const maiorNome = Math.max(1, ...[...porNome.keys()].map((k) => k.split(" ").length));
  return { cidades, porNome, porIbge: new Map(cidades.map((c) => [c.ibge, c])), maiorNome };
}

export type Achado =
  | { tipo: "uma"; cidade: Cidade; aproximada: boolean }
  | { tipo: "varias"; cidades: Cidade[]; total: number }
  /** A pessoa escreveu o nome de um estado, não de uma cidade. */
  | { tipo: "estado"; uf: string }
  /** Parecia o nome de uma cidade, mas não achamos. */
  | { tipo: "nenhuma" }
  /** "Oi", "quero ver minha cidade": a pessoa ainda não disse qual. */
  | { tipo: "saudacao" }
  /** Não é busca (elogio, pergunta, conversa): o robô fica quieto e uma pessoa responde. */
  | { tipo: "silencio" };

/** Palavras que costumam vir em volta do nome da cidade e não mudam a busca. */
const ENCHIMENTO = new Set(
  ("a o as os e de da do das dos em no na pra para por favor pfv pfvr pf quero queria gostaria ver saber ve minha meu " +
    "cidade municipio prefeitura video videos reel reels link site faz fazer faca fazem manda mandar mande envia enviar " +
    "tem teria voces vcs vc voce ai oi ola opa eai hey hello bom boa dia tarde noite sobre um uma me que qual como eh " +
    "moro sou aqui la tambem tb tbm busca buscar procurar dados conta contas gastos orcamento sua dela nome agora " +
    "proxima estado").split(" "),
);
const SAUDACAO = new Set("oi ola opa eai hey hello dia tarde noite cidade municipio video videos reel link quero queria gostaria manda mandar mande".split(" "));
/** Elogio, agradecimento ou conversa: se não vier o nome de uma cidade junto, não é com o robô. */
const CONVERSA = new Set(
  ("obrigado obrigada obg valeu vlw parabens otimo excelente trabalho conteudo amei adorei top show legal massa " +
    "incrivel perfil pagina kkk kkkk rs haha sim nao ok blz beleza porque pq quando onde quem quanto").split(" "),
);
/** Cidades de uma palavra só que também são palavra comum: no meio de uma frase, não contam. */
const COMUNS = new Set(
  ("esperanca planalto central colinas formosa extrema estrela vitoria saudades maravilha primavera liberdade socorro " +
    "paraiso tesouro alegria alvorada aurora progresso soledade trindade conquista prudente floresta fortaleza " +
    "pinheiro pinheiros palmeiras cachoeira cascavel diamante piedade planaltina princesa redencao varginha").split(" "),
);
const LIGA = new Set(["de", "do", "da", "no", "na", "em", "estado"]);

/** A UF escrita logo depois do nome ("campinas sp", "bonito no para", "natal rio grande do norte"). */
function ufDepois(t: string[], i: number): { uf: string; ate: number } | null {
  for (const pulo of [0, 1, 2]) {
    if (pulo && !LIGA.has(t[i + pulo - 1] ?? "")) break;
    for (let n = 4; n >= 1; n--) {
      const uf = UF_DE.get(t.slice(i + pulo, i + pulo + n).join(" "));
      if (uf && i + pulo + n <= t.length) return { uf, ate: i + pulo + n };
    }
  }
  return null;
}

function distancia(a: string, b: string, teto: number): number {
  if (Math.abs(a.length - b.length) > teto) return teto + 1;
  let antes = Array.from({ length: b.length + 1 }, (_, j) => j);
  for (let i = 1; i <= a.length; i++) {
    const linha = [i];
    let menor = i;
    for (let j = 1; j <= b.length; j++) {
      linha[j] = Math.min(antes[j] + 1, linha[j - 1] + 1, antes[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
      if (linha[j] < menor) menor = linha[j];
    }
    if (menor > teto) return teto + 1;
    antes = linha;
  }
  return antes[b.length];
}

const MOSTRAR = 5;
const varias = (cs: Cidade[]): Achado => ({ tipo: "varias", cidades: cs.slice(0, MOSTRAR), total: cs.length });

/** Erro de digitação ("campnas", "sao jose dos canpos"): os nomes mais parecidos, se algum for parecido o bastante. */
function parecidas(q: string, base: Cidade[]): Cidade[] {
  const teto = q.length <= 5 ? 1 : q.length <= 11 ? 2 : 3;
  let menor = teto + 1;
  let perto: Cidade[] = [];
  for (const c of base) {
    const d = distancia(q, c.n, Math.min(teto, menor));
    if (d < menor) { menor = d; perto = [c]; } else if (d === menor && d <= teto) perto.push(c);
  }
  return perto.sort((a, b) => b.pop - a.pop);
}

/** O que a pessoa quis dizer com a mensagem. Na dúvida entre responder errado e calar, cala. */
export function buscar(texto: string, ix: Indice): Achado {
  const t = norm(texto).split(" ").filter(Boolean);
  if (!t.length) return { tipo: "silencio" };

  // A mensagem sem as palavras de enchimento das pontas ("quero ver … por favor"). As do meio ficam: "de" e
  // "dos" fazem parte do nome de muita cidade.
  let de = 0;
  let ate = t.length;
  while (de < ate && ENCHIMENTO.has(t[de])) de++;
  while (ate > de && ENCHIMENTO.has(t[ate - 1])) ate--;
  let miolo = t.slice(de, ate);
  // Tem cara de busca: curta, sem pergunta e sem conversa.
  const curta = miolo.length <= 6 && t.length <= 9 && !texto.includes("?") && !t.some((p) => CONVERSA.has(p));

  // O estado escrito por extenso e mais nada ("Rio Grande do Sul"). São Paulo e Rio de Janeiro são a capital.
  const soEstado = miolo.length && miolo.join(" ").length > 2 ? UF_DE.get(miolo.join(" ")) : undefined;
  if (soEstado && !ix.porNome.get(miolo.join(" "))?.some((c) => c.pop >= 500_000)) return { tipo: "estado", uf: soEstado };

  // 1) O nome inteiro de uma cidade em algum trecho da mensagem. Entre os trechos que batem, vale primeiro o
  //    que vem seguido do estado ("campinas são paulo" é Campinas, não São Paulo), depois o mais comprido
  //    ("são josé dos campos", não "são josé"), depois o que vem antes.
  type Trecho = { cidades: Cidade[]; i: number; n: number; uf: string | null; fim: number };
  let melhor: Trecho | null = null;
  for (let n = Math.min(ix.maiorNome, t.length); n >= 1; n--) {
    for (let i = 0; i + n <= t.length; i++) {
      const nomes = ix.porNome.get(t.slice(i, i + n).join(" "));
      if (!nomes) continue;
      const dica = ufDepois(t, i + n);
      const doEstado = dica ? nomes.filter((c) => c.uf === dica.uf) : [];
      const tr: Trecho = doEstado.length
        ? { cidades: doEstado, i, n, uf: dica!.uf, fim: dica!.ate }
        : { cidades: nomes, i, n, uf: null, fim: i + n };
      if (!melhor || Number(!!tr.uf) > Number(!!melhor.uf) || (!!tr.uf === !!melhor.uf && tr.n > melhor.n)) melhor = tr;
    }
  }

  // O estado no fim ("itapetiniga sp") vira filtro do que vem a seguir.
  let uf: string | null = null;
  for (let n = Math.min(4, miolo.length - 1); n >= 1 && !uf; n--) {
    const achou = UF_DE.get(miolo.slice(-n).join(" "));
    if (achou) { uf = achou; miolo = miolo.slice(0, -n); }
  }
  const base = uf ? ix.cidades.filter((c) => c.uf === uf) : ix.cidades;
  const q = miolo.join(" ");

  if (melhor) {
    const m = melhor;
    const exato: Achado = m.cidades.length === 1 ? { tipo: "uma", cidade: m.cidades[0], aproximada: false } : varias(m.cidades);
    const sobra = t.filter((p, k) => (k < m.i || k >= m.fim) && !ENCHIMENTO.has(p));
    const nome = t.slice(m.i, m.i + m.n).join(" ");
    // "Feliz Natal" é cidade do Mato Grosso; sem o estado, em dezembro, é só um cumprimento.
    if (nome === "feliz natal" && !m.uf) return { tipo: "silencio" };
    if (!sobra.length) return exato;
    // Sobrou palavra: no meio de uma frase, só vale nome que dificilmente é outra coisa.
    if (m.uf || m.n >= 2 || (nome.length >= 7 && !COMUNS.has(nome))) {
      // …a não ser que a mensagem inteira seja um nome maior com erro de digitação: "são josé dos canpos"
      // não é São José.
      const maior = curta ? parecidas(q, base).filter((c) => c.n.length > nome.length) : [];
      return maior.length === 1 ? { tipo: "uma", cidade: maior[0], aproximada: true } : exato;
    }
    // "Bonito lugar": tem nome de cidade, mas não dá para saber se é dela que a pessoa fala.
    return { tipo: "silencio" };
  }

  // 2) Sem nome exato.
  if (!miolo.length) return t.some((p) => SAUDACAO.has(p)) ? { tipo: "saudacao" } : { tipo: "silencio" };
  if (!curta) return { tipo: "silencio" };

  // Um pedaço do nome ("itapetin", "são josé do rio"), como na busca de /cidades/.
  const termos = miolo.filter((p) => p.length >= 3);
  if (termos.length) {
    const parte = base
      .filter((c) => termos.every((p) => c.n.includes(p)))
      .sort((a, b) => Number(!a.n.startsWith(q)) - Number(!b.n.startsWith(q)) || b.pop - a.pop);
    if (parte.length === 1) return { tipo: "uma", cidade: parte[0], aproximada: true };
    if (parte.length > 1) return varias(parte);
  }

  const perto = parecidas(q, base);
  if (perto.length === 1) return { tipo: "uma", cidade: perto[0], aproximada: true };
  if (perto.length > 1) return varias(perto);
  // "Não achei" só para quem escreveu pouco: frase mais longa que não deu em cidade é conversa.
  return miolo.length <= 3 ? { tipo: "nenhuma" } : { tipo: "silencio" };
}

// ---------------------------------------------------------------------------------------------------------
// A resposta

/** social/sua-cidade/videos.json: código do IBGE (7 dígitos) → Reel. */
export type Videos = Record<string, { instagram?: string }>;
export interface Botao { content_type: "text"; title: string; payload: string }
/** O corpo de `message` na API de mensagens da Meta. */
export interface Mensagem { text: string; quick_replies?: Botao[] }

const REEL = /^https:\/\/www\.instagram\.com\/reel\/[A-Za-z0-9_-]{5,40}\/$/;
/** O botão de resposta rápida leva o código do IBGE; o título cabe em 20 letras. */
const PAYLOAD = /^mun-(\d{1,7})$/;
function botao(c: Cidade): Botao {
  const cabe = 20 - 1 - c.uf.length;
  const nome = c.nome.length > cabe ? `${c.nome.slice(0, cabe - 1)}…` : c.nome;
  return { content_type: "text", title: `${nome} ${c.uf}`, payload: `mun-${c.ibge}` };
}

/** Brasília aparece na lista com o código do Distrito Federal (53); o vídeo está no código da cidade. */
const chaveVideo = (c: Cidade) => (c.ibge === 53 ? "5300108" : String(c.ibge));

export function responder(a: Achado, videos: Videos): Mensagem[] {
  switch (a.tipo) {
    case "uma": {
      const c = a.cidade;
      const msgs: Mensagem[] = [{
        text: [
          a.aproximada ? `Achei ${c.nome} (${c.uf}). Se não era essa, escreva o nome com o estado.` : `${c.nome} (${c.uf})`,
          "Para onde vai o dinheiro da prefeitura:",
          `${SITE}${c.caminho}/prefeitura/`,
        ].join("\n"),
      }];
      const reel = videos[chaveVideo(c)]?.instagram;
      if (reel && REEL.test(reel)) msgs.push({ text: `O vídeo de ${c.nome}:\n${reel}` });
      return msgs;
    }
    case "varias": {
      const nomes = a.cidades.map((c) => `${c.nome} ${c.uf}`).join(", ");
      const text = a.total > a.cidades.length
        ? `Achei ${a.total} cidades com esse nome. As maiores: ${nomes}.\nQual é a sua? Escreva o nome com o estado, por exemplo: ${a.cidades[0].nome} ${a.cidades[0].uf}`
        : `Tem mais de uma cidade com esse nome: ${nomes}.\nQual é a sua?`;
      return [{ text, quick_replies: a.cidades.map(botao) }];
    }
    case "estado":
      return [{ text: `${ESTADOS[a.uf]} é um estado. As contas do governo dele:\n${SITE}/estados/${a.uf.toLowerCase()}/governo/\nPara ver uma cidade, escreva o nome dela.` }];
    case "nenhuma":
      return [{ text: `Não achei nenhuma cidade com esse nome. Confira como se escreve, com ou sem acento, ou procure aqui:\n${SITE}/cidades/` }];
    case "saudacao":
      return [{ text: "Oi! Escreva o nome da sua cidade e eu mando o link das contas dela. Por exemplo: Campinas SP\n(Esta resposta é automática.)" }];
    case "silencio":
      return [];
  }
}

// ---------------------------------------------------------------------------------------------------------
// O aviso da Meta

/** Uma mensagem recebida: a nossa conta que recebeu, quem mandou (o id que a Meta dá à pessoa nesta conta) e o que escreveu. */
export interface Recebida { conta: string; de: string; texto: string; botao: string | null; mid: string }

/**
 * As mensagens de texto de um aviso do Instagram. Ficam de fora as que nós mesmos mandamos (is_echo, senão o
 * robô responderia a si mesmo), as apagadas, as respostas a story e as que só têm figurinha, foto ou áudio.
 */
export function lerAviso(corpo: unknown): Recebida[] {
  const doc = corpo as { object?: unknown; entry?: unknown };
  if (doc?.object !== "instagram" || !Array.isArray(doc.entry)) return [];
  const saida: Recebida[] = [];
  type Mensageiro = { sender?: { id?: unknown }; message?: Record<string, unknown> };
  for (const e of doc.entry as { id?: unknown; messaging?: unknown; changes?: unknown }[]) {
    const conta = typeof e?.id === "string" && /^\d{5,25}$/.test(e.id) ? e.id : "";
    // Conforme o tipo de app, a Meta manda a mensagem em `messaging` ou em `changes`, com field "messages".
    const itens: Mensageiro[] = [
      ...(Array.isArray(e?.messaging) ? (e.messaging as Mensageiro[]) : []),
      ...(Array.isArray(e?.changes) ? (e.changes as { field?: unknown; value?: Mensageiro }[]).filter((c) => c?.field === "messages").map((c) => c.value ?? {}) : []),
    ];
    for (const m of itens) {
      const msg = m?.message;
      const de = m?.sender?.id;
      if (!msg || typeof de !== "string" || !/^\d{5,25}$/.test(de) || de === conta) continue;
      if (msg.is_echo || msg.is_deleted || msg.is_unsupported || (msg.reply_to as { story?: unknown } | undefined)?.story) continue;
      if (typeof msg.text !== "string" || !msg.text.trim()) continue;
      const payload = (msg.quick_reply as { payload?: unknown } | undefined)?.payload;
      saida.push({
        conta,
        de,
        texto: msg.text.slice(0, 300),
        botao: typeof payload === "string" && PAYLOAD.test(payload) ? payload : null,
        mid: typeof msg.mid === "string" ? msg.mid : "",
      });
    }
  }
  return saida;
}

/** A resposta a uma mensagem: pelo botão que a pessoa tocou, se houver, ou pelo que escreveu. */
export function atender(m: Recebida, ix: Indice, videos: Videos): Mensagem[] {
  const ibge = m.botao ? Number(PAYLOAD.exec(m.botao)![1]) : NaN;
  const cidade = ix.porIbge.get(ibge);
  return responder(cidade ? { tipo: "uma", cidade, aproximada: false } : buscar(m.texto, ix), videos);
}

/**
 * Confere que o aviso veio da Meta: o cabeçalho X-Hub-Signature-256 traz "sha256=" e o HMAC do corpo, feito
 * com o segredo do app. A comparação é a do próprio crypto.subtle.verify, que não vaza tempo.
 */
export async function assinaturaConfere(segredo: string, corpo: ArrayBuffer, cabecalho: string | null): Promise<boolean> {
  const hex = /^sha256=([0-9a-f]{64})$/i.exec(cabecalho ?? "")?.[1];
  if (!segredo || !hex) return false;
  const assinatura = new Uint8Array(hex.match(/../g)!.map((b) => parseInt(b, 16)));
  const chave = await crypto.subtle.importKey("raw", new TextEncoder().encode(segredo), { name: "HMAC", hash: "SHA-256" }, false, ["verify"]);
  return crypto.subtle.verify("HMAC", chave, assinatura, corpo);
}
