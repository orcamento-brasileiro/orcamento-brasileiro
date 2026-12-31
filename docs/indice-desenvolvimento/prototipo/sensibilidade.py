"""Quanto a posição de uma cidade depende das escolhas do método, e não dos dados. Refaz o índice de 2022–2024:

- com os pisos e metas escolhidos à mão antes da calibração (PISOS_A_MAO) e com a regra de 2% em vez de 1%;
- sem cada uma das seis dimensões, uma de cada vez;
- com média aritmética em vez de geométrica, e com piso de 0,05 em vez de 0,01 na média geométrica.

Compara a posição de cada cidade em cada versão com a oficial (saida/resultado.csv) e a largura do conjunto de
posições com a faixa de 90% que vem dos dados (posicao_melhor a posicao_pior). Saída: o resumo na tela e
saida/sensibilidade.csv (por cidade: posição oficial, a melhor e a pior entre as versões)."""
import contextlib
import csv
import io
import json

import numpy as np

import calculo
import calibra
import dimensoes as dim
from dimensoes import SAIDA

DIMS = ["vida_longa", "seguranca", "saude", "educacao", "renda", "infraestrutura"]
PISOS_A_MAO = {  # os da décima segunda rodada, antes da calibração (com a projeção de 2018 do IBGE)
    "e0": (65.0, 80.0), "dcnt": (500.0, 150.0), "homicidio": (60.0, 0.0), "transito": (40.0, 0.0),
    "suicidio": (20.0, 0.0), "mort_infantil": (25.0, 5.0), "prenatal_inadequado": (0.50, 0.0),
    "maes_ate_19": (0.25, 0.05), "icsap": (0.35, 0.10), "vacinas": (50.0, 95.0), "nota_ai": (3.0, 7.5),
    "nota_af": (3.0, 7.5), "tdi_fun": (40.0, 0.0), "tdi_med": (50.0, 0.0), "aband_fun": (5.0, 0.0),
    "aband_med": (15.0, 0.0), "pobreza": (0.90, 0.05), "emprego_formal": (0.0, 0.36),
    "massa_salarial": (100.0, 2500.0), "agua": (0.40, 0.99), "esgoto": (0.0, 0.90), "lixo": (0.35, 0.99),
    "pavimento": (0.40, 1.0), "calcada": (0.30, 1.0), "bueiro": (0.0, 0.90), "iluminacao": (0.85, 1.0),
    "arvore": (0.15, 1.0), "trajeto_longo": (0.40, 0.0), "banda_larga": (0.0, 0.80), "sinal_4g": (0.40, 1.0),
    "parto_longe": (0.75, 0.05), "parede": (0.90, 1.0), "aperto": (0.12, 0.0), "superior": (0.04, 0.40),
    "creche": (0.05, 0.50),
}


def posicao(x: np.ndarray) -> np.ndarray:
    return np.argsort(np.argsort(-x)) + 1


def com_pisos(pm: dict) -> dict[str, float]:
    """Roda o cálculo com outros pisos e metas, numa pasta à parte, e devolve {ibge: índice}."""
    guarda = {k: dict(v) for k, v in (("c", calculo.PISO_META), ("d", dim.PISO_META))}
    destino = SAIDA / "sensibilidade"
    destino.mkdir(exist_ok=True)
    try:
        for k, v in pm.items():
            (calculo.PISO_META if k in calculo.PISO_META else dim.PISO_META)[k] = tuple(v)
        with contextlib.redirect_stdout(io.StringIO()):
            calculo.main(destino)
    finally:
        calculo.PISO_META.clear(); calculo.PISO_META.update(guarda["c"])
        dim.PISO_META.clear(); dim.PISO_META.update(guarda["d"])
    return {l["ibge"]: float(l["indice"]) for l in csv.DictReader((destino / "resultado.csv").open())}


def main() -> None:
    linhas = list(csv.DictReader((SAIDA / "resultado.csv").open()))
    ids = [l["ibge"] for l in linhas]
    hab = np.array([float(l["habitantes"]) for l in linhas])
    d = np.array([[float(l[k]) if l[k] != "" else np.nan for k in DIMS] for l in linhas])   # (n, 6)
    oficial = np.array([int(l["posicao"]) for l in linhas])
    faixa = np.array([int(l["posicao_pior"]) - int(l["posicao_melhor"]) for l in linhas])

    def geometrica(m, piso=0.01):
        return np.exp(dim.nanmedia(np.log(np.maximum(m, piso)), axis=1))

    versoes = {}
    for nome, pm in (("pisos à mão", PISOS_A_MAO),
                     ("regra de 2%", calibra.propor(list(csv.DictReader((SAIDA / "indicadores_serie.csv").open())), 0.02))):
        idx = com_pisos(pm)
        versoes[nome] = np.array([idx[i] for i in ids])
    for j, k in enumerate(DIMS):
        versoes[f"sem {k}"] = geometrica(np.delete(d, j, axis=1))
    versoes["média aritmética"] = dim.nanmedia(d, axis=1)
    versoes["piso 0,05"] = geometrica(d, 0.05)
    pos = {k: posicao(v) for k, v in versoes.items()}
    print(f"{'versão':22s} {'postos':>7s} {'mediana':>8s} {'até 5 mil':>10s} {'5-20 mil':>9s} {'20-100 mil':>11s} {'100 mil+':>9s}")
    faixas = ((0, 5e3), (5e3, 2e4), (2e4, 1e5), (1e5, 1e12))
    for k, p in pos.items():
        dif = np.abs(p - oficial)
        print(f"{k:22s} {np.corrcoef(p, oficial)[0, 1]:7.3f} {np.median(dif):8.0f} "
              + " ".join(f"{np.median(dif[(hab >= a) & (hab < b)]):>10.0f}" for a, b in faixas))
    todas = np.stack(list(pos.values()) + [oficial])
    amplitude = todas.max(axis=0) - todas.min(axis=0)
    print("\namplitude das posições entre todas as versões (mediana) x faixa de 90% dos dados (mediana):")
    for a, b in faixas:
        m = (hab >= a) & (hab < b)
        print(f"  {int(a):>7d}+  método {np.median(amplitude[m]):5.0f}   dados {np.median(faixa[m]):5.0f}")
    top = oficial <= 100
    print(f"\ndas 100 primeiras, ficam entre as 100 primeiras em todas as versões: {(top & (todas.max(axis=0) <= 100)).sum()}; "
          f"entre as 200: {(top & (todas.max(axis=0) <= 200)).sum()}")
    fundo = oficial > len(ids) - 100
    print(f"das 100 últimas, ficam entre as 200 últimas em todas as versões: {(fundo & (todas.min(axis=0) > len(ids) - 200)).sum()}")
    with (SAIDA / "sensibilidade.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ibge", "nome", "uf", "posicao", "posicao_melhor_metodo", "posicao_pior_metodo", *pos])
        for i, l in enumerate(linhas):
            w.writerow([l["ibge"], l["nome"], l["uf"], oficial[i], todas[:, i].min(), todas[:, i].max(), *[p[i] for p in pos.values()]])
    for c in ("3550308", "3304557", "3106200", "4106902", "5300108", "2927408", "3525003", "3505708", "3516309"):
        i = ids.index(c)
        print(f"  {linhas[i]['nome']:18s} oficial {oficial[i]:5d}  método {todas[:, i].min():5d}–{todas[:, i].max():5d}  dados {linhas[i]['posicao_melhor']}–{linhas[i]['posicao_pior']}  | "
              + " ".join(f"{k.replace('sem ', '-')[:10]} {p[i]}" for k, p in pos.items()))


if __name__ == "__main__":
    main()
