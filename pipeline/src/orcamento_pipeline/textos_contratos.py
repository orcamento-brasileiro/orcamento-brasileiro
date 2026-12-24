"""O texto de um contrato do PNCP sem quem é atendido e sem dado de pessoa: o filtro do site e do aplicativo.

O portal publica textos com o nome de quem está doente, foi acolhido ou recebe ajuda: esses viram um texto neutro (pessoas.py).
Dos outros saem CPF, identidade, cartão do SUS, nascimento, telefone, e-mail, conta de banco, número de processo na Justiça e
endereço de casa. O programa para se sobrar algum.

    limpador = Limpador(pessoas_da_tabela(con, "t", cidades))
    texto, neutro = limpador.texto(objeto, fornecedor, pessoa=True)
"""

from __future__ import annotations

import html
import json
import os
import re
import tempfile
import unicodedata
from collections import Counter, deque
from collections.abc import Iterable
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from itertools import chain
from pathlib import Path

import duckdb

from .cpf import nome_sem_cpf, tem_cpf, texto_sem_cpf
from .pessoas import LIGA, Pessoas, plano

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


def sem_dados(s: str, pessoa: bool, tirados: Counter[str] | None = None) -> str:
    """O texto sem os dados de pessoa. `pessoa`: quem foi contratado é uma pessoa, e a conta de banco é a dela."""
    if not pessoa and not com_pista(s):
        return texto_sem_cpf(s)
    antes, saiu = s, set()
    for nome, r in [*DADOS.items(), *([("conta de banco", CONTA)] if pessoa or DE_PESSOA.search(s) else [])]:
        s, n = r.subn(" ", s)
        if n:
            saiu.add(nome)
    if (t := texto_sem_cpf(s)) != s.strip():
        saiu.add("CPF")
    if tirados is not None:
        tirados.update(saiu)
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


def nome_limpo(s: str | None) -> str:
    """O nome de quem foi contratado, sem CPF (inteiro ou cortado) nem telefone; há quem ponha só o CPF no lugar do nome."""
    s = re.sub(r"\s+", " ", limpo(s)).strip()
    return nome_sem_cpf(s) or ("Nome não informado" if s else "")


def pessoas_da_tabela(con: duckdb.DuckDBPyConnection, tabela: str, cidades: Iterable[str]) -> Pessoas:
    """Os nomes de gente, tirados dos próprios contratos (colunas pessoa, fornecedor e objeto)."""
    primeiros, sobrenomes = Counter(), Counter()
    for (nome,) in con.execute(f"SELECT DISTINCT fornecedor FROM {tabela} WHERE pessoa = 'PF'").fetchall():
        p = re.findall("[a-z]+", plano(nome or ""))
        if len(p) >= 2:
            primeiros[p[0]] += 1
            sobrenomes.update(p[1:])
    textos = dict(con.execute("SELECT p, count(*) FROM (SELECT unnest(list_distinct(regexp_extract_all(strip_accents(lower(objeto)), '[a-z]+'))) p "
                              f"FROM (SELECT DISTINCT objeto FROM {tabela})) GROUP BY p").fetchall())
    return Pessoas(primeiros, sobrenomes, textos, cidades)


# Quem recebe a ajuda, e não quem vende: "ajuda de custo para tratamento fora do domicílio", "auxílio por vulnerabilidade", "auxílio-funeral".
OCULTO = "Pessoa física (nome não mostrado)"
_AJUDA = re.compile(r"\bauxilio[- ](?:(?:financeiro|eventual|de|por|em|para|a)\s+){0,3}(?:vulnerab|funer|natalidade|saude\b|moradia\b|doenca)|\bajuda de custo\b.{0,60}\b(?:tfd|tratamento|relatorio social|vulnerab)|\bbeneficios? eventua")
_COMPRA = re.compile(r"\b(?:loca[cd]|alugue|credencia|contrata|prestac|servicos?\b|fornecimento|aquisic|imove|medicos?\b|servidor|conselheir)")
# No aluguel, quem foi contratado é o dono da casa; só sai quando o texto diz que é a família dele que vai morar nela.
_FAMILIA = re.compile(r"\b(?:familia|beneficiari[oa])\b[^,;]{0,20}$")


