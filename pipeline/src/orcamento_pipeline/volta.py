"""E o que volta? De cada R$ 100 que os governos gastaram em 2025 com benefícios, SUS e escola, quanto chegou a cada
faixa de renda das famílias.

Parte da análise do topo (analise_imposto_topo.py). É a outra ponta de quem_financia.py: lá, de onde vem o dinheiro
dos impostos; aqui, para quem ele volta, nas coisas que dá para saber que família recebe. A mesma conta está escrita
e provada em Lean em analises/imposto-topo/QuemFinancia.lean (parte "E o que volta?"), com frações exatas e o
mesmo arredondamento.

1. Quanto cada governo gastou em 2025 com cada item (`gastos_2025`): as contas anuais entregues ao Tesouro (SICONFI,
   DCA, despesa empenhada por função e subfunção) da União, dos estados e das prefeituras, mais as pensões e a
   reserva dos militares (Portal da Transparência, em pipeline/referencia/defesa.json). O dinheiro que a União passa
   aos estados e prefeituras para o SUS, e os estados às prefeituras, aparece no gasto de quem recebe e sai do de
   quem passa, para não contar duas vezes (as receitas de transferência do SUS na DCA de quem recebe).
2. Como cada item se divide entre as 7 faixas (`pof["volta"]`, de pof_volta.py): os benefícios, pelo que as pessoas
   dizem receber na POF 2024-2025; a escola pública de cada nível e o SUS, por quantas pessoas de cada faixa os
   usaram sem pagar. A POF só dá a divisão; o total é o das contas.
3. O gasto com educação que as contas não separam por nível (merenda, transporte, administração) vai para a creche,
   o fundamental e o médio, na proporção do gasto de cada um.
"""

from __future__ import annotations

import gzip
import json
import math
from fractions import Fraction as Fr
from pathlib import Path

from .quem_financia import q, r100

ITENS = [  # (chave, nome na página); a ordem é a do Lean
    ("inss", "Aposentadorias e pensões do INSS"),
    ("servidores", "Aposentadorias e pensões de servidores e militares"),
    ("bpc", "BPC, para idosos e pessoas com deficiência de baixa renda"),
    ("bolsa_familia", "Bolsa Família"),
    ("trabalho", "Seguro-desemprego e abono salarial"),
    ("sus", "SUS"),
    ("infantil", "Creche e pré-escola públicas"),
    ("fundamental", "Ensino fundamental público"),
    ("medio", "Ensino médio público, com o técnico"),
    ("superior", "Universidade pública"),
]
BASICA = ["infantil", "fundamental", "medio"]
NIVEIS = {"infantil": ["12.365"], "fundamental": ["12.361", "12.366"], "medio": ["12.362", "12.363"],
          "superior": ["12.364"], "sem_nivel": ["12.368", "12.367", "12.122"]}
# Receitas de quem recebe (DCA, Anexo I-C): o SUS que veio da União e o que veio do estado.
SUS_DA_UNIAO = ["1.7.1.3.00.0.0", "2.4.1.1.00.0.0", "1.7.1.7.50.0.0", "2.4.1.4.50.0.0"]
SUS_DO_ESTADO = ["1.7.2.3.00.0.0", "2.4.2.1.00.0.0", "1.7.2.4.50.0.0", "2.4.2.2.50.0.0"]
# FNDE (merenda, dinheiro direto na escola, transporte), sem o salário-educação: sai da educação básica da União.
FNDE, SALARIO_EDUCACAO = ["1.7.1.4.00.0.0", "2.4.1.2.00.0.0"], "1.7.1.4.50.0.0"


