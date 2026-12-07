"""Robô dos portais próprios da Prefeitura e da Câmara de Jundiaí (SP). Sem captcha nem login (achado em 05/12/2026).

Prefeitura: o link do PNTP (`funcionalism%20o/...`) está quebrado; a "Busca de Servidores" do portal
(transparencia.jundiai.sp.gov.br/funcionalismo/remuneracao/) redireciona para um app AngularJS da CIJUN em
web21.cijun.sp.gov.br/PMJ/YC/Funcionalismo/Remuneracao, que lê JSON:
- `GET /PMJ/YC/Home/GetCargos` → [{nome_cargo, codigo_cargo}] (PREFEITO = 0701001, VICE PREFEITO = 0701002);
- `GET /PMJ/YC/Funcionalismo/GetRemuneracaoDosFuncionarios?secretaria=0&cargo=<código>&nome=&page=1&per_page=10
  &ano=AAAA&mes=M` → {total_pages, salarios: [{titulo_sec_prov, remuneracao: [{nome_funcionario, descricao_cargo,
  descricao_provimento ("AGENTE POLITICO"), valor_total_venc, valor_total_mes, valor_salario_base, ...}]}]}.
  `valor_total_venc` vira o bruto; o portal não mostra o líquido. O código do funcionário vem mascarado e não é lido.

Câmara: transparencia.jundiai.sp.leg.br aponta para portalservidor.jundiai.sp.leg.br/transparencia/consulta3.php, um
formulário PHP: `POST` com mesSelecionado (01-12), anoSelecionado, selecionarCargo (VEREADOR, PRESIDENTE...) e
buscaNome. A resposta é um bloco por pessoa (`container-servidor`) com nome, "Cargo: VEREADOR | Admissão | ID
(mascarado)" e uma tabela Referência (MM/AAAA), Bruto, Líquido e Obs ("Abono de Férias"...). O presidente da Câmara
aparece com o cargo "PRESIDENTE": ele é vereador, e o robô o guarda como "PRESIDENTE DA CÂMARA".
"""

from __future__ import annotations

import json
import re
import urllib.parse

from ..comum import SemConsulta, mandato, sem_acento
from ._mensal import Sessao, percorrer
from ._tabela import texto

EMPRESAS = ("jundiai",)
CIJUN = "https://web21.cijun.sp.gov.br/PMJ/YC"
FONTE_PREF = CIJUN + "/Funcionalismo/Remuneracao"
CAMARA = "https://portalservidor.jundiai.sp.leg.br/transparencia/consulta3.php"
CARGOS_CAMARA = ("VEREADOR", "PRESIDENTE")


# --- prefeitura ---

def cargos_prefeitura(s) -> list[str]:
    lista = json.loads(s.texto(CIJUN + "/Home/GetCargos"))
    return [str(c["codigo_cargo"]) for c in lista if mandato(c.get("nome_cargo") or "") in ("prefeito", "vice-prefeito")]


def folha_prefeitura(s, codigos: list[str], ano: int, mes: int) -> list[dict]:
    out = []
    for cod in codigos:
        pagina, total = 1, 1
        while pagina <= total and pagina <= 20:
            q = urllib.parse.urlencode({"secretaria": 0, "cargo": cod, "nome": "", "page": pagina, "per_page": 50,
                                        "ano": ano, "mes": mes})
            r = json.loads(s.texto(f"{CIJUN}/Funcionalismo/GetRemuneracaoDosFuncionarios?{q}"))
            total = int(r.get("total_pages") or 1)
            for grupo in r.get("salarios") or []:
                for x in grupo.get("remuneracao") or []:
                    out.append({"nome": x.get("nome_funcionario"), "cargo": x.get("descricao_cargo"),
                                "bruto": x.get("valor_total_venc"), "liquido": None,
                                "situacao": x.get("descricao_provimento") or ""})
            pagina += 1
    return out


# --- Câmara ---

def ler_camara(pagina: str, ano: int, mes: int) -> list[dict]:
    out = []
    ref = f"{mes:02d}/{ano}"
    for bloco in pagina.split("class='container-servidor'")[1:]:
        nome = re.search(r"class='nome-servidor'>(.*?)</div>", bloco, re.S)
        cargo = re.search(r"Cargo:</strong>\s*([^|<]*)", bloco)
        if not nome or not cargo:
            continue
        cargo_txt = texto(cargo.group(1))
        if sem_acento(cargo_txt) == "PRESIDENTE":
            cargo_txt = "PRESIDENTE DA CÂMARA"
        for tr in re.findall(r"<tr>(.*?)</tr>", bloco, re.S):
            tds = [texto(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
            if len(tds) >= 3 and tds[0] == ref:
                out.append({"nome": texto(nome.group(1)), "cargo": cargo_txt, "bruto": tds[1], "liquido": tds[2],
                            "situacao": tds[3] if len(tds) > 3 else ""})
    return out


def folha_camara(s, ano: int, mes: int) -> list[dict]:
    out = []
    for cargo in CARGOS_CAMARA:
        pagina = s.texto(CAMARA, {"mesSelecionado": f"{mes:02d}", "anoSelecionado": str(ano),
                                  "selecionarCargo": cargo, "buscaNome": ""})
        out += ler_camara(pagina, ano, mes)
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje=None) -> tuple[list, dict]:
    s = s or Sessao()
    if orgao.get("orgao") == "camara":
        s.texto(CAMARA)   # a sessão (cookie), como o navegador
        return percorrer(orgao, "jundiai", CAMARA, meses, lambda a, m: folha_camara(s, a, m), hoje=hoje)
    codigos = cargos_prefeitura(s)
    if not codigos:
        raise SemConsulta("a lista de cargos do portal da CIJUN não tem prefeito nem vice-prefeito")
    return percorrer(orgao, "jundiai", FONTE_PREF, meses, lambda a, m: folha_prefeitura(s, codigos, a, m), hoje=hoje)
