"""Compara a dimensão de contas do protótipo com o IFGF (Firjan), 2015–2024.

    pipeline/.venv/bin/python -I docs/indice-gestao/prototipo/compara_ifgf.py <Evolucao_por_Indicador_2013_a_2024_IFGF_2025.xlsx> [resultado.csv]

A planilha do IFGF 2025 (série 2013–2024 recalculada com a metodologia atual) é baixada de
https://portal.firjan.com.br/data/files/86/20/2F/AC/1345991031B91689D8284EA8/Evolucao_por_Indicador_2013_a_2024_IFGF_2025.xlsx
(página "Análises e Rankings" do IFGF; sem cadastro). Cinco abas: Geral, Autonomia, Gastos com Pessoal, Liquidez e
Investimentos, uma linha por município (código IBGE de 6 dígitos) e uma coluna por ano.

O segundo argumento, opcional, é o resultado do protótipo do índice de desenvolvimento (saida/resultado.csv daquele
protótipo), para medir quanto cada índice anda com o desenvolvimento.
"""
from __future__ import annotations

import csv
import statistics
import sys
from collections import defaultdict
from pathlib import Path

import openpyxl

AQUI = Path(__file__).parent
SAIDA = AQUI / "saida"
ABAS = {"IFGF Geral": "geral", "IFGF Autonomia": "autonomia", "IFGF Gastos com Pessoal": "pessoal",
        "IFGF Liquidez": "liquidez", "IFGF Investimentos": "investimentos"}


def ler_ifgf(arq: Path) -> dict[tuple[str, int], dict[str, float]]:
    wb = openpyxl.load_workbook(arq, read_only=True, data_only=True)
    dados: dict[tuple[str, int], dict[str, float]] = defaultdict(dict)
    for ws in wb.worksheets:
        nome = ABAS.get(ws.title.strip())
        if not nome:
            continue
        linhas = ws.iter_rows(values_only=True)
        cab = next(linhas)
        anos = [int(str(c)[-4:]) if c and str(c)[-4:].isdigit() else None for c in cab]
        for r in linhas:
            if not r or not r[0]:
                continue
            cod = str(r[0]).strip()[:6]
            for ano, v in zip(anos, r):
                if ano and v not in (None, "", "-"):
                    try:
                        dados[(cod, ano)][nome] = float(v)
                    except ValueError:
                        pass
    return dados


