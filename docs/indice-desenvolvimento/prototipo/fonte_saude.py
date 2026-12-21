"""Dados da dimensão saúde, por cidade de residência e ano (2015–2024).

    pipeline/.venv/bin/python docs/indice-desenvolvimento/prototipo/fonte_saude.py   # depois de dados.py

Grava saida/saude.csv com: ibge, ano, nascidos, consultas_7 (nascidos cuja mãe fez 7 ou mais consultas de
pré-natal), maes_ate_19 (nascidos de mães de 10 a 19 anos), obitos_infantis (menores de 1 ano, do SIM, já em
obitos.csv), internacoes e icsap (internações pelo SUS e, entre elas, as sensíveis à atenção primária, lista da
Portaria SAS/MS 221/2008).

Fontes:
- SINASC, nascidos vivos (OpenDataSUS, SINASC/csv/SINASC_{ano}_csv.zip), pelo município de residência da mãe;
- SIM, via saida/obitos.csv (dados.py);
- SIH, via data/raw/datasus/sih-agregado/RD{UF}{aa}{mm}.json, que o módulo `internacoes` do pipeline já soma
  por cidade onde o paciente mora ("t": internações, mortes, dias, valor, sensíveis à atenção primária).
"""
import csv
import io
import json
import zipfile
from collections import defaultdict
import os
from pathlib import Path

AQUI = Path(__file__).parent
SAIDA = AQUI / "saida"
RAIZ = Path(__file__).resolve().parents[3]   # a raiz do repositório
# O cache dos dados brutos; numa worktree, que não tem o data/raw, aponte ORCAMENTO_DADOS para o do checkout principal.
RAIZ_DADOS = Path(os.environ.get("ORCAMENTO_DADOS") or RAIZ / "data" / "raw")
ANOS = range(2015, 2025)


def nascimentos(seis: dict[str, str]) -> dict[tuple[str, int], list[int]]:
    """(ibge, ano) -> [nascidos, com 7+ consultas, de mães de 10 a 19 anos]."""
    cont: dict[tuple[str, int], list[int]] = defaultdict(lambda: [0, 0, 0])
    for ano in ANOS:
        arq = RAIZ_DADOS / "datasus" / f"SINASC_{ano}_csv.zip"
        with zipfile.ZipFile(arq) as z, z.open(z.namelist()[0]) as bruto:
            leitor = csv.reader(io.TextIOWrapper(bruto, encoding="latin-1", newline=""), delimiter=";")
            cab = [x.strip().upper() for x in next(leitor)]
            iM, iC, iI = (cab.index(k) for k in ("CODMUNRES", "CONSULTAS", "IDADEMAE"))
            n = 0
            for l in leitor:
                ibge = seis.get(l[iM].strip()[:6])
                if not ibge:
                    continue
                c = cont[(ibge, ano)]
                c[0] += 1
                c[1] += l[iC].strip() == "4"          # 4 = 7 ou mais consultas
                idade = l[iI].strip()
                c[2] += idade.isdigit() and 10 <= int(idade) <= 19
                n += 1
        print(f"SINASC {ano}: {n:,} nascidos", flush=True)
    return cont


def internacoes(seis: dict[str, str]) -> dict[tuple[str, int], list[int]]:
    """(ibge, ano) -> [internações, sensíveis à atenção primária]."""
    cont: dict[tuple[str, int], list[int]] = defaultdict(lambda: [0, 0])
    for arq in sorted((RAIZ_DADOS / "datasus" / "sih-agregado").glob("RD*.json")):
        ano = 2000 + int(arq.stem[4:6])
        if ano not in ANOS:
            continue
        for ibge6, v in json.loads(arq.read_text()).items():
            ibge = seis.get(ibge6)
            if ibge:
                cont[(ibge, ano)][0] += v["t"][0]
                cont[(ibge, ano)][1] += v["t"][4]
    return cont


def main() -> None:
    mun = [l["ibge"] for l in csv.DictReader((SAIDA / "municipios.csv").open())]
    seis = {i[:6]: i for i in mun}
    infantis: dict[tuple[str, int], float] = defaultdict(float)
    for l in csv.DictReader((SAIDA / "obitos.csv").open()):
        if l["grupo"] == "todos" and l["faixa"] == "0":
            infantis[(l["ibge"], int(l["ano"]))] += int(l["obitos"])
    nasc = nascimentos(seis)
    inter = internacoes(seis)
    with (SAIDA / "saude.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ibge", "ano", "nascidos", "consultas_7", "maes_ate_19", "obitos_infantis", "internacoes", "icsap"])
        for i in mun:
            for a in ANOS:
                n = nasc.get((i, a), [0, 0, 0])
                h = inter.get((i, a), [0, 0])
                w.writerow([i, a, *n, int(infantis.get((i, a), 0)), *h])
    for a in ANOS:
        tn = sum(v[0] for (i, y), v in nasc.items() if y == a)
        ti = sum(v for (i, y), v in infantis.items() if y == a)
        th = sum(v[0] for (i, y), v in inter.items() if y == a)
        ts = sum(v[1] for (i, y), v in inter.items() if y == a)
        t7 = sum(v[1] for (i, y), v in nasc.items() if y == a)
        print(f"{a}: mortalidade infantil {1000 * ti / tn:.1f} por mil; pré-natal 7+ {100 * t7 / tn:.0f}%; "
              f"internações sensíveis à atenção primária {100 * ts / max(th, 1):.1f}% de {th:,}")


if __name__ == "__main__":
    main()
