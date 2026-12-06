"""Robô da lista de servidores `/listaservidores/` dos sites Joomla de Câmaras do Piauí (Bela Vista do Piauí, Geminiano,
São João da Canabrava, Vila Nova do Piauí: `<cidade>.pi.leg.br/index.php/transparencia/servidores/folha-de-pagamento`).
Achado em 06/12/2026; a empresa não se identifica.

Sem captcha nem login. A página da folha no Joomla só abre, num iframe, `/listaservidores/index.php`, que monta as
listas por `POST /listaservidores/ajax.php`: `ano=&mes=` dá os anos (`{"label": "2026", "value": "26"}`) e
`ano=26&mes=` os meses publicados do ano (`{"label": "Outubro", "value": "10"}`; "13 Salario" = 13). A folha do mês
é `GET /listaservidores/lista.php?ano=26&mes=10`: uma tabela HTML (em Latin-1) com CPF (o robô não guarda), Nome,
Lotação, Função, Valor Bruto, Valor de Descontos e Valor Líquido, e uma linha de total no fim.
"""

from __future__ import annotations

import html as html_mod
import json
import re
import urllib.parse
from datetime import date

from ..comum import SemConsulta, sem_acento
from ._mensal import Sessao, percorrer

EMPRESAS = ("listaservidores",)
CAMINHO = "/listaservidores/"


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html_mod.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def base(link: str) -> str:
    u = urllib.parse.urlsplit(link.strip())
    if not u.netloc:
        raise SemConsulta(f"link sem endereço: {link}")
    return f"{u.scheme or 'https'}://{u.netloc}{CAMINHO}"


def decodificar(corpo: bytes) -> str:
    """A página mistura UTF-8 (o cabeçalho) e Latin-1 (os dados): cada linha é lida do jeito que der."""
    out = []
    for linha in corpo.split(b"\n"):
        try:
            out.append(linha.decode("utf-8"))
        except UnicodeDecodeError:
            out.append(linha.decode("latin-1"))
    return "\n".join(out)


def ler(pagina: str) -> list[dict]:
    cab = [sem_acento(_texto(x)).upper() for x in re.findall(r"<th[^>]*>(.*?)</th>", pagina, re.S | re.I)]
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", pagina, re.S | re.I):
        cels = [_texto(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S | re.I)]
        if len(cels) != len(cab):
            continue
        r = {k: v for k, v in zip(cab, cels) if k != "CPF"}
        nome = r.get("NOME", "")
        if not nome:
            continue   # a linha do total
        col = lambda p: next((v for k, v in r.items() if k.startswith(p)), None)   # noqa: E731
        out.append({"nome": nome, "cargo": col("FUN") or col("CARGO") or "", "bruto": col("VALOR BRUTO"),
                    "liquido": col("VALOR LIQ")})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    url = base(orgao.get("link") or "")
    s = s or Sessao(pausa=0.5, tempo=60)

    def lista(ano: str) -> list[str]:
        st, _, corpo = s.pedir(url + "ajax.php", {"ano": ano, "mes": ""})
        if st >= 400:
            raise ConnectionError(f"{url}ajax.php: {st}")
        try:
            return [str(x.get("value")) for x in json.loads(corpo or b"null") or []]
        except ValueError:
            return []

    anos = lista("")
    if not anos:
        raise SemConsulta(f"a lista de anos da folha está vazia em {url}")
    meses_do_ano: dict[str, list[str]] = {}

    def buscar(ano: int, mes: int) -> list[dict]:
        aa = f"{ano % 100:02d}"
        if aa not in anos:
            return []
        if aa not in meses_do_ano:
            meses_do_ano[aa] = lista(aa)
        if str(mes) not in meses_do_ano[aa]:
            return []
        st, _, corpo = s.pedir(f"{url}lista.php?ano={aa}&mes={mes}")
        if st >= 400:
            raise ConnectionError(f"{url}lista.php?ano={aa}&mes={mes}: {st}")
        return ler(decodificar(corpo))

    return percorrer(orgao, "listaservidores", url + "lista.php", meses, buscar, hoje=hoje)
