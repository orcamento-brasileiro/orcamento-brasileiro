/-!
# De onde vem o dinheiro público? (estudo, 16/12/2026)

De cada R$ 100 que os governos arrecadaram em 2025, quanto saiu de cada faixa de renda das famílias,
e quanto disso chega à União, aos estados e às prefeituras, que pagam a saúde e a educação.

**Os dados** (entre as linhas "DADOS") são gerados por `gera_lean.py` a partir dos insumos do comando
`uv run analise-imposto-topo` (`insumos.json` e as faixas da Receita em `resultados.json`); as contas são
escritas à mão. A mesma conta, em Python, está em `pipeline/src/orcamento_pipeline/quem_financia.py`, e
`gera_lean.py` confere que os números dos teoremas são os de `resultados.json`. Confira com
`lean QuemFinancia.lean` (Lean 4.37, sem Mathlib, nenhum `sorry`).

- **Quanto entrou de cada imposto em 2025** e o caminho entre os governos:
  `pipeline/referencia/caminho-impostos.json` (Tesouro, RTN; SICONFI). O imposto de renda retido na
  fonte é repartido entre salários, aplicações e remessas com a arrecadação de 2025 da Receita
  (dados abertos `arrecadacao-estado.csv`).
- **As famílias por faixa de renda:** IBGE, POF 2024-2025 (tabelas 1.1.1, 1.1.7 e 2.1.1 e os
  microdados, em `pof-2024-2025.json`): número de famílias, renda, contribuições ao INSS, o imposto no
  preço do que cada família compra (os 132 gastos vezes a carga de hoje de cada um, a mesma do estudo
  das famílias, `Analises/Familias.lean` em `docs/analises-lean`) e onde moram as pessoas de cada faixa
  de renda (`pof_moradia.py`).
- **Quem declara imposto de renda:** Receita, Grandes Números do IRPF 2025 (ano 2024), as faixas de
  `resultados.json`: renda, imposto de renda, aplicações e lucro de empresa.

**A conta.** Cada imposto é repartido entre as 7 faixas da POF por uma "chave":

| imposto | chave | de onde vem a chave |
|---|---|---|
| ICMS, ISS, PIS/Cofins, IPI, importação, IOF, Cide | o imposto no preço do que a família compra | POF |
| INSS, salário-educação | o INSS que a família paga | POF |
| imposto de renda das pessoas (declaração, salário, servidores) | o imposto de renda de cada faixa | Receita |
| imposto de renda sobre aplicações | a renda de aplicação (tributação exclusiva) | Receita |
| imposto das empresas (IRPJ, CSLL, remessas ao exterior) | **dono:** o lucro de empresa recebido; **preço:** o consumo | Receita / POF |
| IPTU, IPVA, ITBI, herança, ITR, taxas, outras | a renda (suposição nossa) | POF |
| royalties do petróleo e da mineração | fora: não sai do bolso das famílias | |

As faixas da Receita (renda de cada pessoa, em salários mínimos) vão para as faixas da POF (renda da
família) pela tabela `moradia`: nos microdados da POF, de cada R$ 1 de renda das pessoas de uma
faixa, quanto está em famílias de cada faixa. Quem ganha de 10 a 15 salários mínimos, por exemplo,
mora em 18% dos casos numa família do alto. O teorema `sem_moradia` mostra a conta simples, com cada
pessoa na própria faixa.

**Ressalvas.** A POF quase não vê o topo. Ela é de nov/2024 a nov/2025 e a Receita é de 2024: as
duas faixas se encontram em salários mínimos de cada ano (R$ 1.518 e R$ 1.412). A chave do consumo supõe nota fiscal em tudo. O imposto sobre consumo pago por
empresas, governo e investimento vai inteiro para as famílias, pela parte de cada uma no consumo.
-/

namespace QuemFinancia

def soma (l : List Rat) : Rat := l.foldl (· + ·) 0

/-- Divide cada valor pela soma: vira a parte de cada faixa (soma 1). -/
def partes (l : List Rat) : List Rat := let s := soma l; l.map (· / s)

/-! ## Os dados -/

