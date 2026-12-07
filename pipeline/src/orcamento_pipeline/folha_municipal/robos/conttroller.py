"""Robô da "Folha de Pagamento" do portal da transparência da Prefeitura de Parintins (AM), achado em 06/12/2026 no
lote G2 (`transparencia.parintins.am.gov.br/?q=517-lista-8550-folha-de-pagamento`).

Sem captcha nem login. O formulário da página tem a lista de funções (`<select name="funcao">`, "0135 - * PREFEITO",
"2909 - VICE-PREFEITA"...), vínculo, órgão, mês, ano e tipo. A consulta é um POST em `themes/conttroller.php` com
acao=folha, tipo-consulta=folha, funcao, mes, ano e tipo=M (mensal), que devolve uma tabela HTML com Matrícula, Nome,
Função, Vínculo, C.H., Órgão, Bruto, Deduções, Líquido e Competência.

O robô pega, no formulário, as funções que são de mandato (`comum.mandato`) e pede cada uma, mês a mês.
"""

from __future__ import annotations

import html
import re
import urllib.parse

from ..comum import SemConsulta, mandato
from ._mensal import Sessao, percorrer

EMPRESAS = ("conttroller",)
_SELECT = re.compile(r'<select name="funcao".*?</select>', re.S | re.I)
_OPCAO = re.compile(r'<option[^>]*value="([^"]+)"[^>]*>\s*([^<]+)', re.I)
_TR = re.compile(r"<tr[^>]*>(.*?)</tr>", re.S | re.I)
_TD = re.compile(r"<td[^>]*>(.*?)</td>", re.S | re.I)


def _limpo(cargo: str) -> str:
    return re.sub(r"^\s*\d+\s*-\s*\*?\s*", "", cargo).replace("*", "").strip()


def funcoes(pagina: str) -> list[str]:
    """Os códigos das funções de mandato do formulário."""
    m = _SELECT.search(pagina)
    return [v for v, rot in _OPCAO.findall(m.group(0) if m else "") if mandato(_limpo(html.unescape(rot)))]


def ler(texto: str) -> list[dict]:
    out = []
    for tr in _TR.findall(texto):
        c = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", x))).strip() for x in _TD.findall(tr)]
        if len(c) >= 10 and c[1]:
            out.append({"nome": c[1], "cargo": _limpo(c[2]), "bruto": c[6], "liquido": c[8], "situacao": c[3]})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    s = s or Sessao(pausa=0.8, tempo=60)
    link = (orgao.get("link") or "").strip()
    u = urllib.parse.urlsplit(link)
    if not u.netloc:
        raise SemConsulta(f"órgão sem endereço: {link!r}")
    st, _, corpo = s.pedir(link)
    if st >= 400:
        raise ConnectionError(f"{link}: {st}")
    codigos = funcoes(corpo.decode("utf-8", "replace"))
    if not codigos:
        raise SemConsulta(f"o formulário da folha não tem função de prefeito, vice ou vereador ({link})")
    alvo = f"{u.scheme}://{u.netloc}/themes/conttroller.php"

    def buscar(ano, mes):
        regs = []
        for cod in codigos:
            st, _, corpo = s.pedir(alvo, form={"acao": "folha", "tipo-consulta": "folha", "nome": "", "funcao": cod,
                                               "vinculo": "", "orgao_id": "", "mes": mes, "ano": ano, "tipo": "M",
                                               "pag": ""})
            if st >= 400:
                raise ConnectionError(f"{alvo}: {st}")
            regs += ler(corpo.decode("utf-8", "replace"))
        return regs

    return percorrer(orgao, "conttroller", link, meses, buscar)
