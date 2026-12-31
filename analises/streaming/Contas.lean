import Legislacao.TaxasFederais

/-!
# As contas da análise da lei do streaming

Usa as funções da Lei 15.616/2026 do repositório público `legislacao-tributaria-em-lean`
(`TaxasFederais.condecineInternet`) e escreve uma linha por exemplo:

    serviço;receita no ano;contribuição devida;o que sobra a pagar abatendo o máximo;com mais da metade do catálogo brasileiro

Quem roda é `uv run analise-streaming --lean <pasta do repositório>`, que grava `contas-lean.json`.
-/

open TaxasFederais

def receitas : List Nat :=
  [4000000, 4800000, 10000000, 95999999, 96000000, 100000000, 1000000000]

/-- Numerador e denominador, para não perder centavo na passagem. -/
def fracao (x : Rat) : String := s!"{x.num}/{x.den}"

/-- Despesas iguais à receita inteira: mais do que o bastante para bater no limite de 60%. -/
def linha (nome : String) (s : ServicoInternet) (r : Nat) : String :=
  let devida := condecineInternet s r 0 false
  let abatendo := condecineInternet s r r false
  let brasileiro := condecineInternet s r 0 true
  s!"{nome};{r};{fracao devida};{fracao abatendo};{fracao brasileiro}"

def main : IO Unit := do
  for r in receitas do
    IO.println (linha "video-sob-demanda" .videoSobDemanda r)
    IO.println (linha "tv-por-aplicativo" .tvPorAplicacao r)
    IO.println (linha "compartilhamento" .compartilhamento r)