-- DADOS: início (gerado por gera_lean.py; não editar à mão)
/-- As 7 faixas da POF, em salários mínimos de 2025 (R$ 1.518): até 2, 2 a 3, 3 a 6, 6 a 10, 10 a 15,
15 a 25, mais de 25. -/
def limites : List Rat := [0, 2, 3, 6, 10, 15, 25]

/-- Famílias em cada faixa (POF 2024-2025, tabela 1.1.1). -/
def familias : List Rat := [17289710, 13641084, 24922275, 12509384, 5768667, 3392876, 2037640]

/-- Renda média mensal da família, com a variação patrimonial (tabela 2.1.1). -/
def renda : List Rat := [200591 / 100, 378491 / 100, 648229 / 100, 1165229 / 100, 916317 / 50, 570103 / 20, 6826093 / 100]

/-- Contribuições trabalhistas (INSS e outras) da família por mês (tabela 1.1.1). -/
def inss : List Rat := [2281 / 100, 1629 / 25, 16729 / 100, 843 / 2, 18553 / 25, 22241 / 20, 171269 / 100]

/-- Imposto no preço do que a família compra, por mês: os 132 gastos da POF 2024-2025 vezes a carga de
hoje de cada um, a mesma de `Familias.atual`. -/
def consumo : List Rat := [629381 / 2000, 2344313 / 5000, 3743397 / 5000, 773807 / 625, 18052879 / 10000, 6070293 / 2500, 1532593 / 400]

/-- Uma faixa da Receita: de e até quantos salários mínimos (2024), renda do ano (R$ bilhões) e,
de cada R$ 1 de renda, quanto é imposto de renda, renda de aplicação e lucro de empresa. -/
structure FaixaR where
  de : Rat
  ate : Option Rat
  renda : Rat
  ir : Rat
  aplicacao : Rat
  lucro : Rat

def receita : List FaixaR := [
  ⟨0, some (1 / 2), 9 / 5, 27 / 500, 1111 / 5000, 157 / 2500⟩,
  ⟨1 / 2, some (1), 39 / 5, 6 / 625, 787 / 10000, 97 / 2000⟩,
  ⟨1, some (2), 108, 13 / 5000, 21 / 500, 297 / 10000⟩,
  ⟨2, some (3), 1859 / 5, 41 / 5000, 129 / 2000, 29 / 1250⟩,
  ⟨3, some (5), 715, 81 / 2500, 43 / 625, 419 / 10000⟩,
  ⟨5, some (7), 1025 / 2, 337 / 5000, 93 / 1250, 107 / 2000⟩,
  ⟨7, some (10), 540, 943 / 10000, 2 / 25, 367 / 5000⟩,
  ⟨10, some (15), 6073 / 10, 1101 / 10000, 879 / 10000, 209 / 2000⟩,
  ⟨15, some (20), 400, 57 / 500, 243 / 2500, 699 / 5000⟩,
  ⟨20, some (30), 5007 / 10, 1111 / 10000, 133 / 1250, 1781 / 10000⟩,
  ⟨30, some (40), 3079 / 10, 53 / 500, 72 / 625, 541 / 2500⟩,
  ⟨40, some (60), 1669 / 5, 231 / 2500, 1261 / 10000, 34 / 125⟩,
  ⟨60, some (80), 1901 / 10, 397 / 5000, 327 / 2500, 3137 / 10000⟩,
  ⟨80, some (160), 1688 / 5, 27 / 400, 693 / 5000, 3641 / 10000⟩,
  ⟨160, some (240), 1511 / 10, 289 / 5000, 697 / 5000, 2049 / 5000⟩,
  ⟨240, some (320), 492 / 5, 33 / 625, 683 / 5000, 4319 / 10000⟩,
  ⟨320, none, 1811 / 2, 451 / 10000, 1589 / 10000, 3897 / 10000⟩]

