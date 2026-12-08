"""Análise preliminar: o pacote fiscal de 07/12/2026 (PEC do limite de 1,8% e projeto de lei de receitas).

    uv run analise-pec-ajuste-fiscal

Confere o que o governo disse na coletiva contra os números oficiais. Não baixa nada: lê

- analises/pec-ajuste-fiscal/insumos.json: o que o governo disse (coletiva de 07/12/2026), os números do
  Informativo das consultorias de orçamento sobre o projeto de orçamento de 2027 (PLN 24/2026), os mínimos de saúde
  e educação de 2025, o PNAE de 2026 e os pentes-finos anteriores no INSS, cada um com a fonte;
- pipeline/referencia/gasto-obrigatorio.json: o Resultado do Tesouro Nacional (BPC, complementação do FUNDEB) e o
  Boletim Estatístico da Previdência (benefícios assistenciais), os mesmos de /gastos-obrigatorios;
- pipeline/referencia/divida-federal.json: a dívida bruta do governo geral em % do PIB (Banco Central), a mesma de
  /divida;
- pipeline/referencia/regra-fiscal.json: o limite de gasto de 2026 e 2027, o mesmo de /regra-fiscal.

Preliminar: o texto da PEC ainda não tinha sido publicado. Quando sair, conferir as perguntas do README.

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
    """O limite de 2027 do projeto (que já usa o máximo de hoje) refeito com o crescimento real menor."""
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


def emendas_e_saude(ploa: dict, pisos: dict) -> dict:
    """Quanto o corte de 30% das emendas tira da saúde, que no projeto de 2027 está no mínimo."""
    total = ploa["emendas_individuais"] + ploa["emendas_bancada"] + ploa["emendas_comissao_teto"]
    corte = 0.3 * total
    na_saude = 0.3 * ploa["saude_emendas"]
    return {
        "emendas_bi": _r(total),
        "corte_bi": _r(corte, 2),
        "saude_emendas_bi": ploa["saude_emendas"],
        "saude_emendas_individuais_bi": ploa["saude_emendas_individuais"],
        "corte_na_saude_bi": _r(na_saude),
        "economia_se_repuser_bi": _r(corte - na_saude),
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
    """Merenda e ônibus pagos com a complementação da União: quanto pesa nela e quanto do fundo ganha destino fixo."""
    i = gasto["anos"].index(max(gasto["anos"]))
    comp = col["fundeb_complementacao_2027_bi"]
    merenda = next(m["bi"] for m in col["medidas"] if m["id"] == "fundeb")
    integral = sum(col["fundeb_tempo_integral_bi"]) / 2
    return {
        "complementacao_ano": gasto["anos"][i],
        "complementacao_bi": gasto["bi"]["fundeb"][i],
        "complementacao_2027_bi": comp,
        "merenda_e_onibus_bi": merenda,
        "pnae_ano": pnae["ano"],
        "pnae_bi": pnae["bi"],
        "parte_da_complementacao_pct": _r(100 * merenda / comp),
        "parcela_maxima_pct": _r(100 * col["fundeb_parcela_max"], 0),
        "tempo_integral_de_pct": col["fundeb_tempo_integral_de_pct"],
        "tempo_integral_para_pct": col["fundeb_tempo_integral_para_pct"],
        "tempo_integral_bi": col["fundeb_tempo_integral_bi"],
        "destino_fixo_bi": _r(merenda + integral, 0),
    }


def bpc(gasto: dict, ploa: dict, col: dict) -> dict:
    """O gasto com o BPC (RTN), o número de benefícios assistenciais (Boletim da Previdência) e a escala da meta."""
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


def conferir(col: dict, ploa: dict, lim: dict, em: dict, fu: dict) -> list[dict]:
    """Cada medida da coletiva ao lado do que o número oficial permite conferir."""
    oficial = {
        "limite": (lim["corte_bi"], "confere", "Limite de 2027 do projeto refeito com 1,8% em vez de 2,5%."),
        "emendas": (em["corte_bi"], "depende do Congresso",
                    f"30% de R$ {em['emendas_bi']} bi: individuais, de bancada e o teto das de comissão no projeto de 2027."),
        "custeio": (None, "sem como conferir", "O governo não deu o valor; sem o texto, não dá para saber o que é \"custeio administrativo\"."),
        "fundo_partidario": (_r(0.3 * ploa["fundo_partidario"], 2), "confere", f"30% dos R$ {ploa['fundo_partidario']} bi do fundo partidário no projeto; 2027 não tem fundo eleitoral."),
        "inss_bpc": (None, "estimativa do governo", "Não há base pública para conferir. Ver a parte do BPC."),
        "justica": (None, "estimativa do governo", "Não há base pública para conferir."),
        "fundeb": (fu["pnae_bi"], "confere, mas é troca de bolso", f"A merenda (PNAE) custou R$ {fu['pnae_bi']} bi em {fu['pnae_ano']}, mais o transporte."),
        "precatorios": (None, "estimativa do governo",
                        f"Seriam {round(100 * PRECATORIOS / ploa['precatorios'])}% dos R$ {ploa['precatorios']} bi de precatórios do projeto de 2027."),
        "contingenciamento": (None, "plausível", "Meio ponto de limite dá cerca de R$ 12 a 13 bi (análise da LC 239)."),
    }
    linhas = []
    for m in col["medidas"]:
        valor, situacao, nota = oficial[m["id"]]
        linhas.append({**m, "oficial_bi": valor, "situacao": situacao, "nota": nota})
    return linhas


def calcular(ins: dict, gasto: dict, divida: dict, regra: dict) -> dict:
    col, ploa, pisos = ins["coletiva"], ins["ploa_2027"], ins["pisos_2025"]
    limites = {a["ano"]: a["limite"] / 1000 for a in regra["anos"] if a.get("limite")}
    # O limite do projeto no Informativo é o mesmo da página /regra-fiscal; se divergir, uma das duas fontes mudou.
    if 2027 in limites and abs(limites[2027] - ploa["limite_2027"]) > 1:
        raise ValueError(f"limite de 2027: Informativo {ploa['limite_2027']} × regra-fiscal.json {limites[2027]:.1f}")
    lim = limite(ploa, col["limite_real_pct"], col["limite_real_hoje_pct"], col["limite_com_lc239_pct"])
    em = emendas_e_saude(ploa, pisos)
    fu = fundeb(col, gasto, ins["pnae"])
    medidas = conferir(col, ploa, lim, em, fu)
    # Só promessa: o que depende de voto do Congresso (emendas) ou é estimativa do governo sem conta publicada.
    precisa_congresso = sum(m["bi"] for m in medidas if m["id"] in ("emendas", "inss_bpc", "justica", "precatorios"))
    despesa, receita = col["total_despesa_bi"], col["receitas_bi"]
    return {
        "situacao": ins["situacao"],
        "atualizado_em": ins["atualizado_em"],
        "coletiva": {k: col[k] for k in ("data", "video", "quem")},
        "gatilho": gatilho(divida),
        "limite": lim,
        "medidas": medidas,
        "estimativa_ou_congresso_bi": precisa_congresso,
        "anunciado": {
            "despesa_bi": despesa, "receita_bi": receita, "total_bi": despesa + receita,
            "despesa_2027_2030_bi": col["total_despesa_2027_2030_bi"], "receita_2027_2030_bi": col["receitas_2027_2030_bi"],
            "lc239_2027_2030_bi": col["lc239_2027_2030_bi"],
            # Enquanto a dívida subir, metade da economia de despesa pode ir para o fundo de investimento.
            "efeito_minimo_bi": receita + despesa / 2, "efeito_maximo_bi": receita + despesa,
        },
        "emendas_e_saude": em,
        "fundeb": fu,
        "bpc": bpc(gasto, ploa, col) | {
            "economia_2026_dita_bi": col["inss_economia_2026_bi"],
            "bruto_bi": col["inss_bpc_bruto_bi"], "mais_verba_inss_bi": col["inss_mais_verba_bi"],
        },
        "precatorios": {"projeto_2027_bi": ploa["precatorios"], "rpv_2027_bi": ploa["rpv"], "prometido_bi": PRECATORIOS,
                        "parte_pct": round(100 * PRECATORIOS / ploa["precatorios"])},
        "juros_2027_bi": ploa["juros_nominais"],
        "pentes_finos": ins["pentes_finos"],
        "fontes": {"ploa_2027": ploa["url"], "pisos_2025": pisos["fontes"], "pnae": ins["pnae"]["url"],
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
    print(f"saúde 2027: folga R$ {e['saude']['folga_2027_bi']} bi; corte de emendas tira R$ {e['corte_na_saude_bi']} bi da saúde")
    print(f"saída: {SAIDA.relative_to(c.RAIZ)} e {COPIA.relative_to(c.RAIZ)}")


if __name__ == "__main__":
    main()
