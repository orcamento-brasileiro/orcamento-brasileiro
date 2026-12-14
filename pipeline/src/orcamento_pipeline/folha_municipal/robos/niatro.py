"""Robô do InfoPublic da Niatro Sistemas: a folha da Câmara Municipal de Belém (PA).

A página "Folha de Pagamento" do site da Câmara (cmb.pa.gov.br/transparencia/item/folha-de-pagamento) embute num
iframe o portal da Niatro, `web.niatrosistemas.com.br/infopublic/cmb/transparencia/`, sem captcha nem login. O
formulário tem mês, ano e nome (opcional); o JavaScript da página chama `api_consulta.php?mes=MM&ano=AAAA&nome=` e
recebe um JSON `{"success": true, "data": [...], "message": "N registro(s) encontrado(s)"}` com a folha inteira do
mês (~1.300 pessoas): nome, lotação, cargo, carga horária, admissão, situação, contrato, vencimentos, vantagens
pessoais, gratificação natalina, férias, descontos obrigatórios, descontos facultativos, redutor constitucional,
líquido e indenizações. Não há CPF nem matrícula. Mês ainda não publicado vem com `data` vazio (em 14/12/2026 a
folha ia até 09/2026).

O cargo dos vereadores vem soletrado, "V E R E A D O R" (35 por mês): o robô junta as letras ("VEREADOR") para
reconhecer o mandato. bruto = vencimentos + vantagens pessoais − redutor constitucional; a gratificação natalina e as
férias ficam fora do bruto e vão para `situacao`. líquido = o do portal (bruto, natalina e férias menos os
descontos obrigatórios e facultativos; os facultativos são consignados de cada um, por isso o líquido varia muito).
O link do orgaos.csv dá a pasta do cliente (`/infopublic/<cliente>/transparencia/`); só a Câmara de Belém usa.
"""

from __future__ import annotations

import json
import re
from datetime import date

from ..comum import SemConsulta
from ._mensal import Sessao, num, percorrer

EMPRESAS = ("niatro",)
PADRAO = "https://web.niatrosistemas.com.br/infopublic/cmb/transparencia/"
_SOLETRADO = re.compile(r"^\s*(?:\w\s+)+\w\s*$")


def base_do_link(link: str) -> str:
    m = re.search(r"(https?://[^/]+/infopublic/[^/]+/transparencia/)", link or "")
    return m.group(1) if m else PADRAO


def cargo(c) -> str:
    """ "V E R E A D O R" -> "VEREADOR"; os outros cargos ficam como estão."""
    c = re.sub(r"\s+", " ", str(c or "")).strip()
    return c.replace(" ", "") if _SOLETRADO.match(c) else c


def linhas(dados: list[dict]) -> list[dict]:
    out = []
    for x in dados:
        bruto = (num(x.get("vencimentos")) or 0) + (num(x.get("vantagem_pess")) or 0) - (num(x.get("redutor_const")) or 0)
        extra = [f"{nome} R$ {v:.2f}".replace(".", ",") for nome, k in (("13º", "gratif_natalina"), ("férias", "ferias"))
                 if (v := num(x.get(k)) or 0)]
        out.append({"nome": x.get("nome"), "cargo": cargo(x.get("cargo")), "bruto": round(bruto, 2),
                    "liquido": num(x.get("liquido")), "situacao": "; ".join(extra)})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") != "camara":
        raise SemConsulta("o InfoPublic da Niatro só tem a folha da Câmara de Belém")
    s = s or Sessao(pausa=1.0, tempo=180)
    base = base_do_link(orgao.get("link", ""))

    def buscar(ano: int, mes: int) -> list[dict]:
        url = f"{base}api_consulta.php?mes={mes:02d}&ano={ano}&nome="
        st, _, corpo = s.pedir(url, cabecalhos={"Accept": "application/json", "Referer": base})
        if st >= 400:
            raise ConnectionError(f"{url}: {st}")
        r = json.loads(corpo.decode("utf-8", "replace"))
        if not r.get("success"):
            raise ConnectionError(f"{url}: {r.get('message')}")
        return linhas(r.get("data") or [])

    return percorrer(orgao, EMPRESAS[0], base, meses, buscar, hoje=hoje)
