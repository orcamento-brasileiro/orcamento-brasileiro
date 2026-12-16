"""De onde vem o dinheiro público? De cada R$ 100 arrecadado em 2025, quanto saiu de cada faixa de renda das famílias.

Parte da análise do topo (analise_imposto_topo.py), que chama `calcular` com os insumos já guardados. A mesma conta
está escrita e provada em Lean em analises/imposto-topo/QuemFinancia.lean; as duas usam frações exatas e arredondam
do mesmo jeito, então dão os mesmos números (o README diz como conferir).

1. Cada imposto de 2025 (o caminho dos impostos, pipeline/referencia/caminho-impostos.json) é repartido entre as 7
   faixas de renda das famílias da POF 2024-2025 por uma chave: o imposto no preço do que a família compra, o INSS
   que ela paga, a renda, ou (para o imposto de renda e o lucro de empresa) as faixas da Receita levadas às famílias
   pela tabela de onde as pessoas de cada faixa moram (microdados da POF).
2. O imposto sobre o lucro das empresas vai em dois casos: no dono (pelo lucro de empresa recebido) ou no preço (pelo
   consumo). Nem a lei nem os dados dizem quem o paga no fim.
3. O dinheiro passa pelos repasses entre governos: cada repasse sai do imposto que a lei manda (FPE e FPM do imposto
   de renda e do IPI, a cota do ICMS do ICMS…) ou, sem regra, do caixa de quem repassa, em proporção.
"""

from __future__ import annotations

import math
from fractions import Fraction as Fr

LIMITES_SM = [0, 2, 3, 6, 10, 15, 25]  # as 7 faixas de renda da família na POF, em salários mínimos
U, E, M, F = "uniao", "estados", "prefeituras", "fundos"
DO_IR = ["irpf", "irrf-trabalho", "irrf-aplicacoes", "irpj", "irrf-remessas", "ipi"]
DE_ONDE = {  # de que impostos sai cada repasse; o que não está aqui sai do caixa geral
    "fpe": DO_IR, "fpm": DO_IR, "fundos": DO_IR, "ipi-exportacao": ["ipi"], "royalties": ["royalties"],
    "salario-educacao": ["salario-educacao"], "itr": ["itr"], "cota-icms": ["icms"], "cota-ipva": ["ipva"],
    "cota-ipi": ["ipi", "royalties"],
}


def q(x) -> Fr:
    return x if isinstance(x, Fr) else Fr(str(x))


def partes(lista: list[Fr]) -> list[Fr]:
    t = sum(lista)
    return [x / t for x in lista]


def r100(x: Fr, total: Fr) -> float:
    """De cada R$ 100, com uma casa, arredondando a metade para cima (o `r100` do Lean)."""
    return math.floor(1000 * x / total + Fr(1, 2)) / 10


def pedacos(caminho: dict, retido: dict) -> list[dict]:
    """Os impostos de 2025, cada um com quem cobra e a chave nos dois casos. A ordem é a do Lean."""
    comp = {k: {x["nome"]: x["valor"] for x in v} for k, v in caminho["composicao"].items()}
    fl: dict[str, dict[str, float]] = {}
    for f in caminho["fluxos"]:
        if f["tipo"] == "imposto":
            fl.setdefault(f["de"][2:], {})[f["para"][2:]] = f["valor"]
    P = []

    def p(nome, gov, valor, dono, preco=None):
        P.append({"nome": nome, "gov": gov, "valor": q(valor), "dono": dono, "preco": preco or dono})

    for imp, gov in (("icms", E), ("iss", E), ("iss", M), ("cofins", U), ("ipi", U), ("importacao", U), ("iof", U)):
        p(imp, gov, fl[imp][gov], "consumo")
    p("cide", U, comp["outros-federais"]["CIDE dos combustíveis"], "consumo")
    p("inss", U, fl["inss"][U], "inss")
    p("salario-educacao", U, comp["outros-federais"]["Salário-educação (das empresas, para a educação básica)"], "inss")
    p("irpf", U, comp["ir"]["Pessoas físicas (declaração anual)"], "ir")
    p("ir-servidores", E, fl["ir"][E], "ir")
    p("ir-servidores", M, fl["ir"][M], "ir")
    p("irpj", U, comp["ir"]["Empresas"], "lucro", "consumo")
    p("csll", U, fl["csll"][U], "lucro", "consumo")
    for imp, gov in (("ipva", E), ("itcmd", E), ("iptu", E), ("iptu", M), ("itbi", M), ("taxas", E), ("taxas", M)):
        p(imp, gov, fl[imp][gov], "renda")
    p("itr", U, comp["outros-federais"]["ITR (imposto das terras rurais)"], "renda")
    p("outras-federais", U, comp["outros-federais"]["Outras receitas da Receita Federal (taxas, contribuições menores, multas)"], "renda")
    p("royalties", U, fl["royalties"][U], "fora")
    # o imposto de renda retido na fonte pela União, repartido como na arrecadação de 2025 da Receita
    rf = q(comp["ir"]["Descontado na fonte (salários, aplicações, remessas)"])
    t = q(retido["trabalho"]) + q(retido["capital"]) + q(retido["remessas"]) + q(retido["outros"])
    p("irrf-trabalho", U, rf * q(retido["trabalho"]) / t, "ir")
    p("irrf-aplicacoes", U, rf * (q(retido["capital"]) + q(retido["outros"])) / t, "aplicacao")
    p("irrf-remessas", U, rf * q(retido["remessas"]) / t, "lucro", "consumo")
    return P


