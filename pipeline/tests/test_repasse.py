"""O ICMS e o IPVA das prefeituras fora do gasto dos estados (repasse.py).

Os valores são os das contas declaradas ao Tesouro (DCA, Anexos I-C e I-E), em R$ milhões.
"""

import copy
import json

from orcamento_pipeline import cidades as c, mapa, moradores, repasse, rreo
from orcamento_pipeline.receitas import receita

ICMS = "1.1.1.4.50.0.0 - Impostos sobre a Produção e Circulação de Mercadorias e Serviços"
IPVA = "1.1.1.2.51.0.0 - Imposto sobre a Propriedade de Veículos Automotores"
TOTAL = "RECEITAS (EXCETO INTRA-ORÇAMENTÁRIAS) (I)"
CORRENTES = "1.0.0.0.00.0.0 - Receitas Correntes"
M = 1e6


def receitas(icms: float, ipva: float, total: float = 0, deducao: float = 0) -> list[dict]:
    bruta, ded = "Receitas Brutas Realizadas", "Deduções - Transferências Constitucionais"
    linhas = [(ICMS, bruta, icms), (IPVA, bruta, ipva), (TOTAL, bruta, total)]
    if deducao:
        linhas += [(CORRENTES, ded, deducao), (TOTAL, ded, deducao)]
    return [{"conta": k, "coluna": col, "valor": v * M} for k, col, v in linhas]


def despesas(total: float, funcao28: float, subs: dict[str, float], pago: float = 1.0) -> list[dict]:
    contas = {"Despesas Exceto Intraorçamentárias": total, "10 - Saúde": total - funcao28, "28 - Encargos Especiais": funcao28,
              **{f"{k} - Subfunção": v for k, v in subs.items()}}
    return [{"conta": k, "coluna": col, "valor": v * M * parte, "populacao": 1_000_000}
            for k, v in contas.items() for col, parte in ((c.COL_EMPENHADO, 1.0), (c.COL_PAGO, pago))]


# 2025: São Paulo lança o repasse como gasto; o Piauí tem valor na mesma linha, mas é 36% da cota e já descontou o repasse da receita.
SP = despesas(371_170, 116_799, {"28.843": 23_686, "28.845": 75_916, "28.846": 13_350}), receitas(238_100, 31_900, 358_947)
PI = despesas(28_700, 9_056, {"28.841": 5_145, "28.845": 881}), receitas(8_700, 540, 28_900, 2_440)


def resumo(itens):
    return c.resumir(itens)


def test_sao_paulo_fica_sem_o_repasse():
    r = resumo(SP[0])
    assert repasse.tirar(35, r, SP[1])
    assert r["repasse"] == [75_916 * M, 75_916 * M]
    assert r["total"]["emp"] == (371_170 - 75_916) * M
    assert r["funcoes"]["28"] == [(116_799 - 75_916) * M] * 2
    # A linha some: o robô do Instagram desconta s["28.845"] do total e descontaria duas vezes.
    assert "28.845" not in r["subfuncoes"]
    assert r["subfuncoes"]["28.843"] == 23_686 * M


def test_piaui_fica_como_declarou():
    r = resumo(PI[0])
    antes = copy.deepcopy(r)
    assert repasse.tirar(22, r, PI[1])
    assert r == antes


def test_em_linha_misturada_sai_so_a_cota():
    """O Paraná de 2018 pôs o repasse na 28.846, junto com outros encargos: 115% da cota."""
    cota = 0.25 * 30_000 + 0.5 * 3_400
    r = resumo(despesas(50_000, 14_000, {"28.843": 1_100, "28.846": cota * 1.15}, pago=0.9))
    assert repasse.tirar(41, r, receitas(30_000, 3_400))
    assert round(r["repasse"][0] / M) == round(cota)
    assert round(r["repasse"][1] / M) == round(cota * 0.9)
    assert round(r["subfuncoes"]["28.846"] / M) == round(cota * 0.15)


def test_sem_a_receita_nao_da_para_saber():
    r = resumo(SP[0])
    assert not repasse.tirar(35, r, None)
    assert r["total"]["emp"] == 371_170 * M


def test_prefeituras_e_df_passam_sem_mudanca():
    for ibge in ("3550308", "53"):
        r = resumo(SP[0])
        assert repasse.tirar(ibge, r, None)
        assert "repasse" not in r and r["total"]["emp"] == 371_170 * M


