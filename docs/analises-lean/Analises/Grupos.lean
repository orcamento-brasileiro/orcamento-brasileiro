import Analises.GruposDados

/-!
# O sistema de impostos pesa mais em algum grupo?

Estudo 4 (16/12/2026). Mesma conta do estudo das famílias (`Familias.lean`), agora com as
famílias separadas por grupo: cor ou raça, sexo, região, cidade ou campo e a maior fonte de renda.
O grupo é o da pessoa de referência da família (quem a família aponta como responsável).

**Os dados** vêm dos microdados da POF 2017-2018 do IBGE, lidos por `pof_grupos.py` com as mesmas
contas dos programas do IBGE, família por família. Conferência: separadas por faixa de renda, as
famílias dão exatamente as tabelas publicadas no SIDRA (renda, número de famílias, impostos
diretos e os 132 tipos de gasto), que são os dados de `Familias.lean` (teorema `confere_com_sidra`).

**Os impostos** são os mesmos do estudo das famílias:
- sobre o consumo, a nossa estimativa de hoje (uma carga média por tipo de gasto) e a reforma
  inteira em 2033, com a alíquota que arrecada o mesmo que hoje (`Familias.calibrada`);
- os diretos que o IBGE mediu: imposto de renda, IPTU, IPVA e outros (2.2.1) e INSS e outras
  contribuições (2.2.2).

**Ressalvas.** Os valores são de 2018. A carga sobre consumo é estimativa, não medida: supõe nota
fiscal em tudo. Não entram o imposto que fica com a empresa (IRPJ, INSS do patrão), nem o que a
família recebe de volta em serviços públicos. Grupos com amostra pequena (menos de 500 famílias
entrevistadas) têm número incerto: amarela, indígena, sem declaração, "vive de aluguel".
-/

deriving instance Inhabited for GruposDados.Grupo

namespace Grupos

open GruposDados
open Familias (dentro calibrada)

def soma (l : List Rat) : Rat := l.foldl (· + ·) 0

def par (g : Grupo) : List (Familias.Gasto × Rat) := Familias.gastos.zip g.gastos

def consumo (g : Grupo) : Rat := soma g.gastos

/-- Imposto sobre consumo hoje (nossa estimativa). -/
def hoje (g : Grupo) : Rat := soma ((par g).map fun (c, v) => c.hoje * v)

/-- IBS + CBS em 2033, arrecadando o mesmo que hoje. -/
def reforma (g : Grupo) : Rat := soma ((par g).map fun (c, v) => dentro (calibrada * c.fator2033) v)

def diretos (g : Grupo) : Rat := g.diretos + g.contribuicoes

/-- Em % da renda, com uma casa decimal (para baixo, como em `Familias.pct`). -/
def pct (x : Rat) (g : Grupo) : Rat := ((1000 * x / g.renda).floor : Rat) / 10

/-- Uma linha da tabela: renda média, consumo hoje, diretos, total hoje e consumo na reforma,
em % da renda. -/
def linha (g : Grupo) : String × Rat × Rat × Rat × Rat × Rat :=
  (g.nome, g.renda.floor, pct (hoje g) g, pct (diretos g) g, pct (hoje g + diretos g) g, pct (reforma g) g)

/-- Tudo o que a família entrega hoje (consumo + diretos), em % da renda. -/
def total (g : Grupo) : Rat := pct (hoje g + diretos g) g

def totais (l : List Grupo) : List (String × Rat) := l.map fun g => (g.nome, total g)

/-! ## A conferência -/

/-- **Os microdados reproduzem as tabelas do IBGE.** Separadas por faixa de renda, as famílias dão
o mesmo número de famílias, os mesmos impostos diretos e os mesmos 132 gastos que o estudo das
famílias tirou do SIDRA, e a mesma renda a menos de R$ 0,01 (arredondamento numa faixa). -/
theorem confere_com_sidra :
    List.zipWith (· - ·) (faixa.map (·.renda)) Familias.renda = [0, 0, 0, 0, 0, 1/100, 0] ∧ faixa.map (fun g => (g.familias : Rat)) = Familias.familias ∧
      faixa.map (·.diretos) = Familias.diretos ∧ faixa.map (·.contribuicoes) = Familias.contribuicoes ∧
      (List.range 7).all (fun i => (faixa.getD i ⟨"", 0, 0, 0, 0, 0, []⟩).gastos =
        Familias.gastos.map (Familias.valor · i)) := by
  native_decide

/-! ## Os resultados, provados -/

/-- **O país:** de cada R$ 100 de renda, R$ 17,90 vão em imposto (R$ 11 no consumo, R$ 6,90 em IR,
IPTU, IPVA e INSS). A família mais pobre entrega R$ 19,90; a mais rica, R$ 16,20. -/
theorem pais_e_faixas :
    total todos.head! = 17.9 ∧ totais faixa = [("0", 19.9), ("1", 17.2), ("2", 17.6), ("3", 18.5),
      ("4", 18.9), ("5", 18.8), ("6", 16.2)] := by
  native_decide

