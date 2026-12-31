"""Validação do protótipo antes de publicar (seção "Validação antes de publicar" da metodologia).

    pipeline/.venv/bin/python docs/indice-desenvolvimento/prototipo/validar.py

1. Esperança de vida contra o IBGE: por estado e janela, a média das cidades (pesada pela população) contra a das
   Projeções da População, revisão de 2024 (a mesma de calculo.oficial_uf()).
2. Contra o IDHM 2010 (Atlas, Ipeadata): o índice da primeira janela (2015–2017) deve ordenar as cidades de forma
   parecida, sem ser igual; e a esperança de vida de 2015–2017 contra a do Atlas.
3. Contra o IFDM 2013–2023 (Firjan, série histórica, nova metodologia): em cada janela, a nota de cada dimensão
   contra a média do IFDM da mesma área nos mesmos três anos; e a mudança de 2015–2017 a 2021–2023, que deve andar
   junto nas áreas em comum (saúde, educação, emprego e renda).
4. Estabilidade: de uma janela para a seguinte, quanto a posição muda, e de onde vêm os saltos grandes.
"""
import csv
import json
from collections import Counter, defaultdict

import numpy as np

import calculo
from dimensoes import SAIDA

RAIZ = calculo.RAIZ_DADOS
IFDM = RAIZ / "firjan" / "Serie-Historica-IFDM-2013-a-2023.xlsx"   # portal.firjan.com.br/ifdm/downloads/
DIMS = ["vida_longa", "seguranca", "saude", "educacao", "renda", "infraestrutura"]
FAIXAS = ((0, 5e3, "até 5 mil"), (5e3, 2e4, "5 a 20 mil"), (2e4, 1e5, "20 a 100 mil"), (1e5, 1e12, "100 mil ou mais"))


def postos(x):
    x = np.asarray(x, float)
    o = np.full(len(x), np.nan)
    ok = np.isfinite(x)
    o[ok] = np.argsort(np.argsort(x[ok]))
    return o


