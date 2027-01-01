"""Com déficit nas contas, o Congresso ainda pode dar benefício de imposto? A trava da LC 200, art. 6º-A.

    uv run analise-trava-beneficios

Não baixa nada. Lê

- analises/trava-beneficios/insumos.json: o texto da lei, a data em que o Banco Central divulgou o resultado de 2025, a
  frase das consultorias de orçamento, as leis de 2026 que o próprio governo lista como benefício novo (Anexo IV.16 do
  projeto de lei de diretrizes de 2027), os projetos de benefício que já passaram pela Câmara e o freio da Emenda Constitucional 143,
  cada um com a fonte;
- pipeline/referencia/regra-fiscal.json: o resultado primário do Governo Central apurado pelo Banco Central, o mesmo de
  /regra-fiscal;
- pipeline/referencia/impostos-renuncias.json: o total dos benefícios de imposto projetado para 2027, o mesmo de
  /impostos/carga-e-renuncias.

A lei não deixa claro desde quando a trava vale. A análise faz as contas pelas duas leituras:

- leitura 1: a trava vale no ano seguinte ao do resultado (déficit de 2025 → trava em 2026);
- leitura 2: a trava vale no ano seguinte ao da divulgação pelo Banco Central (divulgado em 2026 → trava em 2027).

Saída: data/analises/trava-beneficios/resultados.json, com cópia em analises/trava-beneficios/resultados.json.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import cidades as c

INSUMOS = c.RAIZ / "analises" / "trava-beneficios" / "insumos.json"
REFERENCIA = c.RAIZ / "pipeline" / "referencia"
SAIDA = c.RAIZ / "data" / "analises" / "trava-beneficios" / "resultados.json"
COPIA = c.RAIZ / "analises" / "trava-beneficios" / "resultados.json"
PRIMEIRO_ANO = 2025  # "a partir do exercício de 2025"


def _ler(arq: Path) -> dict:
    return json.loads(arq.read_text(encoding="utf-8"))


def _r(v: float, casas: int = 1) -> float:
    return round(v, casas)


def anos_com_trava(resultados: dict[int, float], leitura: int) -> list[int]:
    """Os anos em que a trava vale, pela leitura 1 ou 2, a partir dos resultados (negativo = déficit) apurados.

    Um déficit no ano A liga a trava no ano A+1 (leitura 1) ou A+2 (leitura 2, porque o Banco Central divulga o
    resultado de A no começo de A+1). Uma sobra apurada desliga a trava no mesmo passo. Só contam os resultados de 2025
    em diante. Devolve os anos com a trava ligada até o último resultado conhecido."""
    passo = 1 if leitura == 1 else 2
    ligada, anos = False, []
    for ano in sorted(a for a in resultados if a >= PRIMEIRO_ANO):
        if resultados[ano] < 0:
            ligada = True
        elif resultados[ano] > 0:
            ligada = False
        if ligada:
            anos.append(ano + passo)
    return anos


def leis_2026(ins: dict, divulgado: str, anos_1: list[int], anos_2: list[int]) -> list[dict]:
    """As leis de 2026 que o governo lista como benefício novo, e se cada uma saiu com a trava ligada em cada leitura."""
    saida = []
    for lei in ins["leis_2026"]["lista"]:
        ano = int(lei["data"][:4])
        saida.append(lei | {
            "depois_da_divulgacao": lei["data"] > divulgado,
            "com_trava_leitura_1": ano in anos_1,
            "com_trava_leitura_2": ano in anos_2,
        })
    return saida


def exemplo_reiq(lei: dict) -> dict:
    """Numa venda de R$ 100 de insumo químico, quanto de PIS e Cofins: cheio, antes e depois da LC 228."""
    soma = lambda par: _r(sum(par), 2)  # noqa: E731
    return {"cheio": soma(lei["aliquota_cheia"]), "antes": soma(lei["aliquota_antes"]), "depois": soma(lei["aliquota_depois"])}


def freio(ins: dict, total_bi: float) -> dict:
    """O freio da Emenda Constitucional 143 (art. 166, § 21, III): até 80% dos benefícios, menos os que a Constituição prevê."""
    f = ins["freio"]
    const = sum(v for _, _, v in f["da_constituicao"]["itens"]) / 1000
    resto = total_bi - const
    return {
        "total_bi": _r(total_bi),
        "da_constituicao_bi": _r(const),
        "resto_bi": _r(resto),
        "corte_bi": _r(resto * (1 - f["limite"])),
        "corte_sem_excecao_bi": _r(total_bi * (1 - f["limite"])),
        "itens": [{"nome": n, "onde": o, "bi": _r(v / 1000)} for n, o, v in f["da_constituicao"]["itens"]],
    }


def calcular(ins: dict, regra: dict, renuncias: dict) -> dict:
    res = {a["ano"]: a["resultado"] for a in regra["anos"] if a.get("resultado") is not None}
    fechados = {a["ano"]: a["resultado"] for a in regra["anos"] if a.get("resultado") is not None and a["situacao"] == "fechado"}
    seg = renuncias["seguinte"]
    divulgado = ins["banco_central"]["divulgado_em"]
    leis = leis_2026(ins, divulgado, anos_com_trava(fechados, 1), anos_com_trava(fechados, 2))
    reiq = next(l for l in ins["leis_2026"]["lista"] if "aliquota_antes" in l)
    projetos = ins["projetos"]["lista"]
    return {
        "atualizado_em": ins["atualizado_em"],
        "lei": ins["lei"],
        "resultados": [{"ano": a, "bi": _r(v / 1000), "situacao": next(x["situacao"] for x in regra["anos"] if x["ano"] == a)}
                       for a, v in sorted(res.items())],
        "banco_central": ins["banco_central"],
        "consultorias": ins["consultorias"],
        "trava": {
            "leitura_1": anos_com_trava(fechados, 1),
            "leitura_2": anos_com_trava(fechados, 2),
            "com_previsao_leitura_1": anos_com_trava(res, 1),
            "com_previsao_leitura_2": anos_com_trava(res, 2),
        },
        "leis_2026": {
            "fonte": ins["leis_2026"]["fonte"], "url": ins["leis_2026"]["url"], "ate": ins["leis_2026"]["ate"],
            "lista": leis, "decretos": ins["leis_2026"]["decretos"],
            "renuncia_total": sum(l["renuncia"] for l in leis),
        },
        "exemplo_reiq": exemplo_reiq(reiq),
        "projetos": {
            "lista": projetos,
            "com_estimativa": sum(p["renuncia_2027"] for p in projetos if p["renuncia_2027"] is not None),
            "sem_estimativa": [p["nome"] for p in projetos if p["renuncia_2027"] is None],
            "ao_contrario": ins["projetos"]["ao_contrario"],
        },
        "beneficios_2027": {
            "total_bi": _r(seg["total"]), "de_cada_100_arrecadados": seg["arrecadacao_pct"], "pib_pct": seg["pib_pct"],
            "fonte": seg["documento"], "url": seg["url"],
        },
        "freio": freio(ins, seg["total"]) | {"norma": ins["freio"]["norma"], "emenda": ins["freio"]["emenda"],
                                             "url": ins["freio"]["url"], "texto": ins["freio"]["texto"],
                                             "lean": ins["freio"]["lean"]},
    }


def main() -> None:
    p = argparse.ArgumentParser(prog="analise-trava-beneficios", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.parse_args()
    doc = calcular(_ler(INSUMOS), _ler(REFERENCIA / "regra-fiscal.json"), _ler(REFERENCIA / "impostos-renuncias.json"))
    texto = json.dumps(doc, ensure_ascii=False, indent=1)
    for destino in (SAIDA, COPIA):
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(texto + "\n", encoding="utf-8")
    t, f = doc["trava"], doc["freio"]
    print("resultados (R$ bi):", ", ".join(f"{r['ano']}: {r['bi']} ({r['situacao']})" for r in doc["resultados"]))
    print(f"trava ligada, leitura 1: {t['leitura_1']} (com a previsão: {t['com_previsao_leitura_1']}); "
          f"leitura 2: {t['leitura_2']} (com a previsão: {t['com_previsao_leitura_2']})")
    for l in doc["leis_2026"]["lista"]:
        print(f"{l['norma']} ({l['data']}): R$ {l['renuncia']} mi; trava pela leitura 1: {l['com_trava_leitura_1']}")
    print(f"projetos com estimativa: R$ {doc['projetos']['com_estimativa']} mi em 2027; sem: {doc['projetos']['sem_estimativa']}")
    print(f"freio: R$ {f['total_bi']} bi de benefícios, R$ {f['da_constituicao_bi']} bi da Constituição, corte de R$ {f['corte_bi']} bi")
    print(f"saída: {SAIDA.relative_to(c.RAIZ)} e {COPIA.relative_to(c.RAIZ)}")


if __name__ == "__main__":
    main()
