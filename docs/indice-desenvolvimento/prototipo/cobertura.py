"""Cobertura do registro de óbitos por estado e região imediata, com os Censos 2010 e 2022.

    pipeline/.venv/bin/python docs/indice-desenvolvimento/prototipo/cobertura.py   # depois de dados.py

Método do crescimento balanceado generalizado (Hill, 1987; manual "Tools for Demographic Estimation",
IUSSP/ONU). Numa população, para cada idade a, entre dois censos:

    entradas na idade a+ / pessoas-ano a+  −  crescimento de a+  =  (1/c) × óbitos a+ / pessoas-ano a+  +  constante

c é a parte dos óbitos que o registro capta (relativa à cobertura média dos dois Censos). Com as idades de 15 a 65
anos, a reta pelos pontos dá 1/c como inclinação (regressão ortogonal, a razão dos desvios-padrão, como no manual);
a constante mede a diferença de cobertura entre os dois Censos.

Supõe população fechada. A migração entre os Censos distorce a conta, mais nas regiões pequenas e nas que
perderam ou ganharam muitos jovens: por isso a cobertura das regiões só é usada relativa à do seu estado, e
puxada para ela quando a região tem poucos óbitos (ver fator_relativo), e descartada quando os dois Censos
discordam demais (ver confiavel).

Saída: saida/cobertura.csv (tipo, área, cobertura, razão de cobertura dos Censos, óbitos, população em 2022).
"""
import csv
import math
from collections import defaultdict
from pathlib import Path

import numpy as np

AQUI = Path(__file__).parent
SAIDA = AQUI / "saida"
T = 12.0                       # anos entre 1/8/2010 e 1/8/2022
G = 17                         # grupos: 0–4, 5–9, ..., 75–79, 80+
IDADES = range(8, 15)          # idades de corte 40, 45, ..., 70 (índice do grupo); de 15 a 65 a migração estraga
OBITOS_REFERENCIA = 5000
RAZAO_CENSOS = (0.9, 1.1)      # fora disto, a região mudou demais entre os Censos (migração) e a estimativa não vale      # óbitos entre Censos com que a região pesa tanto quanto o estado

# Razão entre óbitos informados e estimados (%), 2011, IDB/RIPSA, indicador A.18
# (http://tabnet.datasus.gov.br/cgi/idb2012/a1801b.htm). Estimados com os fatores da busca ativa de 2008.
IDB_2011 = {"RO": 89.7, "AC": 91.7, "AM": 84.1, "RR": 87.7, "PA": 85.0, "AP": 85.9, "TO": 87.8, "MA": 79.1,
            "PI": 88.1, "CE": 89.8, "RN": 87.6, "PB": 91.2, "PE": 93.5, "AL": 92.2, "SE": 92.7, "BA": 87.4,
            "MG": 90.8, "ES": 98.9, "RJ": 99.2, "SP": 99.2, "PR": 99.1, "SC": 96.8, "RS": 98.6, "MS": 98.9,
            "MT": 91.7, "GO": 91.5, "DF": 99.2}


def grupo(faixa: int) -> int:
    """Faixa de dados.py (0 = <1, 1 = 1–4, 2 = 5–9, ..., 17 = 80+) para o grupo de 5 anos."""
    return 0 if faixa <= 1 else faixa - 1


def ggb(n1: np.ndarray, n2: np.ndarray, d: np.ndarray, t: float = T) -> tuple[float, float]:
    """(cobertura do registro de óbitos, razão de cobertura Censo 1 / Censo 2). n1, n2, d: (17,) por grupo."""
    x, y = [], []
    for j in IDADES:
        p1, p2 = n1[j:].sum(), n2[j:].sum()
        if min(p1, p2, n1[j - 1], n2[j]) <= 0:
            continue
        py = t * math.sqrt(p1 * p2)
        entradas = t / 5 * math.sqrt(n1[j - 1] * n2[j])
        x.append(d[j:].sum() / py)
        y.append(entradas / py - math.log(p2 / p1) / t)
    x, y = np.array(x), np.array(y)
    if len(x) < 5 or x.std() == 0:
        return float("nan"), float("nan")
    inclinacao = np.sign(np.corrcoef(x, y)[0, 1]) * y.std() / x.std()
    constante = y.mean() - inclinacao * x.mean()
    return 1 / inclinacao, math.exp(t * constante)


def carregar():
    mun = {l["ibge"]: l for l in csv.DictReader((SAIDA / "municipios.csv").open())}
    n = defaultdict(lambda: np.zeros((2, G)))
    for l in csv.DictReader((SAIDA / "censos_idade.csv").open()):
        n[l["ibge"]][0 if l["censo"] == "2010" else 1, grupo(int(l["faixa"]))] += float(l["pessoas"])
    d = defaultdict(lambda: np.zeros(G))
    ign = defaultdict(float)
    for l in csv.DictReader((SAIDA / "obitos_entre_censos.csv").open()):
        f = int(l["faixa"])
        if f < 0:
            ign[l["ibge"]] += int(l["obitos"])
        else:
            d[l["ibge"]][grupo(f)] += int(l["obitos"])
    for i, k in ign.items():   # idade ignorada, na proporção das conhecidas
        if d[i].sum():
            d[i] += k * d[i] / d[i].sum()
    return mun, n, d


