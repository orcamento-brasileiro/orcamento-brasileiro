"""Tabela 8 dos Grandes Números do IRPF (Receita Federal), somada por faixa de renda total.

Fonte: "Grandes Números do IRPF 2025, ano-calendário 2024, Tabelas", em
https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/estudos/imposto-de-renda/estudos-por-ano/grandes-numeros-do-IRPF-2008-a-2025
(baixado em 16/12/2026). A Tabela 8 separa as declarações por formulário, estado e faixa de
rendimentos totais (tributáveis + tributação exclusiva + isentos) em salários mínimos. Somamos
formulários e estados. Em 3 linhas a Receita esconde o número de declarantes (sigilo, "x"); os
valores em reais dessas linhas entram, só a contagem fica de fora.

    uv run --no-project --with openpyxl python -I receita_faixas.py gn2025.xlsx > Analises/TopoDados.lean
"""
import sys

import openpyxl

ORDEM = ["Até 1/2", "De 1/2 a 1", "De 1 a 2", "De 2 a 3", "De 3 a 5", "De 5 a 7", "De 7 a 10",
         "De 10 a 15", "De 15 a 20", "De 20 a 30", "De 30 a 40", "De 40 a 60", "De 60 a 80",
         "De 80 a 160", "De 160 a 240", "De 240 a 320", "Mais de 320"]
LIM = [(0, 1, 2), (1, 2, 2), (1, 2, 1), (2, 3, 1), (3, 5, 1), (5, 7, 1), (7, 10, 1), (10, 15, 1),
       (15, 20, 1), (20, 30, 1), (30, 40, 1), (40, 60, 1), (60, 80, 1), (80, 160, 1), (160, 240, 1),
       (240, 320, 1), (320, 0, 1)]
COLS = ["qtde_contribuintes", "rendimento_tributavel_total", "rend_sujeitos_a_tribut_exclusiva",
        "rend_tribut_exclusiva_decimo_terceiro", "rend_tribut_excl_alienacao_bens_direitos",
        "rend_isentos_e_nao_tributaveis", "rend_isentos_lucros_dividendos", "rend_isentos_socio_me_simples",
        "rend_isentos_poupanca", "rend_isentos_transf_heranca", "imposto_devido_total", "deducao_previd_oficial"]

wb = openpyxl.load_workbook(sys.argv[1], read_only=True)
rows = list(wb["Tab8"].iter_rows(values_only=True))
ix = {c: i for i, c in enumerate(rows[1]) if c}
S = {f: {c: 0 for c in COLS} for f in ORDEM}
for r in rows[2:]:
    if r[2] in S:
        for c in COLS:
            v = r[ix[c]]
            if isinstance(v, (int, float)):
                S[r[2]][c] += v

print("""import Legislacao

/-! Gerado por `receita_faixas.py` a partir da Tabela 8 dos Grandes Números do IRPF 2025
(ano-calendário 2024, Receita Federal). Valores do ano, em reais inteiros. Não editar à mão. -/

namespace TopoDados

structure Faixa where
  nome : String
  /-- Limites da faixa em salários mínimos por mês: de `de` a `ate` (0 = sem teto), `/2` em `meio`. -/
  de : Nat
  ate : Nat
  meio : Nat
  declarantes : Nat
  tributavel : Int
  exclusiva : Int
  decimo : Int
  ganhoCapital : Int
  isentos : Int
  dividendos : Int
  socioSimples : Int
  poupanca : Int
  heranca : Int
  imposto : Int
  inss : Int

def faixas : List Faixa := [""")
for f, (a, b, m) in zip(ORDEM, LIM):
    s = S[f]
    v = [round(s[c]) for c in COLS]
    print(f'  ⟨"{f}", {a}, {b}, {m}, ' + ", ".join(str(x) for x in v) + "⟩,")
print("]\n\nend TopoDados")
