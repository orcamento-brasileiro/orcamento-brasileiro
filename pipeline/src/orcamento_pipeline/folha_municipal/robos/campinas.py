"""Robô dos portais próprios de Campinas (SP): a Câmara (transparencia.campinas.sp.leg.br) e a Prefeitura.

Câmara: a página "Remuneração de Servidores" é um app Vue que lê uma API JSON aberta, sem captcha nem login (achado em
05/12/2026):
- `GET /api/v1/recursos-humanos/remuneracao-de-servidores/anos-disponiveis/` -> [2026, 2025, ...];
- `GET .../meses-disponiveis/?ano=AAAA` -> [{"ano", "mes"}]; o mês 13 é o 13º, o 14 e o 15 são rescisões;
- `GET .../remuneracao-de-servidores/?ano=AAAA&mes=M&matricula=` -> a folha do mês inteira (uns 500 nomes), com
  matricula, nome_servidor, nome_cargo ("VEREADOR / 40 horas / GABINETE VEREADOR"), des_grupo ("VEREADORES"), bruto,
  eventuais, redutor, descontos_legais, auxilios, sucumbencia, abono_permanencia, indenizacoes, ferias,
  antecipacao_13, remuneracao_recebida e remuneracao_liquida. Sem CPF.
Ficam os vereadores (cargo que começa por VEREADOR); assessores e chefes de gabinete de vereador, não, nem os grupos
de pensionistas e inativos da atividade legislativa, nem as linhas de rescisão ("VEREADORES (RESCISAO)", quando o
vereador sai e volta no mesmo mês). O bruto é a
"Remuneração Bruta" (o subsídio do mês). No mês em que a pessoa recebe férias ou antecipação do 13º, o líquido do
portal soma esses valores e fica vazio aqui (a situação diz o valor).

Prefeitura: remuneracoes-pmc.campinas.sp.gov.br/publico só abre a consulta depois de quem consulta informar nome
completo, CPF e data de nascimento, com reCAPTCHA. O robô não preenche: o órgão fica "sem-consulta".
"""

from __future__ import annotations

import json
import re

from ..comum import SemConsulta
from ._mensal import Sessao, num, percorrer

EMPRESAS = ("campinas",)
API = "https://transparencia.campinas.sp.leg.br/api/v1/recursos-humanos/remuneracao-de-servidores/"
FONTE_CAMARA = "https://transparencia.campinas.sp.leg.br/recursos-humanos/remuneracao-de-servidores/"
PREFEITURA = "https://remuneracoes-pmc.campinas.sp.gov.br/publico"


def ler(dados: list[dict], ano: int, mes: int) -> list[dict]:
    out = []
    for x in dados:
        if int(x.get("ano") or 0) != ano or int(x.get("mes") or 0) != mes:
            continue
        # pensões e inativos de ex-vereadores; a rescisão ("VEREADORES (RESCISAO)") não é a folha mensal
        if re.search(r"PENSION|INATIV|RESCIS", str(x.get("des_grupo") or ""), re.I):
            continue
        cargo = str(x.get("nome_cargo") or "").split("/")[0].strip()
        extras = (num(x.get("ferias")) or 0) + (num(x.get("antecipacao_13")) or 0)
        out.append({"nome": x.get("nome_servidor"), "cargo": cargo, "bruto": num(x.get("bruto")),
                    "liquido": None if extras else num(x.get("remuneracao_liquida")),
                    "situacao": f"líquido com férias/13º de R$ {extras:.2f}".replace(".", ",") if extras else ""})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") == "prefeitura":
        raise SemConsulta("a consulta de remunerações da Prefeitura de Campinas pede nome completo, CPF e data de "
                          "nascimento de quem consulta, com reCAPTCHA")
    s = s or Sessao(pausa=1.0, tempo=120)
    anos = {int(a) for a in json.loads(s.texto(API + "anos-disponiveis/"))}
    meses_ano: dict[int, set[int]] = {}

    def buscar(ano: int, mes: int) -> list[dict]:
        if ano not in anos:
            return []
        if ano not in meses_ano:
            meses_ano[ano] = {int(x["mes"]) for x in json.loads(s.texto(f"{API}meses-disponiveis/?ano={ano}"))}
        if mes not in meses_ano[ano]:
            return []
        return ler(json.loads(s.texto(f"{API}?ano={ano}&mes={mes}&matricula=")), ano, mes)

    return percorrer(orgao, "campinas", FONTE_CAMARA, meses, buscar)