/-- Onde mora quem está em cada faixa da Receita (POF 2024-2025, microdados, `pof_moradia.py`): de
cada R$ 1 de renda das pessoas dessa faixa, quanto está em famílias de cada uma das 7 faixas da POF.
Acima de 30 salários mínimos, tudo na faixa de cima (a família ganha pelo menos o que a pessoa ganha). -/
def moradia : List (List Rat) := [
  [2 / 5, 247 / 1250, 267 / 1000, 859 / 10000, 31 / 1000, 121 / 10000, 13 / 2000],
  [3013 / 10000, 2211 / 10000, 1613 / 5000, 213 / 2000, 281 / 10000, 17 / 1250, 67 / 10000],
  [653 / 5000, 531 / 2500, 4301 / 10000, 793 / 5000, 437 / 10000, 43 / 2500, 3 / 400],
  [17 / 10000, 1251 / 10000, 473 / 1000, 341 / 1250, 811 / 10000, 179 / 5000, 21 / 2000],
  [3 / 2500, 11 / 2500, 3323 / 10000, 799 / 2000, 1667 / 10000, 361 / 5000, 119 / 5000],
  [1 / 1250, 1 / 500, 377 / 5000, 4251 / 10000, 3063 / 10000, 723 / 5000, 457 / 10000],
  [1 / 5000, 3 / 2500, 81 / 5000, 503 / 2000, 4141 / 10000, 2449 / 10000, 9 / 125],
  [0, 3 / 10000, 6 / 625, 21 / 400, 3379 / 10000, 2091 / 5000, 907 / 5000],
  [3 / 5000, 0, 2 / 625, 13 / 1250, 473 / 10000, 5431 / 10000, 1977 / 5000],
  [0, 0, 6 / 625, 209 / 10000, 279 / 10000, 683 / 2500, 1671 / 2500],
  [0, 0, 0, 0, 0, 0, 1],
  [0, 0, 0, 0, 0, 0, 1],
  [0, 0, 0, 0, 0, 0, 1],
  [0, 0, 0, 0, 0, 0, 1],
  [0, 0, 0, 0, 0, 0, 1],
  [0, 0, 0, 0, 0, 0, 1],
  [0, 0, 0, 0, 0, 0, 1]]

inductive Chave where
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

/-- Os impostos de 2025, menos o retido na fonte da União (abaixo). -/
def pedacosBase : List Pedaco := [
  ⟨"icms", .estados, 8629 / 10, .consumo, .consumo⟩,
  ⟨"iss", .estados, 39 / 10, .consumo, .consumo⟩,
  ⟨"iss", .prefeituras, 1539 / 10, .consumo, .consumo⟩,
  ⟨"cofins", .uniao, 2487 / 5, .consumo, .consumo⟩,
  ⟨"ipi", .uniao, 442 / 5, .consumo, .consumo⟩,
  ⟨"importacao", .uniao, 452 / 5, .consumo, .consumo⟩,
  ⟨"iof", .uniao, 432 / 5, .consumo, .consumo⟩,
  ⟨"cide", .uniao, 33 / 10, .consumo, .consumo⟩,
  ⟨"inss", .uniao, 7097 / 10, .inss, .inss⟩,
  ⟨"salario-educacao", .uniao, 36, .inss, .inss⟩,
  ⟨"irpf", .uniao, 781 / 10, .ir, .ir⟩,
  ⟨"ir-servidores", .estados, 453 / 5, .ir, .ir⟩,
  ⟨"ir-servidores", .prefeituras, 273 / 5, .ir, .ir⟩,
  ⟨"irpj", .uniao, 1471 / 5, .lucro, .consumo⟩,
  ⟨"csll", .uniao, 889 / 5, .lucro, .consumo⟩,
  ⟨"ipva", .estados, 94, .renda, .renda⟩,
  ⟨"itcmd", .estados, 101 / 5, .renda, .renda⟩,
  ⟨"iptu", .estados, 19 / 10, .renda, .renda⟩,
  ⟨"iptu", .prefeituras, 402 / 5, .renda, .renda⟩,
  ⟨"itbi", .prefeituras, 269 / 10, .renda, .renda⟩,
  ⟨"taxas", .estados, 259 / 5, .renda, .renda⟩,
  ⟨"taxas", .prefeituras, 377 / 10, .renda, .renda⟩,
  ⟨"itr", .uniao, 41 / 10, .renda, .renda⟩,
  ⟨"outras-federais", .uniao, 447 / 10, .renda, .renda⟩,
  ⟨"royalties", .uniao, 1393 / 10, .fora, .fora⟩]