def ler_csv(arq: Path) -> list[dict]:
    with open(arq, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def postos(xs: list[float]) -> list[float]:
    ordem = sorted(range(len(xs)), key=lambda i: xs[i])
    r = [0.0] * len(xs)
    i = 0
    while i < len(ordem):
        j = i
        while j + 1 < len(ordem) and xs[ordem[j + 1]] == xs[ordem[i]]:
            j += 1
        for k in range(i, j + 1):
            r[ordem[k]] = (i + j) / 2
        i = j + 1
    return r


def spearman(pares: list[tuple[float, float]]) -> tuple[float, int]:
    pares = [(a, b) for a, b in pares if a is not None and b is not None]
    if len(pares) < 10:
        return float("nan"), len(pares)
    a, b = zip(*pares)
    return statistics.correlation(postos(list(a)), postos(list(b))), len(pares)


def f(x: str) -> float | None:
    return float(x) if x not in ("", None) else None


def main() -> None:
    ifgf = ler_ifgf(Path(sys.argv[1]))
    nossa = {(r["ibge"][:6], int(r["ano"])): r for r in ler_csv(SAIDA / "notas_fiscal.csv")}
    brutos = {(r["ibge"][:6], int(r["ano"])): r for r in ler_csv(SAIDA / "fiscal.csv")}

    print("Cobertura (prefeituras com nota):")
    print("ano  IFGF  nós   só nós  dimensão mediana: com IFGF / sem IFGF")
    for ano in range(2015, 2025):
        com_ifgf = {k[0] for k, v in ifgf.items() if k[1] == ano and "geral" in v}
        nos = {k[0] for k, v in nossa.items() if k[1] == ano and v["contas"]}
        so_nos = nos - com_ifgf
        m1 = statistics.median(float(nossa[(c, ano)]["contas"]) for c in nos & com_ifgf)
        m2 = statistics.median(float(nossa[(c, ano)]["contas"]) for c in so_nos) if so_nos else float("nan")
        print(f"{ano} {len(com_ifgf):5} {len(nos):5} {len(so_nos):6}  {m1:.3f} / {m2:.3f}")

    print("\nCorrelação de postos, nossa nota × IFGF (por ano):")
    print("ano  geral  sem-autonomia  pessoal  liquidez  investimento(ano)  investimento(3 anos)  autonomia×tributos")
    for ano in range(2015, 2025):
        pares = defaultdict(list)
        for (c, a), v in ifgf.items():
            if a != ano or (c, a) not in nossa:
                continue
            n = nossa[(c, a)]
            b = brutos.get((c, a), {})
            sem_aut = ([v[k] for k in ("pessoal", "liquidez", "investimentos") if k in v])
            pares["geral"].append((v.get("geral"), f(n["contas"])))
            pares["sem"].append((statistics.mean(sem_aut) if len(sem_aut) == 3 else None, f(n["contas"])))
            pares["pessoal"].append((v.get("pessoal"), f(n["n_pessoal"])))
            pares["liquidez"].append((v.get("liquidez"), f(n["n_caixa_livre"])))
            inv_ano = None
            if b and b.get("receita") and b.get("investimentos") not in ("", None):
                inv_ano = (float(b["investimentos"]) + float(b["inversoes"] or 0)) / float(b["receita"])
            pares["inv_ano"].append((v.get("investimentos"), inv_ano))
            pares["inv3"].append((v.get("investimentos"), f(n["n_investimento"])))
            pares["aut"].append((v.get("autonomia"), f(n["tributos"])))
        linha = "  ".join(f"{spearman(pares[k])[0]:.2f}" for k in ("geral", "sem", "pessoal", "liquidez", "inv_ano", "inv3", "aut"))
        print(f"{ano}  {linha}")

    print("\nIFGF 2024 e nossa nota 2024 por faixa de população (medianas):")
    faixas = [(0, 5e3), (5e3, 2e4), (2e4, 1e5), (1e5, 5e5), (5e5, 1e9)]
    for lo, hi in faixas:
        cs = [k for k, v in nossa.items() if k[1] == 2024 and v["contas"] and v["pop"] and lo <= float(v["pop"]) < hi]
        g = [ifgf[k]["geral"] for k in cs if "geral" in ifgf.get(k, {})]
        a = [ifgf[k]["autonomia"] for k in cs if "autonomia" in ifgf.get(k, {})]
        z = sum(1 for x in a if x == 0)
        nos = [float(nossa[k]["contas"]) for k in cs]
        print(f"{int(lo):>7}–{int(hi) if hi < 1e9 else '':<7} IFGF {statistics.median(g):.3f}  autonomia {statistics.median(a):.3f}"
              f" (zero em {z} de {len(a)})  nossa {statistics.median(nos):.3f}")

    if len(sys.argv) > 2:
        dev = {r["ibge"][:6]: r for r in ler_csv(Path(sys.argv[2]))}
        print("\nCom o índice de desenvolvimento (janela 2022–2024; médias 2022–2024 de cada nota):")
        def media(fonte, c, campo):
            xs = [fonte[(c, a)].get(campo) for a in (2022, 2023, 2024) if (c, a) in fonte]
            xs = [float(x) for x in xs if x not in (None, "")]
            return statistics.mean(xs) if xs else None
        for rotulo, fonte, campo in (("IFGF geral", ifgf, "geral"), ("IFGF autonomia", ifgf, "autonomia"),
                                     ("IFGF pessoal", ifgf, "pessoal"), ("IFGF liquidez", ifgf, "liquidez"),
                                     ("IFGF investimentos", ifgf, "investimentos"), ("nossa dimensão", nossa, "contas")):
            pd = [(media(fonte, c, campo), f(d["indice"])) for c, d in dev.items()]
            pr = [(media(fonte, c, campo), f(d["renda"])) for c, d in dev.items()]
            print(f"  {rotulo:20} × índice {spearman(pd)[0]:.2f}   × renda {spearman(pr)[0]:.2f}")


if __name__ == "__main__":
    main()