def spearman(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    ok = np.isfinite(a) & np.isfinite(b)
    return float(np.corrcoef(postos(a[ok]), postos(b[ok]))[0, 1])


def ipea(arq, ano):
    return {x["TERCODIGO"]: float(x["VALVALOR"]) for x in json.loads((RAIZ / "ipeadata" / arq).read_text())["value"]
            if x["NIVNOME"] == "Municípios" and x["VALDATA"][:4] == ano and x["VALVALOR"] is not None}


def ler_ifdm():
    """{área: {(ibge6, ano): valor}} para geral, educação, saúde e emprego."""
    import openpyxl
    wb = openpyxl.load_workbook(IFDM, read_only=True, data_only=True)
    out = {}
    for ws, area in zip(wb.worksheets, ("geral", "educacao", "saude", "renda")):
        linhas = list(ws.iter_rows(values_only=True))
        cab = linhas[0]
        cols = {int(str(c)[-4:]): j for j, c in enumerate(cab) if c and str(c).startswith("IFDM")}
        out[area] = {(str(l[0])[:6], a): float(l[j]) for l in linhas[1:] if l[0] for a, j in cols.items()
                     if isinstance(l[j], (int, float))}
    return out


def main() -> None:
    serie = list(csv.DictReader((SAIDA / "serie.csv").open()))
    res = {l["ibge"]: l for l in csv.DictReader((SAIDA / "resultado.csv").open())}
    ids = sorted(res)
    hab = np.array([float(res[i]["habitantes"]) for i in ids])
    janelas = sorted({l["janela"] for l in serie})
    S = {j: {l["ibge"]: l for l in serie if l["janela"] == j} for j in janelas}
    col = lambda j, k: np.array([float(S[j][i][k]) if S[j][i][k] != "" else np.nan for i in ids])

    print("== 1. Esperança de vida: média das cidades (pesada pela população) x IBGE, revisão de 2024")
    oficial = calculo.oficial_uf()
    ufs = sorted({i[:2] for i in ids})
    for j in janelas:
        a, b = int(j[:4]), int(j[-4:])
        e0 = col(j, "e0")
        dif = []
        for u in ufs:
            s = np.array([i[:2] == u for i in ids])
            dif.append((float(np.average(e0[s], weights=hab[s])) - np.mean([oficial[(u, x)] for x in range(a, b + 1)]), u))
        d = np.array([x for x, _ in dif])
        print(f"  {j}: diferença mediana {np.median(d):+.2f} anos; maior {max(dif)[0]:+.2f} ({max(dif)[1]}), menor {min(dif)[0]:+.2f} ({min(dif)[1]})")

    print("\n== 2. Contra o IDHM 2010 (índice de 2015–2017)")
    idhm, e0_atlas = ipea("ADH_IDHM.json", "2010"), ipea("ADH_ESPVIDA.json", "2010")
    v15 = col("2015-2017", "indice")
    x = np.array([idhm.get(i, np.nan) for i in ids])
    print(f"  índice 2015–2017 x IDHM 2010: {spearman(v15, x):.3f} (o de 2022–2024: {spearman(col(janelas[-1], 'indice'), x):.3f})")
    for lo, hi, rot in FAIXAS:
        m = (hab >= lo) & (hab < hi)
        print(f"    cidades de {rot}: {spearman(v15[m], x[m]):.2f}")
    ea = np.array([e0_atlas.get(i, np.nan) for i in ids])
    print(f"  esperança de vida 2015–2017 x a do Atlas 2010: {spearman(col('2015-2017', 'e0'), ea):.2f}; "
          f"cidades de 100 mil ou mais: {spearman(col('2015-2017', 'e0')[hab >= 1e5], ea[hab >= 1e5]):.2f}")

    print("\n== 3. Contra o IFDM 2013–2023 (média da área nos três anos da janela)")
    f = ler_ifdm()
    pares = (("indice", "geral"), ("saude", "saude"), ("educacao", "educacao"), ("renda", "renda"))
    ifdm_j = {}
    for j in janelas:
        a, b = int(j[:4]), int(j[-4:])
        if b > 2023:
            continue
        ifdm_j[j] = {ar: np.array([np.nanmean([f[ar].get((i[:6], y), np.nan) for y in range(a, b + 1)]) for i in ids])
                     for _, ar in pares}
    print("  correlação de postos, nível:      " + "  ".join(f"{n:>9s}" for n, _ in pares))
    for j in ifdm_j:
        print(f"    {j}                   " + "  ".join(f"{spearman(col(j, n), ifdm_j[j][ar]):9.2f}" for n, ar in pares))
    j0, j1 = "2015-2017", "2021-2023"
    print(f"  mudança de {j0} a {j1}, correlação de postos (todas | 20 mil ou mais | 100 mil ou mais):")
    for n, ar in pares:
        dn, di = col(j1, n) - col(j0, n), ifdm_j[j1][ar] - ifdm_j[j0][ar]
        print(f"    {n:10s} {spearman(dn, di):5.2f} | {spearman(dn[hab >= 2e4], di[hab >= 2e4]):5.2f} | "
              f"{spearman(dn[hab >= 1e5], di[hab >= 1e5]):5.2f}   mediana da mudança: nossa {np.nanmedian(dn):+.3f}, IFDM {np.nanmedian(di):+.3f}")

    print("\n== 4. Estabilidade: posição de uma janela para a seguinte")
    pos = {j: postos(-col(j, "indice")) + 1 for j in janelas}
    print("  transição                 mediana   95º percentil   mais de 1.000 posições")
    for j0, j1 in zip(janelas, janelas[1:]):
        d = np.abs(pos[j1] - pos[j0])
        print(f"    {j0} → {j1}   {np.median(d):6.0f}   {np.percentile(d, 95):12.0f}   {(d > 1000).sum():8d}")
    d_tot = np.stack([np.abs(pos[b] - pos[a]) for a, b in zip(janelas, janelas[1:])])     # (transições, n)
    for lo, hi, rot in FAIXAS:
        m = (hab >= lo) & (hab < hi)
        print(f"    cidades de {rot}: mediana {np.median(d_tot[:, m]):.0f}, 95º percentil {np.percentile(d_tot[:, m], 95):.0f}")
    print("  saltos de mais de 1.000 posições: de onde vêm (a dimensão que mais mudou, em log, como pesa na média geométrica)")
    motivo, troca = Counter(), 0
    por_transicao = defaultdict(Counter)
    for t, (j0, j1) in enumerate(zip(janelas, janelas[1:])):
        for k in np.where(d_tot[t] > 1000)[0]:
            i = ids[k]
            if S[j0][i]["vida_longa_da"] != S[j1][i]["vida_longa_da"]:
                troca += 1
            dl = []
            for dim_ in DIMS:
                a_, b_ = S[j0][i][dim_], S[j1][i][dim_]
                if a_ and b_:
                    dl.append((abs(np.log(max(float(b_), 0.01)) - np.log(max(float(a_), 0.01))), dim_))
            principal = max(dl)[1]
            motivo[principal] += 1
            por_transicao[f"{j0}→{j1}"][principal] += 1
    tot = sum(motivo.values())
    print(f"    {tot} saltos; " + ", ".join(f"{d_} {100 * c / tot:.0f}%" for d_, c in motivo.most_common()))
    print(f"    em {troca} ({100 * troca / max(tot, 1):.0f}%) a vida longa trocou entre a da cidade e a da região")
    for t, c in por_transicao.items():
        print(f"    {t}: " + ", ".join(f"{d_} {n}" for d_, n in c.most_common(3)))
    small = hab < 2e4
    print(f"    {100 * small[np.where(d_tot > 1000)[1]].mean():.0f}% dos saltos são de cidades com menos de 20 mil habitantes")


if __name__ == "__main__":
    main()