def pessoas_dos_contratos(contratos: Iterable[tuple[str | None, str | None, str | None]], cidades: Iterable[str]) -> Pessoas:
    """O mesmo, de uma lista de (tipo de pessoa, quem foi contratado, texto)."""
    con = duckdb.connect()
    con.execute("CREATE TABLE t (pessoa VARCHAR, fornecedor VARCHAR, objeto VARCHAR)")
    with tempfile.TemporaryDirectory() as d:
        arq = Path(d) / "t.ndjson"
        with arq.open("w", encoding="utf-8") as f:
            f.writelines(json.dumps(c, ensure_ascii=False) + "\n" for c in contratos)
        if arq.stat().st_size:
            con.execute(f"INSERT INTO t SELECT j->>0, j->>1, j->>2 FROM read_ndjson_objects('{arq}') r(j)")
    return pessoas_da_tabela(con, "t", cidades)


class Limpador:
    """`tirados` conta em quantos textos saiu cada tipo de dado."""

    def __init__(self, quem_e: Pessoas):
        self.quem_e, self.tirados = quem_e, Counter()
        self._lido = lru_cache(200_000)(self._ler)
        self._sem_dados = lru_cache(200_000)(self._tirar)

    def _ler(self, oque: str) -> tuple[str, bool]:
        s = re.sub(r"\s+", " ", limpo(oque)).strip()
        return s, self.quem_e.neutro(s) is not None

    def _tirar(self, s: str, pessoa: bool) -> str:
        for _ in range(3):   # tirar um dado pode juntar os pedaços de outro
            s = sem_dados(s, pessoa, self.tirados)
            if not (tem_cpf(s) or com_pista(s) and any(r.search(s) for r in DADOS.values())):
                return s
        raise SystemExit("parei: sobrou o dado de uma pessoa no texto de um contrato")

    def fornecedor(self, oque: str | None, quem: str | None, pessoa: bool) -> str:
        """O nome de quem foi contratado, como pode ser publicado. Some o da pessoa que recebe a ajuda ou que cuida de alguém: ao lado
        de "Acolhimento de uma criança", o nome da família acolhedora diz onde a criança está."""
        nome = nome_limpo(quem)
        if not pessoa or not nome or nome == OCULTO:
            return nome
        s, sobre_alguem = self._lido(oque or "")
        n = plano(s)
        neutro = sobre_alguem and self.quem_e.neutro(s, quem or "")
        if neutro and neutro.startswith("Aluguel"):
            partes = re.findall("[a-z]+", plano(nome))
            esconde = len(partes) > 1 and any(_FAMILIA.search(n[:m.start()]) for m in re.finditer(rf"\b{partes[0]}\W+(?:\w+\W+){{0,3}}?{partes[-1]}\b", n))
        else:
            esconde = bool(neutro) or _AJUDA.search(n) is not None and not _COMPRA.search(n)
        return OCULTO if esconde else nome

    def texto(self, oque: str | None, quem: str | None, pessoa: bool, tirar_nome: bool = False) -> tuple[str, bool]:
        """O texto que pode ser publicado, e se ele foi trocado por um neutro. `quem` foi contratado; `tirar_nome`: quando é
        uma pessoa, o nome dela também sai do texto."""
        s, sobre_alguem = self._lido(oque or "")
        quem = quem or ""
        if neutro := sobre_alguem and self.quem_e.neutro(s, quem):
            return neutro, True
        final = self._sem_dados(sem_nome(s, quem, self.quem_e) if pessoa and tirar_nome else s, pessoa)
        # Sem o CPF no meio, o "Sr." e o nome ficam juntos, e aí dá para ver que o texto fala de quem é atendido.
        if final != s and (neutro := self.quem_e.neutro(final, quem)):
            return neutro, True
        return final, False


