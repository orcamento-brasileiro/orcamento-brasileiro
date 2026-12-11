"""Gasto da prefeitura em educação por aluno, contando as creches e escolas conveniadas (Censo Escolar).

    cd pipeline && uv run python ../docs/video-vox/aluno.py [ibge] [ano]

O site divide o gasto em educação (função 12) pelas matrículas da rede municipal. Em São Paulo isso
deixa de fora quase 290 mil crianças em creches conveniadas, que a prefeitura também paga. Aqui o
denominador soma as matrículas em escolas privadas conveniadas com o município (aba 1.3 da Sinopse
Estatística: convênio com o Município ou com Estado e Município), para a cidade e para as outras do
mesmo porte. Usa a sinopse já baixada por `uv run matriculas` (data/raw/inep).

Saída: docs/video-vox/aluno-<ibge>-<ano>.json, lida pelo prepara.py.

    cd pipeline && uv run python ../docs/video-vox/aluno.py --todas [ano]

faz a mesma conta para todas as cidades, cada uma contra as da sua faixa de população, e grava
docs/video-vox/aluno-todas-<ano>.json ({"cidades": {ibge: [por_aluno, rede, conveniadas]}, "faixas": {faixa: {mediana, n}}}),
que o cidade.py lê.
"""
import io
import json
import statistics
import sys
import zipfile
from pathlib import Path

import openpyxl

RAIZ = Path.home() / "Projects/orcamento-br"
DADOS = RAIZ / "site/public/data"
AQUI = Path(__file__).resolve().parent


def conveniadas(ano: int) -> dict[str, int]:
    z = zipfile.ZipFile(RAIZ / f"data/raw/inep/sinopse_estatistica_censo_escolar_{ano}.zip")
    nome = next(n for n in z.namelist() if n.endswith(".xlsx"))
    wb = openpyxl.load_workbook(io.BytesIO(z.read(nome)), read_only=True)
    saida = {}
    # colunas da aba 1.3: … código do município (3), total (4), conveniadas: total (5), município (6), estado (7), estado e município (8)
    for r in wb["1.3"].iter_rows(values_only=True):
        if r and len(r) > 8 and isinstance(r[3], (int, float)):
            saida[str(int(r[3]))] = int(r[6] or 0) + int(r[8] or 0)
    return saida


def todas(ano):
    cidades = json.load(open(DADOS / "cidades/municipios.json"))["cidades"]
    mat = json.load(open(DADOS / "indicadores/matriculas.json"))["anos"][str(ano)]
    conv = conveniadas(ano)
    out, faixas = {}, {}
    for c in cidades:
        k, f = str(c["ibge"]), (c.get("f") or {}).get("12", [0])[0]
        a = mat.get(k)
        if c["ibge"] == 53 or c.get("ano") != ano or not (a and a[0] and f):
            continue
        out[k] = [round(f / (a[0] + conv.get(k, 0)), 2), a[0], conv.get(k, 0)]
        faixas.setdefault(c.get("faixa"), []).append(out[k][0])
    doc = {"ano": ano, "fonte": "Tesouro Nacional (DCA, função Educação) e INEP, Censo Escolar (Sinopse, abas 1.2 e 1.3)",
           "cidades": out, "faixas": {str(fx): {"mediana": round(statistics.median(v), 2), "n": len(v)} for fx, v in faixas.items()}}
    arq = AQUI / f"aluno-todas-{ano}.json"
    arq.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")) + "\n")
    print(arq.name, len(out), "cidades;", doc["faixas"])


def main():
    if "--todas" in sys.argv:
        resto = [a for a in sys.argv[1:] if a != "--todas"]
        return todas(int(resto[0]) if resto else 2025)
    ibge = sys.argv[1] if len(sys.argv) > 1 else "3550308"
    ano = int(sys.argv[2]) if len(sys.argv) > 2 else 2025
    cidades = json.load(open(DADOS / "cidades/municipios.json"))["cidades"]
    mat = json.load(open(DADOS / "indicadores/matriculas.json"))["anos"][str(ano)]
    conv = conveniadas(ano)
    faixa = next(c for c in cidades if str(c["ibge"]) == ibge)["faixa"]
    grupo = {str(c["ibge"]): c for c in cidades if c.get("faixa") == faixa and c.get("ano") == ano and c["ibge"] != 53}
    por = {}
    for k, c in grupo.items():
        a, f = mat.get(k), (c.get("f") or {}).get("12", [0])[0]
        if a and a[0] and f:
            por[k] = f / (a[0] + conv.get(k, 0))
    c = grupo[ibge]
    out = {
        "ano": ano, "por_aluno": por[ibge], "mediana": statistics.median(por.values()), "n": len(por),
        "posicao": sorted(por.values(), reverse=True).index(por[ibge]) + 1,
        "gasto": c["f"]["12"][0], "rede_municipal": mat[ibge][0], "conveniadas": conv.get(ibge, 0),
        "fonte": "Tesouro Nacional (DCA, função Educação) e INEP, Censo Escolar (Sinopse, abas 1.2 e 1.3)",
    }
    arq = AQUI / f"aluno-{ibge}-{ano}.json"
    arq.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n")
    print(arq.name, {k: (round(v) if isinstance(v, float) else v) for k, v in out.items() if k != "fonte"})


if __name__ == "__main__":
    main()
