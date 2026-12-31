import Legislacao

/-!
# Caçador: procurar falhas nas regras sem saber onde elas estão

As outras partes do protótipo escrevem cada regra e, às vezes, um teorema sobre um degrau que
alguém viu ao ler a lei. Este arquivo faz o caminho contrário: pega as regras já escritas e
procura sozinho, centavo a centavo, dois tipos de problema.

1. **Degrau:** um ponto em que R$ 0,01 a mais de renda, herança ou salário aumenta o imposto em
   mais de R$ 0,01. Quem passa do ponto fica com menos dinheiro do que quem ficou no ponto. Para
   cada degrau, o caçador calcula a **armadilha**: até onde é preciso subir para voltar a ter o
   mesmo dinheiro líquido de quem ficou no ponto.
2. **Fatiamento:** quanto se economiza dividindo o mesmo valor em pedaços (doar em vários anos,
   pagar dividendos em vários meses). Se a lei não soma os pedaços, a diferença é uma brecha.

As contas usam as próprias definições do protótipo (`Estados.SP.itcmdDoacao`, `Inss.empregado`
etc.), não uma cópia. Se uma regra estiver errada no protótipo, o caçador herda o erro.

Como rodar: `lake env lean Analises/Cacador.lean` imprime as listas. Os achados viram teoremas
em `Analises/Achados.lean`.
-/

namespace Cacador

structure Regra where
  nome : String
  f : Rat → Rat
  /-- Até quantos reais procurar. -/
  ate : Nat

/-- `n` centavos em reais. -/
def cent (n : Nat) : Rat := (n : Rat) / 100

/-- Entre `a` e `b` centavos o imposto sobe mais do que o valor. -/
def sobeMais (f : Rat → Rat) (a b : Nat) : Bool :=
  decide (f (cent b) - f (cent a) > cent b - cent a)

/-- O centavo do degrau dentro de `[a, b]`, por bisseção. -/
def acha (f : Rat → Rat) : Nat → Nat → Nat → Nat
  | 0, a, _ => a
  | k + 1, a, b =>
    if b ≤ a + 1 then a
    else
      let m := (a + b) / 2
      if sobeMais f a m then acha f k a m else acha f k m b

/-- O líquido: o valor menos o imposto. -/
def liquido (f : Rat → Rat) (n : Nat) : Rat := cent n - f (cent n)

/-- O primeiro centavo acima de `t` em que o líquido volta ao de `t` (busca dobrando o passo e
depois por bisseção). Supõe que o líquido sobe depois do degrau; serve como estimativa. -/
def fimArmadilha (f : Rat → Rat) (t : Nat) : Nat :=
  let alvo := liquido f t
  let rec dobra : Nat → Nat → Nat
    | 0, k => k
    | fuel + 1, k => if liquido f (t + k) ≥ alvo then k else dobra fuel (2 * k)
  let k := dobra 40 1
  let rec bis : Nat → Nat → Nat → Nat
    | 0, _, b => b
    | fuel + 1, a, b =>
      if b ≤ a + 1 then b
      else
        let m := (a + b) / 2
        if liquido f (t + m) ≥ alvo then bis fuel a m else bis fuel m b
  t + bis 64 (k / 2) k

structure Degrau where
  /-- O último centavo antes do degrau. -/
  ponto : Nat
  /-- Quanto o imposto sobe com o centavo seguinte. -/
  salto : Rat
  /-- Até onde vai a armadilha. -/
  fim : Nat

/-- Varre de R$ 0,01 até `ate` com passo de 0,1% (pelo menos R$ 1) e acha cada degrau. -/
partial def varre (r : Regra) : List Degrau :=
  let fimC := r.ate * 100
  let rec go (x : Nat) (acc : List Degrau) : List Degrau :=
    if x ≥ fimC then acc.reverse
    else
      let y := min fimC (x + max 100 (x / 1000))
      if sobeMais r.f x y then
        let t := acha r.f 64 x y
        let d := { ponto := t, salto := r.f (cent (t + 1)) - r.f (cent t), fim := fimArmadilha r.f t }
        go (t + 1) (d :: acc)
      else go y acc
  go 1 []

