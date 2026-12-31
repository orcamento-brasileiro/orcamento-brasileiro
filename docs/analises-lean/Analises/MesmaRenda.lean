import Analises.Crescer

/-!
# A mesma renda, de fontes diferentes: quanto vai em imposto?

Estudo de 16/12/2026. Pergunta: duas pessoas recebem o mesmo dinheiro no ano, uma pelo trabalho
com carteira, outra como dona de empresa, outra de aluguel, aposentadoria, dividendos ou
aplicação. De cada R$ 100, quanto vai em imposto em cada caso?

**A renda antes de qualquer imposto (`a`, no ano)** é o que sai do bolso de quem paga, antes de
qualquer imposto:
- no emprego com carteira, o custo do patrão (salário, INSS do patrão de 20% + 2% de acidente de
  trabalho, FGTS de 8%); o FGTS conta como dinheiro do trabalhador (`Cacador.liquidoCLT`);
- na empresa, o que ela fatura (serviço feito só pelo dono, sem empregado);
- no aluguel, na aposentadoria e nas aplicações, o que a pessoa recebe;
- nos dividendos de uma empresa grande, o lucro antes do imposto da empresa.

Ficaram de fora: o Sistema S e o salário-educação na folha (5,8% a mais no emprego com carteira),
o IBS e a CBS sobre aluguel de quem tem mais de três imóveis e passa de R$ 240 mil, o 13º e as
férias da aposentadoria e o imposto do que a pessoa compra depois (isso é o estudo das famílias).

Leis, todas no pacote `Legislacao`, mais três lidas no Planalto em 16/12/2026:
- Lei 7.713/1988, art. 6º, XV, "i" (Lei 13.149/2015): quem se aposenta e tem 65 anos ou mais tem
  mais R$ 1.903,98 por mês isentos.
- Lei 11.033/2004, art. 3º, II e IV: LCI e LCA (e CRI, CRA) são isentas de imposto de renda.
- Lei 9.250/1995, art. 16-A, § 1º, V, "b", e VI, "d" (Lei 15.270/2025): a LCI e a LCA também ficam
  fora da tributação mínima de quem ganha mais de R$ 600 mil no ano. O juro do CDB entra.

**Três vozes.** A lei diz quem paga cada imposto. Quem de fato perde o dinheiro (o patrão paga o
INSS dele, mas talvez pague salário menor por causa disso) a lei não diz e nós não medimos: as
contas abaixo põem cada imposto em quem a lei manda pagar, mais o INSS do patrão no trabalhador.
-/

namespace MesmaRenda

open Cacador (liquidoCLT melhorProLabore irMes)

/-- Uma casa decimal, para as tabelas. -/
def d1 (x : Rat) : Rat := ((x * 10 + 1/2).floor : Int) / 10

/-- De cada R$ 100, quanto vai em imposto. -/
def de100 (imposto a : Rat) : Rat := d1 (100 * imposto / a)

/-- A tributação mínima (art. 16-A) por cima do que já foi pago, para quem só tem essa renda. -/
def comMinimo (rend pago : Rat) : Rat := pago + Dividendos.minimoAntes rend pago

/-! ## As fontes -/

/-- 1. Emprego com carteira: INSS do patrão, INSS do empregado e imposto de renda. -/
def clt (a : Rat) : Rat := a - liquidoCLT a

/-- 2. Dona de empresa de serviço no Simples, com o melhor pró-labore (fator r). Só até R$ 4,8
milhões. -/
def simples (a : Rat) : Option Rat :=
  if a ≤ 4800000 then some (a - (melhorProLabore a).2) else none

/-- 3. MEI de serviço: só até o limite de 2026. -/
def mei (a : Rat) : Option Rat := if a ≤ Crescer.limiteMei 2026 then some (Crescer.meiAno true) else none

/-- ISS da empresa no lucro presumido. A lei complementar põe o teto em 5%; usamos o teto. -/
def iss : Rat := 5 / 100

/-- 4. Dona de empresa de serviço no lucro presumido, com pró-labore de um salário mínimo e o resto
em dividendos. A empresa paga IRPJ e CSLL sobre 32% da receita, PIS e Cofins de 3,65%, ISS e o
INSS de 20% sobre o pró-labore; a dona paga 11% de INSS e a tributação mínima sobre os dividendos,
com o redutor (alíquota da empresa contra 34%). -/
def presumido (a : Rat) : Rat :=
  let p := 12 * Inss.minimo
  let ir := LucroEmpresas.presumido (32/100) (32/100) a
  let antesDoIR := a - p - 20/100 * p - PisCofins.devidoCum a - iss * a
  let e := ir / antesDoIR
  let d := antesDoIR - ir
  let socio := Dividendos.minimoDevido p 0 d e (34/100)
  ir + PisCofins.devidoCum a + iss * a + 20/100 * p + 11/100 * p + socio

/-- 5. Aluguel de pessoa física, com o desconto simplificado e a tributação mínima. -/
def aluguel (a : Rat) : Rat := comMinimo a (DeclaracaoAnual.simplificada a)

