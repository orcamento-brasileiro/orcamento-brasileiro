"""A lista de contratos de cada prefeitura, para o aplicativo mostrar inteira:

    uv run --project ../pipeline python scripts/contratos.py <contratos-AAAA.parquet> <pasta>

O Parquet é o do explorador do site (pipeline/src/orcamento_pipeline/explorador_contratos.py). O portal publica textos com o nome de quem está doente,
acolhido ou recebe ajuda: esses viram um texto neutro (pessoas.py). Dos outros saem CPF, identidade, cartão do SUS, nascimento, telefone, e-mail, conta
de banco e número de processo na Justiça. O nome de quem foi contratado como pessoa também não vai. O programa para se sobrar algum. Sai um arquivo por cidade,
<pasta>/contratos/<ibge>.json: {ano, tipos, l: [[o que foi comprado, de quem, valor, mês, tipo, endereço no portal, ressalva]]}, do maior para o menor.
Ressalva (somadas): 1, o valor é um teto estimado (credenciamento); 2, quem recebeu é uma pessoa; 4, o valor publicado não pode estar certo e fica
fora da soma, pela mesma regra da página da cidade (motivo_fora, em pipeline/src/orcamento_pipeline/contratos.py). Estes vêm no fim da lista.

A página da cidade também mostra os maiores contratos, com o texto como foi publicado. <pasta>/do-site.json tem os mesmos textos já limpos, na mesma ordem,
e dados.mjs os põe no lugar antes de montar a página.
"""

import html
import json
import re
import sys
import unicodedata
from collections import Counter
from functools import cache
from itertools import groupby
from pathlib import Path

import duckdb

from orcamento_pipeline.contratos import CONFERIDOS, MUNICIPIOS, SAIDA as DO_SITE, motivo_fora
from pessoas import LIGA, Pessoas, plano
from sem_cpf import nome_sem_cpf, sem_contato, tem_contato, tem_cpf, texto_sem_cpf

SIGLAS = {"sus", "ubs", "upa", "psf", "esf", "cras", "creas", "caps", "samu", "emef", "emei", "cmei", "pnae", "fnde", "glp", "led", "ti", "epi", "epis", "me", "epp", "eireli", "s/a", "s.a", "s.a.", "sa", "cnpj", "gps", "tv", "uti", "apae", "mei"}
PEQUENAS = {"de", "da", "do", "das", "dos", "e", "em", "para", "a", "o", "as", "os", "com", "no", "na", "nos", "nas"}
ROMANO = re.compile(r"(ii|iii|iv|vi|vii|viii|ix)(-[a-z])?[,;:.)]?")