_limpador: Limpador   # o de cada processo
_LOTE = 20_000


def _comecar(quem_e: Pessoas) -> None:
    global _limpador
    _limpador = Limpador(quem_e)


def _limpar_lote(linhas: list[tuple]) -> tuple[list[tuple], Counter[str]]:
    """As linhas (pessoa, fornecedor, objeto, em quantos contratos) que mudam, com o texto e o nome novos, e as contas do que mudou."""
    mudaram, n, _limpador.tirados = [], Counter(), Counter()
    for pessoa, quem, oque, vezes in linhas:
        novo, neutro = _limpador.texto(oque, quem, pessoa == "PF")
        nome = _limpador.fornecedor(oque, quem, pessoa == "PF")
        if (novo, nome) != (oque, quem):
            mudaram.append((pessoa, quem, oque, novo, nome))
            n["texto trocado por um neutro"] += vezes * neutro
            n["texto limpo"] += vezes * (not neutro and novo != " ".join((oque or "").split()))
            n["nome escondido"] += vezes * (nome == OCULTO != quem)
            n["nome limpo"] += vezes * (nome not in (OCULTO, " ".join((quem or "").split())))
    return mudaram, n + Counter({f"{k} (textos)": v for k, v in _limpador.tirados.items()})


def limpar_tabela(con: duckdb.DuckDBPyConnection, tabela: str, cidades: Iterable[str], pasta: Path) -> Counter[str]:
    """Troca na própria tabela (colunas pessoa, fornecedor e objeto) os textos e os nomes que não podem ser publicados; `pasta` é
    temporária. Devolve quantos contratos mudaram, por motivo, e em quantos textos saiu cada tipo de dado."""
    quem_e, mudou, n = pessoas_da_tabela(con, tabela, cidades), pasta / "mudou.ndjson", Counter()
    # São mais de um milhão de textos por ano: aos poucos, e em até 4 processos.
    lidos = con.cursor().execute(f"SELECT pessoa, fornecedor, objeto, count(*) FROM {tabela} GROUP BY ALL")
    lotes = iter(lambda: lidos.fetchmany(_LOTE), [])
    with mudou.open("w", encoding="utf-8") as arq:
        def guardar(feito: tuple[list[tuple], Counter[str]]) -> None:
            arq.writelines(json.dumps(m, ensure_ascii=False) + "\n" for m in feito[0])
            n.update(feito[1])
        primeiro = next(lotes, [])
        if len(primeiro) < _LOTE:
            _comecar(quem_e)
            guardar(_limpar_lote(primeiro))
        else:
            with ProcessPoolExecutor(min(4, os.cpu_count() or 1), initializer=_comecar, initargs=(quem_e,)) as ex:
                fila = deque()
                for lote in chain([primeiro], lotes):
                    fila.append(ex.submit(_limpar_lote, lote))
                    if len(fila) >= 8:
                        guardar(fila.popleft().result())
                while fila:
                    guardar(fila.popleft().result())
    con.execute(f"CREATE TEMP TABLE mudou AS SELECT j->>0 AS pessoa, j->>1 AS fornecedor, j->>2 AS objeto, j->>3 AS novo, j->>4 AS nome FROM read_ndjson_objects('{mudou}') r(j)")
    con.execute(f"UPDATE {tabela} t SET objeto = m.novo, fornecedor = m.nome FROM mudou m "
                "WHERE t.objeto IS NOT DISTINCT FROM m.objeto AND t.fornecedor IS NOT DISTINCT FROM m.fornecedor AND t.pessoa IS NOT DISTINCT FROM m.pessoa")
    con.execute("DROP TABLE mudou")
    mudou.unlink()
    return +n
