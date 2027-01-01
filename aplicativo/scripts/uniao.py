"""O que o Início do aplicativo precisa do governo federal e o site não guarda (juntos.mjs):

    uv run --project ../pipeline python scripts/uniao.py [ano] [pasta com os AAAAMM_Despesas.zip]

- o fundo que só o DF tem (Fundo Constitucional, unidade 73901) paga parte da saúde, da educação, dos salários e das compras de Brasília. Vem dos arquivos mensais
  da execução da despesa, do Portal da Transparência, os mesmos da página dos gastos do governo federal. As ações "Pessoal Ativo" do fundo também pagam aposentados
  e pensionistas (elementos 01 e 03): ficam de fora, como nos outros lugares, onde eles estão na Previdência (menos no estado de São Paulo, que conta os dele na Educação: a folha avisa);
- a dívida líquida do governo federal e do Banco Central no fim do ano: série 4468 do Banco Central. Já desconta o que o governo tem guardado e a receber,
  inclusive dos estados, e assim a dívida deles com a União não conta duas vezes.

Sai data/raw/aplicativo/uniao-<ano>.json, em reais: {fundo_df: {saude, educacao, salarios, compras}, divida}.
"""

import csv
import io
import json
import re
import sys
import urllib.request
import zipfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from orcamento_pipeline import cidades as c
from orcamento_pipeline.gasto_federal import PASTA_EXECUCAO

ANO = int(sys.argv[1]) if len(sys.argv) > 1 else 2025
PASTA = Path(sys.argv[2]) if len(sys.argv) > 2 else PASTA_EXECUCAO
SAIDA = c.PASTA_BRUTO.parent / "aplicativo" / f"uniao-{ANO}.json"
FUNDO_DO_DF = "73901"
ACOES = {"saude": {"009T", "00WW"}, "educacao": {"0312", "00WX"}}
APOSENTADOS = {"01", "03"}
# As mesmas linhas de scripts/somar.mjs (ELEMENTOS), por grupo da despesa: 1, pessoal; 3, o dia a dia; 4, obras e equipamentos.
SALARIOS = {("1", e) for e in ("04", "11", "12", "16", "17")}
DO_DIA_A_DIA = ("30", "32", "33", "34", "35", "36", "37", "39", "40")
COMPRAS = {("3", e) for e in DO_DIA_A_DIA} | {("4", e) for e in (*DO_DIA_A_DIA, "51", "52")}


def do_mes(arq: Path) -> Counter:
    """O que o fundo empenhou no mês, por (ação, grupo, elemento)."""
    soma: Counter = Counter()
    with zipfile.ZipFile(arq) as z, z.open(next(n for n in z.namelist() if n.endswith(".csv"))) as f:
        linhas = csv.reader(io.TextIOWrapper(f, encoding="latin-1"), delimiter=";")
        cab = next(linhas)
        uo, acao, grupo, elemento = (cab.index(n) for n in ("Código Unidade Orçamentária", "Código Ação", "Código Grupo de Despesa", "Código Elemento de Despesa"))
        valor = next(i for i, n in enumerate(cab) if n.startswith("Valor Empenhado"))
        for linha in linhas:
            if linha[uo] == FUNDO_DO_DF:
                soma[linha[acao], linha[grupo], linha[elemento].zfill(2)] += float(linha[valor].replace(".", "").replace(",", ".") or 0)
    return soma


def main() -> None:
    meses = sorted(a for a in PASTA.glob(f"{ANO}*_Despesas.zip") if re.fullmatch(rf"{ANO}(0[1-9]|1[0-2])_Despesas\.zip", a.name))
    if len(meses) != 12:
        raise SystemExit(f"{len(meses)} meses de {ANO} em {PASTA}: são precisos os 12")
    fundo: dict = {}
    with ProcessPoolExecutor(4) as ex:
        for mes in ex.map(do_mes, meses):
            for k, v in mes.items():   # somar Counter com + joga fora os estornos
                fundo[k] = fundo.get(k, 0) + v

    def soma(serve) -> int:
        return round(sum(v for k, v in fundo.items() if serve(*k)))

    partes = {
        "saude": soma(lambda a, g, e: a in ACOES["saude"] and e not in APOSENTADOS),
        "educacao": soma(lambda a, g, e: a in ACOES["educacao"] and e not in APOSENTADOS),
        "salarios": soma(lambda a, g, e: (g, e) in SALARIOS),
        "compras": soma(lambda a, g, e: (g, e) in COMPRAS),
    }
    if min(partes.values()) <= 0:
        raise SystemExit(f"o fundo do DF mudou de forma: {partes}")
    url = f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.4468/dados?formato=json&dataInicial=01/12/{ANO}&dataFinal=31/12/{ANO}"
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": c.USER_AGENT}), timeout=60, context=c.CONTEXTO_TLS) as r:
        (dezembro,) = json.load(r)
    doc = {"ano": ANO, "fundo_df": partes, "divida": round(float(dezembro["valor"]) * 1e6)}   # a série vem em milhões
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    SAIDA.write_text(json.dumps(doc), encoding="utf-8")
    print(f"fundo do DF em {ANO}: R$ {sum(fundo.values()) / 1e9:.2f} bi ao todo", doc)


if __name__ == "__main__":
    main()
