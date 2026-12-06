"""Robô do portal de transparência com a lista `/servidores?competencia=M_AAAA&page=N` e o detalhe de cada pessoa em
`/servidores/<id>?competencia=M_AAAA` (Prefeitura de Jacaré dos Homens, AL). A empresa não se identifica no site.

Sem captcha nem login. A lista do mês (15 por página) traz Matrícula, Nome, Cargo, Lotação, Carga Horária e Data de
Admissão, sem valores; o filtro de competência só aceita os meses do seu `<select>` (outro mês responde 500). O
detalhe de cada pessoa ("Remunerações") traz o "Salário Bruto" de cada mês, sem líquido. O robô percorre a lista do
mês e abre o detalhe só de quem tem cargo de mandato; o líquido fica vazio. O detalhe mostra o CPF mascarado: o robô não
lê.

Na Prefeitura de Jacaré dos Homens a folha publicada (até 4/2026) não tem prefeito nem vice: o órgão fica sem eleitos.
"""

from __future__ import annotations

import html as html_mod
import re
import urllib.parse

from ..comum import SemConsulta, mandato
from ._mensal import Sessao, percorrer

EMPRESAS = ("servidoresdetalhe",)
EMPRESA = "servidoresdetalhe"
MAX_PAGINAS = 60


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html_mod.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def raiz(link: str) -> str:
    p = urllib.parse.urlsplit(link or "")
    if not p.netloc:
        raise SemConsulta(f"link sem endereço: {link}")
    return f"{p.scheme or 'https'}://{p.netloc}"


def competencias(pagina: str) -> set[str]:
    m = re.search(r'<select[^>]*name="competencia"[^>]*>(.*?)</select>', pagina or "", re.S | re.I)
    return set(re.findall(r'<option value="(\d{1,2}_\d{4})"', m.group(1))) if m else set()


def linhas_da_lista(pagina: str) -> list[dict]:
    out = []
    for tr in re.findall(r"<tr\b.*?</tr>", pagina or "", re.S | re.I):
        tds = [_texto(x) for x in re.findall(r"<td\b[^>]*>(.*?)</td>", tr, re.S | re.I)]
        ref = re.search(r"/servidores/(\d+)\?competencia=", tr)
        if len(tds) >= 4 and ref:
            out.append({"id": ref.group(1), "nome": tds[1], "cargo": tds[2]})
    return out


def bruto_do_mes(pagina: str, ano: int, mes: int) -> str | None:
    t = _texto(re.sub(r"<script.*?</script>|<style.*?</style>", "", pagina or "", flags=re.S))
    m = re.search(rf"\b{mes:02d}/{ano} Cargo .*? Salário Bruto (R\$ ?[\d.,]+)", t)
    return m.group(1) if m else None


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    s = s or Sessao()
    lista = raiz(orgao.get("link")) + "/servidores"
    abertas = competencias(s.texto(lista))
    if not abertas:
        raise SemConsulta(f"a lista de servidores não tem filtro de competência: {lista}")

    def buscar(ano: int, mes: int):
        comp = f"{mes}_{ano}"
        if comp not in abertas:
            return []
        out = []
        for n in range(1, MAX_PAGINAS + 1):
            regs = linhas_da_lista(s.texto(f"{lista}?{urllib.parse.urlencode({'competencia': comp, 'page': n})}"))
            if not regs:
                break
            for r in regs:
                bruto = None
                if mandato(r["cargo"]):
                    bruto = bruto_do_mes(s.texto(f"{lista}/{r['id']}?competencia={comp}"), ano, mes)
                out.append({"nome": r["nome"], "cargo": r["cargo"], "bruto": bruto, "liquido": None})
        return out

    return percorrer(orgao, EMPRESA, lista, meses, buscar)
