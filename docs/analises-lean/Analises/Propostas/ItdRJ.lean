import Legislacao

/-!
# Proposta: a herança do RJ cobrada por faixas

**A lei diz** (Lei estadual 7.174/2015, art. 26, redação da Lei 7.786/2017; modelada em
`Estados.RJ.itd`): de 4% a 8% conforme o tamanho da herança ou doação, e a alíquota da faixa vale
sobre o valor **inteiro**. Isso cria degraus: em R$ 1.984.160 (400 mil UFIR-RJ de 2026), R$ 1 a
mais custa R$ 19.841,68, e quem herda R$ 2 milhões fica com R$ 5.268,80 a menos do que quem herda
R$ 1.984.160 (`Achados.rj_herdar_mais_deixa_menos`).

Aqui estão duas versões da mesma tabela cobrada **por faixas**: cada alíquota só vale sobre o
pedaço do valor que está dentro da sua faixa, como no imposto de renda.

- **(a) mesmas alíquotas por faixas:** 4% até R$ 347.228, 4,5% no pedaço até R$ 496.040, 5% até
  R$ 992.080, 6% até R$ 1.488.120, 7% até R$ 1.984.160 e 8% no que passar. Paga menos que hoje em
  todo valor acima de R$ 347.228.
- **(b) calibrada no fim da tabela:** 4% até R$ 496.040 (100 mil UFIR) e 8% no que passar.
  Critério: cobra **exatamente o mesmo que hoje em R$ 1.984.160**, o fim da tabela; e, de todas as
  tabelas sem degrau com alíquotas entre 4% e 8% que cobram isso no fim, é a que cobra **menos**
  de quem herda até R$ 1.984.160 e **mais** de quem herda acima (`b_e_a_mais_barata`). Acima do
  fim, cobra sempre R$ 19.841,60 a menos que hoje: o tamanho do degrau que ela tira.

Cada versão está escrita de dois jeitos (faixa a faixa e "alíquota × valor − parcela a deduzir")
e o Lean prova que os dois dão o mesmo para todo valor. Para todo valor também se prova que não
há degrau: ir de `a` para `b ≥ a` sobe o imposto no máximo 8% de `b − a`, então receber mais deixa
sempre mais dinheiro.

**Nossa leitura** da Constituição e da LC 227 está no `achados.md`, seção "Proposta: herança do RJ
por faixas". Não temos a distribuição das heranças do RJ por tamanho: não dá para dizer quanto o
Estado arrecadaria com cada versão.

Este arquivo importa o pacote `Legislacao` inteiro (é uma das
`roots` da biblioteca `Analises` no `lakefile.toml`).
-/

namespace Propostas.ItdRJ

open Patrimonio (porFaixas Valida)

/-! ## 1. Os limites da tabela, em reais (UFIR-RJ 2026 = R$ 4,9604) -/

def t1 : Rat := 347228    -- 70 mil UFIR
def t2 : Rat := 496040    -- 100 mil UFIR
def t3 : Rat := 992080    -- 200 mil UFIR
def t4 : Rat := 1488120   -- 300 mil UFIR
def t5 : Rat := 1984160   -- 400 mil UFIR

theorem limites_em_ufir :
    70000 * Estados.RJ.ufir = t1 ∧ 100000 * Estados.RJ.ufir = t2 ∧
    200000 * Estados.RJ.ufir = t3 ∧ 300000 * Estados.RJ.ufir = t4 ∧
    400000 * Estados.RJ.ufir = t5 := by native_decide

/-- O imposto de hoje com os limites em reais: a alíquota da faixa sobre o valor todo. -/
theorem hoje (v : Rat) : Estados.RJ.itd v =
    (if v ≤ t1 then 4/100 else if v ≤ t2 then 45/1000 else if v ≤ t3 then 5/100
     else if v ≤ t4 then 6/100 else if v ≤ t5 then 7/100 else 8/100) * v := by
  obtain ⟨h1, h2, h3, h4, h5⟩ := limites_em_ufir
  simp only [Estados.RJ.itd, Estados.RJ.aliquotaItd, h1, h2, h3, h4, h5]

