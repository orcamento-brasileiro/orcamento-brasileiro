"""Escreve os dados de QuemFinancia.lean (o bloco entre as linhas "DADOS"); as contas ficam à mão.

Uso, da raiz do repositório:

    python3 -I analises/quem-financia/gera_dados.py arrecadacao-estado.csv

- `pof-2024-2025.json`: as famílias por faixa de renda (IBGE, POF 2024-2025), gerado por `pof_2024_2025.py`;
- `arrecadacao-estado.csv`: dados abertos da Receita, https://www.gov.br/receitafederal/dados/arrecadacao-estado.csv
  (só para repartir o imposto de renda retido na fonte de 2025 entre salários, aplicações e remessas);
- o resto já está no repositório: `pipeline/referencia/caminho-impostos.json` (impostos de 2025 e o
  caminho entre os governos) e `analises/imposto-topo/resultados.json` (as faixas da Receita).
"""
import csv
import io
import json
import pathlib
import re
import sys
from fractions import Fraction as Fr

AQUI = pathlib.Path(__file__).resolve().parent
W = AQUI.parent.parent
CSV = sys.argv[1]
cam = json.load(open(W / "pipeline/referencia/caminho-impostos.json"))
topo = json.load(open(W / "analises/imposto-topo/resultados.json"))
pof = json.load(open(AQUI / "pof-2024-2025.json"))


def retido_2025(caminho):
    """Soma de 2025 do imposto de renda retido na fonte, por tipo (R$ bilhões, uma casa)."""
    t = open(caminho, "rb").read().decode("latin1")
    linhas = list(csv.reader(io.StringIO(t), delimiter=";"))
    cab = linhas[0]
    col = {k: cab.index(f"IRRF - {n}") for k, n in (("trabalho", "RENDIMENTOS DO TRABALHO"),
           ("capital", "RENDIMENTOS DO CAPITAL"), ("remessas", "REMESSAS P/ EXTERIOR"), ("outros", "OUTROS RENDIMENTOS"))}
    ano = [x for x in linhas[1:] if x and x[0] == "2025"]
    assert len({x[1] for x in ano}) == 12, "faltam meses de 2025"
    return {k: round(sum(float((x[i] or "0").replace(",", ".")) for x in ano) / 1e9, 1) for k, i in col.items()}


arr = retido_2025(CSV)


def q(x):
    """Racional do Lean a partir de número decimal ou Fraction."""
    f = x if isinstance(x, Fr) else Fr(str(x))
    return f"{f.numerator}" if f.denominator == 1 else f"{f.numerator} / {f.denominator}"


familias = [Fr(str(x)).limit_denominator(1) for x in pof["familias"]]
renda = [Fr(str(x)) for x in pof["renda"]]
contrib = [Fr(str(x)) for x in pof["contribuicoes"]]
assert len(pof["gastos"]) == 132
consumo = [sum(Fr(g["hoje"]) * Fr(str(g["valores"][i])) for g in pof["gastos"]) for i in range(7)]

comp = {k: {x["nome"]: x["valor"] for x in v} for k, v in cam["composicao"].items()}
fl = {}
for f in cam["fluxos"]:
    if f["tipo"] == "imposto":
        fl.setdefault(f["de"][2:], {})[f["para"][2:]] = f["valor"]

U, E, M = "uniao", "estados", "prefeituras"
P = []  # (nome, gov, valor, chave_dono, chave_preco)
def pedaco(nome, gov, valor, kd, kp=None):
    P.append((nome, gov, valor, kd, kp or kd))

for imp, gov in (("icms", E), ("iss", E), ("iss", M), ("cofins", U), ("ipi", U), ("importacao", U), ("iof", U)):
    pedaco(imp, gov, fl[imp][gov], "consumo")
pedaco("cide", U, comp["outros-federais"]["CIDE dos combustíveis"], "consumo")
pedaco("inss", U, fl["inss"][U], "salario")
pedaco("salario-educacao", U, comp["outros-federais"]["Salário-educação (das empresas, para a educação básica)"], "salario")
pedaco("irpf", U, comp["ir"]["Pessoas físicas (declaração anual)"], "ir")
IRRF = "irrf"  # o retido na fonte entra como um pedaço repartido no Lean
pedaco("ir-servidores", E, fl["ir"][E], "ir")
pedaco("ir-servidores", M, fl["ir"][M], "ir")
pedaco("irpj", U, comp["ir"]["Empresas"], "dividendos", "consumo")
pedaco("csll", U, fl["csll"][U], "dividendos", "consumo")
for imp, gov in (("ipva", E), ("itcmd", E), ("iptu", E), ("iptu", M), ("itbi", M), ("taxas", E), ("taxas", M)):
    pedaco(imp, gov, fl[imp][gov], "renda")
pedaco("itr", U, comp["outros-federais"]["ITR (imposto das terras rurais)"], "renda")
pedaco("outras-federais", U, comp["outros-federais"]["Outras receitas da Receita Federal (taxas, contribuições menores, multas)"], "renda")
pedaco("royalties", U, fl["royalties"][U], "fora")

irrf_total = comp["ir"]["Descontado na fonte (salários, aplicações, remessas)"]

faixas_r = [(f["de_sm"], f["ate_sm"], f["renda_bi"], f["ir"], f["exclusiva"], f["dividendos"]) for f in topo["faixas"]]

