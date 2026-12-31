"""CPF nunca aparece em arquivo público: tirar o número dos textos e parar a geração se algum sobrar.

O nome de empresa do microempreendedor antigo termina com o CPF da pessoa ("FULANO DE TAL 12345678909"), e há quem
escreva o próprio CPF no texto de um contrato. Outros números também têm 11 dígitos (o registro de um CRAS, um processo)
e ficam: o que separa é a conta dos dois últimos dígitos, que só fecha num CPF (e, por acaso, em 1 de cada 100 dos outros).
"""

from __future__ import annotations

import copy
import csv
import gzip
import io
import json
import re
import zipfile
from collections.abc import Callable
from pathlib import Path

import duckdb

# Com ou sem pontos, traço, espaços e a palavra "CPF" antes. Com mais de um sinal entre os números ("123. 456.789 - 09"), só quando há sinal nos
# três lugares: "062025. 23085" são dois números. A vírgula antes dos dois últimos dígitos fica de fora: é dinheiro. O que vem depois de outro
# número com ponto é o meio de um código ("7.123.456.789-09"); depois de barra ou traço, não.
_ROTULO = r"\bcpf(?![a-z])[\s.:ºo-]*(?:n[\s.ºo°]*)?"
_SINAL = r"[\s./\-\u00ad\u2010-\u2015\u2212\u200b-\u200f\ufeff]"
_CPF = re.compile(r"(?i)[\s,;:-]*(?:" + _ROTULO + r")?(?<!\d)(?<!\d\.)(?:(\d{3})[.,\s]?(\d{3})[.,\s]?(\d{3})" + _SINAL + r"{0,3}(\d{2})"
                  r"|(\d{3})" + _SINAL + r"{1,3}(\d{3})" + _SINAL + r"{1,3}(\d{3})" + _SINAL + r"{1,3}(\d{2}))(?!\d)")
# Depois da palavra "CPF", de 9 a 12 dígitos já são o de alguém, cortado ou digitado errado. O CNPJ fica, e também o pregão, o processo e o
# convênio ("certificado digital e-CPF, pregão 90001/2026").
_PAPEL = r"\b(?:preg|proc|edital|contrat|conv[eê]n|empenho|dispensa|inexig|licita|protocolo|nota|(?:ata|arp|srp|sei|lei|nf)\b)|r\$"
_PERTO = re.compile(r"(?i)(?:[\s,;:-]*" + _ROTULO + r"|(\bcpf(?![a-z])(?:(?!" + _PAPEL + r")\D){0,30}?))(?<!\d)(?!\d{2}\W?\d{3}\W?\d{3}\W{0,3}\d{4}\W{0,3}\d{2}(?!\d))"
                    r"(?![\d.-]{1,15}/(?:19|20)\d{2}(?!\d))\d(?:\W{0,3}\d){8,11}(?!\d)")
# O mesmo, sem olhar em volta, para o DuckDB separar os candidatos.
_ENTRE = "[^0-9A-Za-z_]{0,3}"
_CANDIDATO = f"[0-9]{{3}}{_ENTRE}[0-9]{{3}}{_ENTRE}[0-9]{{3}}{_ENTRE}[0-9]{{2}}|(?i:cpf)[^0-9]{{0,40}}[0-9](?:{_ENTRE}[0-9]){{8}}"
_TALVEZ = re.compile(_CANDIDATO)
# Na ponta de um NOME, de 9 a 11 dígitos são o CPF, inteiro ou cortado; a raiz do CNPJ do microempreendedor novo ("12.345.678 FULANO") tem 8.
_PONTA = re.compile(r"^\W*\d(?:[\s./-]{0,3}\d){8,10}(?!\d)(?![\s./-]\d)[\s.-]*|[\s(-]*(?<!\d)(?<!\d[\s./-])\d(?:[\s./-]{0,3}\d){8,10}\)?(?=(?:[\s-]*(?:mei?|epp|ltda|eireli))?\W*$)", re.I)
_FONE = re.compile(r"[\s,-]*\b(?:(?:pix|tel(?:efone)?|fone|cel(?:ular)?|whats\w*|zap)\b[\s:.-]*)+\(?\d[\d\s()./-]{6,}", re.I)


def cpf_valido(d: str) -> bool:
    if len(d) != 11 or len(set(d)) == 1:
        return False
    return all((sum(int(d[i]) * (n + 1 - i) for i in range(n)) * 10) % 11 % 10 == int(d[n]) for n in (9, 10))


def _confere(m: re.Match) -> bool:
    return cpf_valido("".join(g for g in m.groups() if g))


def tem_cpf(s: str) -> bool:
    return _TALVEZ.search(s) is not None and (any(map(_confere, _CPF.finditer(s))) or _PERTO.search(s) is not None)


