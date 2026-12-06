"""Robô da "Folha de Pagamento" em PDF listada numa tabela do WordPress (JetEngine), achado em 06/12/2026 no lote G2
nas Câmaras de Caroebe (transparencia.camaracaroebe.rr.gov.br/servidores/) e Normandia
(transparencia.camaranormandia.rr.gov.br/servidores-2/), em Roraima.

Sem captcha nem login. A página tem uma tabela (`jet-dynamic-table`) com ano, mês, descrição e o link do PDF de
cada mês; o nome do arquivo não segue padrão (FolhadePagamento01-3.pdf, FolhadePagamento-JUNHO-1.pdf...), então o
link sai da tabela. As linhas com "13" na descrição (13º salário) ficam de fora.

O PDF é o relatório "Folha de Pagamento" do sistema da Fiorilli: para cada pessoa, a linha "<matrícula> <nome>
<admissão> <código> - <cargo>", as rubricas e, depois da linha "Base FGTS ... Proventos Descontos Líquido", os sete
valores; o bruto são os proventos e o líquido, o último valor.
"""

from __future__ import annotations

import html
import io
import re

from ..comum import sem_acento
from ._mensal import Sessao, percorrer

EMPRESAS = ("jet-folha-pdf",)
MESES = ["JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
         "NOVEMBRO", "DEZEMBRO"]
_LINHA_TAB = re.compile(r'<tr class="jet-dynamic-table__row[^"]*"[^>]*>(.*?)</tr>', re.S)
_COL = re.compile(r'col--([\w-]+)"[^>]*>(.*?)</td>', re.S)
_PDF = re.compile(r'href="([^"]+\.pdf)"', re.I)
_PESSOA = re.compile(r"^\d+-\d+ (.+?) \d{2}/\d{2}/\d{4} \d+ - (.+)$")
_V = r"-?\d{1,3}(?:\.\d{3})*,\d{2}"
_VALORES = re.compile(rf"^(?:{_V} ){{6}}{_V}$")


def texto_pdf(dados: bytes) -> str:
    import pdfplumber
    with pdfplumber.open(io.BytesIO(dados)) as pdf:
        return "\n".join((p.extract_text() or "") for p in pdf.pages)


def arquivos(pagina: str) -> dict[tuple[int, int], list[str]]:
    out: dict[tuple[int, int], list[str]] = {}
    for tr in _LINHA_TAB.findall(pagina):
        c = {k: v for k, v in _COL.findall(tr)}
        txt = {k: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", v))).strip() for k, v in c.items()}
        mes = sem_acento(txt.get("ms") or txt.get("mes") or "").upper()
        ano = txt.get("ano", "")
        pdf = _PDF.search(c.get("arquivo", ""))
        if not (ano.isdigit() and mes in MESES and pdf) or re.search(r"\b13", txt.get("descrio", "")):
            continue
        lista = out.setdefault((int(ano), MESES.index(mes) + 1), [])
        if pdf.group(1) not in lista:
            lista.append(html.unescape(pdf.group(1)))
    return out


def ler(texto: str) -> list[dict]:
    out, atual = [], None
    for l in texto.splitlines():
        l = l.strip()
        m = _PESSOA.match(l)
        if m:
            atual = {"nome": m.group(1).strip(), "cargo": m.group(2).strip()}
        elif atual and _VALORES.match(l):
            v = l.split()
            out.append(atual | {"bruto": v[4], "liquido": v[6]})
            atual = None
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, ler_pdf=texto_pdf) -> tuple[list, dict]:
    s = s or Sessao(pausa=0.8, tempo=60)
    link = (orgao.get("link") or "").strip()
    st, _, corpo = s.pedir(link)
    if st >= 400:
        raise ConnectionError(f"{link}: {st}")
    pdfs = arquivos(corpo.decode("utf-8", "replace"))

    def buscar(ano, mes):
        regs = []
        for url in pdfs.get((ano, mes), []):
            st, _, corpo = s.pedir(url)
            if st >= 400:
                raise ConnectionError(f"{url}: {st}")
            regs += ler(ler_pdf(corpo))
        return regs

    return percorrer(orgao, "jet-folha-pdf", link, meses, buscar)
