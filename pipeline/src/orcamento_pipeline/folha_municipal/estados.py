"""Notas do Índice de Transparência Verificada dos estados: o Governo e a Assembleia de cada um.

    uv run folha-municipal notas-estados

O que entra (decidido em 20/12/2026; docs/indice-transparencia-verificada.md, "Estados"):
- **Governo**, tema "folha dos servidores": o que o robô da folha do Executivo leu (supersalarios_estados.py, a
  cópia de referência pipeline/referencia/supersalarios-estados.json, no git): meses lidos, último mês, data da coleta.
- **Assembleia**, tema "verba dos deputados": o que o robô da verba leu (assembleias.py, o cache
  data/raw/assembleias/<uf>/<ano>.csv, que fica no release "dados-politicos"): meses com nota, último mês e quanto vem
  com o CNPJ de quem recebeu. Sem o cache de uma Casa, fica a linha que já estava em notas-estados.csv.
- O formato, as partes do salário, o corte pelo teto, a barreira e a marca de cada portal vêm de
  pipeline/referencia/folha-municipal/portais-estados.csv, escrito à mão a partir dos levantamentos de 22/11/2026
  (docs/levantamento-supersalarios.md, "A folha do Executivo nos 27 estados"; docs/levantamento-parlamentar.md, 9.2).
- Portal sem robô fica sem nota ("Ainda não medimos"); só a barreira vista de verdade no levantamento aparece.
- A folha da Assembleia (quanto ganham os deputados) entra como tema quando houver robô; até lá, não aparece.

Saída: pipeline/referencia/folha-municipal/notas-estados.csv, lido por indice_site.py.
"""

from __future__ import annotations

import csv
import datetime as dt
import json
from collections import Counter
from pathlib import Path

from . import comum
from .notas import NOTA_FORMATO, nota_atualidade

PORTAIS = comum.PASTA_REF / "portais-estados.csv"
NOTAS_ESTADOS = comum.PASTA_REF / "notas-estados.csv"
SUPERSALARIOS = comum.PASTA_REF.parent / "supersalarios-estados.json"
CACHE_ASSEMBLEIAS = comum.RAIZ / "data" / "raw" / "assembleias"
CAMPOS = ["uf", "orgao", "tema", "mes_coleta", "disponibilidade", "meses_com_valor", "meses_lidos", "atualidade",
          "atraso_meses", "formato", "nota_formato", "completude", "itens_conferidos", "faltam"]


def _mes(aaaa_mm: str) -> int:
    a, m = aaaa_mm.split("-")[:2]
    return int(a) * 12 + int(m) - 1


def _aaaa_mm(n: int) -> str:
    return f"{n // 12}-{n % 12 + 1:02d}"


def ler_portais() -> list[dict]:
    with PORTAIS.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def nota_governo(p: dict, e: dict, gerado: str) -> dict:
    """A folha do Executivo: os meses que o robô leu (a janela pode ser menor que 12 por limite nosso, como no RN, e
    aí a nota é sobre os meses lidos), o atraso do último mês contado do mês da coleta, e o que a folha traz."""
    coleta = gerado[:7]
    lidos = min(12, _mes(e["ate"]) - _mes(e["de"]) + 1)
    meses = min(e["meses"], lidos)
    atraso = max(0, _mes(coleta) - _mes(e["ate"]))
    partes, teto = float(p["partes"] or 0), float(p["teto"] or 0)
    faltam = (["partes"] if partes == 0 else ["partes_detalhe"] if partes < 1 else []) + (["teto"] if teto == 0 else [])
    return {
        "mes_coleta": coleta, "meses_com_valor": meses, "meses_lidos": lidos,
        "disponibilidade": round(100 * meses / lidos) if lidos else None,
        "atraso_meses": atraso, "atualidade": nota_atualidade(atraso),
        "formato": p["formato"], "nota_formato": NOTA_FORMATO.get(p["formato"]),
        # o órgão onde a pessoa trabalha (todos trazem), as partes do salário e o corte pelo teto
        "completude": round(100 * (1 + partes + teto) / 3), "itens_conferidos": 3, "faltam": "; ".join(faltam),
    }


def nota_assembleia(p: dict, pasta: Path) -> dict | None:
    """A verba dos deputados: meses com nota nos 12 antes da coleta, o atraso e quanto vem com o CNPJ."""
    arquivos = sorted(pasta.glob("20*.csv"))
    meses: Counter = Counter()
    linhas = com_cnpj = 0
    for arq in arquivos:
        with arq.open(encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                meses[f"{r['ano']}-{int(r['mes']):02d}"] += 1
                linhas += 1
                com_cnpj += len(r.get("doc", "")) == 14
    if not meses:
        return None
    # a coleta é o dia em que o robô gravou o cache (o arquivo mais novo)
    coleta = dt.date.fromtimestamp(max(a.stat().st_mtime for a in arquivos)).strftime("%Y-%m")
    fim = _mes(coleta)
    janela = {_aaaa_mm(n) for n in range(fim - 12, fim)}
    ultimo = max(meses)
    atraso = max(0, fim - _mes(ultimo))
    cnpj = com_cnpj / linhas >= 0.5
    return {
        "mes_coleta": coleta, "meses_com_valor": len(janela & set(meses)), "meses_lidos": 12,
        "disponibilidade": round(100 * len(janela & set(meses)) / 12),
        "atraso_meses": atraso, "atualidade": nota_atualidade(atraso),
        "formato": p["formato"], "nota_formato": NOTA_FORMATO.get(p["formato"]),
        # o deputado, o tipo de gasto e o CNPJ de quem recebeu
        "completude": 100 if cnpj else 67, "itens_conferidos": 3, "faltam": "" if cnpj else "cnpj",
    }


def montar() -> list[dict]:
    antigas = {}
    if NOTAS_ESTADOS.exists():
        with NOTAS_ESTADOS.open(encoding="utf-8", newline="") as f:
            antigas = {(r["uf"], r["orgao"], r["tema"]): r for r in csv.DictReader(f)}
    sup = json.loads(SUPERSALARIOS.read_text(encoding="utf-8"))
    saida = []
    for p in ler_portais():
        chave = (p["uf"], p["orgao"], p["tema"])
        n = None
        if p["robo"] == "supersalarios-estados" and p["uf"] in sup["estados"]:
            n = nota_governo(p, sup["estados"][p["uf"]], sup["gerado"])
        elif p["robo"] == "assembleias":
            n = nota_assembleia(p, CACHE_ASSEMBLEIAS / p["uf"].lower())
            if n is None and chave in antigas:
                print(f"{p['uf']} assembleia: sem o cache da verba, fica a nota de {antigas[chave]['mes_coleta']}")
                saida.append(antigas[chave])
                continue
        if n:
            saida.append({"uf": p["uf"], "orgao": p["orgao"], "tema": p["tema"], **n})
    return saida


def main(argv: list[str] | None = None) -> None:
    linhas = montar()
    with NOTAS_ESTADOS.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CAMPOS, extrasaction="ignore")
        w.writeheader()
        w.writerows(sorted(linhas, key=lambda r: (r["uf"], r["orgao"])))
    for r in linhas:
        print(f"{r['uf']} {r['orgao']:10} {r['mes_coleta']} meses {r['meses_com_valor']}/{r['meses_lidos']} "
              f"atraso {r['atraso_meses']} formato {r['formato']} completude {r['completude']}")
    print(f"{len(linhas)} órgãos com nota; {NOTAS_ESTADOS.relative_to(comum.RAIZ)}")