/-! ## 2. Sem degrau, para qualquer tabela por faixas

Se todas as alíquotas ficam entre 0 e `m`, ir de `a` para `b ≥ a` nunca baixa o imposto e nunca o
sobe mais que `m` vezes o que entrou a mais. Vale para qualquer número de faixas. -/

private theorem parte (p t b : Rat) (h : p ≤ t) :
    max 0 (min b t - p) + max 0 (b - t) = max 0 (b - p) := by
  grind

theorem faixas_sem_degrau (m : Rat) : ∀ (fs : List (Rat × Rat)) (piso topo a b : Rat),
    Valida m piso fs → 0 ≤ topo → topo ≤ m → a ≤ b →
    0 ≤ porFaixas piso fs topo b - porFaixas piso fs topo a ∧
    porFaixas piso fs topo b - porFaixas piso fs topo a ≤
      m * (max 0 (b - piso) - max 0 (a - piso)) := by
  intro fs
  induction fs with
  | nil =>
    intro piso topo a b _ h0 h1 hab
    simp only [porFaixas]
    have hX : max 0 (a - piso) ≤ max 0 (b - piso) := by grind
    generalize max 0 (a - piso) = A at *
    generalize max 0 (b - piso) = B at *
    have e : topo * B - topo * A = topo * (B - A) := by grind
    rw [e]
    exact ⟨Rat.mul_nonneg h0 (by grind), Rat.mul_le_mul_of_nonneg_right h1 (by grind)⟩
  | cons f r ih =>
    intro piso topo a b hv h0 h1 hab
    obtain ⟨teto, al⟩ := f
    simp only [Valida] at hv
    obtain ⟨hpt, ha0, ham, hr⟩ := hv
    obtain ⟨ih0, ih1⟩ := ih teto topo a b hr h0 h1 hab
    simp only [porFaixas]
    have pa := parte piso teto a hpt
    have pb := parte piso teto b hpt
    have hX : max 0 (min a teto - piso) ≤ max 0 (min b teto - piso) := by grind
    generalize porFaixas teto r topo a = Ra at *
    generalize porFaixas teto r topo b = Rb at *
    generalize max 0 (min a teto - piso) = Xa at *
    generalize max 0 (min b teto - piso) = Xb at *
    generalize max 0 (a - teto) = Ya at *
    generalize max 0 (b - teto) = Yb at *
    rw [← pa, ← pb]
    have e1 : al * Xb + Rb - (al * Xa + Ra) = al * (Xb - Xa) + (Rb - Ra) := by grind
    have e2 : m * (Xb + Yb - (Xa + Ya)) = m * (Xb - Xa) + m * (Yb - Ya) := by grind
    have k0 : 0 ≤ al * (Xb - Xa) := Rat.mul_nonneg ha0 (by grind)
    have k1 : al * (Xb - Xa) ≤ m * (Xb - Xa) := Rat.mul_le_mul_of_nonneg_right ham (by grind)
    rw [e1, e2]
    constructor <;> grind

/-- Com piso 0 e teto de 8%: de `a` para `b ≥ a`, o imposto sobe de 0 a 8% de `b − a`. -/
theorem sem_degrau_8 (fs : List (Rat × Rat)) (topo a b : Rat) (hv : Valida (8/100) 0 fs)
    (h0 : 0 ≤ topo) (h1 : topo ≤ 8/100) (hab : a ≤ b) :
    0 ≤ porFaixas 0 fs topo b - porFaixas 0 fs topo a ∧
    porFaixas 0 fs topo b - porFaixas 0 fs topo a ≤ 8/100 * (b - a) := by
  obtain ⟨k0, k1⟩ := faixas_sem_degrau (8/100) fs 0 topo a b hv h0 h1 hab
  refine ⟨k0, ?_⟩
  have : max 0 (b - 0) - max 0 (a - 0) ≤ b - a := by grind
  grind