def por_area(mun, n, d, chave: str) -> dict[str, dict]:
    soma_n = defaultdict(lambda: np.zeros((2, G)))
    soma_d = defaultdict(lambda: np.zeros(G))
    for i, m in mun.items():
        soma_n[m[chave]] += n[i]
        soma_d[m[chave]] += d[i]
    out = {}
    for a in soma_n:
        c, k = ggb(soma_n[a][0], soma_n[a][1], soma_d[a])
        out[a] = {"cobertura": c, "k1_k2": k, "obitos": soma_d[a].sum(), "pop2022": soma_n[a][1].sum()}
    return out


def confiavel(r: dict | None) -> bool:
    """A estimativa da região só vale se a razão de cobertura entre os Censos (que absorve também a migração)
    ficar perto de 1. Fora disso aparecem as regiões de praia e estância que receberam muitos aposentados
    (litoral do RS, de SC e do PR, Caldas Novas): lá o método vê falta de registro onde há migração."""
    return (r is not None and np.isfinite(r["cobertura"]) and r["cobertura"] > 0
            and RAZAO_CENSOS[0] <= r["k1_k2"] <= RAZAO_CENSOS[1])


def fator_relativo(mun, uf: dict, reg: dict, referencia: float = OBITOS_REFERENCIA) -> dict[str, float]:
    """Por cidade: quanto multiplicar os óbitos, relativo ao estado (o nível do estado vem do IBGE, em calculo.py).
    A cobertura da região é puxada para a do estado com peso óbitos / (óbitos + referencia), e o fator
    fica entre 0,8 e 1,6. Com referencia = 0, usa a cobertura da região sem puxar (para a conta da região inteira)."""
    fator = {}
    for i, m in mun.items():
        cu, r = uf[m["uf"]]["cobertura"], reg.get(m["imediata"])
        if not confiavel(r):
            fator[i] = 1.0
            continue
        w = r["obitos"] / (r["obitos"] + referencia)
        cr = w * r["cobertura"] + (1 - w) * cu
        fator[i] = float(np.clip(cu / cr, 0.8, 1.6))
    return fator


def main() -> None:
    mun, n, d = carregar()
    uf = por_area(mun, n, d, "uf")
    reg = por_area(mun, n, d, "imediata")
    with (SAIDA / "cobertura.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["tipo", "area", "cobertura", "k1_k2", "obitos", "pop2022"])
        for tipo, dados in (("uf", uf), ("imediata", reg)):
            for a, r in sorted(dados.items()):
                w.writerow([tipo, a, round(r["cobertura"], 4), round(r["k1_k2"], 4), round(r["obitos"]), round(r["pop2022"])])
    print("Cobertura do registro de óbitos, 2010–2022 (crescimento balanceado) x razão informados/estimados do IDB 2011")
    for sigla, r in sorted(uf.items(), key=lambda x: x[1]["cobertura"]):
        print(f"  {sigla}: {100 * r['cobertura']:5.1f}%   IDB {IDB_2011[sigla]:5.1f}%   Censos 2010/2022 = {r['k1_k2']:.3f}")
    a = np.array([[uf[s]["cobertura"], IDB_2011[s]] for s in uf])
    print(f"  correlação com o IDB: {np.corrcoef(a[:, 0], a[:, 1])[0, 1]:.2f}")
    c = np.array([r["cobertura"] for r in reg.values() if np.isfinite(r["cobertura"])])
    print(f"\nRegiões imediatas: {len(c)} com estimativa; cobertura nos percentis 5/25/50/75/95 = "
          + " / ".join(f"{100 * x:.0f}%" for x in np.percentile(c, [5, 25, 50, 75, 95])))
    fr = fator_relativo(mun, uf, reg)
    v = np.array(list(fr.values()))
    print(f"Fator relativo das cidades: percentis 5/50/95 = {np.percentile(v, 5):.2f} / {np.median(v):.2f} / "
          f"{np.percentile(v, 95):.2f}; no limite de 1,6: {(v >= 1.6).sum()}; no de 0,8: {(v <= 0.8).sum()}")
    nomes = {i: m["nome"] for i, m in mun.items()}
    for i in ("1504505", "1502509", "1501105", "1504901", "1502806"):   # Marajó: Melgaço, Chaves, Bagre, Muaná, Curralinho
        if i in fr:
            r = reg[mun[i]["imediata"]]
            print(f"  {nomes[i]}: região {mun[i]['imediata']} cobertura {100 * r['cobertura']:.0f}% (PA "
                  f"{100 * uf['PA']['cobertura']:.0f}%), fator {fr[i]:.2f}")


if __name__ == "__main__":
    main()
