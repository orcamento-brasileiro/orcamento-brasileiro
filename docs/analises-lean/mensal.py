"""FPE, FPM e IPI-exportação mês a mês em 2025: a regra do art. 159 contra o Tesouro (RTN, aba 1.1).

    uv run --no-project --with openpyxl python -I mensal.py CAMINHO/seriehistoricajul26.xlsx

A planilha vem de https://www.tesourotransparente.gov.br/ckan/dataset/resultado-do-tesouro-nacional.
O RTN não dá a arrecadação por decêndio, então o script testa hipóteses de defasagem com os meses.
As parcelas extras de 1% (julho, setembro e dezembro) usam os 12 meses até o mês anterior.
"""
import datetime
import sys

import openpyxl

wb = openpyxl.load_workbook(sys.argv[1], read_only=True, data_only=True)
linhas = list(wb["1.1"].iter_rows(values_only=True))
cab = next(l for l in linhas if l[0] and str(l[0]).strip().lower().startswith("discrimina"))
col = {(c.year, c.month): i for i, c in enumerate(cab) if isinstance(c, datetime.datetime)}


def serie(prefixo):
    l = next(l for l in linhas if str(l[0] or "").strip().startswith(prefixo))
    return {k: (l[i] or 0) / 1000 for k, i in col.items()}


ir, ipi, rtn21 = serie("1.1.03 "), serie("1.1.02 "), serie("2.1 ")
base = {k: ir[k] + ipi[k] for k in col}


def antes(k, n=1):
    a, m = k
    m -= n
    while m <= 0:
        m += 12
        a -= 1
    return (a, m)


def doze_meses(fim):
    return sum(base[antes(fim, n)] for n in range(12))


HIPOTESES = [("mesmo mês", (1, 0, 0)), ("1/3 do mês anterior + 2/3 do mês", (2 / 3, 1 / 3, 0)),
             ("mês anterior", (0, 1, 0)), ("2/3 do anterior + 1/3 de dois antes", (0, 2 / 3, 1 / 3))]
for nome, (p0, p1, p2) in HIPOTESES:
    regra = tesouro = erro = 0
    for m in range(1, 13):
        k = (2025, m)
        mistura = lambda s: p0 * s[k] + p1 * s[antes(k)] + p2 * s[antes(k, 2)]
        e = 0.44 * mistura(base) + 0.10 * mistura(ipi)       # FPE 21,5% + FPM 22,5% + 10% do IPI
        if m in (7, 9, 12):
            e += 0.01 * doze_meses(antes(k))                 # 159, I, d, e, f
        regra += e
        tesouro += rtn21[k]
        erro += abs(rtn21[k] - e)
    print(f"{nome:38s} regra {regra:7.2f}  Tesouro {tesouro:7.2f}  diferença {tesouro - regra:+6.2f} "
          f"({(tesouro / regra - 1) * 100:+.2f}%)  erro médio por mês {erro / 12:5.2f}")
