"""Robô dos portais da Publicom (`<órgão>.portalpublicom.com.br` e `<órgão>.portaldomunicipio.com.br`), achado em
05/12/2026 na Câmara de Valença (BA) e na Prefeitura de Bela Vista do Maranhão (MA).

Sem captcha nem login: `GET /transparencia/pessoal/folha-pagamento?f=&tipo=<código>&ano=AAAA&mes=M&nome=&page=N`
traz a folha do mês em páginas (50 ou 10 linhas): matrícula (mascarada), nome, cargo ("0101005 - VEREADOR"),
lotação, admissão, total de vencimentos, descontos e líquido. Não há filtro de cargo: o robô lê as páginas todas. O
`tipo` (a folha) é o do link do PNTP ou o primeiro do campo `tipo` da página.
"""

from __future__ import annotations

import re
import urllib.parse

from ..comum import SemConsulta
from ._mensal import Sessao, percorrer
from ._tabela import linhas

EMPRESAS = ("outra:portalpublicom.com.br", "outra:portaldomunicipio.com.br")
CAMINHO = "/transparencia/pessoal/folha-pagamento"
TIPOS = {"camaravalenca.portalpublicom.com.br": "213", "belavista.portaldomunicipio.com.br": "198"}


def host(link: str) -> str:
    h = urllib.parse.urlsplit((link or "").strip()).netloc.lower()
    if not re.search(r"portalpublicom\.com\.br$|portaldomunicipio\.com\.br$", h):
        raise SemConsulta(f"o link não é de um portal da Publicom: {link}")
    return h


def ler(pagina: str) -> list[dict]:
    """Dois modelos de tabela: com matrícula (Matrícula, Nome, cargo, ..., Total Vencimento, Descontos, Total Líquido)
    e sem (NOME, CARGO, LOTAÇÃO, ADMISSÃO, DEMISSÃO, HORAS SEMANAIS, PROVENTOS, LÍQUIDOS)."""
    out = []
    for c in linhas(pagina):
        if len(c) >= 10 and re.search(r"\d,\d{2}", c[-1]):
            out.append({"nome": c[1], "cargo": re.sub(r"^\d+\s*-\s*", "", c[2]), "bruto": c[-3], "liquido": c[-1]})
        elif len(c) == 8 and re.search(r"\d,\d{2}", c[-1]):
            out.append({"nome": c[0], "cargo": re.sub(r"^\d+\s*-\s*", "", c[1]), "bruto": c[-2], "liquido": c[-1]})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    h = host(orgao["link"])
    url = f"https://{h}{CAMINHO}"
    s = s or Sessao(pausa=0.5)
    tipo = TIPOS.get(h)
    if not tipo:
        m = re.search(r'name="tipo"[^>]*>.*?<option value="(\d+)"', s.texto(url), re.S)
        if not m:
            raise SemConsulta(f"sem a folha de pagamento em {url}")
        tipo = m.group(1)

    def buscar(ano, mes):
        out, page = [], 1
        while page <= 200:
            pagina = s.texto(url + "?" + urllib.parse.urlencode(
                {"f": "", "tipo": tipo, "ano": ano, "mes": mes, "nome": "", "page": page}))
            regs = ler(pagina)
            if not regs or (out and regs[0] in out):
                break
            out += regs
            ultima = max([int(x) for x in re.findall(r"[?&]page=(\d+)", pagina)] or [page])
            if page >= ultima:
                break
            page += 1
        return out

    return percorrer(orgao, orgao.get("empresa") or EMPRESAS[0], url, meses, buscar)
