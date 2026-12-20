"""Resumo do quadro de pessoal contado pelos robôs (`uv run folha-municipal quadro`), para a metodologia.

    uv run --project pipeline python docs/indice-gestao/prototipo/quadro_resumo.py

Lê pipeline/referencia/folha-municipal/quadro/<robô>.csv e o gasto com pessoal de 2025 (saida/fiscal.csv, do
fiscal.py) e grava saida/quadro_resumo.csv, um órgão por linha, com:
- a parte de cada vínculo entre os ativos (sem aposentados, estagiários, agentes políticos e conselho tutelar);
- folha_vs_pessoal: o bruto do mês × 13 ÷ o gasto com pessoal declarado (DCA, sem as intraorçamentárias). Abaixo de
  0,5, a folha do portal é só uma parte (ou o mês está pela metade); a conta inclui encargos e 13º, então folha
  completa dá menos que 1;
- admitidos_12m_pct: quantos dos ativos entraram nos últimos 12 meses;
- diárias por habitante (Portal TP) e a lista de cargos de confiança contra os comissionados da folha;
- cc_sem_chefia_pct: dos comissionados, quantos estão em cargo que não é de direção, chefia ou assessoramento (a
  Constituição, art. 37, V, só permite esses; STF, Tema 1010). Sai da folha guardada
  (data/folha-municipal/servidores-mensal), pelo cargo de cada um.
Imprime a tabela por robô.
"""

from __future__ import annotations

import csv
import json
import statistics
from collections import defaultdict
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[2]
QUADRO = RAIZ / "pipeline" / "referencia" / "folha-municipal" / "quadro"
FORA = {"aposentado", "estagiario", "politico", "conselho"}
ATIVOS = ["efetivo", "efetivo_comissao", "comissionado", "temporario", "clt", "cedido", "prestador", "indistinto",
          "outros"]


def _f(x) -> float | None:
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def fiscal() -> dict[str, dict]:
    out = {}
    for r in csv.DictReader((AQUI / "saida" / "fiscal.csv").open(encoding="utf-8")):
        if r["ano"] == "2025":
            out[r["ibge"]] = r
    return out


def comissionados_por_cargo() -> dict[tuple, tuple[int, int]]:
    """(robô, ibge, órgão, mês) → (comissionados com cargo, quantos sem cargo de chefia), da folha guardada. Na Betha,
    quando o cargo só existe no filtro, a linha vem sem cargo e o órgão fica fora."""
    import re

    import duckdb

    from orcamento_pipeline.folha_municipal.quadro import CARGO_DE_CHEFIA, PASTA_SERVIDORES, _norm
    if not any(PASTA_SERVIDORES.rglob("*.parquet")):
        return {}
    out: dict[tuple, list[int]] = {}
    for robo, ibge, orgao, mes, cargo, n in duckdb.connect().execute(f"""
            SELECT robo, ibge, orgao, competencia, cargo, count(*)
            FROM read_parquet('{PASTA_SERVIDORES}/*/*/*.parquet', union_by_name=true)
            WHERE grupo = 'comissionado' AND coalesce(cargo, '') <> '' GROUP BY ALL""").fetchall():
        t = out.setdefault((robo, ibge, orgao, mes), [0, 0])
        t[0] += n
        t[1] += 0 if re.search(CARGO_DE_CHEFIA, _norm(cargo)) else n
    return {k: tuple(v) for k, v in out.items()}