# O que é de uma pessoa e pode vir em qualquer texto.
_NUM = r"(?:\s*(?:civil|profissional|r\.g\.|(?:rg|sob|de|o|sus)\b))*(?:\s*n\.?\s?[º°ªo]?\.?)?[\s:.,º°}(-]*"
DADOS = {k: re.compile(r, re.I) for k, r in {
    # No formato de CPF sai mesmo quando os dígitos finais não conferem: é o CPF de alguém digitado errado. O tampado ("123.XXX.789-XX") também.
    "CPF": r"(?<![\d.])\d{3}\.\d{3}\.\d{3}-\d{2}(?!\d)|\bcpf\b(?:/mf)?" + _NUM + r"[\dx*]{3}[.\s]?[\dx*]{3}[.\s]?[\dx*]{3}[-\s.]{0,2}[\dx*]{2}(?![\dx*])",
    "identidade": r"(?:\bportador\w*(?:\(a\))?\s+d[aeo]s?\s+)?\b(?:(?:carteira|c[ée]dula|documento)\s+de\s+identidade|r\.?g\.?|identidade|cnh)(?!\w)" + _NUM
                  + r"(?:[a-z]{1,2}[-.\s]{0,2})?\d[\d.\s/x-]{4,}(?:[-–/(\s]*\b(?:ssp\w*|mex|sds|sesp|sjs|pc|detran|dgpc|iitep|ses|if?p)\b[\s/–-]*(?:[a-z]{2}\b)?\)?)?",
    "cartão do SUS": r"\b(?:cns|cart[ãa]o\s+(?:nacional\s+)?(?:do\s+|de\s+)?(?:sus|sa[úu]de))\b" + _NUM + r"\d[\d\s.-]{9,}",
    "nascimento": r"\b(?:nascid[oa]s?(?:\(a\))?(?:\s+em)?|(?:data\s+de\s+)?nascimento|d\.?n\.?|nasc\.?)[\s:]*\d{1,2}\s?[/.-]\s?\d{1,2}\s?[/.-]\s?\d{2,4}",
    "telefone": r"(?:(?:(?:tele)?fones?|\b(?:tel|cel(?:ular)?|whats\w*|zap|contatos?))\b[\s:.º°n-]*)*\(\s?0?\d{2}\s?\)\s*(?:9[\s.]?)?\d{4,5}[-\s.]{0,3}\d{4}(?!\d)"
                r"|(?:(?:(?:tele)?fones?|\b(?:tel|cel(?:ular)?|whats\w*|zap|contatos?))\b[\s:.º°n-]*)+(?:0?\d{2}[\s-]*)?(?:9[\s.]?)?\d{4,5}[-\s.]{0,3}\d{4}(?!\d)|(?<![\d./-])9\d{4}-\d{4}(?![\d/-])",
    "e-mail": r"(?:\be-?mail\b[\s:]*)?[\w.+-]+@[\w-]+(?:\.(?:com|gov|org|net|edu|br|[\w-]{2,20}?(?![\w-])))+",
    "processo na Justiça": r"(?:\bn\.?\s?[º°ªo]?\.?\s*)?(?<!\d)\d{7}[-\s.]{0,2}\d{2}\.?\s?20\d{2}\.?\s?\d\.?\s?\d{2}\.?\s?\d{4}(?!\d)(?:\s*/\s*[a-z]{2}\b)?",
    "endereço de casa": r"[,\s]*\bresidentes?\s+e\s+domiciliad\w+(?:\([oa]\))?\s+(?:n[oa]s?(?:\([oa]\))?|em|[àa])\s+(?:r\.|rua|av|pra[çc]a|trav|al\.|alameda|povoado|s[íi]tio|fazenda|estrada|rodovia|loteamento|bairro|quadra|distrito)(?:[^;]{0,200}?\bcep\b[^\d;]{0,6}[\d.-]+|[^,;]*(?:,\s*(?:n[º°.o]|s/n|\d|bairro|centro|cep|cidade|zona|munic)[^,;]*)*)",
}.items()}
# A conta pode ser da própria prefeitura: só sai do texto que fala de uma pessoa.
CONTA = re.compile(r"(?:\bbanco\b[^,;.]{0,30}[\s,;-]*)?\b(?:ag(?:[êe]ncia|\.)?|c\s?[./]\s?c\.?|conta(?:\s+(?:corrente|poupan[çc]a))?|pix)(?!\w)" + _NUM + r"\d[\d.x/-]{2,}(?:\s*-\s*[\dx]\b)?", re.I)
DE_PESSOA = re.compile(r"\bcpf\b|\bpix\b|favorecid|titular", re.I)
SOBRAS = re.compile(r"(?:[,\s]*\b(?:inscrit\w*(?:\(a\))?\s+n[oa]|portador\w*(?:\(a\))?\s+d[aeo]s?))?[,\s]*\bcpf\b(?:/mf)?" + _NUM + r"(?=[,;.)]|$)|[,\s]*\b(?:inscrit\w*(?:\(a\))?\s+n[oa]|portador\w*(?:\(a\))?\s+d[aeo]s?)\s*(?:e\s*)?(?=[,;.)]|$)", re.I)
# Sem nenhuma destas pistas não há o que tirar: são as buscas que custam.
PISTA = re.compile(r"\(\s?0?\d{2}\s?\)|9\d{4}-\d{4}|\d{7}|\d{3}\.\d{3}\.\d{3}-")
PISTAS = ("cpf", "rg", "r.g", "identidade", "cnh", "cns", "cart", "nasc", "dn", "d.n", "@", "tel", "fone", "cel", "whats", "zap", "contato", "domiciliad", "pix", "titular")
tirados: Counter[str] = Counter()


