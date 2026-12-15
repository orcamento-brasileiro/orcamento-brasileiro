"""Estudo de impacto: e se as parcelas extras do FPM (Constituição, art. 159, I, d, e, f) entrassem
na base do mínimo da saúde (LC 141, art. 7º), como já entram na da educação? Ano de 2025.

    python3 -I estudo_fpm_saude.py RAIZ a14/2025.jsonl [A|B]

Cenário A: as extras que a prefeitura lançou à parte na DCA (conta 1.7.1.1.51.2.0). Muitas lançam o
FPM inteiro na cota mensal; nelas o impacto sai zero, então A é um piso. Cenário B: as extras
estimadas em 2/17 do FPM de cada cidade (a proporção da Constituição), um teto. Cenário G: só a
nova parcela de março da PEC 231/2019, se ela entrasse na base (gasto de 2025 mantido).

Para cada prefeitura:
- base atual: impostos próprios, IR dos servidores, ITR, cotas de IPVA, ICMS e IPI-exportação e o FPM
  regular (DCA 2025, Anexo I-C, como em conferir_cidades.py);
- extras: conta 1.7.1.1.51.2.0 ("Cotas Extraordinárias" do FPM);
- gasto em saúde com recursos próprios: o % que a prefeitura declarou (RREO, Anexo 14) vezes a base
  atual. Onde o arquivo a14 tem o valor em reais, usa o valor. Nas cidades em que os dois existem, a
  base que a prefeitura usou bate com a da DCA (ver conferir_cidades.py, seção 4).
O que falta para o mínimo é max(0, mínimo − gasto) (Minimos.falta); o impacto é a diferença entre o
que faltaria com as extras e o que falta hoje (Minimos.impacto_limitado: entre 0 e 15% das extras).
"""
import csv
import gzip
import json
import re
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path

RAIZ = Path(sys.argv[1])
B, OD = "Receitas Brutas Realizadas", "Outras Deduções da Receita"


def cod(c):
    m = re.match(r"\s*([\d.]+)\s*-", c or "")
    return m.group(1) if m else c


cidades = {str(c["ibge"]): c for c in json.loads((RAIZ / "site/public/data/cidades/municipios.json").read_text())["cidades"]}
faixas = json.loads((RAIZ / "site/public/data/cidades/municipios.json").read_text())["faixas"]
mins = json.loads((RAIZ / "site/public/data/cidades/minimos.json").read_text())["anos"]["2025"]
valor_a14 = {}
if len(sys.argv) > 2 and Path(sys.argv[2]).exists():
    for l in open(sys.argv[2]):
        l = json.loads(l)
        for r in l["linhas"] or []:
            if "Saúde" in r["conta"] and r["coluna"] == "Valor Apurado Até o Bimestre" and r["valor"]:
                valor_a14.setdefault(l["ibge"], float(r["valor"]))

CENARIO = sys.argv[3] if len(sys.argv) > 3 else "A"
linhas, erros = [], []
for ibge, v in json.loads(gzip.decompress((RAIZ / "data/raw/siconfi/dca-ic/2025.json.gz").read_bytes())).items():
    if len(ibge) != 7 or not v or ibge not in mins or mins[ibge][0] is None:
        continue
    x = defaultdict(float)
    for r in v:
        x[(cod(r["conta"]), r["coluna"])] += float(r["valor"] or 0)
    liq = lambda c: x[(c, B)] - abs(x[(c, OD)])
    base = (sum(liq(c) for c in ("1.1.1.2.50.0.0", "1.1.1.2.53.0.0", "1.1.1.4.51.0.0", "1.1.1.3.03.0.0"))
            + sum(x[(c, B)] for c in ("1.7.1.1.52.0.0", "1.7.2.1.51.0.0", "1.7.2.1.50.0.0", "1.7.1.1.51.1.0",
                                       "1.7.2.1.52.0.0")))
    extras = x[("1.7.1.1.51.2.0", B)]
    fpm_total = x[("1.7.1.1.51.0.0", B)] or (x[("1.7.1.1.51.1.0", B)] + extras)
    if CENARIO == "G":   # só a nova parcela "g" da PEC 231/2019: 1% de 25,5% = FPM/25,5
        extras = fpm_total / 25.5
    elif CENARIO == "B":   # as extras como 2/17 do FPM inteiro (Minimos.extras_do_fpm), em todas as cidades
        base = base - x[("1.7.1.1.51.1.0", B)] + 15 / 17 * fpm_total
        extras = 2 / 17 * fpm_total
    if base <= 0:
        continue
    if ibge not in valor_a14 and mins[ibge][0] < 5:
        erros.append(ibge)
        continue
    gasto = valor_a14.get(ibge, mins[ibge][0] / 100 * base)
    falta_hoje = max(0.0, .15 * base - gasto)
    falta_com = max(0.0, .15 * (base + extras) - gasto)
    c = cidades.get(ibge, {})
    linhas.append({"ibge": ibge, "nome": c.get("nome", ibge), "uf": c.get("uf", "?"), "faixa": c.get("faixa"),
                   "base": base, "extras": extras, "gasto": gasto, "pct": 100 * gasto / base,
                   "pct_com": 100 * gasto / (base + extras), "impacto": falta_com - falta_hoje,
                   "cai": falta_hoje == 0 and falta_com > 0, "ja_abaixo": falta_hoje > 0})

