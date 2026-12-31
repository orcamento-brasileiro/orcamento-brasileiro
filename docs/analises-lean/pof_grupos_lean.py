"""Escreve Analises/GruposDados.lean a partir de pof-grupos.json (saída de pof_grupos.py).

    python3 -I pof_grupos_lean.py pof-grupos.json > Analises/GruposDados.lean
"""
import json
import sys
from fractions import Fraction as F

d = json.load(open(sys.argv[1]))


def q(x):
    f = F(str(x)).limit_denominator(100)
    return str(f.numerator) if f.denominator == 1 else f"{f.numerator} / {f.denominator}"


RECORTES = [("faixa", "faixa de renda"), ("cor", "cor ou raça"), ("cor2", "cor ou raça, em 3"),
            ("sexo", "sexo"), ("regiao", "região"), ("situacao", "cidade ou campo"),
            ("fonte", "maior fonte de renda"), ("cor_faixa", "cor ou raça em cada faixa de renda"),
            ("fonte_faixa", "maior fonte de renda em cada faixa de renda"),
            ("todos", "Brasil")]
print("""import Analises.Familias

/-! Gerado por `pof_grupos_lean.py` a partir de `pof-grupos.json` (microdados da POF 2017-2018).
Não editar à mão. Cada grupo é definido pela pessoa de referência da família. Os gastos seguem a
ordem de `Familias.gastos`. -/

set_option maxRecDepth 20000

namespace GruposDados

structure Grupo where
  nome : String
  amostra : Nat
  familias : Nat
  renda : Rat
  diretos : Rat
  contribuicoes : Rat
  gastos : List Rat
""")
for k, desc in RECORTES:
    print(f"/-- Por {desc}. -/")
    print(f"def {k} : List Grupo := [")
    for g in d[k]:
        gs = ", ".join(q(x) for x in g["gastos"])
        print(f'  ⟨"{g["grupo"]}", {g["amostra"]}, {g["familias"]}, {q(g["renda"])}, {q(g["diretos"])}, '
              f'{q(g["contribuicoes"])},\n    [{gs}]⟩,')
    print("]\n")
print("end GruposDados")