def arrumado(s: str) -> str:
    """Os sinais que sobraram em volta do que saiu."""
    for r, por in ((r"\(\W*\)|[“\"]\s*[”\"]", " "), (r"\s+", " "), (r"(?:\s*,(?:\s*e(?=\s*,))?)+(?=\s*,)|[\s:,]+(?=[.;)])|[\s:]+(?=,)", ""), (r"-(?:\s+-)+", "-")):
        s = re.sub(r, por, s)
    return s.strip(" ,;:–-")


# "AquisiÃ§Ã£o": o acento que o órgão enviou quebrado em duas letras. "MAÇÃ”", no fim da palavra, é só a aspa.
QUEBRADO = re.compile("[\u00c2-\u00f4](?:[\u0080-\u00bf\u0152\u0153\u0160\u0161\u0178\u017d\u017e\u0192\u02c6\u02dc\u2020-\u2026\u2030\u2039\u203a\u20ac\u2122]|[\u2013-\u201e](?=[^\\W\\d_]|[\u201c\u201d])){1,3}(?:(?<=\u20ac)[\u201c\u201d])?")


def acento_inteiro(m: re.Match[str]) -> str:
    try:
        return b"".join(c.encode("latin-1" if c < "\u0100" else "cp1252") for c in m[0]).decode("utf-8")
    except UnicodeError:
        return m[0]


def limpo(s: str | None) -> str:
    """Letra que veio como código ("&#807;") ou com o acento quebrado volta a ser letra, e o marcador sem desenho sai."""
    s = html.unescape(s or "")
    if (inteiro := QUEBRADO.sub(acento_inteiro, s)) != s:
        s = re.sub("\u00c3(?=\\s)", "\u00e0", inteiro)
    return re.sub(r"[\ue000-\uf8ff\U000f0000-\U0010ffff\x00-\x1f]+", " ", unicodedata.normalize("NFC", s))


def com_pista(s: str) -> bool:
    n = s.lower()
    return any(p in n for p in PISTAS) or PISTA.search(s) is not None


def sem_dados(s: str, pessoa: bool) -> str:
    if not pessoa and not com_pista(s):
        return texto_sem_cpf(s)
    antes = s
    for nome, r in [*DADOS.items(), *([("conta de banco", CONTA)] if pessoa or DE_PESSOA.search(s) else [])]:
        s, n = r.subn(" ", s)
        tirados[nome] += n > 0
    if (t := texto_sem_cpf(s)) != s.strip():
        tirados["CPF"] += 1
    return antes if t == antes.strip() else arrumado(SOBRAS.sub("", re.sub(r"\s+", " ", t)))


def sem_nome(s: str, quem: str, quem_e: Pessoas) -> str:
    """O nome de quem foi contratado como pessoa sai do texto: "da Sra. Fulana de Tal" vira "de uma pessoa"."""
    partes = re.findall("[a-z]+", plano(quem))
    if len(partes) < 2 or partes[0] not in (n := plano(s)):
        return s
    dele, out, i = {*partes[1:], *quem_e.gente}, [], 0
    for m in re.finditer(r"(?P<titulo>(?:\b(?:d|pel|a|)[oa]s?(?:\([oa]\))?\s+|\ba\s+)?\bs(?:r|ra|enhora?|rta)\b(?:\.?\(a\))?(?:[.ªº]+\s*|\s+))?\b" + partes[0] + r"\b", n):
        fim, resto = 0, m.end()
        while (p := re.compile(r"[\s.]+([a-z]+)").match(n, resto)) and (p[1] in LIGA or p[1] in dele or fim and quem_e._raro(p[1])):
            resto = p.end()
            if p[1] in partes[1:] and p[1] not in LIGA or fim and p[1] not in LIGA:
                fim = resto
        if not fim or m.start() < i:
            continue
        if artistico := re.compile(r"\s*[(“\"][^()\d“”\"]{2,60}[)”\"]").match(n, fim):
            fim = artistico.end()
        antes = s[max(0, m.start() - 25):m.start()]
        volta = [plano(x).strip(":(") for x in antes.split()[-2:]]
        sozinho = "uma pessoa" if volta and volta[-1] in ("com", "de", "por", "para", "a", "contratar") and not volta[0].startswith("aquisic") else ""
        # "contratação de Fulana" e "da Sra. Fulana" viram "de uma pessoa"; em "do artista Fulano" basta tirar o nome
        titulo = (m["titulo"] or "").lstrip()
        novo = ("de " if titulo[:2] in ("do", "da") else "por " if titulo[:3] == "pel" else "a " if titulo[:2] == "ao" else "") + "uma pessoa" if titulo[:1] in tuple("dpao") else sozinho
        out += [s[i:m.start()], novo.upper() if antes.upper() == antes and re.search("[A-Z]{3}", antes) else novo]
        i = fim
    return arrumado("".join([*out, s[i:]])) if out else s


