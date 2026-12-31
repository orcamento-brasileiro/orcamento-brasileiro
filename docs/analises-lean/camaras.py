"""Vereadores pagos acima do teto e Câmaras com mais vereadores do que a Constituição permite.

    uv run --no-project --with duckdb python -I camaras.py politicos.csv municipios.json ANO saida.csv

politicos.csv: a folha dos eleitos publicada no espelho (folha-municipal/<versão>/politicos.csv).
municipios.json: site/public/data/cidades/municipios.json (população).
As faixas vêm do Lean (Legislacao/Camara.lean), em camara-faixas.json, gerado por
`lake env lean --run tabela_camara.lean > camara-faixas.json`.

O teto usa o maior salário que um deputado estadual pode ter: 75% do deputado federal
(Constituição, art. 27, § 2º), R$ 46.366,19 desde fev/2025 (Decreto Legislativo 172/2022), ou
R$ 34.774,64. Estado que paga menos ao deputado tem teto de vereador menor; aqui a conta é a mais
folgada possível, então quem aparece passa do teto em qualquer estado.

Para cada vereador, a mediana do bruto mensal no ano (tira o 13º e o terço de férias). Quem passa
do teto pode ser o presidente da Câmara com verba de representação; a coluna "quantos" ajuda a
separar o caso de uma pessoa do caso da Câmara inteira.
"""
import bisect
import csv
import json
import sys
from pathlib import Path

import duckdb

POL, MUN, ANO, SAIDA = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
DEPUTADO = 34774.64
faixas = {int(k): v for k, v in json.loads((Path(__file__).parent / "camara-faixas.json").read_text()).items()}
cortes = sorted(faixas)


def regra(pop):
    """[teto em % do deputado, máximo de vereadores, limite da Câmara × 2] pela leitura do Lean."""
    return faixas[cortes[bisect.bisect_right(cortes, pop) - 1]]


pop = {str(c["ibge"]): c["pop"] for c in json.load(open(MUN))["cidades"]}

por_pessoa = duckdb.sql(f"""
    select ibge, any_value(uf) uf, any_value(municipio) municipio, nome,
           median(bruto) mediana, count(*) meses
    from '{POL}'
    where orgao = 'camara' and mandato = 'vereador' and competencia like '{ANO}-%' and bruto > 0
    group by ibge, nome""").fetchall()
por_mes = dict(duckdb.sql(f"""
    select ibge, max(n) from (
      select ibge, competencia, count(distinct nome) n from '{POL}'
      where orgao = 'camara' and mandato = 'vereador' and competencia like '{ANO}-%' and bruto > 0
      group by all) group by ibge""").fetchall())

camaras = {}
for ibge, uf, mun, nome, mediana, meses in por_pessoa:
    p = pop.get(str(ibge))
    if p is None:
        continue
    teto = regra(p)[0] / 100 * DEPUTADO
    c = camaras.setdefault(ibge, {"uf": uf, "municipio": mun, "pop": p, "teto": teto, "acima": [], "pessoas": 0, "medianas": []})
    c["pessoas"] += 1
    c["medianas"].append(mediana)
    if mediana > teto * 1.005 and meses >= 3:
        c["acima"].append((nome, mediana))

# Classificação por Câmara: o salário-base (a mediana entre os vereadores) e quem passa dele.
import statistics


def proxima_faixa(p):
    """O teto da faixa de cima e quantos habitantes faltam para chegar nela."""
    for c in cortes:
        if c > p and regra(c)[0] > regra(p)[0]:
            return regra(c)[0] / 100 * DEPUTADO, c - p
    return None, None


grupos = {"base acima": [], "base acima, mas cabe na faixa de cima (população perto da fronteira)": [],
          "só presidente ou mesa acima": []}
for ibge, c in camaras.items():
    if not c["acima"]:
        continue
    base = statistics.median(c["medianas"])
    c["base"] = base
    if base > c["teto"] * 1.005:
        teto2, falta = proxima_faixa(c["pop"])
        if teto2 and base <= teto2 * 1.005 and falta <= 0.1 * c["pop"]:
            grupos["base acima, mas cabe na faixa de cima (população perto da fronteira)"].append(ibge)
        else:
            grupos["base acima"].append(ibge)
    else:
        grupos["só presidente ou mesa acima"].append(ibge)

print(f"{len(camaras)} Câmaras com vereadores pagos em {ANO}; alguém acima do maior teto possível em "
      f"{sum(len(v) for v in grupos.values())}")
for g, v in grupos.items():
    print(f"  {g}: {len(v)}")
acima = {k: camaras[k] for k in grupos["base acima"]}
ordem = sorted(acima.items(), key=lambda kv: -kv[1]["base"] / kv[1]["teto"])
print("\nSalário-base acima do teto, os 20 maiores em proporção:")
for ibge, c in ordem[:20]:
    print(f"  {c['municipio']} ({c['uf']}), {c['pop']:,} hab.: teto R$ {c['teto']:,.2f}, base R$ {c['base']:,.2f} "
          f"({c['base'] / c['teto'] - 1:+.0%}), {len(c['acima'])} de {c['pessoas']} acima")
from collections import Counter
print("  por estado:", Counter(c["uf"] for c in acima.values()).most_common(8))

mais = [(k, n, regra(camaras[k]["pop"])[1]) for k, n in por_mes.items() if k in camaras and n > regra(camaras[k]["pop"])[1]]
print(f"\nMês com mais vereadores pagos do que o máximo do art. 29, IV: {len(mais)} Câmaras "
      "(suplente e titular no mesmo mês contam os dois; a conferir)")
for k, n, m in sorted(mais, key=lambda x: x[2] - x[1])[:10]:
    print(f"  {camaras[k]['municipio']} ({camaras[k]['uf']}): {n} pagos num mês, máximo {m}")

with open(SAIDA, "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["ibge", "municipio", "uf", "populacao", "grupo", "teto_reais", "salario_base", "vereadores_pagos",
                "acima_do_teto", "nome", "salario_mediano"])
    for g, v in grupos.items():
        for ibge in v:
            c = camaras[ibge]
            for nome, m in sorted(c["acima"], key=lambda x: -x[1]):
                w.writerow([ibge, c["municipio"], c["uf"], c["pop"], g, round(c["teto"], 2), round(c["base"], 2),
                            c["pessoas"], len(c["acima"]), nome, round(m, 2)])
