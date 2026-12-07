"""Ajudante dos robôs pequenos do lote G1 cujo portal entrega vários meses de uma vez. Não é um robô.

`juntar(orgao, empresa, fonte, registros, meses)` recebe registros {competencia: (ano, mês), nome, cargo, bruto,
liquido, situacao?} de quaisquer meses, guarda só os eleitos do órgão (prefeito e vice na prefeitura, vereadores na
Câmara) nos `meses` meses mais novos em que eles aparecem e monta o resumo do estado, como `_mensal.percorrer`.

`cargo_tse(orgao)` serve aos portais que não dão o cargo: devolve uma função nome -> cargo do TSE (eleitos de 2024
do órgão, nome idêntico sem acento), ou "" quando o nome não é de um eleito.
"""

from __future__ import annotations

import re
from datetime import date

from ..comum import Linha, SemConsulta, eleitos_2024, mandato, so_letras
from ._mensal import DO_ORGAO, num


def juntar(orgao: dict, empresa: str, fonte: str, registros, meses: int,
           hoje: date | None = None) -> tuple[list[Linha], dict]:
    quero = DO_ORGAO[orgao["orgao"]]
    bons, fora = [], 0
    for r in registros:
        cargo = re.sub(r"\s+", " ", str(r.get("cargo") or "")).strip()
        m = mandato(cargo)
        if not m:
            continue
        if m not in quero:
            fora += 1
            continue
        bons.append((r["competencia"], m, cargo, r))
    publicados = sorted({c for c, *_ in bons}, reverse=True)[:meses]
    if not publicados:
        raise SemConsulta(f"nenhum eleito do órgão na folha publicada em {fonte}")
    hoje = hoje or date.today()
    out, vistos, cargos = [], set(), set()
    for (ano, mes), m, cargo, r in bons:
        if (ano, mes) not in publicados:
            continue
        comp = f"{ano}-{mes:02d}"
        nome = re.sub(r"\s+", " ", str(r.get("nome") or "")).strip()
        chave = (comp, nome, cargo, r.get("bruto"), r.get("liquido"))
        if not nome or chave in vistos:
            continue
        vistos.add(chave)
        cargos.add(cargo)
        out.append(Linha(
            ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"], municipio=orgao["municipio"],
            orgao=orgao["orgao"], empresa=empresa, mandato=m, nome=nome, cargo=cargo, competencia=comp,
            bruto=num(r.get("bruto")), liquido=num(r.get("liquido")), situacao=str(r.get("situacao") or ""),
            fonte=fonte, coletado_em=hoje.isoformat()))
    consulta = fonte + (f"; {fora} linhas de mandato do outro órgão ficaram de fora" if fora else "")
    return out, {"consulta": consulta, "ultimo_mes": "%d-%02d" % publicados[0], "meses_publicados": len(publicados),
                 "cargos": "; ".join(sorted(cargos))}


def cargo_tse(orgao: dict):
    quero = DO_ORGAO[orgao["orgao"]]
    eleitos = {so_letras(n): c for c, n in eleitos_2024(orgao["uf"], orgao["municipio"]) if mandato(c) in quero}
    return lambda nome: eleitos.get(so_letras(nome), "")