/-- **Cor ou raça.** A família branca ganha em média R$ 7.158 e a preta ou parda R$ 3.972 (80% a
mais), mas as duas entregam quase a mesma parte da renda: 18% e 17,8%. A preta ou parda paga mais
no consumo (11,6% contra 10,5%) e menos nos diretos (6,1% contra 7,5%). -/
theorem cor_ou_raca :
    cor2.map linha = [("branca", 7158, 10.5, 7.5, 18, 10.6), ("outras", 7537, 10.7, 8, 18.8, 11.2),
      ("preta ou parda", 3972, 11.6, 6.1, 17.8, 11.4)] := by
  native_decide

/-- Como todos entregam quase a mesma parte, o imposto não diminui a distância: antes dele a família
branca tem 1,802 vez a renda da preta ou parda; depois, 1,797. -/
def depois (g : Grupo) : Rat := g.renda - hoje g - diretos g

theorem distancia_nao_muda :
    let b := cor2.head!; let p := cor2.getLast!
    ((1000 * b.renda / p.renda).floor, (1000 * depois b / depois p).floor) = (1802, 1797) := by
  native_decide

/-- **Na mesma faixa de renda, a família preta ou parda entrega um pouco menos** que a branca em
seis das sete faixas. A diferença no país inteiro vem da renda, não de uma regra que olhe a cor. -/
theorem mesma_renda_cor :
    (List.range 7).map (fun i => (total (cor_faixa.getD i todos.head!),
      total (cor_faixa.getD (i + 14) todos.head!))) =
      [(21.1, 19.3), (17.5, 17), (18.2, 17.1), (19, 17.9), (19, 18.7), (18.9, 18), (15.9, 17.8)] := by
  native_decide

/-- **Sexo, região e cidade ou campo.** As famílias chefiadas por mulher entregam 17,2% e as por
homem 18,3%. O Nordeste e o Sudeste, 17,6%; o Centro-Oeste, 19,4%. O campo, 16% (menos imposto
direto), mas 12,3% no consumo, mais que a cidade (10,8%). -/
theorem sexo_regiao_campo :
    totais sexo = [("homem", 18.3), ("mulher", 17.2)] ∧
      totais regiao = [("Centro-Oeste", 19.4), ("Nordeste", 17.6), ("Norte", 18.8), ("Sudeste", 17.6),
        ("Sul", 18.1)] ∧
      situacao.map linha = [("campo", 3050, 12.3, 3.7, 16, 11.3), ("cidade", 5806, 10.8, 7.2, 18.1, 10.9)] := by
  native_decide

/-- **De onde vem a renda.** Quem vive de salário com carteira entrega 21,2% da renda; o servidor
público, 24,6%. Quem é empregador, com quase três vezes a renda (R$ 15.280), entrega 15,4%; quem
vive de aposentadoria, 12,6%; quem vive de aluguel, 13,2%. -/
theorem fonte_de_renda :
    fonte.map linha = [
      ("aluguel", 11308, 10.2, 3, 13.2, 10.3), ("aposentadoria", 4902, 9.8, 2.8, 12.6, 9.6),
      ("carteira", 5511, 11.6, 9.6, 21.2, 11.7), ("conta própria", 4552, 12.5, 4.5, 17.1, 12.4),
      ("doméstico", 2330, 13.9, 3.6, 17.6, 13.7), ("empregador", 15280, 9.3, 6.1, 15.4, 9.8),
      ("outras rendas", 6378, 10.5, 4.2, 14.7, 10.7), ("outras transferências", 2652, 13.1, 2.1, 15.3, 12.8),
      ("programas sociais", 1363, 14.7, 1, 15.8, 13.8), ("sem carteira", 4497, 11.9, 6.6, 18.6, 11.8),
      ("sem renda", 1576, 20.4, 3.5, 23.9, 20.4), ("servidor", 9675, 9.8, 14.7, 24.6, 10)] := by
  native_decide

/-- **Na mesma faixa de renda, a carteira entrega mais** que a conta própria e que a aposentadoria
em todas as sete faixas. Na faixa mais rica (mais de R$ 23.850): carteira 21,2%, conta própria
13,3%, empregador 11,3%, aposentadoria 9,7%. -/
theorem mesma_renda_fonte :
    (List.range 7).all (fun i =>
      let ap := fonte_faixa.getD i todos.head!; let ca := fonte_faixa.getD (i + 7) todos.head!
      let cp := fonte_faixa.getD (i + 14) todos.head!
      decide (total cp < total ca ∧ total ap < total ca)) ∧
    [0, 7, 14, 21].map (fun k => total (fonte_faixa.getD (k + 6) todos.head!)) = [9.7, 21.2, 13.3, 11.3] := by
  native_decide

/-- **A reforma em 2033 mexe pouco entre os grupos.** Arrecadando o mesmo, o imposto sobre consumo
da família preta ou parda passa de 11,6% para 11,4% da renda; o da branca, de 10,5% para 10,6%. Na
família mais pobre, de 16,9% para 15,8%. -/
theorem reforma_nos_grupos :
    cor2.map (fun g => (pct (hoje g) g, pct (reforma g) g)) = [(10.5, 10.6), (10.7, 11.2), (11.6, 11.4)] ∧
      (pct (hoje faixa.head!) faixa.head!, pct (reforma faixa.head!) faixa.head!) = (16.9, 15.8) := by
  native_decide

end Grupos
