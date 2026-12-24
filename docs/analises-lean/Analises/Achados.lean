import Analises.Cacador

/-!
# Achados do caçador, provados

O `Cacador.lean` varre as regras e imprime onde estão os degraus, quanto se ganha fatiando e qual
formato de contratação deixa mais dinheiro. Aqui cada achado novo vira um teorema: o Lean confere
a conta exata com as definições do protótipo.

Os degraus que as sessões já tinham visto ao ler a lei (MG R$ 57.899, SP R$ 96.050, RJ
R$ 1.984.160, SC R$ 200 mil e outros) o caçador achou de novo sozinho. Eles não se repetem aqui.
-/

namespace Achados

open Cacador

/-! ## 1. Armadilhas: receber mais e ficar com menos -/

/-- **RJ:** quem herda R$ 2 milhões fica com R$ 1.840.000; quem herda R$ 1.984.160 fica com
R$ 1.845.268,80. Herdar R$ 15.840 a mais deixa R$ 5.268,80 a menos. O caçador mostra que a
armadilha vai até R$ 2.005.726,96. -/
theorem rj_herdar_mais_deixa_menos :
    (2000000 : Rat) - Estados.RJ.itd 2000000 = 1840000 ∧
    (1984160 : Rat) - Estados.RJ.itd 1984160 = 9226344 / 5 ∧
    (2000000 : Rat) - Estados.RJ.itd 2000000 < 1984160 - Estados.RJ.itd 1984160 := by
  native_decide

/-- **RJ, degrau que ninguém tinha listado:** em R$ 347.228 (70 mil UFIR-RJ) a alíquota passa de
4% para 4,5% sobre tudo: R$ 0,01 a mais custa R$ 1.736,14. -/
theorem rj_degrau_70_mil_ufir :
    Estados.RJ.itd 347228 = 347228 / 25 ∧
    Estados.RJ.itd (34722801 / 100) - Estados.RJ.itd 347228 = 34722809 / 20000 := by
  native_decide

/-- **BA:** herdar R$ 104 mil deixa R$ 99.840; herdar R$ 100 mil deixa R$ 100 mil. -/
theorem ba_herdar_mais_deixa_menos :
    (104000 : Rat) - Estados.BA.heranca 104000 = 99840 ∧ Estados.BA.heranca 100000 = 0 := by
  native_decide

/-- **RS, degrau na doação e na herança em R$ 283.264 (10 mil UPF):** a alíquota passa de 3% para
4% sobre tudo; R$ 1 a mais custa R$ 2.832,68. -/
theorem rs_degrau_10_mil_upf :
    Estados.RS.doacaoLei 283264 = 212448 / 25 ∧ Estados.RS.doacaoLei 283265 = 56653 / 5 ∧
    Estados.RS.herancaLei 283265 - Estados.RS.herancaLei 283264 = 283268 / 100 := by
  native_decide

/-- **SP, previdência lida "sobre a totalidade":** o servidor que ganha R$ 4.200 fica com R$ 3.612;
o que ganha R$ 4.174,58 fica com R$ 3.673,63. Aumento de R$ 25 deixaria R$ 61 a menos. (É a
leitura que a sessão de SP já apontou como uma das duas possíveis; o caçador achou os três
degraus dela: R$ 1.621, R$ 4.174,58 e R$ 8.475,55.) -/
theorem sp_previdencia_totalidade :
    (4200 : Rat) - Estados.SP.totalidade 4200 = 3612 ∧
    (417458 / 100 : Rat) - Estados.SP.totalidade (417458 / 100) = 2296019 / 625 := by
  native_decide

/-! ## 2. Fatiamento: doar em pedaços

Cada estado diz quanto tempo as doações se somam. Onde não há regra para a tabela, doar um pedaço
por ano reduz o imposto. A LC 227/2026 (art. 155) manda somar "no prazo definido" pelo estado. -/

/-- **SP soma por ano civil** (Lei 10.705, art. 9º, § 3º). Doar R$ 1 milhão de uma vez paga
R$ 40 mil; em 11 anos (R$ 90.909,09 por ano, abaixo da isenção de 2.500 UFESPs), nada. -/
theorem sp_doar_em_onze_anos :
    Estados.SP.itcmdDoacao 1000000 = 40000 ∧ 11 * Estados.SP.itcmdDoacao (1000000 / 11) = 0 := by
  native_decide

/-- **CE:** não achamos regra que some as doações. R$ 1 milhão de uma vez: R$ 71.500; em 12 anos:
R$ 34.000. **Nossa leitura:** a lei do CE não define o prazo que a LC 227 pede. -/
theorem ce_doar_em_doze_anos :
    Estados.CE.doacao 1000000 = 71500 ∧ 12 * Estados.CE.doacao (1000000 / 12) = 34000 := by
  native_decide

/-- **GO:** o código soma 2 anos só para a isenção de R$ 20 mil. R$ 1 milhão de uma vez:
R$ 63.500; em 12 doações a cada 2 anos: R$ 34.000. -/
theorem go_doar_em_doze_vezes :
    Estados.GO.itcd false 1000000 = 63500 ∧ 12 * Estados.GO.itcd false (1000000 / 12) = 34000 := by
  native_decide

/-- **RJ:** a tabela cobra pelo valor de cada doação. R$ 3 milhões de uma vez: R$ 240 mil; em 9
pedaços: R$ 120 mil. **Nossa leitura:** não achamos na Lei 7.174 regra que some doações para a
tabela (só a isenção de dinheiro é "por ano civil"). -/
theorem rj_doar_em_nove_vezes :
    Estados.RJ.itd 3000000 = 240000 ∧ 9 * Estados.RJ.itd (3000000 / 9) = 120000 := by
  native_decide

/-! ## 3. Formato: o mesmo dinheiro como salário ou como empresa

Contas da seção "Escolha de formato" do caçador. Orçamento de R$ 120 mil por ano da empresa
contratante (R$ 10 mil por mês). -/

/-- **CLT x empresa no Simples:** o CLT fica com R$ 79.731,51 no ano (já com o FGTS); o dono da
empresa, com R$ 109.104. São R$ 29.372,49 a mais (37%) pelo mesmo trabalho e o mesmo gasto de
quem contrata. -/
theorem clt_ou_empresa :
    liquidoCLT 120000 = 1295637113 / 16250 ∧ liquidoPJ 120000 2800 = 109104 ∧
    liquidoPJ 120000 2800 - liquidoCLT 120000 = 477302887 / 16250 := by
  native_decide

/-- **O melhor pró-labore é exatamente 28% do faturamento** (R$ 2.800 de R$ 10 mil), o limite do
fator r. O caçador testou de 0 a 100% em passos de 1% e nenhum deixou mais. Com 27%: R$ 97.836;
com 28%: R$ 109.104; com 29%: R$ 108.972. -/
theorem pro_labore_otimo :
    (List.range 101).all (fun k =>
      decide (liquidoPJ 120000 (max Inss.minimo ((k : Rat) / 100 * 10000)) ≤ liquidoPJ 120000 2800))
      = true ∧
    liquidoPJ 120000 2700 = 97836 ∧ liquidoPJ 120000 2900 = 108972 := by
  native_decide

/-- **Degrau ao contrário (fator r):** com receita de R$ 1 milhão, subir a folha de R$ 279.999 para
R$ 280.000 (R$ 1 a mais) derruba o imposto em R$ 63.540. -/
theorem fator_r_um_real :
    Simples.impostoServico 1000000 279999 - Simples.impostoServico 1000000 280000 = 63540 := by
  native_decide

end Achados
