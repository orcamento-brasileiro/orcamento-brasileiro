"""Teste: a coleta da folha municipal funciona fora do Mac (num servidor do GitHub Actions)?

Para cada robô (menos o da IPM), pega até 3 órgãos que o estado dá como coletados, espalhados pela lista, e chama o
robô direto, pedindo 1 mês. Não grava nada: nem estado/, nem politicos/, nem o bucket. A saída é um CSV com o
resultado de cada órgão, para comparar o Actions com o Mac rodando a mesma amostra.

    uv run --project pipeline python .github/scripts/folha-amostra.py --parte 0 --partes 6 --saida amostra-0.csv
"""

from __future__ import annotations

import argparse
import csv
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, wait
from urllib.parse import urlparse

from orcamento_pipeline.folha_municipal import robos
from orcamento_pipeline.folha_municipal.comum import ORGAOS, PASTA_ESTADO, SemConsulta, chave_orgao, ler_csv

FORA = {"ipm"}
POR_ROBO = 3
LIMITE_S = 240


def amostra() -> list[tuple[str, dict]]:
    todos = robos.carregar()
    orgaos = ler_csv(ORGAOS)
    saida = []
    for nome in sorted(todos):
        if nome in FORA:
            continue
        coletados = {chave_orgao(r["uf"], r["municipio"], r["orgao"])
                     for r in ler_csv(PASTA_ESTADO / f"{nome}.csv") if r.get("situacao") == "coletado"}
        empresas = set(getattr(todos[nome], "EMPRESAS", ()))
        lista = [o for o in orgaos if o["empresa"] in empresas and o.get("link")
                 and chave_orgao(o["uf"], o["municipio"], o["orgao"]) in coletados]
        if not lista:
            continue
        idx = sorted({0, len(lista) // 2, len(lista) - 1})[:POR_ROBO]
        saida += [(nome, lista[i]) for i in idx]
    return saida


def um(nome: str, o: dict) -> dict:
    robo = robos.carregar()[nome]
    t = time.time()
    try:
        linhas, _ = robo.coletar(o, 1)
        res = "coletado" if any(x.bruto or x.liquido for x in linhas) else "sem-eleitos"
        n, erro = len(linhas), ""
    except SemConsulta as e:
        res, n, erro = "sem-consulta", 0, str(e)
    except Exception as e:  # noqa: BLE001
        res, n, erro = "erro", 0, f"{type(e).__name__}: {e}"
    return {"robo": nome, "uf": o["uf"], "municipio": o["municipio"], "orgao": o["orgao"],
            "host": urlparse(o["link"]).hostname or "", "resultado": res, "linhas": n,
            "erro": " ".join(erro.split())[:240], "segundos": round(time.time() - t, 1)}


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--parte", type=int, default=0)
    p.add_argument("--partes", type=int, default=1)
    p.add_argument("--paralelo", type=int, default=8)
    p.add_argument("--saida", required=True)
    a = p.parse_args()
    tudo = amostra()
    nomes = sorted({n for n, _ in tudo})
    meus = {n for i, n in enumerate(nomes) if i % a.partes == a.parte}
    pedidos = [(n, o) for n, o in tudo if n in meus]
    print(f"parte {a.parte}/{a.partes}: {len(meus)} robôs, {len(pedidos)} órgãos", flush=True)
    campos = ["robo", "uf", "municipio", "orgao", "host", "resultado", "linhas", "erro", "segundos"]
    with open(a.saida, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=campos)
        w.writeheader()
        ex = ThreadPoolExecutor(a.paralelo)
        fut = {ex.submit(um, n, o): (n, o) for n, o in pedidos}
        inicio = {k: time.time() for k in fut}
        pendentes = set(fut)
        feitos = 0
        while pendentes:
            prontos, pendentes = wait(pendentes, timeout=10)
            for k in prontos:
                r = k.result()
                w.writerow(r)
                f.flush()
                feitos += 1
                print(f"[{feitos}/{len(pedidos)}] {r['robo']} {r['uf']} {r['municipio']} ({r['orgao']}): "
                      f"{r['resultado']} {r['erro'][:100]}", flush=True)
            # um portal que trava não segura o teste: passa do limite, vira "tempo"
            for k in [k for k in pendentes if k.running() and time.time() - inicio[k] > LIMITE_S]:
                n, o = fut[k]
                w.writerow({"robo": n, "uf": o["uf"], "municipio": o["municipio"], "orgao": o["orgao"],
                            "host": urlparse(o["link"]).hostname or "", "resultado": "tempo", "linhas": 0,
                            "erro": f"mais de {LIMITE_S} s", "segundos": LIMITE_S})
                f.flush()
                pendentes.discard(k)
                feitos += 1
            for k in pendentes:
                if not k.running():
                    inicio[k] = time.time()
    sys.stdout.flush()
    os._exit(0)   # threads presas num portal lento não seguram o processo


if __name__ == "__main__":
    main()
