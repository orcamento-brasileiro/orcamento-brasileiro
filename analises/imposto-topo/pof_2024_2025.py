# /// script
# dependencies = ["python-calamine"]
# ///
"""Tira das tabelas da POF 2024-2025 (IBGE) o que a conta usa e grava pof-2024-2025.json.

    uv run --script analises/imposto-topo/pof_2024_2025.py Despesas.zip Rendimentos.zip docs/analises-lean/Analises/Familias.lean

Os dois zip são os "Primeiros Resultados" da POF 2024-2025, em
https://ftp.ibge.gov.br/Orcamentos_Familiares/Pesquisa_de_Orcamentos_Familiares_2024_2025/Primeiros_Resultados/xlsx/
(Despesas_Brasil_e_situacao_do_domicilio_XLSX.zip e Rendimentos_Brasil_e_situacao_do_domicilio_XLSX.zip).
Tabelas usadas: 1.1.1 (despesas por faixa de renda, número de famílias), 1.1.7 (alimentação) e 2.1.1 (renda).

Os 132 gastos são os mesmos do estudo das famílias (`Familias.lean`, POF 2017-2018), na mesma ordem: o
script confere nome por nome e leva junto a carga de imposto de hoje de cada um (`hoje`).
"""
import io
import json
import pathlib
import re
import sys
import unicodedata
import zipfile
from fractions import Fraction as Fr

from python_calamine import CalamineWorkbook

DESP, REND, FAM = sys.argv[1:4]
SAIDA = pathlib.Path(__file__).resolve().parent / "pof-2024-2025.json"


def aba(zip_, comeco, nome):
    z = zipfile.ZipFile(zip_)
    arq = next(n for n in z.namelist() if n.endswith(".xlsx") and pathlib.Path(n).name.startswith(comeco))
    linhas = []
    for r in CalamineWorkbook.from_filelike(io.BytesIO(z.read(arq))).get_sheet_by_name(nome).to_python():
        if len(r) > 8 and isinstance(r[0], str) and r[0].strip() and all(isinstance(x, (int, float)) or x == "-" for x in r[2:9]):
            linhas.append((len(r[0]) - len(r[0].lstrip()), r[0].strip(), [0.0 if x == "-" else float(x) for x in r[2:9]]))
    return linhas


def folhas(ls):
    """As linhas sem subitens: os gastos de verdade."""
    return [(n, v) for i, (ind, n, v) in enumerate(ls) if not (i + 1 < len(ls) and ls[i + 1][0] > ind)]


def simples(x):
    x = unicodedata.normalize("NFKD", x).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z]", "", x)


desp = aba(DESP, "Tab 1.1.1 ", "1.1.1")
alim = aba(DESP, "Tab 1.1.7 ", "1.1.7")
rend = aba(REND, "Tab 2.1.1 ", "2.1.1")
linha = lambda ls, nome: next(v for _, n, v in ls if n == nome)
nomes = [n for _, n, _ in desp]
novos = folhas([x for x in alim if not x[1].startswith(("Número de famílias", "Tamanho médio"))]) + \
    folhas(desp[nomes.index("Habitação"):nomes.index("Outras despesas correntes")])

fam = open(FAM).read()
gastos = re.findall(r'⟨"([^"]+)", [\d/ ]+, ([\d/ ]+), (?:true|false), "[^"]*",', fam)
assert len(gastos) == 132 and len(novos) == 132, (len(gastos), len(novos))
for (novo, _), (velho, _) in zip(novos, gastos):
    a, b = simples(novo), simples(re.sub(r"^[\d.]+ ", "", velho))
    assert a[:6] in b or b[:6] in a, (velho, novo)

antes = json.load(open(SAIDA)) if SAIDA.exists() else {}
json.dump({
    "fonte": "IBGE, POF 2024-2025, Primeiros Resultados, tabelas 1.1.1, 1.1.7 e 2.1.1 (Brasil)",
    "salario_minimo": 1518,
    "faixas_reais": [0, 3036, 4554, 9108, 15180, 22770, 37950],
    "familias": linha(desp, "Número de famílias"),
    "renda": linha(rend, "Rendimento total e variação patrimonial"),
    "impostos_diretos": linha(desp, "Impostos"),
    "contribuicoes": linha(desp, "Contribuições trabalhistas"),
    "gastos": [{"nome": velho, "hoje": h.replace(" ", ""), "valores": v} for (_, v), (velho, h) in zip(novos, gastos)],
    **({"moradia": antes["moradia"]} if "moradia" in antes else {}),  # de pof_moradia.py
}, open(SAIDA, "w"), ensure_ascii=False, indent=1)
print("ok:", SAIDA.name, "132 gastos casados")
