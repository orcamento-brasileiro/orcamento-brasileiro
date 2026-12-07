"""Robô do portal de folha do e-cidade (DBSeller) quando o órgão o tem num endereço próprio, sem passar pelo site
da Softcam (que `softcam.py` já segue). Achado em 05/12/2026 na Câmara de Novo Hamburgo/RS:
transparenciarh.camaranh.rs.gov.br/api/folha_pagamentos. Sem captcha nem login.

É o mesmo sistema que `softcam.DBSeller` lê, numa versão mais antiga:
1. `folha_pagamentos` traz a lista de instituições (`FiltroInstituicao`); `getAnos/<inst>` e `getMeses/<ano>/<inst>`
   dão os meses publicados.
2. `folha_pagamentos/pesquisar` (POST, jqGrid) devolve as pessoas do mês. Nesta versão cada linha vem como
   `{"id", "cell": [matrícula, nome, cargo, lotação]}`, sem valores; a versão nova traz campos com nome. O robô lê
   os dois formatos.
3. `folha_pagamentos/view/<id>` mostra a folha da pessoa no mês, em blocos (`tipo-folha adiantamento`,
   `tipo-folha salario`...). O bloco "salário" traz "Total Bruto", "Descontos Obrigatórios" (previdência e IR) e
   "Total Descontos", que soma também o adiantamento já pago no mês e descontos pessoais (consignados etc.).
   Por isso o líquido aqui é Total Bruto − Descontos Obrigatórios: o que sobra depois dos descontos de lei.
   Se a página não tem a linha dos descontos obrigatórios, o líquido fica vazio.
Na Câmara, os vereadores têm o cargo "VEREADOR" e a lotação "VEREADORES"; o presidente pode vir só como
"PRESIDENTE" nessa lotação e entra como "VEREADOR (PRESIDENTE)". Nenhum CPF é lido.
"""

from __future__ import annotations

import re
import urllib.parse

from ..comum import SemConsulta, sem_acento
from ._mensal import Sessao, num, percorrer
from .softcam import _CAMARA, _PREFEITURA, DBSeller, mandato_dbseller

EMPRESAS = ("outra:dbseller.com.br",)
EMPRESA = "ecidade"


def base(link: str) -> str:
    """O endereço da aplicação (o que vem antes de `/folha_pagamentos`)."""
    link = (link or "").strip()
    u = urllib.parse.urlsplit(link)
    if not u.netloc:
        raise SemConsulta(f"link sem endereço: {link}")
    caminho = re.split(r"/folha_pagamentos\b", u.path, maxsplit=1)[0].rstrip("/")
    return f"{u.scheme or 'https'}://{u.netloc}{caminho}"


def pessoas(resposta: dict) -> list[dict]:
    """As linhas do `pesquisar`, nos dois formatos: `cell` (matrícula, nome, cargo, lotação) ou com nomes."""
    out = []
    for x in (resposta or {}).get("rows") or []:
        c = x.get("cell")
        if isinstance(c, list) and len(c) >= 4:
            out.append({"id": str(x.get("id") or ""), "nome": str(c[1] or ""), "cargo": str(c[2] or ""),
                        "lotacao": str(c[3] or ""), "vinculo": "", "bruto": None})
        else:
            out.append({"id": str(x.get("id") or ""), "nome": x.get("nome") or "", "cargo": x.get("cargo") or "",
                        "lotacao": x.get("lotacao") or "", "vinculo": x.get("vinculo") or "",
                        "bruto": x.get("totalBruto")})
    return out


def valores(p: str) -> tuple[float | None, float | None]:
    """(total bruto, descontos obrigatórios) do bloco "salário" da página da pessoa."""
    m = re.search(r"""<div class=['"]tipo-folha salario['"]>(.*?)(?=<div class=['"]tipo-folha |$)""", p, re.S)
    if not m:
        return None, None
    bloco = m.group(1)
    bruto = re.search(r"Total Bruto\s*</strong>\s*</td>\s*<td[^>]*>\s*</td>\s*<td[^>]*>\s*<strong>\s*([\d.,-]+)", bloco)
    obrig = re.search(r"Descontos Obrigat\S*\s*</td>\s*<td[^>]*>\s*</td>\s*<td[^>]*>\s*([\d.,-]+)", bloco)
    return (num(bruto.group(1)) if bruto else None), (num(obrig.group(1)) if obrig else None)


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    b = base(orgao.get("link"))
    d = DBSeller(b, s or Sessao())
    quer = _CAMARA if orgao["orgao"] == "camara" else _PREFEITURA
    inst = [(v, n) for v, n in d.instituicoes() if quer.search(sem_acento(n))]
    if not inst:
        raise SemConsulta(f"o e-cidade ({b}) não tem a {orgao['orgao']} entre as instituições da folha")
    inst_id, inst_nome = inst[0]
    publicados = set(d.meses(inst_id))

    def buscar(ano: int, mes: int) -> list[dict]:
        if (ano, mes) not in publicados:
            return []
        regs, pagina = [], 1
        while True:
            r = d.json("folha_pagamentos/pesquisar", {
                "instituicao": inst_id, "ano": ano, "mes": mes, "demitidos": 0, "cargo": "", "lotacao": "",
                "vinculo": "", "matricula": "", "nome": "", "_search": "false", "rows": 100, "page": pagina,
                "sidx": "Servidor.nome", "sord": "asc"}) or {}
            regs += pessoas(r)
            if pagina >= int(r.get("total") or 0):
                break
            pagina += 1
        out = []
        for r in regs:
            m = mandato_dbseller(r, orgao["orgao"])
            if not m:
                continue
            cargo = re.sub(r"\s+", " ", r["cargo"]).strip()
            if m == "vereador" and not sem_acento(cargo).startswith("VEREAD"):
                cargo = f"VEREADOR ({cargo})"
            bruto, obrig = valores(d.pagina(f"folha_pagamentos/view/{r['id']}")) if r["id"] else (None, None)
            if bruto is None:
                bruto = num(r["bruto"])
            out.append({"nome": r["nome"], "cargo": cargo, "bruto": bruto,
                        "liquido": round(bruto - obrig, 2) if bruto is not None and obrig is not None else None})
        # mês publicado sem ninguém de mandato: devolve uma linha vazia para contar o mês
        return out or [{"nome": "", "cargo": ""}]

    linhas, resumo = percorrer(orgao, EMPRESA, f"{d.base}/folha_pagamentos", meses, buscar)
    return linhas, {**resumo, "consulta": f"e-cidade DBSeller: {resumo['consulta']} ({inst_nome})"}
