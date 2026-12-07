"""Robô das Câmaras que publicam a folha como anexos PDF de um "documento" no site
(`/documento?tipo=<tipo>` → `/documento/ver/<id>/anexos`). Achado em 05/12/2026 na Câmara de Santa Luzia/MG
(cmsantaluzia.mg.gov.br/documento?tipo=29). Sem captcha nem login. O fornecedor do site não aparece na página.

1. A lista do tipo traz um documento por ano, com o ano como título ("2026", "2025"); anos mais antigos vêm com
   outros títulos e ficam de fora.
2. A página `anexos` do documento lista os PDFs do ano, dois por mês ("NOVEMBRO COMISSIONADOS",
   "NOVEMBRO EFETIVOS"). Às vezes o mesmo mês sai duas vezes (uma digitalizada, sem texto) e o título nem sempre
   bate com o arquivo; por isso o robô abre os PDFs do mês, primeiro os de comissionados e os mais novos, e para no
   primeiro cujo cabeçalho ("FOLHA DE PAGAMENTO - MM/AAAA") é do mês e que tem os vereadores.
3. O PDF (feito pela contabilidade da Câmara) separa a folha por lotação. Em "001 - CORPO LEGISLATIVO" ficam as
   seções "002 - PRESIDENTE" e "001 - VEREADORES", com uma linha por pessoa: matrícula, CPF mascarado, nome,
   cargo, código, situação e "Salário". O robô lê só nome, cargo, situação e o valor; o CPF não é lido.
O PDF só tem um valor por pessoa, o salário do mês: entra como bruto, e o líquido fica vazio. O presidente entra
como "VEREADOR (PRESIDENTE)".
"""

from __future__ import annotations

import html
import io
import re
import urllib.parse

from ..comum import SemConsulta, sem_acento
from ._mensal import Sessao, percorrer

EMPRESAS = ("portaldocumentos",)
EMPRESA = "portaldocumentos"
MESES = ["JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
         "NOVEMBRO", "DEZEMBRO"]
_SECAO = re.compile(r"^\d{3} - (.+)$")
_PESSOA = re.compile(r"^\d+\s+\S+\s+(?P<nome>.+?)\s+(?P<cargo>VEREADORA?)\s+(?:Cod\.:\s*\d+\s+)?(?P<situacao>\S+)\s+"
                     r"(?P<valor>-?\d{1,3}(?:\.\d{3})*,\d{2})$")
_MES = re.compile(r"FOLHA DE PAGAMENTO - (\d{2})/(\d{4})")


def ler_pdf_texto(texto: str) -> tuple[tuple[int, int] | None, list[dict]]:
    """((ano, mês) do cabeçalho, [vereadores]) do texto do PDF."""
    m = _MES.search(texto)
    comp = (int(m.group(2)), int(m.group(1))) if m else None
    out, secao = [], ""
    for linha in texto.splitlines():
        linha = linha.strip()
        s = _SECAO.match(linha)
        if s:
            secao = sem_acento(s.group(1)).strip()
            continue
        p = _PESSOA.match(linha)
        if not p or secao not in ("VEREADORES", "PRESIDENTE"):
            continue
        cargo = p.group("cargo") if secao == "VEREADORES" else f"{p.group('cargo')} (PRESIDENTE)"
        out.append({"nome": p.group("nome"), "cargo": cargo, "situacao": p.group("situacao"),
                    "bruto": p.group("valor"), "liquido": None})
    return comp, out


def ler_pdf(corpo: bytes) -> tuple[tuple[int, int] | None, list[dict]]:
    import pdfplumber
    with pdfplumber.open(io.BytesIO(corpo)) as pdf:
        return ler_pdf_texto("\n".join(p.extract_text() or "" for p in pdf.pages))


def documentos_por_ano(pagina: str, base: str) -> dict[int, str]:
    """{ano: endereço da página de anexos} dos documentos cujo título é só o ano."""
    out = {}
    for href, texto in re.findall(r'<a[^>]*href="([^"]*/documento/ver/\d+)/detalhes"[^>]*>(.*?)</a>', pagina, re.S):
        t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", texto))).strip()
        if re.fullmatch(r"\d{4}", t):
            out.setdefault(int(t), urllib.parse.urljoin(base, html.unescape(href)) + "/anexos")
    return out


def anexos(pagina: str, base: str) -> list[tuple[str, str]]:
    """[(título, endereço do PDF)] da página de anexos, sem repetir."""
    out, vistos = [], set()
    for href, texto in re.findall(r'<a[^>]*href="([^"]+\.pdf)"[^>]*>(.*?)</a>', pagina, re.S | re.I):
        t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", texto))).strip()
        url = urllib.parse.urljoin(base, html.unescape(href))
        if t and url not in vistos:
            vistos.add(url)
            out.append((t, url))
    return out


def pdfs_do_mes(arquivos: list[tuple[str, str]], mes: int) -> list[str]:
    """Os PDFs com o título do mês: comissionados antes, e o envio mais novo antes (13º e férias fora)."""
    nomes = [(sem_acento(t), u) for t, u in arquivos]
    do_mes = [(t, u) for t, u in nomes
              if t.startswith(MESES[mes - 1]) and not re.search(r"13|DECIMO|FERIAS|COMPLEMENTAR", t)]
    do_mes.sort(key=lambda x: ("COMISSION" not in x[0], [-ord(c) for c in x[1].rsplit("/", 1)[-1]]))
    return [u for _, u in do_mes]


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") != "camara":
        raise SemConsulta("a folha em documentos PDF é do site da Câmara")
    link = (orgao.get("link") or "").strip()
    if not re.search(r"/documento\?tipo=\d+", link):
        raise SemConsulta(f"link fora da lista de documentos (documento?tipo=): {link}")
    s = s or Sessao()
    anos = documentos_por_ano(s.texto(link), link)
    if not anos:
        raise SemConsulta(f"{link}: nenhum documento com o ano como título")
    arquivos: dict[int, list[tuple[str, str]]] = {}

    def buscar(ano: int, mes: int) -> list[dict]:
        if ano not in anos:
            return []
        if ano not in arquivos:
            arquivos[ano] = anexos(s.texto(anos[ano]), anos[ano])
        for url in pdfs_do_mes(arquivos[ano], mes):
            st, _, corpo = s.pedir(url)
            if st >= 400:
                raise ConnectionError(f"{url}: {st}")
            comp, linhas = ler_pdf(corpo)
            if comp == (ano, mes) and linhas:
                return linhas
        return []

    linhas, resumo = percorrer(orgao, EMPRESA, link, meses, buscar)
    return linhas, {**resumo, "consulta": f"PDF mensal da folha nos documentos da Câmara: {resumo['consulta']}"}
