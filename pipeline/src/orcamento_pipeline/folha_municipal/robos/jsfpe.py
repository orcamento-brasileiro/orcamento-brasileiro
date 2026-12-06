"""Robô do portal JSF (GlassFish) de Câmaras de Pernambuco em `http://162.214.186.142:16444/transparencia/<cidade>/camara/`
(Araçoiaba, Caetés, Casinhas, Iati, Itaquitinga, São Vicente Férrer). A empresa não se identifica no site.

Sem captcha nem login. A página "Folha dos Servidores" (`remuneracaodosservidores.faces` ou `remuneracao.faces`) é
uma DataTable que pede o mês a um serviço aberto, sem sessão:
`POST servicos/servidores/servidorescompetencia` com `ano` e `mes` → lista JSON, uma linha por pessoa com nome, vinculo,
cargo, cargaHoraria, lotacao, matricula, tipo ("Normal"), totalVantagens e totalDescontos (números). Mês sem folha
responde `[]`. A página mostra as duas colunas como "Vantagens" e "Descontos": o bruto é totalVantagens e o líquido é
totalVantagens − totalDescontos (há vereador com desconto grande, de consignado ou pensão; é o que a folha diz).

Na Câmara de Casinhas o cargo dos vereadores vem só como código ("6C"), com vínculo "Eletivo" e lotação "C
DELIBERATIVO": numa Câmara, linha "Eletivo" cujo cargo é só um código vira "VEREADOR (<código>)". Outras linhas
"Eletivo" sem cargo de mandato ficam de fora (Caetés: a "VERBA DE REPESENTACAO" do presidente, numa matrícula à parte).

O site responde só por http (porta 16444, sem TLS).
"""

from __future__ import annotations

import json
import re

from ..comum import SemConsulta
from ._mensal import Sessao, percorrer

EMPRESAS = ("jsfpe",)
EMPRESA = "jsfpe"
_BASE = re.compile(r"^(https?://[^/]+/transparencia/[^/]+/(?:camara|prefeitura)/)")


def base(link: str) -> str:
    m = _BASE.match((link or "").strip())
    if not m:
        raise SemConsulta(f"link fora do modelo /transparencia/<cidade>/<órgão>/: {link}")
    return m.group(1)


def cargo_da_linha(x: dict, orgao: str) -> str:
    cargo = re.sub(r"\s+", " ", str(x.get("cargo") or "")).strip()
    so_codigo = re.fullmatch(r"[0-9A-Z]{0,4}", cargo)
    if orgao == "camara" and so_codigo and str(x.get("vinculo") or "").strip().lower() == "eletivo":
        return f"VEREADOR ({cargo})" if cargo else "VEREADOR"
    return cargo


def linhas_do_mes(dados: list, orgao: str) -> list[dict]:
    out = []
    for x in dados or []:
        if (x.get("tipo") or "Normal").strip().lower() != "normal":
            continue
        bruto, desc = x.get("totalVantagens"), x.get("totalDescontos")
        liquido = round(bruto - desc, 2) if isinstance(bruto, (int, float)) and isinstance(desc, (int, float)) else None
        out.append({"nome": x.get("nome"), "cargo": cargo_da_linha(x, orgao), "situacao": x.get("vinculo"),
                    "bruto": round(bruto, 2) if isinstance(bruto, (int, float)) else bruto, "liquido": liquido})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    s = s or Sessao()
    servico = base(orgao.get("link")) + "servicos/servidores/servidorescompetencia"

    def buscar(ano: int, mes: int):
        texto = s.texto(servico, {"ano": str(ano), "mes": str(mes)})
        return linhas_do_mes(json.loads(texto or "[]"), orgao["orgao"])

    return percorrer(orgao, EMPRESA, servico, meses, buscar)
