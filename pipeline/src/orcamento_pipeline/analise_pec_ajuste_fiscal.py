"""O pacote fiscal aprovado em 11/12/2026: a Emenda Constitucional 143 (freio de 1,8%) e a Lei 15.588 (impostos).

    uv run analise-pec-ajuste-fiscal

Compara o que o governo anunciou em 07/12/2026 com o texto aprovado e faz as contas com os números oficiais. Não baixa
nada: lê

- analises/pec-ajuste-fiscal/insumos.json: o texto aprovado (o que cada medida virou, votos, o que a Câmara tirou), o
  que o governo disse (coletiva de 07/12/2026 e o cálculo preliminar de 11/12), os números do
  Informativo das consultorias de orçamento sobre o projeto de orçamento de 2027 (PLN 24/2026), os mínimos de saúde
  e educação de 2025, o PNAE de 2026 e os pentes-finos anteriores no INSS, cada um com a fonte;
- pipeline/referencia/gasto-obrigatorio.json: o Resultado do Tesouro Nacional (BPC, complementação do FUNDEB) e o
  Boletim Estatístico da Previdência (benefícios assistenciais), os mesmos de /gastos-obrigatorios;
- pipeline/referencia/divida-federal.json: a dívida bruta do governo geral em % do PIB (Banco Central), a mesma de
  /divida;
- pipeline/referencia/regra-fiscal.json: o limite de gasto de 2026 e 2027, o mesmo de /regra-fiscal.

O texto usado em 11/12 foi o que o Senado enviou, menos os trechos que a Câmara tirou. Em 01/01/2027 foi conferido com o
texto promulgado: as regras são as mesmas. As contas usam o projeto de orçamento; quando a lei for sancionada, refazer.

Saída: data/analises/pec-ajuste-fiscal/resultados.json, com cópia em analises/pec-ajuste-fiscal/resultados.json.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import cidades as c

INSUMOS = c.RAIZ / "analises" / "pec-ajuste-fiscal" / "insumos.json"
REFERENCIA = c.RAIZ / "pipeline" / "referencia"
SAIDA = c.RAIZ / "data" / "analises" / "pec-ajuste-fiscal" / "resultados.json"
COPIA = c.RAIZ / "analises" / "pec-ajuste-fiscal" / "resultados.json"
PRECATORIOS = 15.0  # R$ bi por ano, a economia que o governo diz esperar da conferência dos precatórios


def _ler(arq: Path) -> dict:
    return json.loads(arq.read_text(encoding="utf-8"))


def _r(v: float, casas: int = 1) -> float:
    return round(v, casas)


def gatilho(divida: dict) -> dict:
    """A dívida bruta/PIB em dezembro de cada ano e no último mês. O gatilho de 2027 compara 2025 com 2024."""
    por_mes = dict(zip(divida["meses"], divida["dbgg_pib"]))
    dez = {int(m[:4]): v for m, v in por_mes.items() if m.endswith("-12")}
    ultimo = divida["meses"][-1]
    anos = sorted(dez)
    return {
        "dezembro": {str(a): dez[a] for a in anos[-4:]},
        "ultimo_mes": ultimo,
        "ultimo": por_mes[ultimo],
        "ligado_em_2027": dez[2025] > dez[2024],
        "subindo_em_2026": por_mes[ultimo] > dez[2025],
    }


def limite(ploa: dict, real: float, hoje: float, com_lc239: float) -> dict:
    """O limite de 2027 do projeto (feito com o máximo de antes da emenda, 2,5%) refeito com o crescimento real menor."""
    l27 = ploa["limite_2027"]
    com = lambda pct: l27 * (1 + pct / 100) / (1 + hoje / 100)  # noqa: E731
    livre = ploa["discricionarias_executivo"] + ploa["emendas_impositivas"]
    corte = l27 - com(real)
    return {
        "projeto_bi": _r(l27),
        "com_pec_bi": _r(com(real)),
        "corte_bi": _r(corte),
        "com_lc239_bi": _r(com(com_lc239)),
        "corte_com_lc239_bi": _r(l27 - com(com_lc239)),
        "gasto_livre_bi": _r(livre),
        "parte_discricionaria_pct": ploa["parte_discricionaria_pct"],
        # O Informativo dá só a parte das discricionárias do Executivo no gasto primário; o gasto livre soma as emendas.
        "parte_livre_pct": _r(100 * livre * ploa["parte_discricionaria_pct"] / 100 / ploa["discricionarias_executivo"]),
        "corte_no_gasto_livre_pct": _r(100 * corte / livre),
    }


def emendas_e_saude(ploa: dict, pisos: dict, corte_anuncio: float = 0.3, corte_aprovado: float = 0.1) -> dict:
    """O corte das emendas no anúncio (30%) e no texto aprovado (10%): quanto os parlamentares mantêm, e quanto disso
    fica na saúde, que no projeto de 2027 está no mínimo. Supõe o mesmo corte em todas as emendas."""
    total = ploa["emendas_individuais"] + ploa["emendas_bancada"] + ploa["emendas_comissao_teto"]
    anuncio, aprovado = corte_anuncio * total, corte_aprovado * total
    a_mais = anuncio - aprovado
    saude_a_mais = (corte_anuncio - corte_aprovado) * ploa["saude_emendas"]
    na_saude = corte_aprovado * ploa["saude_emendas"]
    return {
        "emendas_bi": _r(total),
        "corte_anuncio_pct": round(100 * corte_anuncio), "corte_aprovado_pct": round(100 * corte_aprovado),
        "corte_anuncio_bi": _r(anuncio, 2),
        "corte_bi": _r(aprovado, 2),
        "parlamentares_mantem_bi": _r(a_mais),
        "dos_quais_na_saude_bi": _r(saude_a_mais),
        "dos_quais_fora_da_saude_bi": _r(a_mais - saude_a_mais),
        "saude_emendas_bi": ploa["saude_emendas"],
        "saude_emendas_individuais_bi": ploa["saude_emendas_individuais"],
        "corte_na_saude_bi": _r(na_saude),
        "economia_se_repuser_bi": _r(aprovado - na_saude),
        "saude": {
            "folga_2025_bi": [_r(pisos["saude_pago"] - pisos["saude_minimo"]), _r(pisos["saude_empenhado"] - pisos["saude_minimo"])],
            "minimo_2025_bi": pisos["saude_minimo"],
            "minimo_2027_bi": ploa["saude_minimo"],
            "programado_2027_bi": ploa["saude_programado"],
            "folga_2027_bi": _r(ploa["saude_programado"] - ploa["saude_minimo"]),
        },
        "educacao": {
            "folga_2025_bi": _r(pisos["educacao_aplicado"] - pisos["educacao_minimo"]),
            "minimo_2027_bi": ploa["educacao_minimo"],
            "folga_2027_bi": _r(ploa["educacao_conta_para_minimo"] - ploa["educacao_minimo"]),
        },
    }


def fundeb(col: dict, gasto: dict, pnae: dict) -> dict:
    """O Fundeb no texto aprovado: a merenda saiu (o que o governo queria economizar), ficou o tempo integral."""
    i = gasto["anos"].index(max(gasto["anos"]))
    return {
        "complementacao_ano": gasto["anos"][i],
        "complementacao_bi": gasto["bi"]["fundeb"][i],
        "complementacao_2027_bi": col["fundeb_complementacao_2027_bi"],
        "merenda_e_onibus_bi": next(m["bi"] for m in col["medidas"] if m["id"] == "fundeb"),
        "pnae_ano": pnae["ano"],
        "pnae_bi": pnae["bi"],
        "parcela_maxima_pct": _r(100 * col["fundeb_parcela_max"], 0),
        "tempo_integral_para_pct": col["fundeb_tempo_integral_para_pct"],
        "tempo_integral_bi": col["fundeb_tempo_integral_bi"],
    }


def bpc(gasto: dict, ploa: dict, col: dict) -> dict:
    """O gasto com o BPC (RTN), o número de benefícios assistenciais (Boletim da Previdência) e a escala da meta que o
    governo anunciou. A meta em reais não entrou no texto aprovado; fica a escala do que o governo diz esperar."""
    anos = gasto["anos"]
    serie = [{"ano": a, "bi": gasto["bi"]["bpc"][k]} for k, a in enumerate(anos) if a >= 2015]
    beneficios = {m: assist for m, _total, _rgps, assist in gasto["previdencia"]["serie"]}
    ultimo_mes = gasto["previdencia"]["serie"][-1][0]
    crescer = lambda de, ate: _r(100 * (beneficios[ate] / beneficios[de] - 1))  # noqa: E731
    por_ano = ploa["salario_minimo"] * 12  # o BPC não tem 13º
    meta = next(m["bi"] for m in col["medidas"] if m["id"] == "inss_bpc")
    equivale = meta * 1e9 / por_ano
    return {
        "gasto": serie,
        "beneficios": {m: beneficios[m] for m in ("2021-12", "2024-12", "2025-12", ultimo_mes)},
        "ultimo_mes": ultimo_mes,
        "cresceu_2021_2024_pct": crescer("2021-12", "2024-12"),
        "cresceu_2025_pct": crescer("2024-12", "2025-12"),
        "cresceu_2026_ate_agora_pct": crescer("2025-12", ultimo_mes),
        "valor_mensal_2027": ploa["salario_minimo"],
        "meta_bi": meta,
        "meta_equivale_beneficios": round(equivale, -4),
        "meta_um_em_cada": round(beneficios[ultimo_mes] / equivale),
        "meta_parte_do_inss_pct": _r(100 * meta / ploa["inss"]),
    }


def conta_final(col: dict, apr: dict) -> dict:
    """Com os números do próprio anúncio, quanto valia o que saiu do texto, contra o que o governo diz que caiu."""
    medida = {m["id"]: m["bi"] for m in col["medidas"]}
    corte_anuncio, corte_aprovado = 0.3, 1 - apr["freio"]["emendas"]
    saiu = {
        "emendas": _r(medida["emendas"] * (corte_anuncio - corte_aprovado) / corte_anuncio, 2),
        "merenda": medida["fundeb"],
        "fundo_partidario": medida["fundo_partidario"],
    }
    total = sum(saiu.values())
    return {
        "anuncio_bi": col["total_despesa_bi"],
        "anuncio_detalhado_bi": apr["governo_antes_bi"],
        "governo_agora_bi": apr["governo_depois_bi"],
        "governo_diz_que_caiu_bi": _r(apr["governo_antes_bi"] - apr["governo_depois_bi"]),
        "saiu_bi": saiu,
        "saiu_total_bi": _r(total),
        "diferenca_bi": _r(total - (apr["governo_antes_bi"] - apr["governo_depois_bi"])),
        "receitas_bi": apr["impostos"]["governo_bi"],
        "com_impostos_bi": apr["governo_depois_bi"] + apr["impostos"]["governo_bi"],
        "fonte": apr["governo_depois_fonte"], "url": apr["governo_depois_url"],
    }


def pessoal(p: dict) -> dict:
    """O freio (art. 166, § 21, VI): o gasto com pessoal de cada Poder ou órgão só sobe pelo IPCA do ano anterior.

    Compara o projeto de 2027 com a dotação de 2026 corrigida, antes do que fica fora da conta (reposição, sentenças e
    leis anteriores), que o Informativo não separa. R$ milhões."""
    fator = 1 + p["ipca_2026_pct"] / 100
    linhas = []
    for nome, loa, ploa in p["poderes"]:
        teto = loa * fator
        linhas.append({"nome": nome, "loa_2026": loa, "ploa_2027": ploa, "teto": _r(teto), "acima": _r(ploa - teto)})
    acima = [x for x in linhas if x["acima"] > 0]
    return {"ipca_pct": p["ipca_2026_pct"], "poderes": linhas, "acima_total": _r(sum(x["acima"] for x in acima)),
            "acima_n": len(acima), "fonte": p["url"]}


def calcular(ins: dict, gasto: dict, divida: dict, regra: dict) -> dict:
    col, ploa, pisos, apr = ins["coletiva"], ins["ploa_2027"], ins["pisos_2025"], ins["aprovado"]
    limites = {a["ano"]: a["limite"] / 1000 for a in regra["anos"] if a.get("limite")}
    # O limite do projeto no Informativo é o mesmo da página /regra-fiscal; se divergir, uma das duas fontes mudou.
    if 2027 in limites and abs(limites[2027] - ploa["limite_2027"]) > 1:
        raise ValueError(f"limite de 2027: Informativo {ploa['limite_2027']} × regra-fiscal.json {limites[2027]:.1f}")
    lim = limite(ploa, apr["freio"]["limite_real_pct"], col["limite_real_hoje_pct"], col["limite_com_lc239_pct"])
    em = emendas_e_saude(ploa, pisos, 0.3, round(1 - apr["freio"]["emendas"], 4))
    fu = fundeb(col, gasto, ins["pnae"])
    despesa, receita = col["total_despesa_bi"], col["receitas_bi"]
    return {
        "situacao": ins["situacao"],
        "atualizado_em": ins["atualizado_em"],
        "coletiva": {k: col[k] for k in ("data", "video", "quem")},
        "aprovado": {
            "promulgada": apr["promulgada"], "texto_senado": apr["texto_senado"],
            "tramitacao_camara": apr["tramitacao_camara"], "votos": apr["votos"],
            "tirado_na_camara": apr["tirado_na_camara"], "medidas": apr["medidas"], "impostos": apr["impostos"],
        },
        "conta_final": conta_final(col, apr),
        "fundo_eleitoral": {
            "dotacao_2026_bi": apr["fundo_eleitoral_2026_bi"],
            "corte_pct": round(100 * (1 - apr["freio"]["fundo_eleitoral"])),
            "corte_bi": _r(apr["fundo_eleitoral_2026_bi"] * (1 - apr["freio"]["fundo_eleitoral"]), 2),
            "fonte": apr["fundo_eleitoral_fonte"],
        },
        "gatilho": gatilho(divida),
        "limite": lim,
        "anunciado": {
            "despesa_bi": despesa, "receita_bi": receita, "total_bi": despesa + receita,
            "despesa_2027_2030_bi": col["total_despesa_2027_2030_bi"], "receita_2027_2030_bi": col["receitas_2027_2030_bi"],
            "lc239_2027_2030_bi": col["lc239_2027_2030_bi"],
        },
        "emendas_e_saude": em,
        "fundeb": fu,
        "bpc": bpc(gasto, ploa, col) | {
            "valor_mensal_2027": ins["salario_minimo_2027"]["valor"],  # o do decreto; a escala da meta usa o do projeto
            "economia_2026_dita_bi": col["inss_economia_2026_bi"],
            "bruto_bi": col["inss_bpc_bruto_bi"], "mais_verba_inss_bi": col["inss_mais_verba_bi"],
        },
        "pessoal_2027": pessoal(ins["pessoal_2027"]),
        "precatorios": {"projeto_2027_bi": ploa["precatorios"], "rpv_2027_bi": ploa["rpv"], "prometido_bi": PRECATORIOS,
                        "parte_pct": round(100 * PRECATORIOS / ploa["precatorios"])},
        "juros_2027_bi": ploa["juros_nominais"],
        "orcamento_2027": ins["orcamento_2027"],
        "custeio_administrativo": ins["custeio_administrativo"],
        "pentes_finos": ins["pentes_finos"],
        "fontes": {"ploa_2027": ploa["url"], "pisos_2025": pisos["fontes"], "pnae": ins["pnae"]["url"],
                   "salario_minimo": ins["salario_minimo_2027"]["url"],
                   "gasto_obrigatorio": gasto["fonte"], "divida": divida["fonte"]},
    }


def main() -> None:
    p = argparse.ArgumentParser(prog="analise-pec-ajuste-fiscal", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.parse_args()
    doc = calcular(_ler(INSUMOS), _ler(REFERENCIA / "gasto-obrigatorio.json"), _ler(REFERENCIA / "divida-federal.json"),
                   _ler(REFERENCIA / "regra-fiscal.json"))
    texto = json.dumps(doc, ensure_ascii=False, indent=1)
    for destino in (SAIDA, COPIA):
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(texto + "\n", encoding="utf-8")
    g, l, e = doc["gatilho"], doc["limite"], doc["emendas_e_saude"]
    print(f"dívida bruta: {g['dezembro']['2024']}% → {g['dezembro']['2025']}% do PIB; gatilho ligado em 2027: {g['ligado_em_2027']}")
    print(f"limite 2027: R$ {l['projeto_bi']} bi → R$ {l['com_pec_bi']} bi (−{l['corte_bi']}; {l['corte_no_gasto_livre_pct']}% do gasto livre)")
    print(f"emendas: corte de R$ {e['corte_anuncio_bi']} bi → R$ {e['corte_bi']} bi; parlamentares mantêm R$ {e['parlamentares_mantem_bi']} bi "
          f"(R$ {e['dos_quais_na_saude_bi']} bi na saúde)")
    cf = doc["conta_final"]
    print(f"conta final: governo diz −R$ {cf['governo_diz_que_caiu_bi']} bi; o que saiu somava R$ {cf['saiu_total_bi']} bi")
    print(f"saída: {SAIDA.relative_to(c.RAIZ)} e {COPIA.relative_to(c.RAIZ)}")


if __name__ == "__main__":
    main()
