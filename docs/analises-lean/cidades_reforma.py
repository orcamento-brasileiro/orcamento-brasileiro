"""Quem ganha e quem perde com a troca da cota do ICMS pela cota do IBS (CF art. 158, §§ 1º e 2º).

    python3 -I cidades_reforma.py ANO saida.csv

Lê site/public/data/mapa/anos/{ANO}.json (registro: população, ..., receita na posição 6, ISS na
13, cota de ICMS na 19) e site/public/data/cidades/municipios.json (nome e UF). O peso do critério
novo em cada ano vem do Lean (Legislacao/CidadesReforma.lean), em reforma-pesos.json.

Hipóteses, todas a favor da simplicidade e ditas no README:
- o bolo de cada estado fica do tamanho de hoje (a soma das cotas de ICMS de 2024 nas cidades que
  informaram a DCA); a reforma promete manter a arrecadação (ADCT art. 130);
- a parte antiga de cada cidade é a fatia dela nas cotas de 2024;
- a parte nova é 95% pela população (os 80% da população e os 15% de educação e meio ambiente,
  que dependem de lei estadual e aqui seguem a população) e 5% em partes iguais.
"""
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

ANO, SAIDA = sys.argv[1], sys.argv[2]
AQUI = Path(__file__).parent
DADOS = AQUI.parent.parent / "site" / "public" / "data"
pesos = {int(k): v[0] / v[1] for k, v in json.loads((AQUI / "reforma-pesos.json").read_text()).items()}
reg = json.loads((DADOS / "mapa" / "anos" / f"{ANO}.json").read_text())["mun"]
mun = {str(c["ibge"]): c for c in json.loads((DADOS / "cidades" / "municipios.json").read_text())["cidades"]}

por_uf = defaultdict(list)
for ibge, r in reg.items():
    if len(r) < 20 or not r[19] or r[19] <= 0 or not r[0] or ibge not in mun:
        continue
    por_uf[mun[ibge]["uf"]].append((ibge, r[0], r[6], r[13], r[19]))

linhas = []
for uf, cs in por_uf.items():
    bolo = sum(c[4] for c in cs)
    pop_uf = sum(c[1] for c in cs)
    m = len(cs)
    for ibge, pop, receita, iss, cota in cs:
        antiga = cota / bolo
        nova = 0.95 * pop / pop_uf + 0.05 / m
        dif = bolo * (nova - antiga)
        linhas.append({"ibge": ibge, "municipio": mun[ibge]["nome"], "uf": uf, "populacao": pop,
                       "receita": receita, "cota_icms": cota, "cota_longo_prazo": round(cota + dif),
                       "diferenca_longo_prazo": round(dif), "diferenca_2033": round(pesos[2033] * dif),
                       "pct_receita": dif / receita if receita else None,
                       "por_morador": dif / pop, "iss_por_morador": iss / pop})

# Receita por morador abaixo da metade da mediana do estado: DCA provavelmente incompleta (a cota
# também), então a cidade aparece ganhando mais do que ganharia. Fica marcada, não sai da conta.
import statistics
for uf in por_uf:
    med = statistics.median(l["receita"] / l["populacao"] for l in linhas if l["uf"] == uf and l["receita"])
    for l in linhas:
        if l["uf"] == uf:
            l["dado_suspeito"] = (l["receita"] or 0) / l["populacao"] < med / 2
print(f"Marcadas como dado suspeito (receita por morador < metade da mediana do estado): "
      f"{sum(l['dado_suspeito'] for l in linhas)}")
ganha = [l for l in linhas if l["diferenca_longo_prazo"] > 0]
perde = [l for l in linhas if l["diferenca_longo_prazo"] < 0]
mexe = sum(l["diferenca_longo_prazo"] for l in ganha)
print(f"{len(linhas)} cidades em {len(por_uf)} estados com cota de ICMS informada em {ANO}")
print(f"Ganham: {len(ganha)} ({len(ganha) / len(linhas):.0%}); perdem: {len(perde)}")
print(f"Dinheiro que muda de cidade quando a troca termina (2078): R$ {mexe / 1e9:,.1f} bi por ano, "
      f"{mexe / sum(l['cota_icms'] for l in linhas):.0%} do bolo das cotas")
print(f"Em 2033 (peso {pesos[2033]:.0%}): R$ {pesos[2033] * mexe / 1e9:,.1f} bi")


def faixa(p):
    return ("até 10 mil" if p <= 10000 else "10 a 50 mil" if p <= 50000 else "50 a 200 mil" if p <= 200000
            else "mais de 200 mil")


g = defaultdict(lambda: [0, 0, 0.0])
for l in linhas:
    f = g[faixa(l["populacao"])]
    f[0] += 1
    f[1] += l["diferenca_longo_prazo"] > 0
    f[2] += l["diferenca_longo_prazo"]
print("\nPor tamanho de cidade:")
for k in ["até 10 mil", "10 a 50 mil", "50 a 200 mil", "mais de 200 mil"]:
    n, gan, d = g[k]
    print(f"  {k}: {gan} de {n} ganham; saldo R$ {d / 1e9:+,.2f} bi")

com_receita = [l for l in linhas if l["pct_receita"] is not None and not l["dado_suspeito"]]
print("\nMaiores perdas em proporção da receita de hoje:")
for l in sorted(com_receita, key=lambda l: l["pct_receita"])[:12]:
    print(f"  {l['municipio']} ({l['uf']}), {l['populacao']:,} hab.: R$ {l['diferenca_longo_prazo'] / 1e6:,.1f} mi "
          f"({l['pct_receita']:+.0%} da receita)")
print("Maiores ganhos em proporção da receita de hoje:")
for l in sorted(com_receita, key=lambda l: -l["pct_receita"])[:8]:
    print(f"  {l['municipio']} ({l['uf']}), {l['populacao']:,} hab.: R$ {l['diferenca_longo_prazo'] / 1e6:,.1f} mi "
          f"({l['pct_receita']:+.0%} da receita)")
print("Capitais:")
for nome, uf in [("São Paulo", "SP"), ("Rio de Janeiro", "RJ"), ("Belo Horizonte", "MG"), ("Salvador", "BA"),
                 ("Fortaleza", "CE"), ("Manaus", "AM"), ("Curitiba", "PR"), ("Recife", "PE"), ("Porto Alegre", "RS")]:
    l = next((l for l in linhas if l["municipio"] == nome and l["uf"] == uf), None)
    if l:
        print(f"  {nome}: R$ {l['diferenca_longo_prazo'] / 1e6:+,.0f} mi ({l['pct_receita']:+.1%} da receita)")

with open(SAIDA, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(linhas[0]))
    w.writeheader()
    for l in sorted(linhas, key=lambda l: l["pct_receita"] or 0):
        w.writerow({k: (round(v, 4) if isinstance(v, float) else v) for k, v in l.items()})