/-- Reais com centavos, para imprimir (valores não negativos). -/
def reais (q : Rat) : String :=
  let c : Nat := (q.num.toNat * 100 + q.den / 2) / q.den
  let r := c / 100
  let cc := c % 100
  -- separador de milhar
  let rec mil (n : Nat) (fuel : Nat) : String :=
    match fuel with
    | 0 => toString n
    | f + 1 =>
      if n < 1000 then toString n
      else
        let resto := n % 1000
        let s := toString resto
        let s := String.ofList (List.replicate (3 - s.length) '0') ++ s
        mil (n / 1000) f ++ "." ++ s
  "R$ " ++ mil r 10 ++ "," ++ (if cc < 10 then "0" else "") ++ toString cc

/-! ## As regras varridas -/

def regras : List Regra := [
  -- União
  ⟨"IR do mês 2026 (desconto simplificado)", fun r => ImpostoRenda.devido r ImpostoRenda.simplificado, 60000⟩,
  ⟨"IR anual 2026, declaração simplificada", DeclaracaoAnual.simplificada, 600000⟩,
  ⟨"INSS do empregado", Inss.empregado, 20000⟩,
  ⟨"Retenção de 10% sobre dividendos do mês", Dividendos.retencaoMensal, 1000000⟩,
  ⟨"IR sobre ganho de capital", Investimentos.ganhoCapital, 50000000⟩,
  ⟨"IOF do VGBL (aporte no ano)", Iof.iofVgbl, 5000000⟩,
  ⟨"Imposto de importação, Remessa Conforme (US$)", Importacao.iiConforme, 3000⟩,
  ⟨"Previdência do servidor da União (antigo)", Rpps.ativoAntigo, 100000⟩,
  ⟨"Previdência do aposentado da União", Rpps.aposentado, 100000⟩,
  ⟨"IRPJ + CSLL no lucro real", LucroEmpresas.real, 5000000⟩,
  ⟨"Simples Nacional, Anexo III (receita do ano)", Simples.imposto Simples.anexoIII, 4800000⟩,
  ⟨"IPTU de São Paulo, casa simples, 2026", fun v => Municipais.spResidencial (Municipais.baseSimples v), 3000000⟩,
  -- Herança e doação nos estados
  ⟨"SP: doação", Estados.SP.itcmdDoacao, 10000000⟩,
  ⟨"SP: herança de imóvel único", Estados.SP.itcmdHerancaImovelUnico, 10000000⟩,
  ⟨"SP: herança da casa da família", Estados.SP.itcmdHerancaResidencia, 10000000⟩,
  ⟨"RJ: herança e doação", Estados.RJ.itd, 10000000⟩,
  ⟨"RJ: herança (com isenção)", Estados.RJ.itdHeranca, 10000000⟩,
  ⟨"MG: doação", Estados.MG.itcdDoacao, 10000000⟩,
  ⟨"BA: herança", Estados.BA.heranca, 10000000⟩,
  ⟨"BA: doação", Estados.BA.doacao, 10000000⟩,
  ⟨"RS: herança", Estados.RS.herancaLei, 10000000⟩,
  ⟨"RS: herança de imóvel urbano", Estados.RS.herancaImovelUrbano, 10000000⟩,
  ⟨"RS: doação", Estados.RS.doacaoLei, 10000000⟩,
  ⟨"PR: herança e doação", Estados.PR.itcmd, 10000000⟩,
  ⟨"PE: herança e doação", Estados.PE.itcmd, 10000000⟩,
  ⟨"CE: herança", Estados.CE.heranca, 10000000⟩,
  ⟨"CE: doação", Estados.CE.doacao, 10000000⟩,
  ⟨"SC: herança e doação", Estados.SC.itcmd false, 10000000⟩,
  ⟨"SC: herança do imóvel de moradia", Estados.SC.itcmd true, 10000000⟩,
  ⟨"GO: herança e doação", Estados.GO.itcd false, 10000000⟩,
  ⟨"GO: herança do imóvel único", Estados.GO.itcd true, 10000000⟩,
  -- Previdência dos servidores nos estados
  ⟨"SP: aposentado (leitura A)", Estados.SP.aposentadoA, 100000⟩,
  ⟨"SP: servidor, tabela 'sobre a totalidade'", Estados.SP.totalidade, 100000⟩,
  ⟨"RJ: servidor", Estados.RJ.ativo, 100000⟩,
  ⟨"RJ: aposentado", Estados.RJ.aposentado, 100000⟩,
  ⟨"MG: aposentado (leitura A)", Estados.MG.aposentadoA, 100000⟩,
  ⟨"BA: servidor", Estados.BA.contribuicao, 100000⟩,
  ⟨"BA: aposentado", Estados.BA.aposentado, 100000⟩,
  ⟨"RS: servidor", Estados.RS.ativo, 100000⟩,
  ⟨"RS: aposentado (com déficit)", Estados.RS.aposentado true, 100000⟩,
  ⟨"PR: aposentado", Estados.PR.aposentado, 100000⟩,
  ⟨"CE: aposentado", Estados.CE.aposentado, 100000⟩,
  ⟨"GO: aposentado", Estados.GO.aposentado, 100000⟩,
  -- IPVA pelo valor do carro
  ⟨"BA: IPVA do carro elétrico", fun v => Estados.BA.ipva .eletrico v 0, 2000000⟩,
  ⟨"PE: IPVA do carro a gás (2028)", fun v => Estados.PE.ipvaLei 2028 .gnv v 3, 2000000⟩,
  ⟨"PE: IPVA do carro elétrico (2028)", fun v => Estados.PE.ipvaLei 2028 .carroEletrico v 1, 2000000⟩
]

