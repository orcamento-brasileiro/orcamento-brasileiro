"""Robô do "Relatório de Remunerações" da Câmara de Paraguaçu Paulista (SP), achado em 06/12/2026 no lote G2.

Sem captcha nem login. A página "Remunerações dos servidores" do site (Joomla) embute uma grade do Scriptcase
(`/relatorios_sapl31/rel_remuneracoes/`) com Número, Ano, Título ("Folha de Pagamento Agosto/2026") e o link do PDF,
que fica no SAPL da Câmara (`sapl.<câmara>/media/sapl/private/documentoadministrativo/<id>/<mm>-<mmm>-<aa>.pdf`; o
endereço `http://` não responde, o `https://` sim). A primeira página da grade traz os 13 documentos mais novos: os
últimos 12 meses e o 13º.

O PDF é uma tabela com uma linha por pessoa: número, status, nome, cargo, categoria ("Político" para os vereadores),
divisão, data de admissão, vencimento, vantagens fixas, pagamentos eventuais, a nota dos eventuais, previdência, IRRF,
redutor constitucional, outros descontos e líquido. O bruto é vencimento + vantagens + eventuais. O robô lê só nome,
cargo e valores; a data de admissão não é guardada, nem o PDF.
"""

from __future__ import annotations

import html
import io
import re
import urllib.parse

from ..comum import SemConsulta, sem_acento
from ._mensal import Sessao, num, percorrer

EMPRESAS = ("rel-remuneracoes",)
GRADE = "relatorios_sapl31/rel_remuneracoes/"
MESES = ["JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
         "NOVEMBRO", "DEZEMBRO"]
_DOC = re.compile(r"id_sc_field_assunto_\d+\">([^<]*)</span>.*?nm_gp_submit5\('([^']+\.pdf)'", re.S)
_TITULO = re.compile(r"([A-Za-zçÇ]+)\s*/\s*(\d{4})\s*$")
_V = r"-?\d{1,3}(?:\.\d{3})*(?:,\d{1,2})?"
_CATEGORIA = r"(Pol[íi]tico|Efetiv[oa]|Comissionad[oa]|Contratad[oa]|Tempor[áa]ri[oa]|Estagi[áa]ri[oa]|Cedid[oa]|Eletiv[oa])"
_LINHA = re.compile(rf"^\d+ \S+ (.+?) {_CATEGORIA} (.+?) \S+ ({_V}) ({_V}) ({_V}) (\S+) ({_V}) ({_V}) ({_V}) ({_V}) ({_V})$")
_CARGO = re.compile(r"^(.+?) (Vereador(?:a)?(?: Presidente)?|Presidente(?: da C[âa]mara)?|Vice[- ]Presidente|"
                    r"\d?[ºª°]? ?Secret[áa]ri[oa](?: da Mesa)?)$", re.I)


def raiz(link: str) -> str:
    u = urllib.parse.urlsplit((link or "").strip())
    if not u.netloc:
        raise SemConsulta(f"órgão sem endereço: {link!r}")
    return f"https://{u.netloc}/"


def texto_pdf(dados: bytes) -> str:
    import pdfplumber
    with pdfplumber.open(io.BytesIO(dados)) as pdf:
        return "\n".join((p.extract_text() or "") for p in pdf.pages)


def ler(texto: str) -> list[dict]:
    """Os políticos da folha (nome, cargo, bruto, líquido); os outros entram vazios, só para o mês contar."""
    out = []
    for l in texto.splitlines():
        m = _LINHA.match(l.strip())
        if not m:
            continue
        pessoa, categoria = m.group(1), m.group(2)
        if sem_acento(categoria).upper() != "POLITICO":
            out.append({"nome": "", "cargo": ""})
            continue
        c = _CARGO.match(pessoa)
        nome, cargo = (c.group(1), c.group(2)) if c else pessoa.rsplit(" ", 1)
        if not sem_acento(cargo).upper().startswith(("VEREAD", "PREFEIT", "VICE-PREFEIT", "VICE PREFEIT")):
            cargo = f"VEREADOR ({cargo})"
        venc, vant, event, liq = (num(m.group(i)) or 0.0 for i in (4, 5, 6, 12))
        out.append({"nome": nome.strip(), "cargo": cargo, "bruto": round(venc + vant + event, 2), "liquido": liq})
    return out


def documentos(s: Sessao, base: str) -> dict[tuple[int, int], list[str]]:
    st, _, corpo = s.pedir(base + GRADE)
    if st >= 400:
        raise ConnectionError(f"{base}{GRADE}: {st}")
    out: dict[tuple[int, int], list[str]] = {}
    for titulo, pdf in _DOC.findall(corpo.decode("utf-8", "replace")):
        t = _TITULO.search(sem_acento(html.unescape(titulo)).upper())
        if t and t.group(1) in MESES:
            url = re.sub(r"^http://", "https://", html.unescape(pdf))
            out.setdefault((int(t.group(2)), MESES.index(t.group(1)) + 1), []).append(url)
    if not out:
        raise SemConsulta(f"a grade do relatório de remunerações não tem folha mensal ({base}{GRADE})")
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, ler_pdf=texto_pdf) -> tuple[list, dict]:
    s = s or Sessao(pausa=0.8, tempo=60)
    base = raiz(orgao.get("link") or "")
    pdfs = documentos(s, base)

    def buscar(ano, mes):
        regs = []
        for url in pdfs.get((ano, mes), []):
            st, _, corpo = s.pedir(url)
            if st >= 400:
                raise ConnectionError(f"{url}: {st}")
            regs += ler(ler_pdf(corpo))
        return regs

    return percorrer(orgao, "rel-remuneracoes", base + GRADE, meses, buscar)
