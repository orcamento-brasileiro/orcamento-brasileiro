"""A parte das prefeituras no ICMS e no IPVA, que alguns estados declaram como gasto deles.

A Constituição (art. 158) dá às prefeituras um quarto do ICMS e metade do IPVA arrecadados na cidade: o estado
recolhe e entrega. Nas contas anuais (DCA), quase todos os estados descontam essa parte da receita e ela não aparece
no gasto. Alguns fazem o contrário: deixam a receita cheia e lançam a entrega como despesa, na função 28 (Encargos
Especiais), em geral na subfunção 28.845. Aí o gasto por morador deles não se compara com o dos outros: em 2025, São
Paulo aparecia com R$ 8.055 e gastou, sem o repasse, R$ 6.407.

O site tira esse dinheiro do gasto e da receita de quem o lança, em cada ano. A regra olha a conta do próprio estado:

- a cota das prefeituras é 25% do ICMS + 50% do IPVA, da receita bruta (Anexo I-C) do mesmo ano;
- uma linha da função 28 é o repasse quando chega a `MINIMO` dessa cota. De 2014 a 2025, as que são o repasse vão de
  96% da cota para cima, e nenhuma outra passa de 63%, então o corte não depende do número exato;
- na 28.845 sai a linha inteira, que traz também as partes pequenas do IPI-exportação e da CIDE. Nas outras (Paraná até
  2019, Pará em 2016 e 2017…) o repasse vem misturado com outros encargos, e sai só o valor da cota;
- a receita só muda se o repasse ainda estiver nela: o Ceará, o Maranhão e outros, até 2019, descontavam da receita e
  lançavam no gasto, os dois.

Em 2025 a regra pega São Paulo, Amazonas e Acre. O Piauí, Roraima, o Espírito Santo, o Tocantins e o Mato Grosso também
têm valor na 28.845, mas de 5% a 36% da cota, e já descontam a cota da receita: é outro gasto, e fica.

O relatório bimestral (RREO) não tem subfunção, mas tem a linha "Transferências a Municípios": ver `sem_repasse_no_rreo`.
"""

from __future__ import annotations

import json
from pathlib import Path

from .cidades import IBGE_DF, _so_letras

LINHA = "28.845"                                   # Outras Transferências: só o repasse, sai inteira
LINHAS_MISTURADAS = ("28.846", "28.999", "28.FU")  # Outros Encargos Especiais e "demais": sai só a cota
FUNCAO = "28"
PARTE_ICMS, PARTE_IPVA = 0.25, 0.50
MINIMO = 0.8


def _maior(receitas: list[dict], trecho: str) -> float:
    """O maior valor bruto entre as contas com `trecho` no nome: a conta de cima, que soma as de baixo."""
    return max((float(i["valor"] or 0) for i in receitas
                if "Realizadas" in i["coluna"] and trecho in _so_letras(i["conta"] or "")), default=0.0)


def cota(receitas: list[dict]) -> float:
    """25% do ICMS + 50% do IPVA arrecadados pelo estado no ano."""
    return (PARTE_ICMS * _maior(receitas, "circulacaodemercadorias")
            + PARTE_IPVA * _maior(receitas, "propriedadedeveiculos"))


def descontado_da_receita(receitas: list[dict], da_cota: float) -> bool:
    """Verdadeiro se o estado já tirou a cota da receita ("Deduções - Transferências Constitucionais").

    Só vale perto da cota inteira: em 2014 e 2015, o Acre, a Bahia e o Rio Grande do Sul puseram nessa coluna o
    desconto do Fundeb, que dá de 32% a 64% dela.
    """
    deducoes = sum(abs(float(i["valor"] or 0)) for i in receitas
                   if "Constitucionais" in i["coluna"] and (i["conta"] or "").strip().startswith("1.0.0.0.0"))
    return deducoes >= MINIMO * da_cota


