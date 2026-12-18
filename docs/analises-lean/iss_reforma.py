"""Quem ganha e quem perde com a troca do ISS pela parte municipal do IBS (destino).

    python3 -I iss_reforma.py ANO saida.csv

O ISS fica com a cidade onde está quem presta o serviço. O IBS municipal vai para o "local da
operação" (LC 214, art. 11): onde o bem é entregue, onde o serviço é prestado à pessoa, ou o
domicílio de quem compra. Como quem compra para revender credita o imposto, o que sobra para cada
cidade, somando tudo, é o imposto sobre o consumo final de quem está nela. Não há dado de consumo
por cidade; usamos dois limites:

- A, população: todo mundo consome igual;
- B, renda do trabalho declarada no IR (rendimento tributável + 13º, Tabela 13 das Grandes Números
  do IRPF 2024, pela cidade onde mora quem declara; irpf-renda-2024.csv): consumo proporcional à
  renda de quem declara, o que exagera o peso das cidades ricas.

O consumo de verdade fica entre os dois. Hipóteses: o bolo nacional fica do tamanho do ISS de hoje
(ADCT art. 130, III); toda cidade com a alíquota de referência. O peso de cada ano vem do Lean
(reforma-pesos.json; a retenção do ADCT 131 também conta o ISS, § 2º, III, a).
"""
import csv
import json
import statistics
import sys
from pathlib import Path

ANO, SAIDA = sys.argv[1], sys.argv[2]
AQUI = Path(__file__).parent
DADOS = AQUI.parent.parent / "site" / "public" / "data"
pesos = {int(k): v[0] / v[1] for k, v in json.loads((AQUI / "reforma-pesos.json").read_text()).items()}
reg = json.loads((DADOS / "mapa" / "anos" / f"{ANO}.json").read_text())["mun"]
mun = {str(c["ibge"]): c for c in json.loads((DADOS / "cidades" / "municipios.json").read_text())["cidades"]}
renda = {l["ibge"]: float(l["renda_trabalho"]) for l in csv.DictReader(open(AQUI / "irpf-renda-2024.csv"))}
cota = {l["ibge"]: l for l in csv.DictReader(open(AQUI / "cota-ibs-cidades-2024.csv"))}

cs = []
for ibge, r in reg.items():
    if len(r) < 14 or r[13] is None or not r[0] or ibge not in mun or ibge not in renda or not r[6]:
        continue
    cs.append({"ibge": ibge, "municipio": mun[ibge]["nome"], "uf": mun[ibge]["uf"], "populacao": r[0],
               "receita": r[6], "iss": r[13], "renda": renda[ibge]})

# Mesma marca de dado suspeito da conta da cota: receita por morador < metade da mediana do estado.
for uf in {c["uf"] for c in cs}:
    med = statistics.median(c["receita"] / c["populacao"] for c in cs if c["uf"] == uf)
    for c in cs:
        if c["uf"] == uf:
            c["dado_suspeito"] = c["receita"] / c["populacao"] < med / 2

bolo = sum(c["iss"] for c in cs)
pop = sum(c["populacao"] for c in cs)
ren = sum(c["renda"] for c in cs)
for c in cs:
    c["dif_pop"] = bolo * (c["populacao"] / pop - c["iss"] / bolo)
    c["dif_renda"] = bolo * (c["renda"] / ren - c["iss"] / bolo)
    c["dif_cota"] = float(cota[c["ibge"]]["diferenca_longo_prazo"]) if c["ibge"] in cota else 0.0

print(f"{len(cs)} cidades; ISS de {ANO}: R$ {bolo / 1e9:,.1f} bi")
for k, nome in [("dif_pop", "A, população"), ("dif_renda", "B, renda declarada")]:
    mexe = sum(c[k] for c in cs if c[k] > 0)
    print(f"  {nome}: ganham {sum(c[k] > 0 for c in cs)}; R$ {mexe / 1e9:,.1f} bi mudam de cidade em 2078 "
          f"({mexe / bolo:.0%} do ISS), R$ {pesos[2033] * mexe / 1e9:,.1f} bi em 2033")
gg = sum(c["dif_pop"] > 0 and c["dif_renda"] > 0 for c in cs)
pp = sum(c["dif_pop"] < 0 and c["dif_renda"] < 0 for c in cs)
print(f"  ganham nos dois: {gg}; perdem nos dois: {pp}; depende: {len(cs) - gg - pp}")

bons = [c for c in cs if not c["dado_suspeito"]]
lim = lambda c: max(c["dif_pop"], c["dif_renda"])
print("\nPerdem mesmo no limite mais favorável, em proporção da receita (ISS concentrado):")
for c in sorted(bons, key=lambda c: lim(c) / c["receita"])[:12]:
    print(f"  {c['municipio']} ({c['uf']}), {c['populacao']:,} hab.: ISS R$ {c['iss'] / 1e6:,.0f} mi; "
          f"perde de R$ {-lim(c) / 1e6:,.0f} a {-min(c['dif_pop'], c['dif_renda']) / 1e6:,.0f} mi "
          f"({lim(c) / c['receita']:+.0%} a {min(c['dif_pop'], c['dif_renda']) / c['receita']:+.0%} da receita)")

print("\nSomando cota e ISS (limite A e B), capitais e maiores cidades:")
for c in sorted(cs, key=lambda c: -c["populacao"])[:15]:
    a = c["dif_pop"] + c["dif_cota"]
    b = c["dif_renda"] + c["dif_cota"]
    print(f"  {c['municipio']} ({c['uf']}): R$ {a / 1e6:+,.0f} mi a {b / 1e6:+,.0f} mi "
          f"({a / c['receita']:+.1%} a {b / c['receita']:+.1%})")


def faixa(p):
    return ("até 10 mil" if p <= 10000 else "10 a 50 mil" if p <= 50000 else "50 a 200 mil" if p <= 200000
            else "mais de 200 mil")


print("\nSaldo por tamanho de cidade (cota + ISS), em R$ bi por ano quando a troca termina:")
for f in ["até 10 mil", "10 a 50 mil", "50 a 200 mil", "mais de 200 mil"]:
    g = [c for c in cs if faixa(c["populacao"]) == f]
    print(f"  {f}: A {sum(c['dif_pop'] + c['dif_cota'] for c in g) / 1e9:+,.1f}; "
          f"B {sum(c['dif_renda'] + c['dif_cota'] for c in g) / 1e9:+,.1f}")

with open(SAIDA, "w", newline="", encoding="utf-8") as f:
    campos = ["ibge", "municipio", "uf", "populacao", "receita", "iss", "renda", "dif_pop", "dif_renda",
              "dif_cota", "total_A", "total_B", "dado_suspeito"]
    w = csv.DictWriter(f, fieldnames=campos)
    w.writeheader()
    for c in sorted(cs, key=lambda c: (c["dif_pop"] + c["dif_cota"]) / c["receita"]):
        c["total_A"] = c["dif_pop"] + c["dif_cota"]
        c["total_B"] = c["dif_renda"] + c["dif_cota"]
        w.writerow({k: (round(c[k]) if isinstance(c[k], float) else c[k]) for k in campos})