print(f"cenário {CENARIO}: " + {"A": "as extras que a prefeitura separou na DCA",
      "B": "as extras estimadas em 2/17 do FPM de cada cidade",
      "G": "só a nova parcela da PEC 231/2019 (1/25,5 do FPM de cada cidade)"}[CENARIO])
print(f"fora do estudo por % de saúde abaixo de 5% (provável erro de digitação no relatório): {len(erros)}")
print(f"prefeituras: {len(linhas)} (com o valor em reais do Anexo 14: {sum(1 for l in linhas if l['ibge'] in valor_a14)})")
E = sum(l["extras"] for l in linhas)
print(f"parcelas extras do FPM em 2025: R$ {E / 1e9:.2f} bi; 15% disso (o teto do impacto): R$ {.15 * E / 1e9:.2f} bi")
print(f"queda do % aplicado em saúde se a base incluísse as extras: mediana "
      f"{st.median(l['pct'] - l['pct_com'] for l in linhas):.2f} p.p.")
cai = [l for l in linhas if l["cai"]]
ja = [l for l in linhas if l["ja_abaixo"]]
I = sum(l["impacto"] for l in linhas)
print(f"\nhoje abaixo de 15%: {len(ja)}")
print(f"passariam a ficar abaixo: {len(cai)}  (precisariam pôr R$ {sum(l['impacto'] for l in cai) / 1e6:.1f} mi a mais)")
print(f"as que já estão abaixo precisariam de mais R$ {sum(l['impacto'] for l in ja) / 1e6:.1f} mi")
print(f"impacto total (dinheiro a mais que teria de ir para a saúde): R$ {I / 1e6:.1f} mi "
      f"= {I / (.15 * E):.1%} do teto")

print("\npor tamanho de cidade:")
for f, nome in enumerate(faixas):
    g = [l for l in linhas if l["faixa"] == f]
    if g:
        print(f"  {nome:28s} cidades {len(g):5d}  extras/base {sum(l['extras'] for l in g) / sum(l['base'] for l in g):6.1%}"
              f"  passariam a ficar abaixo {sum(1 for l in g if l['cai']):4d}  R$ {sum(l['impacto'] for l in g) / 1e6:7.1f} mi")
print("\npor estado (as que passariam a ficar abaixo):")
por_uf = defaultdict(list)
for l in cai:
    por_uf[l["uf"]].append(l)
print("  " + ", ".join(f"{u} {len(v)}" for u, v in sorted(por_uf.items(), key=lambda kv: -len(kv[1]))))
print("\nmaiores impactos (R$ mi a mais):")
for l in sorted(linhas, key=lambda l: -l["impacto"])[:12]:
    print(f"  {l['nome'][:30]:30s} {l['uf']}  hoje {l['pct']:5.2f}%  com extras {l['pct_com']:5.2f}%  R$ {l['impacto'] / 1e6:5.2f} mi")

CSV_SAIDA = sys.argv[4] if len(sys.argv) > 4 else None
if CSV_SAIDA:
    with open(CSV_SAIDA, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["ibge", "municipio", "uf", "populacao", "situacao", "saude_hoje_pct", "saude_com_parcela_pct",
                    "a_mais_para_saude_reais"])
        for l in sorted((l for l in linhas if l["impacto"] > 0), key=lambda l: -l["impacto"]):
            pop = cidades.get(l["ibge"], {}).get("pop")
            w.writerow([l["ibge"], l["nome"], l["uf"], pop, "já abaixo de 15%" if l["ja_abaixo"] else "passaria a ficar abaixo",
                        f"{l['pct']:.2f}", f"{l['pct_com']:.2f}", round(l["impacto"])])
    print(f"lista: {CSV_SAIDA}")
