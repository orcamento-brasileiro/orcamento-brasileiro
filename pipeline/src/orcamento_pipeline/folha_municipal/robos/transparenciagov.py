"""Robô do portal transparenciagov.com.br (Câmara de Calçado, PE), achado em 05/12/2026.

Sem captcha nem login: `GET /cm/<cidade>/servidores/folha-pagamentos/servidoresAtivos?ug-codigo=1&ano=AAAA&mes=M
&limit=500` devolve a página com `var mydata = [...]`: matrícula, servidor, cargo, competência ("2026/Out"),
SALARIO_BRUTO ("R$ 9500,00"), DESCONTO e LIQUIDO. Sem CPF.
Na Câmara, os vereadores da Mesa aparecem só com a função ("PRESIDENTE", "1SECRETARIO", "VICE-PRESIDENTE"), com
vínculo "Eletivo": o robô os grava como "VEREADOR (PRESIDENTE)" etc.
"""

from __future__ import annotations

import json
import re
import urllib.parse

from ..comum import SemConsulta, mandato
from ._mensal import Sessao, percorrer

EMPRESAS = ("outra:transparenciagov.com.br",)


def raiz(link: str) -> str:
    m = re.match(r"https?://(?:www\.)?transparenciagov\.com\.br/(cm|pm)/([^/?#]+)", (link or "").strip())
    if not m:
        raise SemConsulta(f"o link não é do transparenciagov.com.br: {link}")
    return f"https://transparenciagov.com.br/{m.group(1)}/{m.group(2)}/servidores/folha-pagamentos/servidoresAtivos"


def ler(pagina: str, camara: bool = False) -> list[dict]:
    m = re.search(r"var mydata\s*=\s*", pagina)
    if not m:
        return []
    dados, _ = json.JSONDecoder().raw_decode(pagina[m.end():])
    out = []
    for x in dados or []:
        cargo = str(x.get("cargo") or "").strip()
        if camara and not mandato(cargo) and str(x.get("vinculo") or "").strip().upper() == "ELETIVO":
            cargo = f"VEREADOR ({cargo})"
        out.append({"nome": x.get("servidor"), "cargo": cargo, "bruto": x.get("SALARIO_BRUTO"),
                    "liquido": x.get("LIQUIDO"), "situacao": x.get("vinculo") or ""})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    url = raiz(orgao["link"])
    s = s or Sessao()
    return percorrer(orgao, "outra:transparenciagov.com.br", url, meses, lambda a, m: ler(s.texto(
        url + "?" + urllib.parse.urlencode({"ug-codigo": 1, "ano": a, "mes": m, "limit": 500})), orgao["orgao"] == "camara"))