/-! ## 3. Versão (a): as mesmas alíquotas, cada uma no seu pedaço -/

def tabelaA : List (Rat × Rat) :=
  [(t1, 4/100), (t2, 45/1000), (t3, 5/100), (t4, 6/100), (t5, 7/100)]

/-- Faixa a faixa. -/
def faixasA (v : Rat) : Rat := porFaixas 0 tabelaA (8/100) v

/-- A mesma conta já estava no protótipo, escrita com a UFIR: `Estados.RJ.itdPorFaixas`. -/
theorem faixasA_eh_a_do_rj : faixasA = Estados.RJ.itdPorFaixas := by
  obtain ⟨h1, h2, h3, h4, h5⟩ := limites_em_ufir
  funext v
  simp only [faixasA, tabelaA, Estados.RJ.itdPorFaixas, h1, h2, h3, h4, h5]

/-- Alíquota × valor − parcela a deduzir. As parcelas: R$ 1.736,14; 4.216,34; 14.137,14;
29.018,34 e 48.859,94. -/
def deduzirA (v : Rat) : Rat :=
  if v ≤ 0 then 0
  else if v ≤ t1 then 4/100 * v
  else if v ≤ t2 then 45/1000 * v - 173614/100
  else if v ≤ t3 then 5/100 * v - 421634/100
  else if v ≤ t4 then 6/100 * v - 1413714/100
  else if v ≤ t5 then 7/100 * v - 2901834/100
  else 8/100 * v - 4885994/100

theorem a_duas_formas (v : Rat) : faixasA v = deduzirA v := by
  simp only [faixasA, tabelaA, deduzirA, porFaixas, t1, t2, t3, t4, t5]
  repeat' split
  all_goals grind

theorem tabelaA_valida : Valida (8/100) 0 tabelaA := by
  simp only [tabelaA, Valida, t1, t2, t3, t4, t5]; native_decide

/-- **Sem degrau (a):** de `a` para `b ≥ a`, o imposto sobe no máximo 8% de `b − a`. -/
theorem a_sem_degrau (a b : Rat) (h : a ≤ b) :
    0 ≤ faixasA b - faixasA a ∧ faixasA b - faixasA a ≤ 8/100 * (b - a) :=
  sem_degrau_8 tabelaA (8/100) a b tabelaA_valida (by native_decide) (by native_decide) h

/-- **Receber mais deixa mais (a):** quem recebe `b > a` fica com pelo menos 92% da diferença. -/
theorem a_herdar_mais_deixa_mais (a b : Rat) (h : a < b) :
    (b - faixasA b) - (a - faixasA a) ≥ 92/100 * (b - a) ∧ a - faixasA a < b - faixasA b := by
  have := (a_sem_degrau a b (by grind)).2
  constructor <;> grind

/-- (a) nunca cobra mais que hoje, e cobra menos em todo valor acima de R$ 347.228. -/
theorem a_nunca_cobra_mais (v : Rat) (h : 0 ≤ v) :
    faixasA v ≤ Estados.RJ.itd v ∧ (t1 < v → faixasA v < Estados.RJ.itd v) := by
  rw [a_duas_formas, hoje]
  simp only [deduzirA, t1, t2, t3, t4, t5]
  by_cases c0 : v ≤ 0 <;> by_cases c1 : v ≤ 347228 <;> by_cases c2 : v ≤ 496040 <;>
    by_cases c3 : v ≤ 992080 <;> by_cases c4 : v ≤ 1488120 <;> by_cases c5 : v ≤ 1984160 <;>
    simp only [c0, c1, c2, c3, c4, c5, ↓reduceIte] <;> grind

/-! ## 4. Versão (b): 4% até R$ 496.040 e 8% no que passar -/

def tabelaB : List (Rat × Rat) := [(t2, 4/100)]

/-- Faixa a faixa. Nas seis faixas da lei, as alíquotas seriam 4%, 4%, 8%, 8%, 8% e 8%. -/
def faixasB (v : Rat) : Rat := porFaixas 0 tabelaB (8/100) v