/-- Imposto de renda retido na fonte pela União em 2025 (RTN), R$ bilhões. -/
def retido : Rat := 495

/-- Arrecadação de 2025 da Receita (R$ bilhões), para repartir o retido: salários, aplicações,
remessas ao exterior e outros rendimentos. -/
def retidoTrabalho : Rat := 2319 / 10
def retidoCapital : Rat := 1607 / 10
def retidoRemessas : Rat := 85
def retidoOutros : Rat := 47 / 2

/-- Os repasses entre governos em 2025 (R$ bilhões): de, para, qual e quanto. -/
def repasses : List (Gov × Gov × String × Rat) := [
  (.uniao, .estados, "fpe", 205),
  (.uniao, .estados, "ipi-exportacao", 44 / 5),
  (.uniao, .estados, "royalties", 176 / 5),
  (.uniao, .estados, "salario-educacao", 8),
  (.uniao, .estados, "fundeb-uniao", 99 / 10),
  (.uniao, .estados, "outros-obrigatorios", 67 / 10),
  (.uniao, .estados, "programas", 289 / 5),
  (.uniao, .prefeituras, "fpm", 1198 / 5),
  (.uniao, .prefeituras, "itr", 18 / 5),
  (.uniao, .prefeituras, "royalties", 35),
  (.uniao, .prefeituras, "salario-educacao", 133 / 10),
  (.uniao, .prefeituras, "fundeb-uniao", 497 / 10),
  (.uniao, .prefeituras, "outros-obrigatorios", 4 / 5),
  (.uniao, .prefeituras, "programas", 158),
  (.uniao, .fundos, "fundos", 289 / 10),
  (.estados, .prefeituras, "cota-icms", 2087 / 10),
  (.estados, .prefeituras, "cota-ipva", 229 / 5),
  (.estados, .prefeituras, "cota-ipi", 63 / 10),
  (.estados, .prefeituras, "fundeb", 392 / 5),
  (.estados, .prefeituras, "programas", 236 / 5)]

-- DADOS: fim

/-! ## As contas -/

def get (l : List Rat) (i : Nat) : Rat := l.getD i 0

def idx : List Nat := List.range 7

/-- A parte de cada faixa da POF num valor médio por família (vezes o número de famílias). -/
def chavePof (porFamilia : List Rat) : List Rat :=
  partes (idx.map fun i => get familias i * get porFamilia i)

/-- Quanto do intervalo de `a` a `b` salários mínimos cai na faixa `i` da POF. -/
def sobre (a b : Rat) (i : Nat) : Rat :=
  let lo := max a (get limites i)
  let hi := if i + 1 < 7 then min b (get limites (i + 1)) else b
  if hi > lo then hi - lo else 0

/-- Leva o valor `v` de uma faixa da Receita para as faixas da POF, pela parte do intervalo em
cada uma. A última faixa da Receita (mais de 320 salários mínimos, sem teto) cai inteira na última
da POF (mais de 25). -/
def leva (f : FaixaR) (v : Rat) : List Rat :=
  match f.ate with
  | some b => idx.map fun i => v * sobre f.de b i / (b - f.de)
  | none => idx.map fun i => if i = 6 then v else 0

def somaListas (ls : List (List Rat)) : List Rat := idx.map fun i => soma (ls.map (get · i))

/-- Como levar as pessoas da Receita às famílias da POF: pela tabela de onde elas moram (`moradia`,
a conta principal) ou supondo que cada pessoa mora numa família da mesma faixa de renda dela (a conta
simples, que deixa o alto menor do que é). -/
inductive Mapa where
  | moradia | mesmaFaixa
  deriving DecidableEq

/-- A parte de cada faixa da POF em algo que a Receita mede (renda × fração). -/
def chaveReceita (m : Mapa) (campo : FaixaR → Rat) : List Rat :=
  match m with
  | .moradia => partes (somaListas ((receita.zip moradia).map fun (f, onde) =>
      (partes onde).map (· * (f.renda * campo f))))
  | .mesmaFaixa => partes (somaListas (receita.map fun f => leva f (f.renda * campo f)))

