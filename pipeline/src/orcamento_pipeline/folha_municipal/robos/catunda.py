"""Robô da Câmara de Catunda/CE (portal React com Supabase atrás de `/api/rest/v1`).

A página `/pagina/detalhamento-pessoal` lê a tabela Supabase `detalhamento_pessoal` pelo mesmo domínio
(`<portal>/api/rest/v1/detalhamento_pessoal`), sem chave no cliente: o proxy do site fala com o Supabase. Cada linha tem
nome, cargo, vínculo, lotação, `proventos` (bruto), `descontos`, `competencia`, `exercicio` e `mes`. O líquido é
`proventos - descontos`. O robô lê os eleitos por cargo e mês; o CPF que a tabela também tem nunca é pedido nem lido.
"""

from __future__ import annotations

import json
import re
from datetime import date
from urllib.parse import urlsplit

from ..comum import Http, Linha, SemConsulta, mandato

EMPRESAS = ("catunda",)
COLUNAS = "nome,cargo,vinculo,lotacao,proventos,descontos,competencia,exercicio,mes,ativo"
_RE_COMP = re.compile(r"^\s*(\d{1,2})\s*/\s*(\d{4})\s*$")


def _num(v) -> float | None:
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).replace("R$", "").strip()
    s = s.replace(".", "").replace(",", ".") if "," in s else s
    try:
        return float(s)
    except ValueError:
        return None


def _mes(r: dict) -> tuple[int, int] | None:
    m = _RE_COMP.match(str(r.get("competencia") or ""))
    if m:
        return int(m.group(2)), int(m.group(1))
    try:
        return int(r["exercicio"]), int(r["mes"])
    except (KeyError, TypeError, ValueError):
        return None


def coletar(orgao: dict, meses: int) -> tuple[list[Linha], dict]:
    p = urlsplit(orgao["link"])
    base = f"{p.scheme}://{p.netloc}/api/rest/v1"
    http = Http()
    st, corpo = http.chamar(f"{base}/detalhamento_pessoal?select={COLUNAS}&order=competencia.desc&limit=1000",
                            None, {"Accept": "application/json"})
    if st >= 400:
        raise ConnectionError(f"{base}/detalhamento_pessoal: {st} {corpo[:100]!r}")
    try:
        regs = json.loads(corpo or b"[]")
    except ValueError:
        raise SemConsulta(f"{base}/detalhamento_pessoal: a resposta não é JSON") from None
    if not isinstance(regs, list) or not regs:
        raise SemConsulta("o detalhamento de pessoal de Catunda está vazio")

    do_orgao = {"vereador"} if orgao["orgao"] == "camara" else {"prefeito", "vice-prefeito"}
    por_mes: dict[tuple[int, int], dict[tuple, dict]] = {}
    for r in regs:
        ym = _mes(r)
        cargo = (r.get("cargo") or "").strip()
        if not ym or mandato(cargo) not in do_orgao:
            continue
        bruto = _num(r.get("proventos"))
        if bruto is None:
            continue
        por_mes.setdefault(ym, {}).setdefault((r.get("nome"), cargo), r)
    if not por_mes:
        raise SemConsulta("o detalhamento de pessoal de Catunda não tem eleitos com valor")

    hoje = date.today().isoformat()
    out: list[Linha] = []
    for ym in sorted(por_mes, reverse=True)[:meses]:
        for r in por_mes[ym].values():
            cargo = (r.get("cargo") or "").strip()
            bruto = _num(r.get("proventos"))
            descontos = _num(r.get("descontos")) or 0.0
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="catunda",
                mandato=mandato(cargo), nome=(r.get("nome") or "").strip(), cargo=cargo,
                competencia=f"{ym[0]}-{ym[1]:02d}", bruto=bruto, liquido=round(bruto - descontos, 2),
                situacao="Ativo" if r.get("ativo") in (True, "true") else "Inativo",
                fonte=orgao["link"], coletado_em=hoje))
    ultimo = max(por_mes)
    resumo = {"consulta": "supabase", "ultimo_mes": f"{ultimo[0]}-{ultimo[1]:02d}",
              "meses_publicados": len({x.competencia for x in out}),
              "cargos": "; ".join(sorted({x.cargo for x in out}))}
    return out, resumo
