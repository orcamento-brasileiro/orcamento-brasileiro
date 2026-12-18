import Analises.TopoDados
import Analises.Grupos

/-!
# O topo: quanto imposto de renda pagam os mais ricos?

Estudo 5 (16/12/2026). A pesquisa do IBGE junta todo mundo acima de R$ 23.850 por mês numa faixa
só e capta mal dividendos e aplicações. As declarações de imposto de renda mostram o topo: a
Receita Federal publica, por faixa de renda total, quanto cada faixa recebeu de renda tributável,
isenta e de tributação exclusiva, e quanto imposto deve (Grandes Números do IRPF 2025,
ano-calendário 2024, Tabela 8; dados em `TopoDados`, gerados por `receita_faixas.py`).

**As contas.**
- Renda total = tributável + tributação exclusiva + isenta (como a Receita define a faixa).
- Imposto da pessoa = o imposto devido na declaração, mais uma **estimativa** do imposto retido
  na fonte sobre a tributação exclusiva, que a tabela não traz: o 13º com a mesma alíquota média
  dos rendimentos tributáveis da faixa e o resto (aplicações, ganho de capital, PLR, juros sobre
  capital próprio) a 15%, a menor alíquota das aplicações.
- O lucro distribuído como dividendo pagou imposto antes, na empresa. Quanto, a Receita não diz
  por faixa. Mostramos dois cenários: a empresa pagou 15% ou 34% do lucro (34% é o máximo do lucro
  real; empresas no Simples e no presumido pagam bem menos).

**Três vozes.** A lei diz que dividendos eram isentos até 2025 e que, desde 2026, quem ganha mais
de R$ 600 mil no ano paga um mínimo de até 10% (Lei 9.250, art. 16-A). A Receita diz quanto cada
faixa declarou. A estimativa do imposto na fonte e os cenários da empresa são nossos.
-/

deriving instance Inhabited for TopoDados.Faixa

namespace Topo

open TopoDados

/-- Salário mínimo de 2024. -/
def sm : Rat := 1412

def renda (f : Faixa) : Rat := f.tributavel + f.exclusiva + f.isentos

/-- Renda média por mês de quem está na faixa. -/
def mediaMes (f : Faixa) : Rat := renda f / f.declarantes / 12

/-- Imposto da pessoa: o da declaração mais a estimativa do retido na fonte. -/
def irPessoa (f : Faixa) : Rat :=
  let media : Rat := if f.tributavel = 0 then 0 else (f.imposto : Rat) / f.tributavel
  f.imposto + media * f.decimo + 15/100 * (f.exclusiva - f.decimo)

def d1 (x : Rat) : Rat := ((x * 10 + 1/2).floor : Int) / 10

def pct (x : Rat) (f : Faixa) : Rat := d1 (100 * x / renda f)

/-- Dividendos (e retiradas isentas de sócio de microempresa). -/
def divid (f : Faixa) : Rat := f.dividendos + f.socioSimples

/-- Imposto da pessoa, INSS e o que a empresa pagou antes do dividendo, se ela pagou `e` do lucro;
em % da renda contada antes do imposto da empresa. -/
def comEmpresa (e : Rat) (f : Faixa) : Rat :=
  let t := divid f * e / (1 - e)
  d1 (100 * (irPessoa f + f.inss + t) / (renda f + t))

/-- **O mínimo de 2026**, sem o redutor (por isso, o máximo que ele pode cobrar): 10% da renda,
fora poupança, herança e ganho de capital, menos o que a pessoa já pagou. Vale para as faixas a
partir de 80 salários mínimos por mês, que passam de R$ 1,2 milhão no ano. -/
def comMinimo (f : Faixa) : Rat :=
  let base := renda f - f.poupanca - f.heranca - f.ganhoCapital
  pct (irPessoa f + max 0 (ImpostoRenda.aliquotaMinima (12 * f.de * sm) * base - irPessoa f)) f

def topo : Faixa := faixas.getLast!
def meio : Faixa := faixas.getD 8 topo   -- de 15 a 20 salários mínimos

/-! ## A conferência -/

/-- **As faixas fecham com o salário mínimo de 2024 (R$ 1.412):** a renda média de cada faixa cai
dentro dos seus limites. -/
theorem media_dentro_da_faixa :
    faixas.all (fun f => decide ((f.de : Rat) / f.meio * sm ≤ mediaMes f ∧
      (f.ate = 0 ∨ mediaMes f ≤ (f.ate : Rat) / f.meio * sm))) := by
  native_decide

/-- 41,7 milhões de declarações, R$ 6,09 trilhões de renda e R$ 348,8 bilhões de imposto devido. -/
theorem totais :
    (faixas.map (·.declarantes)).sum = 41676491 ∧
      ((faixas.map renda).sum / 10^9).floor = 6089 ∧
      ((faixas.map (fun (f : Faixa) => (f.imposto : Rat))).sum / 10^8).floor = 3488 := by
  native_decide

