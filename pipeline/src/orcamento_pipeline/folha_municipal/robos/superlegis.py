"""Robô da "Folha de Pagamento Sintético" nos sites de Câmara da Superlegis, achado em 06/12/2026 no lote G2 na
Câmara de Tarumirim (MG): https://cmtarumirim.mg.gov.br/tce/folha-pagamento.

Sem captcha nem login. A lista (/tce/folha-pagamento?page=N, 12 por página) tem, para cada documento, a competência
"MM/AAAA" e o link do PDF (/media/camaras/<n>/transparencia/<n>/<hash>.pdf). O PDF ("Folha de Pagamento Sintético
(Modelo I)") tem uma linha por pessoa: matrícula, nome, função, grupo/nível/padrão, conta corrente, proventos,
descontos e líquido, com ponto antes dos centavos ("8.400.00"). O robô lê só as linhas de mandato (as outras contam
para o mês valer como publicado) e nunca guarda a conta corrente. O PDF repete linhas na virada de página; a
repetição sai pela matrícula.
"""

from __future__ import annotations

import html
import io
import re
import urllib.parse

from ._mensal import Sessao, percorrer

EMPRESAS = ("superlegis",)
_ITEM = re.compile(r'status-badge[^>]*>\s*(\d{2})/(\d{4})\s*</span>\s*<h3>\s*<a href="([^"]+\.pdf)"[^>]*>([^<]*)</a>')
_V = r"\d{1,3}(?:\.\d{3})*\.\d{2}"
_LINHA = re.compile(rf"^(\d+) (.+) \d+/\d+/\d+ .*?({_V}) ({_V}) ({_V})$")
_MANDATO = re.compile(r"^(.+?) ((?:VICE[- ]?)?PREFEIT[OA]|VEREADOR[A]?(?: PRESIDENTE)?|PRESIDENTE DA C[AÂ]MARA)$")


def valor(v: str) -> str:
    """"8.400.00" -> "8400.00"."""
    d = v.replace(".", "")
    return f"{d[:-2]}.{d[-2:]}"


def texto_pdf(dados: bytes) -> str:
    import pdfplumber
    with pdfplumber.open(io.BytesIO(dados)) as pdf:
        return "\n".join((p.extract_text() or "") for p in pdf.pages)


def itens(pagina: str, base: str) -> list[tuple[int, int, str]]:
    return [(int(a), int(m), urllib.parse.urljoin(base, html.unescape(u))) for m, a, u, titulo in _ITEM.findall(pagina)
            if "folha" in titulo.lower() and "13" not in titulo]


def ler(texto: str) -> list[dict]:
    out, vistos = [], set()
    for l in texto.splitlines():
        m = _LINHA.match(l.strip())
        if not m or m.group(1) in vistos:
            continue
        vistos.add(m.group(1))
        c = _MANDATO.match(m.group(2).strip())
        out.append({"nome": c.group(1), "cargo": c.group(2), "bruto": valor(m.group(3)), "liquido": valor(m.group(5))}
                   if c else {"nome": "", "cargo": ""})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, ler_pdf=texto_pdf) -> tuple[list, dict]:
    s = s or Sessao(pausa=0.8, tempo=60)
    link = (orgao.get("link") or "").strip()
    lista = link.split("?")[0]
    docs: list[tuple[int, int, str]] = []
    for n in range(1, 30):
        url = lista + (f"?page={n}" if n > 1 else "")
        st, _, corpo = s.pedir(url)
        if st >= 400:
            raise ConnectionError(f"{url}: {st}")
        novos = itens(corpo.decode("utf-8", "replace"), url)
        docs += novos
        if not novos or f"page={n + 1}" not in corpo.decode("utf-8", "replace"):
            break

    def buscar(ano, mes):
        regs = []
        for a, m, u in docs:
            if (a, m) == (ano, mes):
                st, _, corpo = s.pedir(u)
                if st >= 400:
                    raise ConnectionError(f"{u}: {st}")
                regs += ler(ler_pdf(corpo))
        return regs

    return percorrer(orgao, "superlegis", link, meses, buscar)