def chave (k : Chave) (m : Mapa := .moradia) : List Rat :=
  match k with
  | .consumo => chavePof consumo
  | .inss => chavePof inss
  | .renda => chavePof renda
  | .ir => chaveReceita m (·.ir)
  | .aplicacao => chaveReceita m (·.aplicacao)
  | .lucro => chaveReceita m (·.lucro)
  | .fora => idx.map fun _ => 0

def totalRetido : Rat := retidoTrabalho + retidoCapital + retidoRemessas + retidoOutros

/-- Todos os pedaços: o retido na fonte da União entra repartido como na arrecadação da Receita. -/
def pedacos : List Pedaco := pedacosBase ++ [
  ⟨"irrf-trabalho", .uniao, retido * retidoTrabalho / totalRetido, .ir, .ir⟩,
  ⟨"irrf-aplicacoes", .uniao, retido * (retidoCapital + retidoOutros) / totalRetido, .aplicacao, .aplicacao⟩,
  ⟨"irrf-remessas", .uniao, retido * retidoRemessas / totalRetido, .lucro, .consumo⟩]

/-! ### O caminho entre os governos -/

/-- O dinheiro de cada governo, pedaço por pedaço (na ordem de `pedacos`). -/
structure Caixas where
  u : List Rat
  e : List Rat
  m : List Rat
  f : List Rat

def Caixas.de (s : Caixas) : Gov → List Rat
  | .uniao => s.u | .estados => s.e | .prefeituras => s.m | .fundos => s.f

def Caixas.poe (s : Caixas) : Gov → List Rat → Caixas
  | .uniao, l => { s with u := l } | .estados, l => { s with e := l }
  | .prefeituras, l => { s with m := l } | .fundos, l => { s with f := l }

def inicial (g : Gov) : List Rat := pedacos.map fun p => if p.gov = g then p.valor else 0

/-- De quais impostos sai cada repasse (lista vazia: do caixa geral, em proporção). -/
def deOnde (qual : String) : List String :=
  if qual = "fpe" || qual = "fpm" || qual = "fundos" then
    ["irpf", "irrf-trabalho", "irrf-aplicacoes", "irpj", "irrf-remessas", "ipi"]
  else if qual = "ipi-exportacao" then ["ipi"]
  else if qual = "royalties" then ["royalties"]
  else if qual = "salario-educacao" then ["salario-educacao"]
  else if qual = "itr" then ["itr"]
  else if qual = "cota-icms" then ["icms"]
  else if qual = "cota-ipva" then ["ipva"]
  else if qual = "cota-ipi" then ["ipi", "royalties"]
  else []

/-- Leva `valor` do governo `de` ao `para`, tirado em proporção dos pedaços de onde ele sai. -/
def tira (s : Caixas) (de para : Gov) (valor : Rat) (nomes : List String) : Caixas :=
  let c := s.de de
  let pega := (pedacos.zip c).map fun (p, x) =>
    if (nomes.isEmpty || nomes.contains p.nome) && decide (x > 0) then x else 0
  let t := soma pega
  let mov := pega.map (· * valor / t)
  let s1 := s.poe de (List.zipWith (· - ·) c mov)
  s1.poe para (List.zipWith (· + ·) (s1.de para) mov)

/-- Primeiro os repasses que saem de um imposto certo, depois os do caixa geral; a União antes dos
estados (o estado repassa às prefeituras também o que recebeu da União). -/
def ordem : List (Gov × Gov × String × Rat) :=
  let certo := fun (r : Gov × Gov × String × Rat) => !(deOnde r.2.2.1).isEmpty
  let u := repasses.filter (·.1 = .uniao)
  let e := repasses.filter (·.1 = .estados)
  u.filter certo ++ u.filter (! certo ·) ++ e.filter certo ++ e.filter (! certo ·)

def final : Caixas :=
  ordem.foldl (fun s (de, para, q, v) => tira s de para v (deOnde q))
    ⟨inicial .uniao, inicial .estados, inicial .prefeituras, inicial .fundos⟩

/-! ### Por faixa de renda -/

inductive Caso where
  | dono | preco
  deriving DecidableEq

def chaveDe : Caso → Pedaco → Chave
  | .dono, p => p.dono
  | .preco, p => p.preco

