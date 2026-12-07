"""Robô da folha analítica em PDF listada nas "categorias" do site da Câmara de São Luiz (RR), achado em 06/12/2026
no lote G2: https://camara.saoluiz.rr.gov.br/categoria/9?sub=52 ("Remuneração dos Servidores Detalhada").

Sem captcha nem login. A lista é paginada (&page=N, 10 por página) e cada linha da tabela tem ano, mês, título,
categoria, data e o PDF (/storage/uploads/<hash>.pdf, no botão "Baixar"). O robô fica com a primeira folha de cada
mês cujo título tem "FOLHA" e não é de 13º nem complementar.

O PDF é o mesmo relatório "Folha de Pagamento" da Fiorilli das Câmaras de Caroebe e Normandia; a leitura é a do
robô `jetfolhapdf`. Em 06/12/2026 a última folha publicada era 12/2025.
"""

from __future__ import annotations

import html
import re

from ..comum import sem_acento
from ._mensal import Sessao, percorrer
from .jetfolhapdf import ler, texto_pdf

EMPRESAS = ("categoria-folha",)
MESES = ["JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
         "NOVEMBRO", "DEZEMBRO"]
_LINHA = re.compile(r"<tr[^>]*>\s*<td[^>]*>\s*(\d{4})\s*</td>\s*<td[^>]*>\s*([^<]+?)\s*</td>\s*<td[^>]*>\s*([^<]*?)\s*"
                    r"</td>(.*?)</tr>", re.S)
_PDF = re.compile(r'href="([^"]+\.pdf)"[^>]*\bdownload', re.I)


def itens(pagina: str) -> dict[tuple[int, int], str]:
    out = {}
    for ano, mes, titulo, resto in _LINHA.findall(pagina):
        m, t = sem_acento(html.unescape(mes)).upper(), sem_acento(html.unescape(titulo)).upper()
        pdf = _PDF.search(resto)
        if m in MESES and pdf and "FOLHA" in t and not re.search(r"13|COMPLEMENTAR|FERIAS", t):
            out.setdefault((int(ano), MESES.index(m) + 1), html.unescape(pdf.group(1)))
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, ler_pdf=texto_pdf) -> tuple[list, dict]:
    s = s or Sessao(pausa=0.8, tempo=60)
    link = (orgao.get("link") or "").strip()
    docs: dict[tuple[int, int], str] = {}
    for n in range(1, 30):
        url = link + (f"&page={n}" if n > 1 else "")
        st, _, corpo = s.pedir(url)
        if st >= 400:
            raise ConnectionError(f"{url}: {st}")
        pag = corpo.decode("utf-8", "replace")
        for k, v in itens(pag).items():
            docs.setdefault(k, v)
        if f"page={n + 1}" not in pag:
            break

    def buscar(ano, mes):
        url = docs.get((ano, mes))
        if not url:
            return []
        st, _, corpo = s.pedir(url)
        if st >= 400:
            raise ConnectionError(f"{url}: {st}")
        return ler(ler_pdf(corpo))

    return percorrer(orgao, "categoria-folha", link, meses, buscar)
