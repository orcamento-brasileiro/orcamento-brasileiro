import Legislacao.Reparticao
/-!
# A regra contra os números de 2025 (R$ bilhões)

- União: Resultado do Tesouro Nacional (RTN), série histórica de julho/2026, aba 2.2.
- Recebido por estados e prefeituras: Declaração de Contas Anuais (SICONFI), como a página
  /impostos já monta (site/public/data/impostos/caminho.json).
-/

namespace Confere2025
open Reparticao

def uniao : Uniao := { ir := 86731 / 100, ipi := 8836 / 100, itr := 41 / 10, outros := 0 }

def bi (x : Rat) : Float := Float.ofInt x.num / Float.ofNat x.den

-- O que a Constituição manda em 2025: FPE 205,5; FPM 243,7; fundos regionais 28,7; IPI-exp 8,8
#eval (bi (fpe uniao), bi (fpm uniao), bi (fundosRegionais uniao), bi (ipiExportacao uniao))

/-- FPE, FPM e IPI-exportação juntos, como o RTN registra (linha 2.1): R$ 458,0 bi pela regra. -/
def mandaRtn21 : Rat := fpe uniao + fpm uniao + ipiExportacao uniao
def tesouroRtn21 : Rat := 45468 / 100

/-- A diferença é de R$ 3,3 bi a menos no Tesouro, 0,73%. -/
theorem diferenca_2025 : tesouroRtn21 - mandaRtn21 = -(33209 / 10000) := by
  simp only [tesouroRtn21, mandaRtn21, fpe, fpm, fpmRegular, fpmExtras, ipiExportacao, uniao, base]
  grind

end Confere2025