/-- Alíquota × valor − parcela a deduzir: a parcela é R$ 19.841,60. -/
def deduzirB (v : Rat) : Rat :=
  if v ≤ 0 then 0 else if v ≤ t2 then 4/100 * v else 8/100 * v - 99208/5

theorem b_duas_formas (v : Rat) : faixasB v = deduzirB v := by
  simp only [faixasB, tabelaB, deduzirB, porFaixas, t2]
  repeat' split
  all_goals grind

theorem tabelaB_valida : Valida (8/100) 0 tabelaB := by
  simp only [tabelaB, Valida, t2]; native_decide

/-- **Sem degrau (b).** -/
theorem b_sem_degrau (a b : Rat) (h : a ≤ b) :
    0 ≤ faixasB b - faixasB a ∧ faixasB b - faixasB a ≤ 8/100 * (b - a) :=
  sem_degrau_8 tabelaB (8/100) a b tabelaB_valida (by native_decide) (by native_decide) h

/-- **Receber mais deixa mais (b).** -/
theorem b_herdar_mais_deixa_mais (a b : Rat) (h : a < b) :
    (b - faixasB b) - (a - faixasB a) ≥ 92/100 * (b - a) ∧ a - faixasB a < b - faixasB b := by
  have := (b_sem_degrau a b (by grind)).2
  constructor <;> grind

/-- **O critério de (b):** no fim da tabela, R$ 1.984.160, cobra o mesmo que hoje:
R$ 138.891,20. -/
theorem b_igual_no_fim : faixasB t5 = Estados.RJ.itd t5 ∧ faixasB t5 = 694456/5 := by
  native_decide

/-- Acima do fim da tabela, (b) cobra sempre R$ 19.841,60 a menos que hoje, seja a herança de
R$ 2 milhões ou de R$ 100 milhões. -/
theorem b_acima_do_fim (v : Rat) (h : t5 < v) : Estados.RJ.itd v - faixasB v = 99208/5 := by
  rw [b_duas_formas, hoje]
  simp only [deduzirB, t1, t2, t3, t4, t5] at *
  repeat' split
  all_goals grind

/-- **O preço de (b):** ela cobra mais que hoje exatamente nas heranças acima de R$ 661.386,67
(um terço de R$ 1.984.160) e até R$ 1.488.120; nunca mais que R$ 9.920,80 a mais. -/
theorem b_onde_cobra_mais (v : Rat) (h : 0 ≤ v) :
    (Estados.RJ.itd v < faixasB v ↔ 1984160/3 < v ∧ v ≤ t4) ∧
    faixasB v - Estados.RJ.itd v ≤ 49604/5 := by
  rw [b_duas_formas, hoje]
  simp only [deduzirB, t1, t2, t3, t4, t5]
  by_cases c0 : v ≤ 0 <;> by_cases c1 : v ≤ 347228 <;> by_cases c2 : v ≤ 496040 <;>
    by_cases c3 : v ≤ 992080 <;> by_cases c4 : v ≤ 1488120 <;> by_cases c5 : v ≤ 1984160 <;>
    simp only [c0, c1, c2, c3, c4, c5, ↓reduceIte] <;> grind

theorem b_mais_caro_no_meio :
    faixasB t4 - Estados.RJ.itd t4 = 49604/5 ∧ faixasB t3 - Estados.RJ.itd t3 = 49604/5 := by
  native_decide

/-- **Isso não é defeito de (b): é inevitável.** Qualquer regra sem degrau (que suba no máximo
8% do que entra a mais) e que cobre o mesmo que hoje em R$ 1.984.160 cobra, em R$ 1.488.120,
pelo menos R$ 9.920,80 a mais que hoje. Porque hoje, logo abaixo do fim, a lei cobra 7% de tudo
e, em R$ 1.488.120, 6% de tudo: um salto que nenhuma regra sem degrau acompanha. -/
theorem degrau_cobra_seu_preco (g : Rat → Rat)
    (hg : ∀ a b, a ≤ b → g b - g a ≤ 8/100 * (b - a)) (hfim : g t5 = Estados.RJ.itd t5) :
    g t4 - Estados.RJ.itd t4 ≥ 49604/5 := by
  have k := hg t4 t5 (by native_decide)
  have e4 : Estados.RJ.itd t4 = 446436/5 := by native_decide
  have e5 : Estados.RJ.itd t5 = 694456/5 := by native_decide
  simp only [t4, t5] at *
  grind

