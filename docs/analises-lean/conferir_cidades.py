"""Camada 5: as prefeituras contra as regras de Legislacao/Minimos.lean (ano de 2025).

    uv run --no-project python -I conferir_cidades.py RAIZ_DO_REPOSITORIO [a14/2025.jsonl]

Fontes, todas do SICONFI (Tesouro Nacional), já baixadas pelo pipeline do site:
- data/raw/siconfi/dca-ic/2025.json.gz: o que cada prefeitura declara ter recebido (DCA, Anexo I-C);
- site/public/data/cidades/minimos.json: % aplicado em saúde e educação (RREO, Anexo 14);
- site/public/data/cidades/pessoal.json: despesa com pessoal e receita corrente líquida (RGF, Anexo 1).
O arquivo opcional a14/2025.jsonl traz o Anexo 14 com o valor aplicado em reais (baixar_a14.py),
que permite descobrir a base que cada prefeitura usou: valor / percentual.
"""
import gzip
import json
import re
import statistics as st
import sys
from collections import Counter, defaultdict
from pathlib import Path

RAIZ = Path(sys.argv[1])
B, F, OD = "Receitas Brutas Realizadas", "Deduções - FUNDEB", "Outras Deduções da Receita"


def cod(c):
    m = re.match(r"\s*([\d.]+)\s*-", c or "")
    return m.group(1) if m else c


dca = {}
for ibge, v in json.loads(gzip.decompress((RAIZ / "data/raw/siconfi/dca-ic/2025.json.gz").read_bytes())).items():
    if len(ibge) == 7 and v:
        x = defaultdict(float)
        for r in v:
            x[(cod(r["conta"]), r["coluna"])] += float(r["valor"] or 0)
        dca[ibge] = x


def bruta(x, c):
    return x[(c, B)]


def liquida(x, c):
    return x[(c, B)] - abs(x[(c, OD)])


def receita(x):
    """Os campos de Minimos.Receita, em reais."""
    return {
        "proprios": sum(liquida(x, c) for c in ("1.1.1.2.50.0.0", "1.1.1.2.53.0.0", "1.1.1.4.51.0.0")),
        "irServidores": liquida(x, "1.1.1.3.03.0.0"),
        "itr": bruta(x, "1.7.1.1.52.0.0"),
        "cotaIpva": bruta(x, "1.7.2.1.51.0.0"),
        "cotaIcms": bruta(x, "1.7.2.1.50.0.0"),
        "fpmRegular": bruta(x, "1.7.1.1.51.1.0"),
        "fpmExtras": bruta(x, "1.7.1.1.51.2.0"),
        "ipiExportacao": bruta(x, "1.7.2.1.52.0.0"),
    }


def base_saude(r):
    return sum(v for k, v in r.items() if k != "fpmExtras")


def base_educacao(r):
    return base_saude(r) + r["fpmExtras"]


print("== 1. Pessoal (LRF): situação do Executivo no fim de 2025 ==")
pes = json.loads((RAIZ / "site/public/data/cidades/pessoal.json").read_text())["anos"]["2025"]
sit = Counter()
for ibge, v in pes.items():
    if not v or not v[0] or not v[1]:
        continue
    p = v[0] / v[1]
    sit["acima de 54%" if p > .54 else "prudencial (51,3% a 54%)" if p > .513 else
        "alerta (48,6% a 51,3%)" if p > .486 else "dentro"] += 1
for k in ("dentro", "alerta (48,6% a 51,3%)", "prudencial (51,3% a 54%)", "acima de 54%"):
    print(f"  {k:28s} {sit[k]:5d}")
print(f"  (prefeituras com o dado: {sum(sit.values())})")

print("\n== 2. Mínimos declarados (RREO, Anexo 14) ==")
mins = json.loads((RAIZ / "site/public/data/cidades/minimos.json").read_text())["anos"]["2025"]
s_abaixo = [k for k, v in mins.items() if v[0] is not None and v[1] and v[0] < v[1]]
e_abaixo = [k for k, v in mins.items() if v[2] is not None and v[3] and v[2] < v[3]]
print(f"  prefeituras com o dado: {len(mins)}; abaixo do mínimo em saúde: {len(s_abaixo)}; "
      f"em educação: {len(e_abaixo)}; nas duas: {len(set(s_abaixo) & set(e_abaixo))}")

print("\n== 3. Fundeb no FPM: 20% da cota mensal, nada das parcelas extras (art. 212-A, II, c) ==")
cat = Counter()
for ibge, x in dca.items():
    bm, fm = bruta(x, "1.7.1.1.51.1.0"), abs(x[("1.7.1.1.51.1.0", F)])
    be, fe = bruta(x, "1.7.1.1.51.2.0"), abs(x[("1.7.1.1.51.2.0", F)])
    if bm <= 0:
        continue
    cat["mensal: 20% (±0,5 p.p.)" if abs(fm / bm - .2) <= .005 else "mensal: menos" if fm / bm < .195
        else "mensal: mais"] += 1
    if be > 0 and fe / be > .005:
        cat["extras: descontou Fundeb"] += 1
for k, n in sorted(cat.items()):
    print(f"  {k:28s} {n:5d}")

if len(sys.argv) > 2:
    print("\n== 4. Qual base cada prefeitura usou (valor aplicado / % aplicado, contra a DCA) ==")
    linhas = [json.loads(l) for l in open(sys.argv[2])]
    rs, re_, comp = [], [], Counter()
    for l in linhas:
        if not l["linhas"] or l["ibge"] not in dca:
            continue
        val = {}
        for r in l["linhas"]:
            area = "saude" if "Saúde" in r["conta"] else "educacao" if "Manutenção e Desenvolvimento" in r["conta"] else None
            if area:
                val[(area, r["coluna"])] = r["valor"]
        rec = receita(dca[l["ibge"]])
        for area, lista, base in (("saude", rs, base_saude(rec)), ("educacao", re_, base_educacao(rec))):
            v, p = val.get((area, "Valor Apurado Até o Bimestre")), val.get((area, "% Aplicado Até o Bimestre"))
            if v and p and base > 0:
                lista.append((v / (p / 100) / base, l["ibge"]))
        if rec["fpmExtras"] > 0 and (("saude", "% Aplicado Até o Bimestre") in val):
            v, p = val.get(("saude", "Valor Apurado Até o Bimestre")), val.get(("saude", "% Aplicado Até o Bimestre"))
            if v and p:
                implicita = v / (p / 100)
                com, sem = base_educacao(rec), base_saude(rec)
                comp["saúde: base mais perto da letra (sem as extras)" if abs(implicita - sem) < abs(implicita - com)
                     else "saúde: base mais perto da com as extras"] += 1
    for nome, lista in (("saúde", rs), ("educação", re_)):
        r = sorted(a for a, _ in lista)
        if r:
            longe = sum(1 for a in r if abs(a - 1) > .05)
            print(f"  {nome:9s} prefeituras {len(r):5d}  base declarada / base da DCA: mediana {st.median(r):.3f}, "
                  f"p10 {r[len(r) // 10]:.3f}, p90 {r[len(r) * 9 // 10]:.3f}; a mais de 5%: {longe}")
    for k, n in comp.items():
        print(f"  {k:48s} {n:5d}")