def gastos_2025(dca_ie: Path, dca_ic: Path, dca_uniao: Path, defesa: Path) -> dict:
    """Os totais de 2025 de cada item, em R$ bilhões com uma casa, e as partes de cada um."""
    ie = json.loads(gzip.decompress(dca_ie.read_bytes()))
    ic = json.loads(gzip.decompress(dca_ic.read_bytes()))
    un = json.loads(dca_uniao.read_text())["items"]
    mil = json.loads(defesa.read_text())["protecao"]
    i25 = mil["anos"].index(2025)

    def desp(itens: list[dict], conta: str) -> float:
        return sum(x["valor"] for x in itens if x["coluna"] == "Despesas Empenhadas" and x["conta"].split(" ")[0] == conta)

    def esfera(estados: bool, conta: str) -> float:
        return sum(desp(v, conta) for k, v in ie.items() if (len(k) == 2) == estados)

    def receita(estados: bool, conta: str) -> float:
        return sum(x["valor"] for k, v in ic.items() if (len(k) == 2) == estados for x in v
                   if x["coluna"] == "Receitas Brutas Realizadas" and x["conta"].split(" ")[0] == conta)

    def tres(conta: str) -> dict[str, float]:
        return {"uniao": desp(un, conta), "estados": esfera(True, conta), "prefeituras": esfera(False, conta)}

    bi = lambda x: round(x / 1e9, 1)  # noqa: E731
    sus_uniao = sum(receita(e, c) for e in (True, False) for c in SUS_DA_UNIAO)
    sus_estado = sum(receita(False, c) for c in SUS_DO_ESTADO)
    fnde = sum(receita(e, c) for e in (True, False) for c in FNDE) - sum(receita(e, SALARIO_EDUCACAO) for e in (True, False))
    saude = tres("10")
    seguranca = tres("06")  # só para comparar com os cenários de progressivo.py
    saneamento = tres("17")  # idem
    estradas = tres("26.782")  # transporte rodoviário; idem
    niveis = {n: sum(sum(tres(c).values()) for c in cs) for n, cs in NIVEIS.items()}
    niveis["sem_nivel"] -= fnde
    serv = {"uniao": desp(un, "09.272"), "estados": esfera(True, "09.272") + esfera(True, "09.274"),
            "prefeituras": esfera(False, "09.272")}
    militares = (mil["inativos"][i25] + mil["pensoes"][i25]) * 1e9
    itens = {
        "inss": bi(desp(un, "09.271")),
        "servidores": bi(sum(serv.values()) + militares),
        "bpc": bi(desp(un, "08.241") + desp(un, "08.242")),
        "bolsa_familia": bi(desp(un, "08.246")),
        "trabalho": bi(desp(un, "11.331")),
        "sus": bi(sum(saude.values()) - sus_uniao - sus_estado),
        **{n: bi(v) for n, v in niveis.items()},
    }
    educacao = sum(tres("12").values())
    return {
        "fonte": ("SICONFI/Tesouro Nacional, DCA 2025 (Anexo I-E, despesa empenhada por função; Anexo I-C, receitas de "
                  "transferência do SUS e do FNDE) da União, dos estados e das prefeituras; Portal da Transparência "
                  "(inativos e pensões militares, em pipeline/referencia/defesa.json)"),
        "itens": itens,
        "partes": {
            "saude_por_governo": {g: bi(v) for g, v in saude.items()},
            "seguranca_por_governo": {g: bi(v) for g, v in seguranca.items()},
            "saneamento_por_governo": {g: bi(v) for g, v in saneamento.items()},
            "estradas_por_governo": {g: bi(v) for g, v in estradas.items()},
            "sus_da_uniao": bi(sus_uniao), "sus_do_estado": bi(sus_estado), "fnde_sem_salario_educacao": bi(fnde),
            "servidores_por_governo": {g: bi(v) for g, v in serv.items()}, "militares": bi(militares),
            "educacao_total": bi(educacao),
            "educacao_sem_nivel_fora": bi(educacao - sum(niveis.values())),
            "entes_com_dca": {"estados": sum(1 for k, v in ie.items() if len(k) == 2 and v),
                              "prefeituras": sum(1 for k, v in ie.items() if len(k) != 2 and v)},
        },
    }


def totais(gastos: dict) -> dict[str, Fr]:
    """O total de cada item, com o gasto sem nível espalhado pela educação básica."""
    g = {k: q(v) for k, v in gastos["itens"].items()}
    base = sum(g[n] for n in BASICA)
    for n in BASICA:
        g[n] += g["sem_nivel"] * g[n] / base
    del g["sem_nivel"]
    return g


def calcular(pof: dict, gastos: dict, ida: dict) -> dict:
    """`ida` é o resultado de quem_financia.calcular (para comparar por família)."""
    T = totais(gastos)
    chave = {k: [q(x) for x in pof["volta"][k]] for k, _ in ITENS}
    fam = [q(x) for x in pof["familias"]]
    por_faixa = {k: [T[k] * x / sum(chave[k]) for x in chave[k]] for k, _ in ITENS}
    faixas = [sum(por_faixa[k][i] for k, _ in ITENS) for i in range(7)]
    total = sum(faixas)

    def grupos(v: list[Fr], t: Fr) -> dict:
        return {"base": r100(sum(v[0:3]), t), "meio": r100(sum(v[3:6]), t), "alto": r100(v[6], t)}

    def mes(bi: Fr, familias: Fr) -> int:
        return math.floor(bi * 10**9 / familias / 12 + Fr(1, 2))

    fg = [sum(fam[0:3]), sum(fam[3:6]), fam[6]]
    vg = [sum(faixas[0:3]), sum(faixas[3:6]), faixas[6]]
    return {
        "total_bi": round(float(total), 1),
        "grupos": grupos(faixas, total),
        "faixas": [r100(x, total) for x in faixas],
        "itens": [{"id": k, "nome": n, "bi": round(float(T[k]), 1), **grupos(por_faixa[k], T[k])} for k, n in ITENS],
        "por_familia_mes": dict(zip(("base", "meio", "alto"), (mes(v, f) for v, f in zip(vg, fg)))),
        "ida_por_familia_mes": ida["por_familia_mes"],
        "educacao_sem_nivel_fora_bi": gastos["partes"]["educacao_sem_nivel_fora"],
    }