def gritado(s: str) -> bool:
    return s == s.upper() and re.search(r"[A-ZÀ-Ú]{4}", s) is not None


def objeto(bruto: str) -> str:
    """"CONTRATAÇÃO DE EMPRESA PARA COLETA DE LIXO" vira "Contratação de empresa para coleta de lixo"."""
    s = re.sub(r"\s+", " ", re.sub(r"\s*¿\s*", " – ", bruto or "")).strip()
    if gritado(s):
        s = " ".join(p.upper() if re.sub(r"[,;:.()]", "", p) in SIGLAS or ROMANO.fullmatch(p) else p for p in s.lower().split(" "))
    return s[:1].upper() + s[1:]


def empresa(s: str) -> str:
    s = re.sub(r"\s+", " ", s or "").strip()
    if not gritado(s):
        return s
    return " ".join(p.upper() if p in SIGLAS else p if i and p in PEQUENAS else p[:1].upper() + p[1:] for i, p in enumerate(s.lower().split(" ")))


def pessoas(parquet: str) -> Pessoas:
    con = duckdb.connect()
    con.execute(f"CREATE VIEW c AS SELECT * FROM read_parquet('{parquet}') WHERE esfera = 'Prefeitura' AND ente <> ''")
    primeiros, sobrenomes = Counter(), Counter()
    for (nome,) in con.execute("SELECT DISTINCT fornecedor FROM c WHERE pessoa = 'PF'").fetchall():
        p = re.findall("[a-z]+", plano(nome or ""))
        if len(p) >= 2:
            primeiros[p[0]] += 1
            sobrenomes.update(p[1:])
    textos = dict(con.execute("SELECT p, count(*) FROM (SELECT unnest(list_distinct(regexp_extract_all(strip_accents(lower(objeto)), '[a-z]+'))) p "
                              "FROM (SELECT DISTINCT objeto FROM c)) GROUP BY p").fetchall())
    return Pessoas(primeiros, sobrenomes, textos, [x["nome"] for x in json.loads(MUNICIPIOS.read_text("utf-8"))["cidades"]])


def do_site(limpos: dict[tuple[str, str], tuple[str, bool]], texto_do) -> dict[str, dict[str, list]]:
    """Os textos e nomes de site/public/data/indicadores/contratos.json, limpos. O site corta o texto: o inteiro, da lista, diz melhor se fala de alguém."""
    def texto(ente: str, oque: str | None, quem: str | None) -> str:
        return (limpos.get((ente, comeco(oque))) or texto_do(oque or "", quem or "", not quem))[0]
    return {ente: {"maiores": [[texto(ente, o, q), q and empresa(nome_sem_cpf(limpo(q)))] for o, _, q, *_ in k.get("maiores") or []],
                   "foraMaiores": [texto(ente, x[0], None) for x in k.get("foraMaiores") or []],
                   "empresas": [empresa(nome_sem_cpf(limpo(x[0]))) for x in k.get("empresas") or []]}
            for ente, k in json.loads(DO_SITE.read_text("utf-8"))["mun"].items()}


def comeco(s: str | None) -> str:
    return re.sub(r"\s+", " ", s or "").strip()[:180]