/-- 6. Aposentadoria do INSS, antes dos 65 anos (o aposentado não paga INSS). -/
def aposentado (a : Rat) : Rat := comMinimo a (DeclaracaoAnual.simplificada a)

/-- 7. Aposentadoria do INSS, com 65 anos ou mais: R$ 1.903,98 a mais isentos por mês. -/
def isento65 : Rat := 12 * 190398 / 100

def aposentado65 (a : Rat) : Rat :=
  comMinimo a (DeclaracaoAnual.simplificada (max 0 (a - isento65)))

/-- 8. Dividendos de uma empresa grande no lucro real, que paga 34% sobre o lucro. -/
def lucroReal (a : Rat) : Rat := Dividendos.total a (34/100) (34/100)

/-- 9. Juro de CDB guardado mais de dois anos: 15% na fonte, e a tributação mínima por cima. -/
def cdb (a : Rat) : Rat := comMinimo a (Investimentos.regressiva 721 * a)

/-- 10. Juro de LCI ou LCA: isento, e fora da tributação mínima. -/
def lci (_a : Rat) : Rat := 0

/-! ## A tabela -/

/-- Rendas do ano: R$ 3 mil, 5 mil, 10 mil, 30 mil, 100 mil e 500 mil por mês. -/
def rendas : List Rat := [36000, 60000, 120000, 360000, 1200000, 6000000]

def linha (f : Rat → Rat) : List Rat := rendas.map (fun a => de100 (f a) a)
def linhaO (f : Rat → Option Rat) : List (Option Rat) := rendas.map (fun a => (f a).map (de100 · a))

/-- **De cada R$ 100, quanto vai em imposto**, nas rendas de R$ 3 mil, 5 mil, 10 mil, 30 mil,
100 mil e 500 mil por mês. -/
theorem tabela_carteira : linha clt = [22.9, 23.7, 33.6, 37.4, 37.9, 38] := by native_decide
theorem tabela_mei : linhaO mei = [some 2.9, some 1.7, none, none, none, none] := by native_decide
theorem tabela_simples :
    linhaO simples = [some 11.9, some 9.6, some 9.1, some 15.5, some 19.3, none] := by native_decide
theorem tabela_presumido : linha presumido = [33.1, 26.4, 21.4, 18, 23.3, 27.6] := by native_decide
theorem tabela_aluguel : linha aluguel = [0, 0, 14.4, 23.1, 26.2, 27.2] := by native_decide
theorem tabela_aposentado : linha aposentado = [0, 0, 14.4, 23.1, 26.2, 27.2] := by native_decide
theorem tabela_aposentado65 : linha aposentado65 = [0, 0, 9.1, 21.4, 25.7, 27.1] := by native_decide
theorem tabela_lucro_real : linha lucroReal = [34, 34, 34, 34, 34, 34] := by native_decide
theorem tabela_cdb : linha cdb = [15, 15, 15, 15, 15, 15] := by native_decide
theorem tabela_lci : linha lci = [0, 0, 0, 0, 0, 0] := by native_decide

/-- **Em reais, com R$ 10 mil por mês** (R$ 120 mil no ano): com carteira vão R$ 40.268,24 ao
imposto; como dona de empresa no Simples, R$ 10.896; no lucro presumido, R$ 25.626,12; de
aluguel, R$ 17.244,24. -/
theorem dez_mil_em_reais :
    clt 120000 = 654362887 / 16250 ∧ simples 120000 = some 10896 ∧
      presumido 120000 = 640653 / 25 ∧ aluguel 120000 = 431106 / 25 := by
  native_decide

/-- Rendas de R$ 3 mil a R$ 402 mil por mês, de R$ 1 mil em R$ 1 mil. -/
def passos : List Rat := (List.range 400).map (fun (k : Nat) => (12000 : Rat) * ((k : Rat) + 3))

/-- **Em todas as 400 rendas, a dona de empresa no Simples paga menos que a pessoa com carteira**
(até o fim do Simples, R$ 400 mil por mês). -/
theorem simples_sempre_menos :
    passos.all (fun a => match simples a with | some s => decide (s < clt a) | none => true) := by
  native_decide

/-- **E quem vive de aluguel também paga menos que quem trabalha com carteira**, em todas elas. -/
theorem aluguel_sempre_menos : passos.all (fun a => decide (aluguel a < clt a)) := by
  native_decide

/-- **O lucro presumido só pesa mais que a carteira até R$ 6 mil por mês**: abaixo disso o
pró-labore mínimo e os impostos sobre a receita pesam; acima, passa a pagar menos. -/
theorem presumido_vira_em_7_mil :
    (passos.filter (fun a => decide (clt a ≤ presumido a))) = [36000, 48000, 60000, 72000] := by
  native_decide

/-- **Quem vive de LCI não paga nada, nem com R$ 500 mil por mês**, e quem tem o mesmo dinheiro
num CDB paga 15%. A lei põe as duas fora ou dentro da tributação mínima de propósito (art. 16-A,
§ 1º, V, "b"). -/
theorem lci_zero_cdb_15 : lci 6000000 = 0 ∧ cdb 6000000 = 900000 := by native_decide

end MesmaRenda
