"""Robô do "Analítico da Folha de Pagamento" (sistema Titanium) publicado no Google Drive pela Prefeitura de
Seritinga (MG), achado em 06/12/2026 no lote G2.

Sem captcha nem login. A página de cada ano (/index.php/transparencia/departamento-pessoal/<ano>) tem uma tabela
"Folha de pagamento <mês>" com o link do PDF no Google Drive (drive.google.com/file/d/<id>/view); o robô baixa pelo
endereço de download direto do Drive (uc?export=download&id=<id>). A consulta da Siplan da Prefeitura está vazia.

O PDF tem um bloco por pessoa: "FUNCIONÁRIO: <matrícula> - <nome> - <cargo> ( Admissao:dd/mm/aaaa )", as rubricas
(que podem trazer pensão e empréstimos: o robô não as lê) e "TOTAL DE PROV. x TOTAL DE DESC. y A RECEBER z". O bruto
são os proventos e o líquido, o "a receber".
"""

from __future__ import annotations

import html
import io
import re

from ..comum import sem_acento
from ._mensal import Sessao, percorrer

EMPRESAS = ("titanium-drive",)
MESES = ["JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
         "NOVEMBRO", "DEZEMBRO"]
_ANO = re.compile(r"/(\d{4})/?$")
_LINK = re.compile(r"<a[^>]+href='(https://drive\.google\.com/file/d/([\w-]+)/[^']*)'[^>]*>\s*Folha de pagamento\s+"
                   r"([^<]+?)\s*</a>", re.I)
_PESSOA = re.compile(r"^FUNCION[ÁA]RIO:\s*\d+\s+-\s+(.+?)\s+-\s+(.+?)\s*\(\s*Admiss")
_TOTAL = re.compile(r"TOTAL DE PROV\.\s*([\d.,]+)\s+TOTAL DE DESC\.\s*[\d.,]+\s+A RECEBER\s*(-?[\d.,]+)")


def texto_pdf(dados: bytes) -> str:
    import pdfplumber
    with pdfplumber.open(io.BytesIO(dados)) as pdf:
        return "\n".join((p.extract_text() or "") for p in pdf.pages)


def arquivos(pagina: str) -> dict[int, str]:
    """Mês -> endereço de download do Drive; só as linhas "Folha de pagamento <mês>" (sem 13º nem férias)."""
    out = {}
    for _, ident, rotulo in _LINK.findall(pagina):
        mes = sem_acento(html.unescape(rotulo)).upper().strip()
        if mes in MESES:
            out.setdefault(MESES.index(mes) + 1, f"https://drive.google.com/uc?export=download&id={ident}")
    return out


def ler(texto: str) -> list[dict]:
    out, atual = [], None
    for l in texto.splitlines():
        m = _PESSOA.match(l.strip())
        if m:
            atual = {"nome": m.group(1).strip(), "cargo": m.group(2).strip()}
            continue
        t = _TOTAL.search(l)
        if t and atual:
            out.append(atual | {"bruto": t.group(1), "liquido": t.group(2)})
            atual = None
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, ler_pdf=texto_pdf) -> tuple[list, dict]:
    s = s or Sessao(pausa=0.8, tempo=90)
    link = (orgao.get("link") or "").strip()
    if not _ANO.search(link):
        raise ConnectionError(f"o link não termina no ano (/departamento-pessoal/<ano>): {link}")
    por_ano: dict[int, dict[int, str]] = {}

    def buscar(ano, mes):
        if ano not in por_ano:
            url = _ANO.sub(f"/{ano}", link)
            st, _, corpo = s.pedir(url)
            if st == 404:
                por_ano[ano] = {}
            elif st >= 400:
                raise ConnectionError(f"{url}: {st}")
            else:
                por_ano[ano] = arquivos(corpo.decode("utf-8", "replace"))
        url = por_ano[ano].get(mes)
        if not url:
            return []
        st, ctype, corpo = s.pedir(url)
        if st >= 400 or not corpo.startswith(b"%PDF"):
            raise ConnectionError(f"{url}: {st} {ctype} (o Drive não devolveu o PDF)")
        return ler(ler_pdf(corpo))

    return percorrer(orgao, "titanium-drive", link, meses, buscar)
