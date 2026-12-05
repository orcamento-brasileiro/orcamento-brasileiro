"""Robô do portal novo da Abaco (REST), achado em 05/12/2026 na Câmara de Diadema (SP): spdiacam.abaco.com.br/transparencia.

Sem captcha nem login. A base é a página do portal (`https://<host>/transparencia/`):
1. `rest/APIServidor_2/ListarResultados?Tipo=ELETIVO&Ano=AAAA&Mes=M&Registrosporpagina=50&Registroinicial=0` →
   `{"SDTServidor_2": [...]}` com nome, cargo, situação, lotação e o id da pessoa naquele mês (`ServidorId_2`). O tipo
   ELETIVO são os vereadores (e o prefeito e o vice, num portal de prefeitura).
2. `rest/APIServidor_2/ListarDetalhesValores?Servidorid_2=<id>` → as verbas do mês: "BRUTO" e "LÍQUIDO".
O portal antigo da Abaco (Genexus, como o de Nova Lima) não tem essa API: lá o robô fica sem consulta.
"""

from __future__ import annotations

import json
import re
import urllib.parse

from ..comum import SemConsulta, sem_acento
from ._mensal import Sessao, percorrer

EMPRESAS = ("outra:abaco.com.br",)
POR_PAGINA = 50


def base(link: str) -> str:
    u = urllib.parse.urlsplit((link or "").strip())
    if not u.netloc or not u.path.startswith("/transparencia"):
        raise SemConsulta(f"o link não é do portal novo da Abaco: {link}")
    return f"{u.scheme}://{u.netloc}/transparencia/"


def valores(d: dict) -> tuple[str | None, str | None]:
    v = {sem_acento(x.get("ServidorValorDescricao_2", "")).strip(): x.get("ServidorValorValor_2")
         for x in (d or {}).get("SDTServidorValor_2") or []}
    return v.get("BRUTO"), v.get("LIQUIDO")


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    b = base(orgao["link"])
    s = s or Sessao(cabecalhos={"Accept": "application/json"})

    def api(caminho, **p):
        st, _, corpo = s.pedir(b + "rest/APIServidor_2/" + caminho + "?" + urllib.parse.urlencode(p))
        if st == 404:
            raise SemConsulta(f"o portal {b} não tem a API de servidores (Abaco antiga?)")
        if st >= 400:
            raise ConnectionError(f"{b}{caminho}: {st}")
        return json.loads(corpo or b"{}")

    def buscar(ano, mes):
        out, inicio = [], 0
        while True:
            lista = api("ListarResultados", Tipo="ELETIVO", Ano=ano, Mes=mes, Registrosporpagina=POR_PAGINA,
                        Registroinicial=inicio).get("SDTServidor_2") or []
            for x in lista:
                bruto, liquido = valores(api("ListarDetalhesValores", Servidorid_2=x.get("ServidorId_2")))
                out.append({"nome": x.get("ServidorNome_2"), "cargo": re.sub(r"\s+", " ", x.get("ServidorCargo_2") or ""),
                            "bruto": bruto, "liquido": liquido, "situacao": (x.get("ServidorSituacao_2") or "").strip()})
            if len(lista) < POR_PAGINA:
                return out
            inicio += POR_PAGINA

    return percorrer(orgao, "outra:abaco.com.br", b, meses, buscar)
