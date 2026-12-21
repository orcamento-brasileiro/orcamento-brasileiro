"""Dimensão "obrigações cumpridas", só com o que o pipeline já tem (rascunho, para medir a cobertura).

    uv run --project pipeline python docs/indice-gestao/prototipo/obrigacoes.py [municipios_bspn_base.csv]

Lê as cópias versionadas do pipeline (pipeline/referencia/) e saida/notas_fiscal.csv. Grava saida/obrigacoes.csv.

- mínimo em educação e em saúde: o percentual declarado no RREO Anexo 14 (minimos-prefeituras.json, 2023–2025);
- limite de pessoal do Executivo, a conta da LRF: RGF Anexo 1 (pessoal-prefeituras.json, só 2025);
- previdência dos servidores: a classificação do ISP-RPPS (previdencia.json; só quem tem regime próprio);
- contas entregues e que fecham: a DCA do ano existe no Siconfi e passa nas conferências de fiscal.py;
- com o arquivo do Ranking da qualidade da informação contábil e fiscal do Tesouro (argumento opcional; baixado de
  https://ranking-municipios.tesouro.gov.br/static/data/down_loads/municipios_bspn.zip, 2019–2025):
  - prazo: média das verificações de entrega no prazo do RREO (D1_00006), da DCA (D1_00007) e do RGF do Executivo
    (D1_00008), cada uma de 0 a 1;
  - qualidade: o percentual de acertos do ranking, de 65% (faixa E) a 95% (faixa A).

Ainda faltam o FUNDEB na remuneração (SIOPE) e o CAUC.
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

AQUI = Path(__file__).parent
SAIDA = AQUI / "saida"
REF = AQUI.parents[2] / "pipeline" / "referencia"
ANOS = (2024, 2025)
NOTA_ISP = {"A": 1.0, "B": 2 / 3, "C": 1 / 3, "D": 0.0}


def nota(valor, piso, meta):
    if valor is None:
        return None
    return min(1.0, max(0.0, (valor - piso) / (meta - piso)))


def main() -> None:
    minimos = json.loads((REF / "minimos-prefeituras.json").read_text())["anos"]
    pessoal = json.loads((REF / "pessoal-prefeituras.json").read_text())["anos"]
    isp = {k: v[0] for k, v in json.loads((REF / "previdencia.json").read_text())["entes"].items() if len(k) == 7}
    fiscal = {}
    with open(SAIDA / "notas_fiscal.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            fiscal[(r["ibge"], int(r["ano"]))] = r
    ranking = {}
    if len(sys.argv) > 1:
        with open(sys.argv[1], encoding="utf-8-sig") as f:
            for r in csv.DictReader(f, delimiter=";"):
                if int(r["exercicio"]) in ANOS:
                    prazos = [_num(r.get(c)) for c in ("D1_00006", "D1_00007", "D1_00008")]
                    prazos = [x for x in prazos if x is not None]
                    ranking[(r["Ente"], int(r["exercicio"]))] = (
                        sum(prazos) / len(prazos) if prazos else None, _num(r.get("per_acertos")))
    entes = sorted({k[0] for k in fiscal} | {k for a in minimos.values() for k in a})
    campos = ["ibge", "ano", "educacao", "saude", "pessoal_lrf", "isp", "contas", "prazo", "qualidade",
              "n_educacao", "n_saude", "n_pessoal_lrf", "n_isp", "n_contas", "n_prazo", "n_qualidade",
              "obrigacoes", "descumpriu"]
    resumo = {}
    with open(SAIDA / "obrigacoes.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(campos)
        for ano in ANOS:
            m = minimos.get(str(ano), {})
            p = pessoal.get(str(ano), {})
            for ibge in entes:
                if ibge.startswith("53"):
                    continue
                mi = m.get(ibge)
                edu = mi[2] if mi else None
                sau = mi[0] if mi else None
                sau_min = (mi[1] or 15.0) if mi else 15.0
                pl = p.get(ibge)
                lrf = pl[0] / pl[1] if pl and pl[1] and 0.1 < pl[0] / pl[1] < 1.5 else None
                fr = fiscal.get((ibge, ano))
                contas = "nao-entregue" if fr is None else ("inconsistente" if fr["marca"] else "ok")
                prazo, qualidade = ranking.get((ibge, ano), (None, None))
                if qualidade is not None and qualidade > 1.5:   # o arquivo pode vir em % ou em fração
                    qualidade /= 100
                notas = {
                    "educacao": nota(edu, 20, 25),
                    "saude": nota(sau, sau_min - 3, sau_min),
                    "pessoal_lrf": nota(lrf, 0.54, 0.486),
                    "isp": NOTA_ISP.get(isp.get(ibge)),
                    "contas": {"ok": 1.0, "inconsistente": 0.0, "nao-entregue": 0.0}[contas],
                    "prazo": prazo,
                    "qualidade": nota(qualidade, 0.65, 0.95),
                }
                descumpriu = [k for k, cond in (("educacao", edu is not None and edu < 25),
                                                ("saude", sau is not None and sau < sau_min),
                                                ("pessoal-lrf", lrf is not None and lrf > 0.54),
                                                ("contas", contas == "nao-entregue")) if cond]
                validas = [v for v in notas.values() if v is not None]
                dim = sum(validas) / len(validas) if validas else None
                w.writerow([ibge, ano, edu, sau, _f(lrf), isp.get(ibge, ""), contas, _f(prazo), _f(qualidade),
                            *(_f(notas[k]) for k in notas), _f(dim), ";".join(descumpriu)])
                for k, v in notas.items():
                    resumo.setdefault((ano, k), [0, 0])
                    resumo[(ano, k)][0] += v is not None
                for d in descumpriu:
                    resumo.setdefault((ano, "x" + d), [0, 0])
                    resumo[(ano, "x" + d)][1] += 1
    for (ano, k), (com, desc) in sorted(resumo.items()):
        print(ano, k, f"com dado {com}" if not k.startswith("x") else f"descumpriu {desc}")


def _num(x):
    """Número do arquivo do Tesouro, que mistura ponto e vírgula decimal."""
    if x in ("", None):
        return None
    return float(str(x).replace(",", "."))


def _f(v):
    return "" if v is None else f"{v:.4f}"


if __name__ == "__main__":
    main()