/-- Quanto de um caixa sai de cada uma das 7 faixas (R$ bilhões). -/
def porFaixa (c : Caso) (cx : List Rat) (m : Mapa := .moradia) : List Rat :=
  somaListas ((pedacos.zip cx).map fun (p, x) => (chave (chaveDe c p) m).map (· * x))

/-- De cada R$ 100 do total, com uma casa (arredondado). -/
def r100 (x total : Rat) : Rat := ((1000 * x / total + 1 / 2).floor : Rat) / 10

/-- Base (até 6 salários mínimos), meio (6 a 25), alto (mais de 25) e o que não sai das famílias
(royalties), de cada R$ 100. -/
def resumo (c : Caso) (cx : List Rat) (m : Mapa := .moradia) : Rat × Rat × Rat × Rat :=
  let v := porFaixa c cx m
  let t := soma cx
  (r100 (get v 0 + get v 1 + get v 2) t, r100 (get v 3 + get v 4 + get v 5) t, r100 (get v 6) t,
   r100 (t - soma v) t)

def todos : List Rat := pedacos.map (·.valor)

/-- As famílias de cada grupo, de cada 100. -/
def familias100 : Rat × Rat × Rat :=
  let t := soma familias
  (r100 (get familias 0 + get familias 1 + get familias 2) t,
   r100 (get familias 3 + get familias 4 + get familias 5) t, r100 (get familias 6) t)

/-- Quantas vezes uma família de um grupo entrega o que entrega uma família de outro (inteiro mais
próximo): a parte do imposto dividida pela parte das famílias. -/
def vezes (c : Caso) : Rat :=
  let v := porFaixa c todos
  let fam := familias
  let porFam := fun (a b : Nat) => soma ((List.range (b - a)).map (fun k => get v (a + k))) /
    soma ((List.range (b - a)).map (fun k => get fam (a + k)))
  ((porFam 6 7 / porFam 0 3 + 1 / 2).floor : Rat)

/-! ## Os resultados, provados -/

/-- **As famílias:** de cada 100, 70,2 têm renda de até 6 salários mínimos (a base), 27,2 de 6 a 25
(o meio) e 2,6 mais de 25 (o alto). -/
theorem grupos : familias100 = (70.2, 27.2, 2.6) := by native_decide

/-- **Todo o imposto de 2025: R$ 4,22 trilhões.** O total dos pedaços é o do caminho dos impostos. -/
theorem total_2025 : soma todos = 21118 / 5 := by native_decide

/-- **De onde vem cada R$ 100 arrecadado em 2025.** Com o imposto das empresas no dono: a base
entrega R$ 25,90, o meio R$ 42,90 e o alto R$ 27,80. Com ele no preço: R$ 31,20, R$ 46,80 e R$ 18,70.
Os royalties (R$ 3,30) não saem do bolso das famílias. -/
theorem pais :
    resumo .dono todos = (25.9, 42.9, 27.8, 3.3) ∧ resumo .preco todos = (31.2, 46.8, 18.7, 3.3) := by
  native_decide

/-- **Sem a tabela de onde as pessoas moram**, supondo cada pessoa numa família da mesma faixa de
renda dela, o alto daria R$ 25,80 (dono) e R$ 17,30 (preço): a tabela sobe o alto em R$ 1,40 a R$ 2. -/
theorem sem_moradia :
    resumo .dono todos .mesmaFaixa = (27.4, 43.5, 25.8, 3.3) ∧
    resumo .preco todos .mesmaFaixa = (32.3, 47.1, 17.3, 3.3) := by
  native_decide

/-- **Faixa por faixa** (até 2, 2 a 3, 3 a 6, 6 a 10, 10 a 15, 15 a 25, mais de 25 salários mínimos),
de cada R$ 100 arrecadado. -/
theorem faixas :
    (porFaixa .dono todos).map (r100 · (soma todos)) = [3.9, 5.1, 16.9, 16.9, 13.3, 12.8, 27.8] ∧
    (porFaixa .preco todos).map (r100 · (soma todos)) = [4.9, 6.3, 20.1, 19.2, 14.5, 13.1, 18.7] := by
  native_decide