/-! ## Fatiamento -/

/-- O melhor número de pedaços (de 1 a 12) para o valor `x` e quanto ele economiza. -/
def fatia (f : Rat → Rat) (x : Rat) : Nat × Rat :=
  (List.range 12).foldl (fun (acc : Nat × Rat) (k : Nat) =>
    let n : Nat := k + 1
    let q : Rat := n
    let e := f x - q * f (x / q)
    if e > acc.2 then (n, e) else acc) (1, 0)

structure Fatiavel where
  nome : String
  f : Rat → Rat
  /-- Como a divisão é feita e o que a lei diz sobre somar os pedaços. -/
  como : String

def fatiaveis : List Fatiavel := [
  ⟨"SP: doação", Estados.SP.itcmdDoacao, "doar uma parte por ano"⟩,
  ⟨"MG: doação", Estados.MG.itcdDoacao, "doar uma parte por ano"⟩,
  ⟨"RJ: doação", Estados.RJ.itd, "doar uma parte por ano"⟩,
  ⟨"BA: doação", Estados.BA.doacao, "doar uma parte por ano"⟩,
  ⟨"RS: doação", Estados.RS.doacaoLei, "doar uma parte por ano"⟩,
  ⟨"PE: doação", Estados.PE.itcmd, "doar uma parte por ano"⟩,
  ⟨"CE: doação", Estados.CE.doacao, "doar uma parte por ano"⟩,
  ⟨"SC: doação", Estados.SC.itcmd false, "doar uma parte por ano"⟩,
  ⟨"GO: doação", Estados.GO.itcd false, "doar uma parte por ano"⟩,
  ⟨"PR: doação", Estados.PR.itcmd, "doar uma parte por ano"⟩,
  ⟨"Dividendos: retenção do mês", Dividendos.retencaoMensal, "pagar uma parte por mês"⟩
]

def valores : List Rat := [100000, 300000, 600000, 1000000, 3000000]

/-! ## Degraus ao contrário: gastar R$ 1 a mais economiza mais de R$ 1

Aqui `f` dá o imposto em função de um gasto (por exemplo, a folha de salários). O caçador procura
o ponto em que R$ 0,01 a mais de gasto derruba o imposto em mais de R$ 0,01: a regra empurra a
empresa a gastar até ali. -/

def regrasAoContrario : List Regra := [
  ⟨"Simples, serviço, receita de R$ 500 mil: imposto pela folha", Simples.impostoServico 500000, 500000⟩,
  ⟨"Simples, serviço, receita de R$ 1 milhão: imposto pela folha", Simples.impostoServico 1000000, 1000000⟩,
  ⟨"Simples, serviço, receita de R$ 3 milhões: imposto pela folha", Simples.impostoServico 3000000, 3000000⟩
]

/-! ## Escolha de formato: o mesmo dinheiro como salário ou como empresa