def chaves(pof: dict, faixas_receita: list[dict]) -> dict[str, dict[str, list[Fr]]]:
    """A parte de cada faixa de família em cada chave, nas duas formas de levar as pessoas da Receita às famílias."""
    fam = [q(x) for x in pof["familias"]]
    consumo = [sum(q(g["hoje"]) * q(g["valores"][i]) for g in pof["gastos"]) for i in range(7)]
    pof_k = lambda por_familia: partes([fam[i] * q(por_familia[i]) for i in range(7)])

    def leva_mesma(f: dict, v: Fr) -> list[Fr]:
        if f["ate_sm"] is None:
            return [Fr(0)] * 6 + [v]
        a, b = q(f["de_sm"]), q(f["ate_sm"])
        out = []
        for i in range(7):
            lo = max(a, q(LIMITES_SM[i]))
            hi = min(b, q(LIMITES_SM[i + 1])) if i + 1 < 7 else b
            out.append(v * (hi - lo) / (b - a) if hi > lo else Fr(0))
        return out

    def receita(campo: str, mapa: str) -> list[Fr]:
        soma = [Fr(0)] * 7
        for f, onde in zip(faixas_receita, pof["moradia"], strict=True):
            v = q(f["renda_bi"]) * q(f[campo])
            linha = [x * v for x in partes([q(y) for y in onde["partes"]])] if mapa == "moradia" else leva_mesma(f, v)
            soma = [a + b for a, b in zip(soma, linha)]
        return partes(soma)

    base = {"consumo": pof_k(consumo), "inss": pof_k(pof["contribuicoes"]), "renda": pof_k(pof["renda"]),
            "fora": [Fr(0)] * 7}
    return {m: {**base, "ir": receita("ir", m), "aplicacao": receita("exclusiva", m), "lucro": receita("dividendos", m)}
            for m in ("moradia", "mesmaFaixa")}


def caminho_final(P: list[dict], caminho: dict) -> dict[str, list[Fr]]:
    """O dinheiro de cada governo depois dos repasses, pedaço por pedaço (o `final` do Lean)."""
    cx = {g: [x["valor"] if x["gov"] == g else Fr(0) for x in P] for g in (U, E, M, F)}
    rep = [(f["de"][2:], f["para"][2:], f["chave"], q(f["valor"])) for f in caminho["fluxos"]
           if f["tipo"] in ("obrigatorio", "programa")]
    certo = lambda r: r[2] in DE_ONDE
    ordem = [r for de in (U, E) for grupo in (True, False) for r in rep if r[0] == de and certo(r) == grupo]
    for de, para, qual, valor in ordem:
        nomes = DE_ONDE.get(qual, [])
        pega = [x if (not nomes or p["nome"] in nomes) and x > 0 else Fr(0) for p, x in zip(P, cx[de])]
        t = sum(pega)
        mov = [x * valor / t for x in pega]
        cx[de] = [a - b for a, b in zip(cx[de], mov)]
        cx[para] = [a + b for a, b in zip(cx[para], mov)]
    return cx


def calcular(pof: dict, faixas_receita: list[dict], caminho: dict, retido: dict) -> dict:
    P = pedacos(caminho, retido)
    K = chaves(pof, faixas_receita)
    fim = caminho_final(P, caminho)
    todos = [p["valor"] for p in P]
    fam = [q(x) for x in pof["familias"]]

    def por_faixa(caso: str, cx: list[Fr], mapa: str = "moradia") -> list[Fr]:
        return [sum(K[mapa][p[caso]][i] * x for p, x in zip(P, cx)) for i in range(7)]

    def resumo(caso: str, cx: list[Fr], mapa: str = "moradia") -> dict:
        v, t = por_faixa(caso, cx, mapa), sum(cx)
        return {"base": r100(sum(v[0:3]), t), "meio": r100(sum(v[3:6]), t), "alto": r100(v[6], t),
                "royalties": r100(t - sum(v), t)}

    def vezes(caso: str) -> int:
        v = por_faixa(caso, todos)
        return math.floor((v[6] / fam[6]) / (sum(v[0:3]) / sum(fam[0:3])) + Fr(1, 2))

    def por_familia_mes(caso: str) -> dict:
        """Reais por família por mês, de cada grupo: o imposto do grupo dividido pelas famílias dele."""
        v = por_faixa(caso, todos)
        return {g: math.floor(sum(v[a:b]) * 10**9 / sum(fam[a:b]) / 12 + Fr(1, 2))
                for g, a, b in (("base", 0, 3), ("meio", 3, 6), ("alto", 6, 7))}

    tf, t = sum(fam), sum(todos)
    sm = pof["salario_minimo"]
    return {
        "total_bi": round(float(t), 1),
        "familias": {"base": r100(sum(fam[0:3]), tf), "meio": r100(sum(fam[3:6]), tf), "alto": r100(fam[6], tf)},
        "faixas_pof": [{"de_reais": a * sm, "ate_reais": b * sm if b else None}
                       for a, b in zip(LIMITES_SM, LIMITES_SM[1:] + [None])],
        "governos_bi": {g: round(float(sum(fim[g])), 1) for g in (U, E, M, F)},
        "casos": {c: {"total": resumo(c, todos), "faixas": [r100(x, t) for x in por_faixa(c, todos)],
                      **{g: resumo(c, fim[g]) for g in (U, E, M)}, "vezes": vezes(c)} for c in ("dono", "preco")},
        "sem_moradia": {c: resumo(c, todos, "mesmaFaixa") for c in ("dono", "preco")},
        "por_familia_mes": {c: por_familia_mes(c) for c in ("dono", "preco")},
        "chaves": {k: [round(float(x), 4) for x in K["moradia"][k]] for k in ("consumo", "inss", "ir", "aplicacao", "lucro", "renda")},
    }