/-- **Por família**, uma do alto entrega 29 vezes o que entrega uma da base (imposto das empresas
no dono) ou 16 vezes (no preço). -/
theorem por_familia : vezes .dono = 29 ∧ vezes .preco = 16 := by native_decide

/-- **O caminho fecha:** depois dos repasses, a União fica com R$ 1.884,5 bilhões, os estados com
R$ 1.070,3, as prefeituras com R$ 1.239,9 e os fundos regionais com R$ 28,9. -/
theorem caminho_fecha :
    (soma final.u, soma final.e, soma final.m, soma final.f) = (3769 / 2, 10703 / 10, 12399 / 10, 289 / 10) := by
  native_decide

/-- **A União** (que paga, entre outras coisas, parte do SUS e as universidades federais). -/
theorem uniao :
    resumo .dono final.u = (23.7, 44, 29.2, 3.2) ∧ resumo .preco final.u = (30.4, 49, 17.4, 3.2) := by
  native_decide

/-- **Os estados** (hospitais estaduais, ensino médio, polícia). -/
theorem estados :
    resumo .dono final.e = (29.9, 42.9, 24.4, 2.8) ∧ resumo .preco final.e = (33.1, 45.2, 18.9, 2.8) := by
  native_decide

/-- **As prefeituras** (posto de saúde, creche e escola do fundamental). -/
theorem prefeituras :
    resumo .dono final.m = (26.4, 41.7, 28, 3.9) ∧ resumo .preco final.m = (30.9, 45, 20.1, 3.9) := by
  native_decide

/-! ## E o que volta?

A outra ponta: de cada R$ 100 que os governos gastaram em 2025 com benefícios, SUS e escola pública,
quanto chegou a cada faixa de renda das famílias. A mesma conta, em Python, está em
`pipeline/src/orcamento_pipeline/volta.py`.

- **Quanto foi gasto** (`gastoItens`, R$ bilhões): as contas anuais de 2025 entregues ao Tesouro
  (SICONFI, DCA, despesa empenhada por função) da União, dos estados e das prefeituras, e as pensões e
  a reserva dos militares. O dinheiro do SUS que a União passa a estados e prefeituras (e os estados às
  prefeituras) conta só no gasto de quem recebe.
- **Como se divide** (`usoVolta`, POF 2024-2025, microdados, `pof_volta.py`): os benefícios, pelo que
  as pessoas de cada faixa dizem receber; a escola pública de cada nível e o SUS, por quantas pessoas
  de cada faixa os usaram sem pagar.
- O gasto com educação básica que as contas não separam por nível (`semNivel`) vai para a creche, o
  fundamental e o médio, na proporção do gasto de cada um.
-/

-- DADOS DA VOLTA: início (gerado por gera_lean.py; não editar à mão)
/-- Gasto de 2025 com cada item (R$ bilhões); `sem_nivel` é a educação básica sem nível. -/
def gastoItens : List (String × Rat) := [
  ("inss", 9913 / 10),
  ("servidores", 2379 / 5),
  ("bpc", 608 / 5),
  ("bolsa_familia", 791 / 5),
  ("trabalho", 901 / 10),
  ("sus", 2971 / 5),
  ("infantil", 509 / 5),
  ("fundamental", 1399 / 5),
  ("medio", 781 / 10),
  ("superior", 683 / 10),
  ("sem_nivel", 597 / 5)]

def semNivel : Rat := 597 / 5