Uma empresa tem `A` reais por ano para pagar um profissional de serviço (por exemplo, um
programador). Duas formas:

- **CLT:** salário `s` com 13º e 1/3 de férias (13,33 salários no ano), INSS da empresa de 20% mais
  RAT de 2% (FAP 1, sem terceiros) e FGTS de 8%, que fica com o trabalhador. Ele paga o INSS do
  empregado e o IR do mês (com o desconto simplificado ou o INSS, o que for maior). Conta
  simplificada: o 13º e as férias pagam IR pela mesma tabela do mês.
- **Empresa no Simples (serviço do fator r):** a empresa dele fatura `A` no ano. Ele se paga um
  pró-labore `p` por mês, com 11% de INSS e o IR do mês; o resto sai como lucro, sem imposto.
  Se a folha (12 pró-labores) for pelo menos 28% da receita, paga o Anexo III; se não, o V.

Valores de 2026 do protótipo. Não entram ISS fixo, contador, plano de saúde, nem o mínimo anual de
quem passa de R$ 600 mil. -/

def empresaCLT : Inss.Empresa := ⟨2/100, 1, 0⟩

/-- IR do mês sobre o rendimento `r`, deduzindo o INSS ou o desconto simplificado. -/
def irMes (r inss : Rat) : Rat := ImpostoRenda.devido r (max inss ImpostoRenda.simplificado)

def salariosNoAno : Rat := 40 / 3

def salarioPara (a : Rat) : Rat := a / (salariosNoAno * (1 + 20/100 + 2/100 + 8/100))

/-- O que fica com o trabalhador CLT no ano (com o FGTS). -/
def liquidoCLT (a : Rat) : Rat :=
  let s := salarioPara a
  let inss := Inss.empregado s
  salariosNoAno * (s - inss - irMes s inss + 8/100 * s)

/-- O que fica com o dono da empresa no ano, com pró-labore `p` por mês. -/
def liquidoPJ (a p : Rat) : Rat :=
  let inss := 11/100 * Inss.ateTeto p
  a - Simples.impostoServico a (12 * p) - 12 * (inss + irMes p inss)

/-- O melhor pró-labore, de um salário mínimo até tudo, em passos de 1% do faturamento do mês. -/
def melhorProLabore (a : Rat) : Rat × Rat :=
  (List.range 101).foldl (fun (acc : Rat × Rat) (k : Nat) =>
    let p : Rat := max Inss.minimo ((k : Rat) / 100 * (a / 12))
    let l := liquidoPJ a p
    if l > acc.2 then (p, l) else acc) (Inss.minimo, liquidoPJ a Inss.minimo)

def orcamentos : List Rat := [60000, 120000, 240000, 480000]

end Cacador

open Cacador in
#eval do
  IO.println "== DEGRAUS =="
  for r in regras do
    let ds := varre r
    if ds.isEmpty then IO.println s!"{r.nome}: nenhum"
    for d in ds do
      IO.println s!"{r.nome}: em {reais (cent d.ponto)}, +R$ 0,01 custa {reais d.salto}; armadilha até {reais (cent d.fim)}"
  IO.println "== DEGRAUS AO CONTRÁRIO =="
  for r in regrasAoContrario do
    let ds := varre ⟨r.nome, fun x => - r.f x, r.ate⟩
    if ds.isEmpty then IO.println s!"{r.nome}: nenhum"
    for d in ds do
      IO.println s!"{r.nome}: em {reais (cent d.ponto)} de gasto, +R$ 0,01 economiza {reais d.salto}"
  IO.println "== FORMATO =="
  for a in orcamentos do
    let (p, l) := melhorProLabore a
    IO.println s!"Orçamento {reais a}/ano: CLT deixa {reais (liquidoCLT a)}; empresa deixa {reais l} com pró-labore de {reais p}/mês (só o mínimo: {reais (liquidoPJ a Inss.minimo)})"
  IO.println "== FATIAMENTO =="
  for fv in fatiaveis do
    for x in valores do
      let (n, e) := fatia fv.f x
      if e > 0 then
        IO.println s!"{fv.nome}: {reais x} em {n} pedaços ({fv.como}) economiza {reais e} de {reais (fv.f x)}"