def tirar(ibge: int | str, resumo: dict, receitas: list[dict] | None) -> bool:
    """Tira o repasse do resumo da despesa (cidades.resumir): do total, da função 28 e da linha dele.

    Guarda em resumo["repasse"] quanto saiu, [empenhado, pago], quando sai alguma coisa. Devolve falso se não há a
    receita do estado no ano: sem ela não dá para saber, e quem chama deixa o ano de fora em vez de mostrar o gasto
    inflado. Prefeituras e o Distrito Federal, que não tem prefeituras, passam sem mudança.
    """
    if len(str(ibge)) != 2 or int(ibge) == IBGE_DF:
        return True
    if not receitas:
        return False
    da_cota = cota(receitas)
    if da_cota <= 0:
        return False
    subs, pagos = resumo["subfuncoes"], resumo["subfuncoes_pago"]
    linha = next((x for x in (LINHA, *LINHAS_MISTURADAS) if subs.get(x, 0.0) >= MINIMO * da_cota), None)
    if linha is None:
        return True
    valor, pago = subs[linha], pagos.get(linha, 0.0)
    emp = valor if linha == LINHA else min(valor, da_cota)
    pago *= emp / valor
    resumo["total"]["emp"] -= emp
    resumo["total"]["pago"] -= pago
    resumo["funcoes"][FUNCAO][0] -= emp
    resumo["funcoes"][FUNCAO][1] -= pago
    if emp < valor:
        subs[linha] -= emp
        pagos[linha] = pagos.get(linha, 0.0) - pago
    else:
        # A linha some da lista: quem soma as subfunções não encontra o repasse de novo.
        del subs[linha]
        pagos.pop(linha, None)
    resumo["repasse"] = [emp, pago]
    return True


def tirar_da_receita(valores: list[float], resumo: dict, receitas: list[dict]) -> list[float]:
    """Os valores de receitas.receita sem o repasse no total e na arrecadação própria, se ele ainda estiver lá."""
    if "repasse" not in resumo or descontado_da_receita(receitas, cota(receitas)):
        return valores
    emp = resumo["repasse"][0]
    return [valores[0] - emp, valores[1] - emp, *valores[2:]]


# ----- o ano em andamento (RREO, Anexo 01) -----

LINHA_RREO = "TransferenciasAMunicipios"
# Coluna da linha -> as contas e colunas de que ela sai. Na previsão da receita sai o que está previsto entregar no ano.
SAI_DE = {
    "DOTAÇÃO ATUALIZADA (e)": [("ReceitasExcetoIntraOrcamentarias", "PREVISÃO ATUALIZADA (a)")],
    "DESPESAS EMPENHADAS ATÉ O BIMESTRE (f)": [("ReceitasExcetoIntraOrcamentarias", "Até o Bimestre (c)")],
    "DESPESAS LIQUIDADAS ATÉ O BIMESTRE (h)": [],
    "DESPESAS PAGAS ATÉ O BIMESTRE (j)": [],
}


def sem_repasse_no_rreo(itens: list[dict] | None) -> list[dict] | None:
    """As linhas do relatório bimestral sem as transferências às prefeituras, no gasto e na receita.

    Só para os estados que lançam o repasse como gasto (`estados_que_lancam`). Em 2025 a linha do ano inteiro deu
    99,9% da 28.845 em São Paulo, 97% no Acre e 94% no Amazonas.
    """
    if not itens:
        return itens
    menos: dict[tuple[str, str], float] = {}
    for i in itens:
        if i.get("cod_conta") == LINHA_RREO and i.get("coluna") in SAI_DE:
            v = float(i["valor"] or 0)
            for conta in ("DespesasExcetoIntraOrcamentarias", "OutrasDespesasCorrentes"):
                menos[conta, i["coluna"]] = v
            for alvo in SAI_DE[i["coluna"]]:
                menos[alvo] = v
    return [i | {"valor": float(i["valor"] or 0) - menos[i["cod_conta"], i["coluna"]]}
            if (i.get("cod_conta"), i.get("coluna")) in menos else i for i in itens]


def estados_que_lancam(estados: Path) -> set[int]:
    """Os códigos dos estados que lançaram o repasse como gasto na última conta anual (estados.json).

    O bimestral.yml roda o `rreo` sozinho, só para encher o cache, sem esse arquivo: aí avisa e segue. Na
    publicação, o `cidades` roda antes e é obrigatório.
    """
    if not estados.exists():
        print(f"  aviso: sem {estados.name}, o repasse dos estados às prefeituras fica no gasto; rode antes `uv run cidades`", flush=True)
        return set()
    return {e["ibge"] for e in json.loads(estados.read_text(encoding="utf-8"))["cidades"] if e.get("repasse")}