/-- Como cada item se divide entre as 7 faixas na POF (benefícios: R$ milhões; o resto: milhares de pessoas). -/
def usoVolta : List (String × List Rat) := [
  ("inss", [594447 / 10, 231657 / 2, 262171, 1572229 / 10, 764433 / 10, 505769 / 10, 173187 / 5]),
  ("servidores", [12029 / 5, 50099 / 10, 61143 / 2, 262512 / 5, 313649 / 5, 302159 / 5, 638009 / 10]),
  ("bpc", [18837, 176111 / 10, 132124 / 5, 32432 / 5, 2707 / 2, 7269 / 10, 604 / 5]),
  ("bolsa_familia", [450973 / 10, 137797 / 5, 169768 / 5, 79501 / 10, 1230, 1125 / 2, 141 / 2]),
  ("trabalho", [8914 / 5, 25639 / 10, 34041 / 5, 19292 / 5, 12511 / 10, 5531 / 10, 3087 / 10]),
  ("sus", [15799 / 2, 16311 / 2, 16136, 72807 / 10, 12566 / 5, 11187 / 10, 4111 / 10]),
  ("infantil", [14367 / 10, 13363 / 10, 5389 / 2, 5983 / 5, 765 / 2, 714 / 5, 349 / 10]),
  ("fundamental", [7115 / 2, 20393 / 5, 40288 / 5, 34067 / 10, 5202 / 5, 3707 / 10, 1047 / 10]),
  ("medio", [10779 / 10, 2461 / 2, 6129 / 2, 7492 / 5, 456, 379 / 2, 153 / 2]),
  ("superior", [2037 / 10, 473 / 2, 681, 6189 / 10, 1878 / 5, 2677 / 10, 787 / 5])]
-- DADOS DA VOLTA: fim

def gastoDe (k : String) : Rat := ((gastoItens.find? (·.1 = k)).map (·.2)).getD 0

def basica : List String := ["infantil", "fundamental", "medio"]

/-- O gasto de cada item, com o gasto sem nível espalhado pela educação básica. -/
def gastoFinal (k : String) : Rat :=
  if k ∈ basica then gastoDe k + semNivel * gastoDe k / soma (basica.map gastoDe) else gastoDe k

/-- O gasto de um item repartido entre as 7 faixas, na proporção do uso na POF. -/
def voltaItem (k : String) (uso : List Rat) : List Rat := (partes uso).map (· * gastoFinal k)

def voltaFaixas : List Rat := somaListas (usoVolta.map fun (k, u) => voltaItem k u)

def voltaTotal : Rat := soma voltaFaixas

/-- De cada R$ 100: base (até 6 salários mínimos), meio (6 a 25) e alto (mais de 25). -/
def grupos3 (v : List Rat) (t : Rat) : Rat × Rat × Rat :=
  (r100 (get v 0 + get v 1 + get v 2) t, r100 (get v 3 + get v 4 + get v 5) t, r100 (get v 6) t)

/-- Reais por mês por família de um grupo, a partir de R$ bilhões no ano. -/
def mes (bi fam : Rat) : Rat := ((bi * 1000000000 / fam / 12 + 1 / 2).floor : Rat)

def porFamilia (v : List Rat) : Rat × Rat × Rat :=
  (mes (get v 0 + get v 1 + get v 2) (get familias 0 + get familias 1 + get familias 2),
   mes (get v 3 + get v 4 + get v 5) (get familias 3 + get familias 4 + get familias 5),
   mes (get v 6) (get familias 6))

/-- **Tudo o que volta** em benefícios, SUS e escola, em 2025: R$ 3,08 trilhões. -/
theorem volta_total : voltaTotal = 15393 / 5 := by native_decide

/-- **De cada R$ 100 que voltam**, quanto chega à base, ao meio e ao alto. -/
theorem volta_grupos : grupos3 voltaFaixas voltaTotal = (60.2, 34.3, 5.5) := by native_decide

/-- **Item por item**, de cada R$ 100 do item: base, meio e alto. -/
theorem volta_itens :
    usoVolta.map (fun (k, u) => grupos3 (voltaItem k u) (gastoFinal k)) = [(57.8, 37.6, 4.6), (13.7, 63.3, 23), (87.9, 12, 0.2), (91.6, 8.4, 0.1), (65.1, 33.1, 1.8), (74, 25.1, 0.9), (75.7, 23.8, 0.5), (76.1, 23.4, 0.5), (70.8, 28.2, 1), (44.1, 49.7, 6.2)] := by
  native_decide

/-- **Por família, por mês:** quanto volta e quanto foi, nos dois casos do imposto das empresas. -/
theorem por_familia_mes :
    porFamilia voltaFaixas = (2766, 4057, 6952) ∧
    porFamilia (porFaixa .dono todos) = (1634, 6975, 48069) ∧ porFamilia (porFaixa .preco todos) = (1966, 7605, 32262) := by
  native_decide

end QuemFinancia