def texto_sem_cpf(s: str | None) -> str:
    """O texto sem CPF: sai o número de 9 a 12 dígitos escrito depois de "CPF" e o de 11 cujos dígitos verificadores conferem.
    Os outros (número de processo, de nota) ficam. O que sai daqui nunca tem_cpf."""
    s = (s or "").strip()
    while _TALVEZ.search(s):   # sem um número, o seguinte pode ficar perto da palavra "CPF"
        t = _CPF.sub(lambda m: "" if "cpf" in m[0].lower() or _confere(m) else m[0], s)
        t = _PERTO.sub(lambda m: m[1] or "", t).strip()
        if t == s:
            break
        s = t
    return s


def nome_sem_cpf(s: str | None) -> str:
    """O nome de uma pessoa ou empresa sem CPF, mesmo cortado, e sem telefone."""
    s = texto_sem_cpf(s)
    t = _PONTA.sub("", _FONE.sub(" ", s)).strip()
    return t if t == s else nome_sem_cpf(t)


def campo_sem_cpf(s: str) -> str:
    """O mesmo para um campo que deve ficar igual, até nos espaços, quando não há CPF nele."""
    if not _TALVEZ.search(s):
        return s
    t = texto_sem_cpf(s)
    return s if t == s.strip() else t


def limpar_json_gz(arquivo: Path, limpar_linha) -> bool:
    """Refaz um .json.gz (uma lista de linhas) com `limpar_linha` em cada uma; se nada muda, não toca no arquivo."""
    linhas = json.loads(gzip.decompress(arquivo.read_bytes()))
    limpas = [limpar_linha(r) for r in linhas]
    if limpas == linhas:
        return False
    tmp = arquivo.with_name(arquivo.name + ".tmp")
    tmp.write_bytes(gzip.compress(json.dumps(limpas, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), mtime=0))
    tmp.replace(arquivo)
    return True


def limpar_zip(arquivo: Path) -> int:
    """Tira o CPF dos campos dos CSV de um zip do Portal da Transparência (";", aspas em tudo, latin-1) e devolve
    quantas linhas mudaram. As outras ficam iguais, byte a byte; sem CPF nenhum, o arquivo não é tocado."""
    mudadas = 0
    novo = arquivo.with_name(arquivo.name + ".tmp")
    try:
        with zipfile.ZipFile(arquivo) as z, zipfile.ZipFile(novo, "w", zipfile.ZIP_DEFLATED) as saida:
            for info in z.infolist():
                if not info.filename.lower().endswith(".csv"):
                    saida.writestr(info, z.read(info))
                    continue
                with z.open(info) as f, saida.open(copy.copy(info), "w") as g:
                    lidas: list[str] = []   # as linhas do arquivo que formam o registro (um texto pode ter quebra de linha)

                    def linhas():
                        for linha in io.TextIOWrapper(f, encoding="latin-1", newline=""):
                            lidas.append(linha)
                            yield linha

                    for campos in csv.reader(linhas(), delimiter=";"):
                        bruto = "".join(lidas)
                        lidas.clear()
                        if _TALVEZ.search(bruto) and (limpos := [campo_sem_cpf(x) for x in campos]) != campos:
                            fim = bruto[len(bruto.rstrip("\r\n")):]
                            bruto = ";".join('"' + x.replace('"', '""') + '"' for x in limpos) + fim
                            mudadas += 1
                        g.write(bruto.encode("latin-1"))
        if mudadas:
            novo.replace(arquivo)
    finally:
        novo.unlink(missing_ok=True)
    return mudadas


def _parar(n: int, onde: str, oque: str) -> None:
    # Só a contagem: o registro da execução no GitHub é público.
    raise SystemExit(f"parei: {n} textos com {oque} em {onde}. Nenhum arquivo público pode ter; falta a limpeza (cpf.py, contatos.py) na geração.")


def conferir_parquet(*arquivos: Path, tem: Callable[[str], bool] = tem_cpf, candidato: str = _CANDIDATO, oque: str = "CPF") -> None:
    """Para o programa se alguma coluna de texto tem um CPF válido (ou o que `tem` procura; `candidato` é a peneira do DuckDB)."""
    con = duckdb.connect()
    for arq in arquivos:
        for coluna, tipo, *_ in con.execute(f"DESCRIBE SELECT * FROM read_parquet('{arq}')").fetchall():
            if tipo != "VARCHAR":
                continue
            textos = con.execute(f"""SELECT DISTINCT "{coluna}" FROM read_parquet('{arq}') WHERE regexp_matches("{coluna}", ?)""", [candidato]).fetchall()
            if n := sum(tem(t) for (t,) in textos):
                _parar(n, f"{Path(arq).name}, coluna {coluna}", oque)


def conferir_json(dados, nome: str, tem: Callable[[str], bool] = tem_cpf, oque: str = "CPF") -> None:
    """O mesmo para o que vai virar JSON: olha cada texto e cada chave (os números soltos são valores em reais)."""
    def textos(x):
        if isinstance(x, dict):
            for k, v in x.items():
                yield str(k)
                yield from textos(v)
        elif isinstance(x, (list, tuple)):
            for v in x:
                yield from textos(v)
        elif isinstance(x, str):
            yield x
    if n := sum(map(tem, textos(dados))):
        _parar(n, nome, oque)