def test_receita_muda_so_se_o_repasse_ainda_estiver_nela():
    """São Paulo deixa o repasse na receita; o Ceará, até 2019, descontava da receita e lançava no gasto também."""
    r = resumo(SP[0])
    repasse.tirar(35, r, SP[1])
    v = repasse.tirar_da_receita(receita(SP[1]), r, SP[1])
    assert [round(x / M) for x in v[:2]] == [358_947 - 75_916] * 2

    cota = 0.25 * 12_000 + 0.5 * 900
    ce = receitas(12_000, 900, 25_000, cota * 0.97)
    r = resumo(despesas(26_000, 5_000, {"28.845": cota * 0.97}))
    assert repasse.tirar(23, r, ce) and "repasse" in r
    assert repasse.tirar_da_receita(receita(ce), r, ce) == receita(ce)


def test_desconto_do_fundeb_na_coluna_errada_nao_conta():
    """O Rio Grande do Sul de 2014 pôs o Fundeb (62% da cota) na coluna das transferências constitucionais."""
    da_cota = repasse.cota(receitas(26_000, 2_400))
    assert not repasse.descontado_da_receita(receitas(26_000, 2_400, 50_000, da_cota / M * 0.62), da_cota)
    assert repasse.descontado_da_receita(receitas(26_000, 2_400, 50_000, da_cota / M * 0.98), da_cota)


def test_lista_mediana_historico_e_mapa_usam_a_mesma_conta(monkeypatch):
    monkeypatch.setattr(moradores, "do_ano", lambda ibge, ano, pop: 1_000_000)
    brutos = {35: SP, 22: PI}
    resumos = {2025: {}}
    for ibge, (desp, rec) in brutos.items():
        r = resumo(desp)
        assert repasse.tirar(ibge, r, rec)
        resumos[2025][ibge] = r
    entes = [{"cod_ibge": i, "ente": str(i), "populacao": 1} for i in brutos]
    doc = c.montar(entes, [2025], resumos, set(), lambda _: 0, ["estados"], lambda e: {"nome": e["ente"], "uf": c.SIGLAS[e["cod_ibge"]]})
    sp, pi = doc["cidades"]
    liquido = (371_170 - 75_916) * 1_000_000
    assert sp["total"][0] == sp["hist"]["2025"] == liquido
    assert sp["repasse"] == [75_916_000_000] * 2 and "repasse" not in pi
    assert doc["medianas"]["2025"][0]["total"] == (liquido + 28_700 * M) / 2 / 1_000_000
    assert c.por_ano(resumos, [2025], lambda _: 0, {})[2025]["35"]["total"][0] == liquido

    registro, d = mapa.registro("35", 2025, *SP)
    assert registro[1] == liquido and registro[6] == (358_947 - 75_916) * M
    assert "repasse" in d
    assert mapa.registro("35", 2025, SP[0], None) == (None, None)


def test_ano_em_andamento():
    """O relatório bimestral de São Paulo até agosto de 2026, em R$ milhões."""
    emp, dot = "DESPESAS EMPENHADAS ATÉ O BIMESTRE (f)", "DOTAÇÃO ATUALIZADA (e)"
    itens = [{"cod_conta": k, "coluna": col, "valor": v, "populacao": 1} for k, col, v in [
        (rreo.RECEITA, "PREVISÃO ATUALIZADA (a)", 378_230), (rreo.RECEITA, "Até o Bimestre (c)", 256_780),
        (rreo.DESPESA, dot, 391_490), (rreo.DESPESA, emp, 274_670),
        ("OutrasDespesasCorrentes", emp, 131_511), ("PessoalEEncargosSociais", emp, 90_000),
        ("TransferenciasAMunicipios", dot, 80_124), ("TransferenciasAMunicipios", emp, 56_428)]]
    antes = copy.deepcopy(itens)
    limpo = repasse.sem_repasse_no_rreo(itens)
    assert itens == antes   # o cache não pode mudar
    r = rreo.resumir(limpo)
    assert (r["receita_prevista"], r["receita"]) == (378_230 - 80_124, 256_780 - 56_428)
    assert (r["dotacao"], r["empenhado"]) == (391_490 - 80_124, 274_670 - 56_428)
    _, natureza, _ = rreo.para_o_mapa("35", 2023, limpo)
    assert natureza[:3] == [90_000, 0, 131_511 - 56_428]


def test_quem_lanca_vem_da_ultima_conta_anual(tmp_path, capsys):
    arq = tmp_path / "estados.json"
    assert repasse.estados_que_lancam(arq) == set()   # o bimestral.yml só enche o cache, sem estados.json
    assert "aviso" in capsys.readouterr().out
    arq.write_text(json.dumps({"cidades": [{"ibge": 35, "repasse": [1, 1]}, {"ibge": 22}]}), encoding="utf-8")
    assert repasse.estados_que_lancam(arq) == {35}