fx = [(f["de"][2:], f["para"][2:], f["chave"], f["valor"]) for f in cam["fluxos"] if f["tipo"] in ("obrigatorio", "programa")]

L = []
w = L.append
w("""/-- As 7 faixas da POF, em salários mínimos de 2025 (R$ 1.518): até 2, 2 a 3, 3 a 6, 6 a 10, 10 a 15,
15 a 25, mais de 25. -/
def limites : List Rat := [0, 2, 3, 6, 10, 15, 25]
""")
w(f"/-- Famílias em cada faixa (POF 2024-2025, tabela 1.1.1). -/\ndef familias : List Rat := [{', '.join(q(x) for x in familias)}]\n")
w(f"/-- Renda média mensal da família, com a variação patrimonial (tabela 2.1.1). -/\ndef renda : List Rat := [{', '.join(q(x) for x in renda)}]\n")
w(f"/-- Contribuições trabalhistas (INSS e outras) da família por mês (tabela 1.1.1). -/\ndef inss : List Rat := [{', '.join(q(x) for x in contrib)}]\n")
w(f"/-- Imposto no preço do que a família compra, por mês: os 132 gastos da POF 2024-2025 vezes a carga de\nhoje de cada um, a mesma de `Familias.atual`. -/\ndef consumo : List Rat := [{', '.join(q(x) for x in consumo)}]\n")
w("""/-- Uma faixa da Receita: de e até quantos salários mínimos (2024), renda do ano (R$ bilhões) e,
de cada R$ 1 de renda, quanto é imposto de renda, renda de aplicação e lucro de empresa. -/
structure FaixaR where
  de : Rat
  ate : Option Rat
  renda : Rat
  ir : Rat
  aplicacao : Rat
  lucro : Rat
""")
w("def receita : List FaixaR := [\n" + ",\n".join(
    f"  ⟨{q(de)}, {('some (' + q(ate) + ')') if ate is not None else 'none'}, {q(r)}, {q(i)}, {q(e)}, {q(d)}⟩"
    for de, ate, r, i, e, d in faixas_r) + "]\n")
w("""/-- Onde mora quem está em cada faixa da Receita (POF 2024-2025, microdados, `pof_moradia.py`): de
cada R$ 1 de renda das pessoas dessa faixa, quanto está em famílias de cada uma das 7 faixas da POF.
Acima de 30 salários mínimos, tudo na faixa de cima (a família ganha pelo menos o que a pessoa ganha). -/
def moradia : List (List Rat) := [\n""" + ",\n".join(
    "  [" + ", ".join(q(x) for x in m["partes"]) + "]" for m in pof["moradia"]) + "]\n")
assert len(pof["moradia"]) == len(faixas_r)
w("""inductive Chave where
  | consumo | inss | ir | aplicacao | lucro | renda | fora
  deriving DecidableEq, Repr

inductive Gov where
  | uniao | estados | prefeituras | fundos
  deriving DecidableEq, Repr

/-- Um pedaço da arrecadação de 2025 (R$ bilhões): o imposto, quem cobra, e a chave nos dois casos
do imposto das empresas (no dono, no preço). -/
structure Pedaco where
  nome : String
  gov : Gov
  valor : Rat
  dono : Chave
  preco : Chave
""")
cmap = {"consumo": "consumo", "salario": "inss", "ir": "ir", "dividendos": "lucro", "renda": "renda", "fora": "fora"}
gmap = {U: ".uniao", E: ".estados", M: ".prefeituras"}
rows = [f'  ⟨"{n}", {gmap[g]}, {q(v)}, .{cmap[kd]}, .{cmap[kp]}⟩' for n, g, v, kd, kp in P]
w("/-- Os impostos de 2025, menos o retido na fonte da União (abaixo). -/\ndef pedacosBase : List Pedaco := [\n" + ",\n".join(rows) + "]\n")
w(f"""/-- Imposto de renda retido na fonte pela União em 2025 (RTN), R$ bilhões. -/
def retido : Rat := {q(irrf_total)}

/-- Arrecadação de 2025 da Receita (R$ bilhões), para repartir o retido: salários, aplicações,
remessas ao exterior e outros rendimentos. -/
def retidoTrabalho : Rat := {q(arr['trabalho'])}
def retidoCapital : Rat := {q(arr['capital'])}
def retidoRemessas : Rat := {q(arr['remessas'])}
def retidoOutros : Rat := {q(arr['outros'])}
""")
gm = {"uniao": ".uniao", "estados": ".estados", "prefeituras": ".prefeituras", "fundos": ".fundos"}
w("/-- Os repasses entre governos em 2025 (R$ bilhões): de, para, qual e quanto. -/\ndef repasses : List (Gov × Gov × String × Rat) := [\n" + ",\n".join(
    f'  ({gm[a]}, {gm[b]}, "{c}", {q(v)})' for a, b, c, v in fx) + "]\n")
bloco = "\n".join(L)
alvo = AQUI / "QuemFinancia.lean"
lean = alvo.read_text()
ini, fim = "-- DADOS: início (gerado por gera_dados.py; não editar à mão)\n", "\n-- DADOS: fim\n"
a, b = lean.index(ini) + len(ini), lean.index(fim)
alvo.write_text(lean[:a] + bloco + lean[b:])
print("ok:", len(P), "pedaços; retido 2025:", arr)
