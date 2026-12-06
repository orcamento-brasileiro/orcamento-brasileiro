"""Robô da Publixel (portal "Portal de transpêrencia", `<site do órgão>/transparencia/...`): prefeituras e Câmaras
de GO e TO.

O portal é um app React servido pelo próprio site do órgão (`/transparencia/servidores`), sem captcha nem login. Os
dados vêm de uma API comum a todos os clientes, `https://api-transparencia.publixel.com.br`, que separa o órgão pelo
cabeçalho `x-tenant-id` ("trombas", "camaramontividiudonorte"...). O nome do tenant está escrito no JavaScript do
portal (`/transparencia/assets/index-<hash>.js`: `e.headers["x-tenant-id"]="trombas"`), e o robô o lê dali.

`GET /api/servidor/paginado?pagina=&tamanhoDaPagina=&ano=&mes=` devolve a folha do mês
(`{"total", "registros": [...]}`), uma linha por pessoa, com nome, cargo, tipo de vínculo, situação, `proventos`
(bruto), `descontos` e `totalLiquido`. Quem ficou sem pagamento no mês vem sem os valores ("NÃO PAGO") e fica de fora.
O mês ainda não publicado volta com total 0 ou, quando a lista do mês já foi aberta, só com linhas sem valor: os dois
contam como mês sem folha. A linha traz o CPF mascarado: o robô nunca o lê.
"""

from __future__ import annotations

import json
import re
import urllib.parse

from ..comum import SemConsulta
from ._mensal import Sessao, percorrer

EMPRESAS = ("publixel",)
API = "https://api-transparencia.publixel.com.br/api/servidor/paginado"
POR_PAGINA = 1000
_JS = re.compile(r"""src=["']([^"']*/transparencia/assets/index-[\w-]+\.js)["']""")
_TENANT = re.compile(r"""x-tenant-id["']\]\s*=\s*["']([\w-]+)["']""")


def pagina_do_portal(link: str) -> str:
    u = urllib.parse.urlsplit((link or "").strip())
    if not u.netloc:
        raise SemConsulta(f"órgão sem endereço: {link!r}")
    return f"https://{u.netloc}/transparencia/servidores"


def tenant(s: Sessao, link: str) -> str:
    """O `x-tenant-id` do órgão, lido do JavaScript do portal."""
    pagina = pagina_do_portal(link)
    st, _, corpo = s.pedir(pagina)
    if st >= 400:
        raise ConnectionError(f"{pagina}: {st}")
    m = _JS.search(corpo.decode("utf-8", "replace"))
    if not m:
        raise SemConsulta(f"o site não tem o portal da Publixel ({pagina})")
    js = urllib.parse.urljoin(pagina, m.group(1))
    st, _, corpo = s.pedir(js)
    if st >= 400:
        raise ConnectionError(f"{js}: {st}")
    t = _TENANT.search(corpo.decode("utf-8", "replace"))
    if not t:
        raise SemConsulta(f"o JavaScript do portal não diz o órgão (x-tenant-id) ({js})")
    return t.group(1)


def linhas(registros: list) -> list[dict]:
    out = []
    for r in registros or []:
        if not isinstance(r, dict) or (r.get("proventos") is None and r.get("totalLiquido") is None):
            continue   # "NÃO PAGO": a pessoa está na lista do mês, mas sem valor
        out.append({"nome": r.get("nome") or "", "cargo": r.get("cargo") or "", "bruto": r.get("proventos"),
                    "liquido": r.get("totalLiquido"),
                    "situacao": " / ".join(str(r.get(k) or "").strip() for k in ("tipoDeVinculo", "situacao")
                                           if r.get(k))})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    s = s or Sessao(pausa=0.8, tempo=60)
    t = tenant(s, orgao.get("link") or orgao.get("site"))
    fonte = pagina_do_portal(orgao.get("link") or orgao.get("site"))
    cab = {"x-tenant-id": t, "Accept": "application/json"}

    def buscar(ano, mes):
        regs, pagina = [], 1
        while True:
            q = urllib.parse.urlencode({"pagina": pagina, "tamanhoDaPagina": POR_PAGINA, "ano": ano, "mes": mes})
            st, _, corpo = s.pedir(f"{API}?{q}", cabecalhos=cab)
            if st >= 400:
                raise ConnectionError(f"{API} ({t}): {st}")
            d = json.loads(corpo or b"{}")
            novos = d.get("registros") or []
            regs += novos
            if not novos or len(regs) >= int(d.get("total") or 0):
                break
            pagina += 1
        return linhas(regs)

    linhas_, resumo = percorrer(orgao, "publixel", fonte, meses, buscar)
    return linhas_, {**resumo, "consulta": f"{resumo['consulta']} (tenant {t})"}
