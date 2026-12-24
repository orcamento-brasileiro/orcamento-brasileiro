import Analises.Cacador

/-!
# Quanto custa crescer R$ 1: MEI, Simples e a saída do Simples

Estudo 2 do caçador (16/12/2026). A pergunta: para um pequeno negócio, quanto do próximo real de
venda vai para imposto, e onde crescer faz o dono ficar com menos.

**A lei diz** (LC 123/2006, texto do Planalto lido em 15/12/2026, e LC 238/2026, de 21/10/2026):

- art. 18-A, § 1º: MEI é quem fatura até R$ 81.000 por ano. A LC 238 sobe o limite para
  R$ 110.000 em 2027 (art. 2º) e R$ 140.000 a partir de 2028 (art. 10, I);
- art. 18-A, § 3º, V: o MEI paga um valor fixo por mês: o INSS (5% do salário mínimo, art. 21,
  § 2º, II, a, da Lei 8.212), mais R$ 1 de ICMS e R$ 5 de ISS;
- art. 18-A, § 7º, III: quem passa do limite em até 20% vira microempresa no ano seguinte; quem
  passa mais de 20% volta a ser microempresa desde janeiro do mesmo ano;
- arts. 18 e anexos: a microempresa paga a guia do Simples pela receita de 12 meses;
- Lei 8.212, art. 21: o dono que tira pró-labore paga 11% de INSS sobre ele.

**O modelo** (nossa leitura, simplificado):

- O negócio fatura o mesmo valor todo ano (sem a tolerância de 20%, que só vale por um ano).
- `margem` é o que sobra das vendas antes dos impostos (compras, aluguel e outros custos já pagos).
- Comércio: Anexo I; o dono tira um salário mínimo de pró-labore.
- Serviço: Anexo III, com pró-labore de 28% da receita (o fator r, ver `Simples.impostoServico`),
  nunca abaixo do salário mínimo. O pró-labore paga INSS e IR do mês.
- O "imposto" é o da empresa mais o do dono. O lucro distribuído não paga IR nesses valores.
- O MEI não pode ser qualquer atividade: a lista é do Comitê Gestor. Aqui supomos que pode.
-/

namespace Crescer

open Cacador (irMes)

/-- Limite do MEI por ano (art. 18-A, § 1º; LC 238/2026, arts. 2º e 10). -/
def limiteMei (ano : Nat) : Rat :=
  if ano ≤ 2026 then 81000 else if ano = 2027 then 110000 else 140000

/-- O que o MEI paga no ano: 12 guias de INSS + R$ 1 de ICMS (comércio) ou R$ 5 de ISS (serviço). -/
def meiAno (servico : Bool) : Rat := 12 * (Inss.mei + if servico then 5 else 1)

/-- INSS e IR do dono sobre um pró-labore mensal `p`, no ano. -/
def donoAno (p : Rat) : Rat :=
  let inss := 11/100 * Inss.ateTeto p
  12 * (inss + irMes p inss)

def proLaboreServico (r : Rat) : Rat := max Inss.minimo (28/100 * r / 12)

/-- Imposto total no ano (empresa + dono) com faturamento `r`, até R$ 3,6 milhões. -/
def imposto (servico : Bool) (ano : Nat) (r : Rat) : Rat :=
  if r ≤ limiteMei ano then meiAno servico
  else if servico then Simples.imposto Simples.anexoIII r + donoAno (proLaboreServico r)
  else Simples.imposto Simples.anexoI r + donoAno Inss.minimo

/-- O que fica com o dono no ano. -/
def fica (servico : Bool) (ano : Nat) (margem r : Rat) : Rat := margem * r - imposto servico ano r

/-! ## O degrau do MEI -/

/-- **Comércio, 2026.** Faturar R$ 81.000 paga R$ 984,60 no ano; R$ 81.001 paga R$ 5.379,76.
O real a mais custa R$ 4.395,16. -/
theorem degrau_mei_comercio_2026 :
    imposto false 2026 81000 = 4923 / 5 ∧ imposto false 2026 81001 = 134494 / 25 := by
  native_decide

/-- **Serviço, 2026.** R$ 81.000 paga R$ 1.032,60; R$ 81.001 paga R$ 7.354,89 (6% do Simples e o
INSS do pró-labore de 28%). -/
theorem degrau_mei_servico_2026 :
    imposto true 2026 81000 = 5163 / 5 ∧ imposto true 2026 81001 = 18387227 / 2500 := by
  native_decide

/-- **A armadilha do comércio, com margem de 30%.** Quem fatura R$ 81 mil fica com R$ 23.315,40.
Quem fatura R$ 97.900 fica com R$ 23.314,28: precisa vender R$ 16.900 a mais por ano para voltar
a ter o mesmo dinheiro. -/
theorem armadilha_comercio_2026 :
    fica false 2026 (3/10) 81000 = 116577 / 5 ∧
    fica false 2026 (3/10) 97900 < fica false 2026 (3/10) 81000 ∧
    fica false 2026 (3/10) 98000 > fica false 2026 (3/10) 81000 := by
  native_decide