/-! ## Os resultados, provados -/

/-- **O imposto de renda sobe até quem ganha de 15 a 20 salários mínimos e depois cai.** Em % da
renda total, com a estimativa do retido na fonte: 11,4% de R$ 21 mil a R$ 28 mil por mês, e 4,5%
acima de R$ 452 mil por mês. -/
theorem sobe_e_cai :
    faixas.map (fun f => pct (irPessoa f) f) =
      [5.4, 1, 0.3, 0.8, 3.2, 6.7, 9.4, 11, 11.4, 11.1, 10.6, 9.2, 7.9, 6.8, 5.8, 5.3, 4.5] := by
  native_decide

/-- **Quem está no topo:** 44.776 declarantes com renda média de R$ 1,685 milhão por mês. Pela
declaração, pagam 2,1% da renda; com o retido na fonte, 4,5%. De cada R$ 100 que recebem, R$ 77,50
são isentos e R$ 39 são dividendos ou retiradas de sócio. -/
theorem quem_esta_no_topo :
    topo.declarantes = 44776 ∧ (mediaMes topo).floor = 1685155 ∧
      pct topo.imposto topo = 2.1 ∧ pct (irPessoa topo) topo = 4.5 ∧
      pct topo.isentos topo = 77.5 ∧ pct (divid topo) topo = 39 := by
  native_decide

/-- **E no meio** (de 15 a 20 salários mínimos, renda média de R$ 24.343 por mês): 9,9% pela
declaração, 11,4% com o retido na fonte, 31,8% da renda isenta. -/
theorem quem_esta_no_meio :
    (mediaMes meio).floor = 24343 ∧ pct meio.imposto meio = 9.9 ∧ pct (irPessoa meio) meio = 11.4 ∧
      pct meio.isentos meio = 31.8 := by
  native_decide

/-- **Contando o imposto da empresa.** Se as empresas pagaram 15% do lucro antes do dividendo, o
topo entrega 10,7% e o meio 17,4%. Mesmo se todas tivessem pago os 34% do lucro real, o topo
entregaria 20,5% e o meio 21,1%: o topo nunca paga mais que o meio. -/
theorem com_a_empresa :
    (comEmpresa (15/100) meio, comEmpresa (15/100) topo) = (17.4, 10.7) ∧
      (comEmpresa (34/100) meio, comEmpresa (34/100) topo) = (21.1, 20.5) := by
  native_decide

/-- **O mínimo de 2026** vale com 10% cheio para as quatro faixas de cima (a partir de 80 salários
mínimos, R$ 1,36 milhão no ano). -/
theorem minimo_cheio : ImpostoRenda.aliquotaMinima (12 * 80 * sm) = 1/10 := by native_decide

/-- Sem o redutor, o mínimo levaria o topo de 4,5% para no máximo 7,6% da renda (poupança, herança
e ganho de capital ficam fora da base). Com o redutor, que desconta o imposto da empresa, fica
entre os dois. -/
theorem minimo_no_topo :
    (faixas.drop 13).map comMinimo = [8.7, 8.5, 8.3, 7.6] := by
  native_decide

/-! ## Junto com o imposto sobre o consumo

A Receita não sabe quanto cada um gasta. A pesquisa do IBGE (estudo 4) sabe, mas só até a faixa
de cima, com renda média de R$ 42 mil por mês: ela entrega 6,7% da renda em imposto sobre o
consumo. Quem ganha R$ 1,7 milhão por mês gasta uma parte ainda menor da renda (nossa leitura:
ninguém consome R$ 1,7 milhão por mês), então 6,7% é o máximo que o consumo soma no topo. -/

/-- A faixa de cima da pesquisa do IBGE (acima de R$ 23.850 por mês). -/
def cimaPOF : GruposDados.Grupo := GruposDados.faixa.getLast!

/-- **O topo entrega menos que o mais pobre.** A família mais pobre da pesquisa do IBGE entrega
19,9% da renda. No topo da Receita, imposto de renda, INSS e no máximo 6,7% de consumo dão 11,2%.
Se as empresas pagaram 15% do lucro antes do dividendo, 17,4%: ainda abaixo do mais pobre. Só se
todas tivessem pago os 34% do lucro real o topo passaria (27,2%), e a Receita não publica quanto
elas pagaram. -/
theorem topo_e_o_mais_pobre :
    Grupos.total GruposDados.faixa.head! = 19.9 ∧ Grupos.pct (Grupos.hoje cimaPOF) cimaPOF = 6.7 ∧
      pct (irPessoa topo + topo.inss) topo + 6.7 = 11.2 ∧
      comEmpresa (15/100) topo + 6.7 = 17.4 ∧ comEmpresa (34/100) topo + 6.7 = 27.2 := by
  native_decide

end Topo
