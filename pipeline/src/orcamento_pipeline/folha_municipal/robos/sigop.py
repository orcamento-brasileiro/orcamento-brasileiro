"""Robô do portal Sigop (sigop.com.br/<órgão>/folha-pagamentos), achado em 05/12/2026 nas Câmaras de Conceição do
Araguaia e Rio Maria (PA).

Sem captcha nem login: `GET /<órgão>/folha-pagamentos?ano=AAAA&mes=MM&cargo=vereador&nomeFuncionario=&departamento=
&page=N` (página 0 em diante, 10 linhas) traz CPF (mascarado), Nome, admissão, Vínculo, Lotação, Cargo/Função,
Total de Proventos, Total de Descontos e Líquido. O robô filtra pelo cargo e não lê a coluna do CPF.

O mesmo sistema roda também no domínio do órgão (`www.pmsaraguaia.pa.gov.br/transparencia/folha-pagamentos`,
Prefeitura de Santana do Araguaia/PA, achado em 21/12/2026), com uma coluna a menos (sem "Data Exoneração"). Por
isso as colunas são achadas pelo título, e não pela posição. Uma pessoa repetida na mesma página conta uma vez.
"""

from __future__ import annotations

import re
import urllib.parse

from ..comum import SemConsulta, sem_acento
from ._mensal import Sessao, percorrer
from ._tabela import linhas, texto

EMPRESAS = ("outra:sigop.com.br",)
BUSCA = {"prefeitura": "prefeit", "camara": "vereador"}


def base(link: str) -> str:
    link = (link or "").strip()
    m = re.match(r"https?://(?:www\.)?sigop\.com\.br/([^/?#]+)", link)
    if m:
        return f"https://www.sigop.com.br/{m.group(1)}/folha-pagamentos"
    m = re.match(r"(https?://[^?#]+?/folha-pagamentos)\b", link)   # o sistema no domínio do órgão
    if m:
        return m.group(1)
    raise SemConsulta(f"o link não é do Sigop: {link}")


# título da coluna (sem acento, minúsculo, começo) → campo
COLUNAS = {"nome": "nome", "vinculo": "situacao", "cargo": "cargo", "total de proventos": "bruto", "liquido": "liquido"}


def ler(pagina: str) -> list[dict]:
    titulos = [sem_acento(texto(t)).lower() for t in re.findall(r"<th[^>]*>(.*?)</th>", pagina, re.S | re.I)]
    pos = {}
    for i, t in enumerate(titulos):
        for chave, campo in COLUNAS.items():
            if t.startswith(chave) and campo not in pos:
                pos[campo] = i
    if len(pos) < len(COLUNAS):   # sem os títulos: as posições do sigop.com.br
        pos, titulos = {"nome": 3, "situacao": 6, "cargo": 9, "bruto": 10, "liquido": 12}, None
    out = []
    for c in linhas(pagina):
        if (len(c) == len(titulos)) if titulos else len(c) >= 13:
            r = {campo: c[i] for campo, i in pos.items()}
            if r not in out:
                out.append(r)
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    url = base(orgao["link"])
    s = s or Sessao()

    def buscar(ano, mes):
        out, page = [], 0
        while page < 20:
            q = {"ano": ano, "mes": f"{mes:02d}", "cargo": BUSCA[orgao["orgao"]], "nomeFuncionario": "",
                 "departamento": "", "page": page}
            regs = [r for r in ler(s.texto(url + "?" + urllib.parse.urlencode(q))) if r not in out]
            if not regs:
                break
            out += regs
            page += 1
        return out

    return percorrer(orgao, orgao.get("empresa") or EMPRESAS[0], url, meses, buscar)
