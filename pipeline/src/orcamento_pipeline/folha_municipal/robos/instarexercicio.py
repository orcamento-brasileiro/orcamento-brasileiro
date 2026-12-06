"""Robô da remuneração mensal em PDF nas páginas de exercício do site da Instar da Prefeitura de Penápolis (SP), achado
em 06/12/2026 no lote G2 (`/portal/transparencia/503/exercicio-2026/`; o robô `instar` não acha a folha ali).

Sem captcha nem login. Cada ano tem uma página com id próprio (2026 = 503, 2025 = 479, ...), com links para os outros
anos (`/portal/transparencia/<id>/exercicio-<ano>/`) e um PDF por mês (`arquivos/transparencia_<mês>_<ano>_<n>.pdf`,
o mês às vezes com letras trocadas: "marCo", "_fevereiro").

O PDF ("REMUNERAÇÃO DOS SERVIDORES - SETEMBRO/2026") tem uma linha por pessoa: nome, cargo e sete valores (rem.
total, rem. fixa, férias/13º/eventual, redutor, dedução legal, outros descontos e rem. líquida). Nome e cargo vêm
juntos; o robô reconhece só os cargos de mandato no fim do texto (e não "CHEFE DE GABINETE DO PREFEITO MUNICIPAL"). O
bruto é a rem. total; o líquido, a rem. líquida. As outras linhas contam só para o mês valer como publicado.
"""

from __future__ import annotations

import io
import re
import urllib.parse

from ..comum import SemConsulta, sem_acento
from ._mensal import Sessao, percorrer

EMPRESAS = ("instar-exercicio",)
MESES = ["JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
         "NOVEMBRO", "DEZEMBRO"]
_ANO = re.compile(r"/portal/transparencia/(\d+)/exercicio-(\d{4})/")
_PDF = re.compile(r"arquivos/transparencia_+([A-Za-zçÇ]+)_(\d{4})_\d+\.pdf")
_V = r"-?\d{1,3}(?:\.\d{3})*,\d{2}"
_LINHA = re.compile(rf"^(.+?)((?: {_V}){{7}})$")
_MANDATO = re.compile(r"^(.+?) ((?:VICE[- ]?)?PREFEIT[OA](?: MUNICIPAL)?|VEREADOR[A]?(?: PRESIDENTE)?|"
                      r"PRESIDENTE DA C[AÂ]MARA)$")
_NAO_NOME = re.compile(r"\b(DO|DA|DE|AO|GABINETE|ASSESSOR\w*|SECRET\w*|CHEFE|DIRETOR\w*|COORDENADOR\w*)$")


def texto_pdf(dados: bytes) -> str:
    import pdfplumber
    with pdfplumber.open(io.BytesIO(dados)) as pdf:
        return "\n".join((p.extract_text() or "") for p in pdf.pages)


def ler(texto: str) -> list[dict]:
    out = []
    for l in texto.splitlines():
        m = _LINHA.match(l.strip())
        if not m:
            continue
        v = m.group(2).split()
        c = _MANDATO.match(m.group(1).strip())
        if not c or _NAO_NOME.search(c.group(1)):
            out.append({"nome": "", "cargo": ""})   # servidor: só conta o mês
            continue
        out.append({"nome": c.group(1).strip(), "cargo": c.group(2), "bruto": v[0], "liquido": v[6]})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, ler_pdf=texto_pdf) -> tuple[list, dict]:
    s = s or Sessao(pausa=0.8, tempo=60)
    link = (orgao.get("link") or "").strip()
    if not _ANO.search(link):
        raise SemConsulta(f"o link não é uma página de exercício do portal (/portal/transparencia/<id>/exercicio-<ano>/): {link}")
    st, _, corpo = s.pedir(link)
    if st >= 400:
        raise ConnectionError(f"{link}: {st}")
    anos = {int(a): urllib.parse.urljoin(link, f"/portal/transparencia/{i}/exercicio-{a}/")
            for i, a in _ANO.findall(corpo.decode("utf-8", "replace") + " " + link)}
    pdfs: dict[tuple[int, int], list[str]] = {}
    lidos: set[int] = set()

    def buscar(ano, mes):
        if ano not in lidos and ano in anos:
            lidos.add(ano)
            st, _, corpo = s.pedir(anos[ano])
            if st >= 400:
                raise ConnectionError(f"{anos[ano]}: {st}")
            for m in _PDF.finditer(corpo.decode("utf-8", "replace")):
                n = sem_acento(m.group(1)).upper()
                if n in MESES:
                    url = urllib.parse.urljoin(anos[ano], "/" + m.group(0))
                    lista = pdfs.setdefault((int(m.group(2)), MESES.index(n) + 1), [])
                    if url not in lista:
                        lista.append(url)
        regs = []
        for url in pdfs.get((ano, mes), []):
            st, _, corpo = s.pedir(url)
            if st >= 400:
                raise ConnectionError(f"{url}: {st}")
            regs += ler(ler_pdf(corpo))
        return regs

    return percorrer(orgao, "instar-exercicio", link, meses, buscar)