/-- **Por que (b) e não outra:** tome qualquer regra `g` que comece em zero, que a cada real a
mais cobre entre 4 e 8 centavos (sem degrau e com alíquotas entre a menor e a maior de hoje) e que
cobre o mesmo que hoje em R$ 1.984.160. Então quem herda até R$ 1.984.160 paga em `g` pelo menos
o que paga em (b), e quem herda acima paga em `g` no máximo o que paga em (b). (b) é a mais barata
para quem está dentro da tabela e a que mais arrecada de quem está acima dela. -/
theorem b_e_a_mais_barata (g : Rat → Rat) (h0 : g 0 = 0)
    (hg : ∀ a b, a ≤ b → 4/100 * (b - a) ≤ g b - g a ∧ g b - g a ≤ 8/100 * (b - a))
    (hfim : g t5 = Estados.RJ.itd t5) :
    (∀ v, 0 ≤ v → v ≤ t5 → faixasB v ≤ g v) ∧ (∀ v, t5 ≤ v → g v ≤ faixasB v) := by
  have e5 : Estados.RJ.itd t5 = 694456/5 := by native_decide
  rw [e5] at hfim
  constructor
  · intro v hv0 hv5
    have k1 := (hg 0 v hv0).1
    have k2 := (hg v t5 hv5).2
    rw [b_duas_formas]
    simp only [deduzirB, t2, t5] at *
    repeat' split
    all_goals grind
  · intro v hv
    have k := (hg t5 v hv).2
    rw [b_duas_formas]
    simp only [deduzirB, t2, t5] at *
    repeat' split
    all_goals grind

/-! ## 5. A tabela: hoje, (a) e (b) -/

/-- Quanto se paga, em reais, por valor recebido: hoje, (a) e (b).

| Herança       | Hoje       | (a)        | (b)        |
|---------------|------------|------------|------------|
| 100.000       | 4.000,00   | 4.000,00   | 4.000,00   |
| 347.228       | 13.889,12  | 13.889,12  | 13.889,12  |
| 500.000       | 25.000,00  | 20.783,66  | 20.158,40  |
| 1.000.000     | 60.000,00  | 45.862,86  | 60.158,40  |
| 1.984.160     | 138.891,20 | 109.872,86 | 138.891,20 |
| 2.000.000     | 160.000,00 | 111.140,06 | 140.158,40 |
| 5.000.000     | 400.000,00 | 351.140,06 | 380.158,40 |
| 10.000.000    | 800.000,00 | 751.140,06 | 780.158,40 |
-/
theorem tabela :
    (Estados.RJ.itd 100000, faixasA 100000, faixasB 100000) = (4000, 4000, 4000) ∧
    (Estados.RJ.itd 347228, faixasA 347228, faixasB 347228) =
      (13889.12, 13889.12, 13889.12) ∧
    (Estados.RJ.itd 500000, faixasA 500000, faixasB 500000) = (25000, 20783.66, 20158.4) ∧
    (Estados.RJ.itd 1000000, faixasA 1000000, faixasB 1000000) =
      (60000, 45862.86, 60158.4) ∧
    (Estados.RJ.itd 1984160, faixasA 1984160, faixasB 1984160) =
      (138891.2, 109872.86, 138891.2) ∧
    (Estados.RJ.itd 2000000, faixasA 2000000, faixasB 2000000) =
      (160000, 111140.06, 140158.4) ∧
    (Estados.RJ.itd 5000000, faixasA 5000000, faixasB 5000000) =
      (400000, 351140.06, 380158.4) ∧
    (Estados.RJ.itd 10000000, faixasA 10000000, faixasB 10000000) =
      (800000, 751140.06, 780158.4) := by
  native_decide

