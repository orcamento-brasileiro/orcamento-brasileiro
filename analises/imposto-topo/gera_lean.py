"""Escreve os dados de QuemFinancia.lean (o bloco entre as linhas "DADOS") e confere os teoremas.

Uso, da raiz do repositório, depois de `uv run analise-imposto-topo`:

    python3 -I analises/imposto-topo/gera_lean.py
    cd analises/imposto-topo && lean QuemFinancia.lean   # Lean 4.37, sem Mathlib

Lê os mesmos insumos do comando (`insumos.json`: a POF 2024-2025, o caminho dos impostos de 2025 e o imposto
retido na fonte) e as faixas da Receita de `resultados.json`. As contas do Lean são escritas à mão; este script
confere que cada número dos teoremas é o mesmo que o comando gravou em `resultados.json` ("quem_financia").
"""
import json
import pathlib
import re
import sys
from fractions import Fraction as Fr

AQUI = pathlib.Path(__file__).resolve().parent
W = AQUI.parent.parent
ins = json.load(open(AQUI / "insumos.json"))
topo = json.load(open(AQUI / "resultados.json"))
cam, pof, arr = ins["caminho"], ins["pof"], ins["retido_fonte_2025"]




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
ini, fim = "-- DADOS: início (gerado por gera_lean.py; não editar à mão)\n", "\n-- DADOS: fim\n"
a, b = lean.index(ini) + len(ini), lean.index(fim)
alvo.write_text(lean[:a] + bloco + lean[b:])
print("dados ok:", len(P), "pedaços; retido 2025:", arr)

# Confere os teoremas contra resultados.json.
qf = topo["quem_financia"]
n = lambda x: f"{x:g}"
tupla = lambda r: f"({n(r['base'])}, {n(r['meio'])}, {n(r['alto'])}, {n(r['royalties'])})"
esperado = [
    f"familias100 = ({n(qf['familias']['base'])}, {n(qf['familias']['meio'])}, {n(qf['familias']['alto'])})",
    f"resumo .dono todos = {tupla(qf['casos']['dono']['total'])}",
    f"resumo .preco todos = {tupla(qf['casos']['preco']['total'])}",
    f"resumo .dono todos .mesmaFaixa = {tupla(qf['sem_moradia']['dono'])}",
    f"resumo .preco todos .mesmaFaixa = {tupla(qf['sem_moradia']['preco'])}",
    f"vezes .dono = {qf['casos']['dono']['vezes']} ∧ vezes .preco = {qf['casos']['preco']['vezes']}",
    *(f"(porFaixa .{c} todos).map (r100 · (soma todos)) = [{', '.join(n(x) for x in qf['casos'][c]['faixas'])}]"
      for c in ("dono", "preco")),
    *(f"resumo .{c} final.{dict(uniao="u", estados="e", prefeituras="m")[g]} = {tupla(qf['casos'][c][g])}" for c in ("dono", "preco")
      for g in ("uniao", "estados", "prefeituras")),
]
texto = re.sub(r"\s+", " ", alvo.read_text())
faltam = [e for e in esperado if e not in texto]
if faltam:
    sys.exit("os teoremas não batem com resultados.json:\n  " + "\n  ".join(faltam))
print("teoremas ok:", len(esperado), "números iguais aos de resultados.json")

# A volta: o segundo bloco de dados e os números dos teoremas, que vêm de resultados.json.
gastos, uso, vt = ins["gastos_2025"]["itens"], pof["volta"], topo["volta"]
ITENS = [i["id"] for i in vt["itens"]]
lean = alvo.read_text()
bloco = "\n".join([
    "/-- Gasto de 2025 com cada item (R$ bilhões); `sem_nivel` é a educação básica sem nível. -/",
    "def gastoItens : List (String × Rat) := [\n" + ",\n".join(f'  ("{k}", {q(v)})' for k, v in gastos.items()) + "]\n",
    f"def semNivel : Rat := {q(gastos['sem_nivel'])}\n",
    "/-- Como cada item se divide entre as 7 faixas na POF (benefícios: R$ milhões; o resto: milhares de pessoas). -/",
    "def usoVolta : List (String × List Rat) := [\n" + ",\n".join(
        f'  ("{k}", [{", ".join(q(x) for x in uso[k])}])' for k in ITENS) + "]",
])
ini, fim = "-- DADOS DA VOLTA: início (gerado por gera_lean.py; não editar à mão)\n", "\n-- DADOS DA VOLTA: fim\n"
a, b = lean.index(ini) + len(ini), lean.index(fim)
lean = lean[:a] + bloco + lean[b:]
t3 = lambda d: f"({n(d['base'])}, {n(d['meio'])}, {n(d['alto'])})"
nomes = {
    "VOLTA_TOTAL": q(Fr(str(vt["total_bi"]))),
    "VOLTA_GRUPOS": t3(vt["grupos"]),
    "VOLTA_ITENS": "[" + ", ".join(t3(i) for i in vt["itens"]) + "]",
    "VOLTA_FAMILIA": t3(vt["por_familia_mes"]),
    "IDA_DONO": t3(vt["ida_por_familia_mes"]["dono"]),
    "IDA_PRECO": t3(vt["ida_por_familia_mes"]["preco"]),
}
# Na primeira vez, os teoremas da volta tinham marcadores (VOLTA_TOTAL…) no lugar dos números; depois, o script
# só confere que os números escritos são os de resultados.json.
for nome, valor in nomes.items():
    lean = lean.replace(nome, valor)
alvo.write_text(lean)
texto = re.sub(r"\s+", " ", lean)
faltam = [f"{k} → {v}" for k, v in nomes.items() if v not in texto]
if faltam:
    sys.exit("os teoremas da volta não batem com resultados.json:\n  " + "\n  ".join(faltam))
print("volta ok:", len(ITENS), "itens; teoremas com os números de resultados.json")