def main(parquet: str, pasta: str) -> None:
    ano = int(re.search(r"(\d{4})", Path(parquet).name).group(1))
    saida = Path(pasta) / "contratos"
    saida.mkdir(parents=True, exist_ok=True)
    linhas = duckdb.connect().execute(
        "SELECT ente, id, tipo, pessoa, fornecedor, objeto, valor, month(data), year(data), teto FROM read_parquet(?) "
        "WHERE esfera = 'Prefeitura' AND ente <> '' ORDER BY ente, valor DESC, id", [parquet]).fetchall()
    gasto = {str(x["ibge"]): x["total"][0] for x in json.loads(MUNICIPIOS.read_text("utf-8"))["cidades"] if x.get("total")}
    conferidos = json.loads(CONFERIDOS.read_text("utf-8"))
    quem_e = pessoas(parquet)
    neutros: Counter[str] = Counter()

    @cache
    def lido(oque: str) -> tuple[str, bool]:
        s = re.sub(r"\s+", " ", limpo(oque)).strip()
        return s, quem_e.neutro(s) is not None

    @cache
    def pronto(s: str, pessoa: bool) -> str:
        s = objeto(sem_contato(sem_dados(s, pessoa)))
        if tem_cpf(s) or tem_contato(s) or com_pista(s) and any(r.search(s) for r in DADOS.values()):
            raise SystemExit(f"{ente}: sobrou o dado de uma pessoa em um contrato")
        return s

    @cache
    def texto_do(oque: str, quem: str, pessoa: bool) -> tuple[str, bool]:
        s, sobre_alguem = lido(oque)
        if neutro := sobre_alguem and quem_e.neutro(s, quem):
            return neutro, True
        final = pronto(sem_nome(s, quem, quem_e), True) if pessoa else pronto(s, False)
        if final != objeto(s) and quem_e.neutro(final, quem):
            raise SystemExit(f"{ente}: sobrou uma pessoa atendida em um contrato")
        return final, False

    cidades, limpos = 0, {}
    for ente, grupo in groupby(linhas, key=lambda r: r[0]):
        tipos: list[str] = []
        l = []
        for _, codigo, tipo, pessoa, quem, oque, valor, mes, quando, teto in grupo:
            if tipo not in tipos:
                tipos.append(tipo)
            conferido = conferidos.get(codigo)
            valor = (conferido or [None])[0] or valor   # o de hoje: o órgão pode ter corrigido
            fora = motivo_fora(codigo, valor, gasto.get(ente), conferido) is not None
            m = re.fullmatch(r"(\d{14})-\d-0*(\d+)/(\d{4})", codigo or "")
            texto, neutro = texto_do(oque or "", quem or "", pessoa == "PF")
            if neutro:
                neutros[texto] += 1
            if neutro or (ente, comeco(oque)) not in limpos:   # o mesmo texto em dois contratos: vale o cuidado maior
                limpos[ente, comeco(oque)] = texto, neutro
            l.append([texto, "" if pessoa == "PF" else empresa(nome_sem_cpf(limpo(quem))), round(valor), f"{mes}/{quando}" if mes else "", tipos.index(tipo), f"{m[1]}/{m[3]}/{m[2]}" if m else "", (1 if teto else 0) + (2 if pessoa == "PF" else 0) + (4 if fora else 0)])
        l.sort(key=lambda x: (x[6] >= 4, -x[2]))
        dado = json.dumps({"ano": ano, "tipos": tipos, "l": l}, ensure_ascii=False, separators=(",", ":"))
        if any(tem_cpf(q) or DADOS["CPF"].search(q) or nome_sem_cpf(q) != q for _, q, *_ in l):
            raise SystemExit(f"{ente}: sobrou o CPF ou o telefone de alguém no nome de uma empresa")
        (saida / f"{ente}.json").write_text(dado, "utf-8")
        cidades += 1
    (Path(pasta) / "do-site.json").write_text(json.dumps(do_site(limpos, texto_do), ensure_ascii=False, separators=(",", ":")), "utf-8")
    print(f"{cidades} cidades, {len(linhas)} contratos de {ano}")
    print("textos trocados:", sum(neutros.values()), dict(neutros.most_common()))
    print("tirado de outros textos:", dict(tirados.most_common()))


if __name__ == "__main__":
    main(*sys.argv[1:3])