/-- A armadilha de hoje some: quem herda R$ 2 milhões fica com mais que quem herda R$ 1.984.160,
nas duas versões (hoje fica com R$ 5.268,80 a menos). -/
theorem armadilha_some :
    (2000000 - faixasA 2000000) - (1984160 - faixasA 1984160) = 1457280/100 ∧
    (2000000 - faixasB 2000000) - (1984160 - faixasB 1984160) = 1457280/100 ∧
    (2000000 - Estados.RJ.itd 2000000) - (1984160 - Estados.RJ.itd 1984160) = -526880/100 := by
  native_decide

/-- **Por quinhão** (CF art. 155, § 1º, VI): a tabela vale para a parte de cada herdeiro. Herança
de R$ 4 milhões: hoje R$ 320 mil com um herdeiro ou com quatro. Em (a), R$ 271.140,06 com um e
R$ 183.451,44 com quatro (R$ 1 milhão cada); em (b), R$ 300.158,40 com um e R$ 240.633,60 com
quatro. -/
theorem por_quinhao :
    Estados.RJ.itd 4000000 = 320000 ∧
    faixasA 4000000 = 271140.06 ∧ 4 * faixasA 1000000 = 183451.44 ∧
    faixasB 4000000 = 300158.4 ∧ 4 * faixasB 1000000 = 240633.6 := by
  native_decide

/-! ## 6. A isenção da herança pequena também vira faixa

Hoje (art. 8º, VII; `Estados.RJ.itdHeranca`) a herança de até 13 mil UFIR (R$ 64.485,20) não paga
nada e, acima, paga 4% de tudo: R$ 1 a mais custa R$ 2.579,45. Com a isenção como uma faixa de 0%,
o degrau some. Em (b) a faixa de 4% passa a ir até 87 mil UFIR (R$ 431.554,80), para continuar
cobrando o mesmo que hoje no fim da tabela. -/

def isento : Rat := 64485.2     -- 13 mil UFIR
def t87 : Rat := 431554.8       -- 87 mil UFIR

theorem isento_em_ufir : 13000 * Estados.RJ.ufir = isento ∧ 87000 * Estados.RJ.ufir = t87 := by
  native_decide

def herancaA (v : Rat) : Rat := porFaixas 0 ((isento, 0) :: tabelaA) (8/100) v
def herancaB (v : Rat) : Rat := porFaixas 0 [(isento, 0), (t87, 4/100)] (8/100) v

theorem heranca_sem_degrau (a b : Rat) (h : a ≤ b) :
    herancaA b - herancaA a ≤ 8/100 * (b - a) ∧ herancaB b - herancaB a ≤ 8/100 * (b - a) := by
  constructor
  · have hv : Valida (8/100) 0 ((isento, 0) :: tabelaA) := by
      simp only [tabelaA, Valida, isento, t1, t2, t3, t4, t5]; native_decide
    exact (sem_degrau_8 _ (8/100) a b hv (by native_decide) (by native_decide) h).2
  · have hv : Valida (8/100) 0 [(isento, 0), (t87, 4/100)] := by
      simp only [Valida, isento, t87]; native_decide
    exact (sem_degrau_8 _ (8/100) a b hv (by native_decide) (by native_decide) h).2

/-- Herança de R$ 64.486,20: hoje R$ 2.579,45; por faixas, 4 centavos. No fim da tabela, (b) com
isenção cobra o mesmo que hoje. -/
theorem heranca_exemplos :
    Estados.RJ.itdHeranca 64486.2 = 2579.448 ∧ herancaA 64486.2 = 0.04 ∧
    herancaB 64486.2 = 0.04 ∧ herancaB t5 = Estados.RJ.itdHeranca t5 := by
  native_decide

end Propostas.ItdRJ
