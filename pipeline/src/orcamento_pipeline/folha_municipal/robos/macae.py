"""Robô do portal próprio da Prefeitura de Macaé (RJ): transparencia.macae.rj.gov.br/funcionalismo/funcionarios.

O PNTP marcou o órgão como cidade360, mas a folha está no portal da transparência da própria Prefeitura (PHP com
DataTables), sem captcha nem login:
- `POST /default/funcionalismo/listarfuncionariosajax` com os campos do formulário (nrano, nrmes, nmfuncionario,
  dsvinculo, situacao...) e os parâmetros do DataTables (draw, start, length) devolve
  `{"recordsFiltered", "data": [{nmfuncionario, dsfuncao, dscargocomissionado, dsvinculo, vlsalariobruto,
  vldesconto, vlsalarioliquido, nrcpf (mascarado), ...}]}`.
- Prefeito e vice têm o vínculo "CARGO ELETIVO-PREF/VICE"; o robô filtra por ele. Se o vínculo vier vazio num mês
  (o nome do vínculo pode mudar), busca pelo nome do prefeito e do vice eleitos em 2024 (TSE).
O CPF nunca é lido. `situacao` vazio = ativos e inativos (o padrão da tela é só ativos).
"""

from __future__ import annotations

import json
from datetime import date

from ..comum import SemConsulta, eleitos_2024
from ._mensal import Sessao, percorrer

EMPRESAS = ("macae",)
PAGINA = "https://transparencia.macae.rj.gov.br/funcionalismo/funcionarios"
AJAX = "https://transparencia.macae.rj.gov.br/default/funcionalismo/listarfuncionariosajax"
VINCULO = "CARGO ELETIVO-PREF/VICE"
POR_PAGINA = 100


def formulario(ano: int, mes: int, vinculo: str = "", nome: str = "", inicio: int = 0) -> dict:
    return {"draw": "1", "start": str(inicio), "length": str(POR_PAGINA), "nrano": str(ano), "nrmes": str(mes),
            "nmfuncionario": nome, "dsvinculo": vinculo, "situacao": "", "cargocomissao": "", "unidade": ""}


def linhas(resposta: dict) -> list[dict]:
    out = []
    for x in resposta.get("data") or []:
        cargo = str(x.get("dsfuncao") or "").strip().rstrip("`").strip()
        out.append({"nome": str(x.get("nmfuncionario") or "").strip(), "cargo": cargo,
                    "bruto": x.get("vlsalariobruto"), "liquido": x.get("vlsalarioliquido"),
                    "situacao": str(x.get("dsvinculo") or "").strip()})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("o portal da Prefeitura de Macaé não tem a folha da Câmara")
    s = s or Sessao(tempo=60, cabecalhos={"X-Requested-With": "XMLHttpRequest", "Referer": PAGINA})
    s.texto(PAGINA)   # a sessão (cookie), como o navegador
    nomes = [n for c, n in eleitos_2024(orgao["uf"], orgao["municipio"]) if "PREFEITO" in c]

    def pedir(**kw) -> list[dict]:
        out, inicio = [], 0
        while True:
            r = json.loads(s.texto(AJAX, formulario(inicio=inicio, **kw)))
            out += linhas(r)
            inicio += POR_PAGINA
            if inicio >= int(r.get("recordsFiltered") or 0) or not r.get("data"):
                return out

    def buscar(ano: int, mes: int) -> list[dict]:
        regs = pedir(ano=ano, mes=mes, vinculo=VINCULO)
        if not regs:
            for n in nomes:
                regs += pedir(ano=ano, mes=mes, nome=n)
        return regs

    return percorrer(orgao, "macae", PAGINA, meses, buscar, hoje)
