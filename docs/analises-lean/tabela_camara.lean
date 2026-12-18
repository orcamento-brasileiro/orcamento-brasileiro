import Legislacao.Camara
open Camara
-- A leitura do Lean em JSON, para o camaras.py: o teto (% do deputado) e o máximo de vereadores
-- em cada população onde a faixa muda (a fronteira e um acima).
def pops : List Nat := [0, 10000, 10001, 50000, 50001, 100000, 100001, 300000, 300001, 500000,
  500001, 15000, 15001, 30000, 30001, 50000, 80000, 80001, 120000, 120001, 160000, 160001, 450000,
  450001, 600000, 600001, 750000, 750001, 900000, 900001, 1050000, 1050001, 1200000, 1200001,
  1350000, 1350001, 1500000, 1500001, 1800000, 1800001, 2400000, 2400001, 3000000, 3000001,
  4000000, 4000001, 5000000, 5000001, 6000000, 6000001, 7000000, 7000001, 8000000, 8000001]
def main : IO Unit := do
  let linhas := pops.map fun p =>
    s!"\"{p}\": [{(tetoVereadorPct p).num}, {maxVereadores p}, {(limiteCamara p * 2).num}]"
  IO.println ("{" ++ ", ".intercalate linhas ++ "}")