/-- **O degrau sobe com o limite novo.** No comércio, o real que passa do limite custa R$ 4.395 em
2026, R$ 5.555 em 2027 e R$ 6.755 a partir de 2028: o MEI fica mais vantajoso, e sair dele mais
caro. -/
theorem degrau_cresce_com_o_limite :
    ([2026, 2027, 2028] : List Nat).map
      (fun a => imposto false a (limiteMei a + 1) - imposto false a (limiteMei a))
      = [109879 / 25, 138879 / 25, 168879 / 25] := by
  native_decide

/-! ## O imposto do próximo real -/

/-- O imposto sobre os próximos R$ 1.000 de venda, em reais. -/
def proximosMil (servico : Bool) (ano : Nat) (r : Rat) : Rat :=
  imposto servico ano (r + 1000) - imposto servico ano r

/-- **Comércio:** dos próximos R$ 1.000 de venda, R$ 0 vão para imposto enquanto é MEI; R$ 40 na
primeira faixa do Simples; R$ 73, R$ 95, R$ 107 e R$ 143 nas seguintes. -/
theorem comercio_proximos_mil :
    ([50000, 150000, 300000, 600000, 1500000, 3000000] : List Rat).map (proximosMil false 2026)
      = [0, 40, 73, 95, 107, 143] := by
  native_decide

/-- **Serviço (fator r):** além da guia, o pró-labore de 28% paga INSS e IR. Em R$ 300 mil por
ano (pró-labore de R$ 7 mil por mês) os próximos R$ 1.000 pagam R$ 248,61, mais do que em R$ 600
mil (R$ 212): é a faixa em que o desconto novo do IR (até R$ 7.350 por mês) vai acabando, e o
INSS ainda não chegou ao teto. -/
theorem servico_proximos_mil :
    ([50000, 150000, 300000, 600000, 1500000, 3000000] : List Rat).map (proximosMil true 2026)
      = [0, 454 / 5, 1243053 / 5000, 212, 237, 287] := by
  native_decide


/-! ## Comércio grande: o ICMS sai do Simples (R$ 3,6 milhões) e a empresa sai do Simples
(R$ 4,8 milhões)

Suposições (nossa leitura): o ICMS fora do Simples é 18% sobre o valor que a loja acrescenta
(venda menos compra), e esse valor é 30% da venda; a folha é 10% da venda. Fora do Simples, a
empresa vai para o lucro presumido (`LucroEmpresas.foraDoSimples`, com INSS de 20% sobre a folha e
sem RAT nem terceiros). Tudo com as regras de 2026, antes do IBS e da CBS. -/

def icmsFora (r : Rat) : Rat := 18/100 * (30/100 * r)

def foraTotal (r : Rat) : Rat :=
  LucroEmpresas.foraDoSimples (8/100) (12/100) r (10/100 * r) + icmsFora r + donoAno Inss.minimo

def impostoComercio (r : Rat) : Rat :=
  if r ≤ 3600000 then imposto false 2026 r
  else if r ≤ 4800000 then Simples.imposto Simples.anexoI r + icmsFora r + donoAno Inss.minimo
  else foraTotal r

/-- **O degrau do ICMS em R$ 3,6 milhões.** Faturar R$ 3.600.000 paga R$ 429.639,72; um real a
mais paga R$ 502.539,96: R$ 72.900 de diferença. Daí em diante cada R$ 1.000 pagam R$ 244 (19% do
Simples mais 5,4% de ICMS), e o lojista com margem de 30% fica com só R$ 56 de cada R$ 1.000. -/
theorem degrau_icms_3_6_milhoes :
    impostoComercio 3600000 = 10740993 / 25 ∧ impostoComercio 3600001 = 125634991 / 250 ∧
    impostoComercio 3701000 - impostoComercio 3700000 = 244 := by
  native_decide

/-- **Sair do Simples baixa o imposto.** Em R$ 4.800.001 (já fora) a loja paga R$ 656.379,86;
em R$ 4.800.000 (dentro), R$ 795.339,72. -/
theorem sair_do_simples_baixa :
    impostoComercio 4800000 = 19883493 / 25 ∧ impostoComercio 4800001 = 6563798613 / 10000 := by
  native_decide

/-- **Entre R$ 3,6 e 4,8 milhões, ficar no Simples é pior para a loja deste modelo.** Nos pontos
testados, o lucro presumido custaria menos. A empresa pode sair do Simples por opção (vale a
partir de janeiro), então isso é uma escolha, não uma obrigação. -/
theorem simples_pior_entre_3_6_e_4_8 :
    ([3600001, 3800000, 4000000, 4400000, 4800000] : List Rat).all
      (fun r => decide (foraTotal r < impostoComercio r)) = true := by
  native_decide

end Crescer