def main() -> None:
    fis = fiscal()
    cc = comissionados_por_cargo()
    linhas = []
    for arq in sorted(QUADRO.glob("*.csv")):
        linhas += list(csv.DictReader(arq.open(encoding="utf-8")))
    saida = []
    for r in linhas:
        d = {k: r[k] for k in ("robo", "uf", "municipio", "orgao", "ibge", "situacao", "mes", "registros")}
        if r["situacao"] != "contado":
            saida.append(d | {"detalhe": r["detalhe"]})
            continue
        d["detalhe_ok"] = r["detalhe"]
        n = {g: int(r[g] or 0) for g in ATIVOS + list(FORA) + ["sem_vinculo"]}
        ativos = sum(n[g] for g in ATIVOS)
        d["ativos"] = ativos
        for g in ATIVOS:
            d[f"{g}_pct"] = round(100 * n[g] / ativos, 1) if ativos else ""
        d["sem_vinculo_pct"] = round(100 * n["sem_vinculo"] / int(r["registros"]), 1) if int(r["registros"]) else ""
        f = fis.get(r["ibge"]) or {}
        pessoal = (_f(f.get("pessoal")) or 0) - (_f(f.get("intra")) or 0)
        bruto = _f(r["bruto_soma"])
        d["folha_vs_pessoal"] = round(bruto * 13 / pessoal, 2) if bruto and pessoal > 0 and r["orgao"] == "prefeitura" else ""
        d["pessoal_por_registro"] = round(pessoal / 13 / int(r["registros"])) if pessoal > 0 and int(r["registros"]) \
            and r["orgao"] == "prefeitura" else ""
        adm = json.loads(r["admitidos_12m"]) if r["admitidos_12m"] else {}
        d["admitidos_12m_pct"] = round(100 * sum(v for k, v in adm.items() if k in ATIVOS) / ativos, 1) \
            if r["campo_admissao"] and ativos else ""
        d["acima_prefeito"] = r["acima_prefeito"]
        areas = json.loads(r["areas"]) if r["areas"] else {}
        d["sem_lotacao_pct"] = round(100 * areas.get("sem_lotacao", 0) / int(r["registros"]), 1) \
            if int(r["registros"]) else ""
        pop = _f(f.get("pop"))
        diarias = _f(r.get("diarias_12m_soma"))
        d["diarias_por_hab"] = round(diarias / pop, 2) if diarias is not None and pop else ""
        d["confianca_lista"] = r.get("confianca_lista", "")
        d["comissionados_folha"] = n["comissionado"] + n["efetivo_comissao"]
        tot, sem = cc.get((r["robo"], r["ibge"], r["orgao"], r["mes"]), (0, 0))
        d["cc_sem_chefia_pct"] = round(100 * sem / tot, 1) if tot >= 10 else ""
        d["frota_n"], d["frota_idade_mediana"] = r.get("frota_n", ""), r.get("frota_idade_mediana", "")
        saida.append(d)
    campos = list(dict.fromkeys(k for d in saida for k in d))
    with (AQUI / "saida" / "quadro_resumo.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=campos)
        w.writeheader()
        w.writerows(saida)

    def med(xs):
        xs = [x for x in xs if x not in ("", None)]
        return (f"{statistics.median(xs):.0f} ({min(xs):.0f}–{max(xs):.0f})" if len(xs) > 1 else
                f"{xs[0]:.0f}" if xs else "–")

    def med2(xs):
        xs = [x for x in xs if x not in ("", None)]
        return f"{statistics.median(xs):.2f} ({min(xs):.2f}–{max(xs):.2f})" if xs else "–"

    por = defaultdict(list)
    for d in saida:
        por[d["robo"]].append(d)
    print("robô | tentadas | contadas | comiss. % | temp. % | efetivo % | folha ÷ pessoal | admitidos 12m % | "
          "acima do prefeito (soma) | sem lotação % | comiss. sem chefia %")
    for robo, ds in por.items():
        c = [d for d in ds if d["situacao"] == "contado"]
        print(f"{robo} | {len(ds)} | {len(c)} | "
              f"{med([d['comissionado_pct'] + d['efetivo_comissao_pct'] for d in c if d['ativos']])} | "
              f"{med([d['temporario_pct'] for d in c if d['ativos']])} | "
              f"{med([d['efetivo_pct'] for d in c if d['ativos']])} | "
              f"{med2([d['folha_vs_pessoal'] for d in c])} | {med([d['admitidos_12m_pct'] for d in c])} | "
              f"{sum(int(d['acima_prefeito'] or 0) for d in c)} | {med([d['sem_lotacao_pct'] for d in c])} | "
              f"{med([d['cc_sem_chefia_pct'] for d in c])}")
    contadas = [d for d in saida if d["situacao"] == "contado"]
    print(f"\n{len(contadas)} órgãos contados, {sum(int(d['registros']) for d in contadas):,} registros".replace(",", "."))
    alertas = []
    for d in saida:
        if "valor zerado no portal" in d.get("detalhe_ok", ""):
            alertas.append((d, "folha sem valor", d["detalhe_ok"].split("valor zerado no portal: ")[1]))
        elif d.get("folha_vs_pessoal") not in ("", None) and d["folha_vs_pessoal"] < 0.5:
            alertas.append((d, "folha parcial", d["folha_vs_pessoal"]))
        if d.get("folha_vs_pessoal") not in ("", None) and d["folha_vs_pessoal"] > 1.3:
            alertas.append((d, "folha acima do gasto", d["folha_vs_pessoal"]))
        if d.get("outros_pct") not in ("", None) and d["outros_pct"] > 5:
            alertas.append((d, "vínculo sem tradução (outros %)", d["outros_pct"]))
        if d.get("indistinto_pct") not in ("", None) and d["indistinto_pct"] > 20:
            alertas.append((d, "vínculo indistinto %", d["indistinto_pct"]))
        if d.get("sem_vinculo_pct") not in ("", None) and d["sem_vinculo_pct"] > 20:
            alertas.append((d, "sem vínculo %", d["sem_vinculo_pct"]))
        if d["situacao"] != "contado":
            alertas.append((d, d["situacao"], d.get("detalhe", "")[:160]))
    with (AQUI / "saida" / "quadro_alertas.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["robo", "uf", "municipio", "orgao", "ibge", "alerta", "valor"])
        for d, tipo, v in alertas:
            w.writerow([d["robo"], d["uf"], d["municipio"], d["orgao"], d["ibge"], tipo, v])
    tipos = defaultdict(int)
    for _, tipo, _ in alertas:
        tipos[tipo] += 1
    print("alertas (saida/quadro_alertas.csv): " + "; ".join(f"{t} {n}" for t, n in sorted(tipos.items())))
    if len(alertas) <= 30:
        for d, tipo, v in alertas:
            print(f"  {d['robo']} {d['uf']} {d['municipio']}: {tipo} {v}")

    def topo(chave, titulo, minimo=200):
        ds = [d for d in contadas if d["ativos"] >= minimo
              and not (d.get("folha_vs_pessoal") not in ("", None) and d["folha_vs_pessoal"] < 0.5)
              and "valor zerado no portal" not in d.get("detalhe_ok", "")]
        ds.sort(key=chave, reverse=True)
        print(f"\n{titulo} (com {minimo}+ ativos e folha completa):")
        for d in ds[:10]:
            print(f"  {d['uf']} {d['municipio']} ({d['robo']}): {chave(d):.0f}% de {d['ativos']} ativos")

    topo(lambda d: (d["comissionado_pct"] or 0) + (d["efetivo_comissao_pct"] or 0), "Mais comissionados")
    topo(lambda d: d["temporario_pct"] or 0, "Mais temporários")
    topo(lambda d: d.get("cc_sem_chefia_pct") or 0, "Mais comissionados fora de cargo de chefia (% dos comissionados)")
    pt = [d for d in contadas if d["robo"] == "portaltp"]
    if pt:
        dh = [d["diarias_por_hab"] for d in pt if d["diarias_por_hab"] not in ("", None)]
        conf = [(int(d["confianca_lista"]), d["comissionados_folha"]) for d in pt if d["confianca_lista"] not in ("", None)]
        perto = sum(1 for a, b in conf if b and abs(a - b) / b <= 0.1)
        fr = [d for d in pt if d["frota_n"] not in ("", None, "0")]
        print(f"\nPortal TP ({len(pt)}): diárias em {len(dh)}, mediana R$ {statistics.median(dh):.2f}/hab em 12 meses"
              f" (máx. {max(dh):.2f}); lista de confiança em {len(conf)}, a 10% da folha em {perto}; frota em {len(fr)}"
              if dh else f"\nPortal TP ({len(pt)})")

if __name__ == "__main__":
    main()
