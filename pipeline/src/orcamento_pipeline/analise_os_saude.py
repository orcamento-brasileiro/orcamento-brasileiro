"""Análise: quanto da saúde das prefeituras é tocado por organizações sociais (OS), Santas Casas e outras
entidades privadas, onde isso se concentra, desde quando e quem recebe.

    uv run analise-os-saude                # baixa 2019–2024 das cidades do painel (~2 h na primeira vez) e calcula
    uv run analise-os-saude --so-cache     # calcula só com o que já está no cache

Insumos (os mesmos da página de cada cidade, saude_entidades.py):
- MSC de dezembro de cada prefeitura (SICONFI), despesa liquidada na função 10 (saúde) por modalidade de
  aplicação. 2025 de todas as cidades vem do cache de `uv run saude-entidades`; 2019 a 2024 (a MSC começa em
  2019) é baixado aqui só para o painel: as cidades com mais de 100 mil habitantes e as que, em 2025, passaram
  mais de um quarto da saúde a entidades privadas.
- Pagamentos por credor dos tribunais de contas de 12 estados (pipeline/referencia/pagamentos*.json) cruzados com
  o CNES, como em saude_entidades.quem_recebe: quem recebe, somando as cidades.
- População e faixa de cada cidade: site/public/data/cidades/municipios.json (cidades.py).

"Privado" = modalidades 50 (entidades sem fins lucrativos, inclusive OS por contrato de gestão), 60 e 67
(empresas, PPP). Saem as cidades cuja MSC não bate com a DCA (saude_entidades.conferir_dca).

Saída: data/analises/os-saude/resultados.json, com cópia em analises/os-saude/resultados.json.
"""

from __future__ import annotations

import argparse
import json
import statistics
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

from . import cidades as c
from . import saude_entidades as se

ANO = 2025
ANOS_SERIE = list(range(2019, ANO + 1))
SAIDA = c.RAIZ / "data" / "analises" / "os-saude" / "resultados.json"
COPIA = c.RAIZ / "analises" / "os-saude" / "resultados.json"
MUNICIPIOS = c.RAIZ / "site" / "public" / "data" / "cidades" / "municipios.json"
GRANDE = 100_000


def privado(v: list[float]) -> float:
    """[liquidado, entidades, OS, empresas, …] → parte privada (0 a 1)."""
    return (v[1] + v[2] + v[3]) / v[0] if v and v[0] > 0 else 0.0


def resumos_do_ano(ano: int, ibges: list[int], consultar: bool, paralelo: int) -> dict[int, list[float]]:
    """ibge → [liquidado da saúde, um valor por grupo de saude_entidades.GRUPOS], conferido com a DCA quando dá."""
    cache = c.CacheAno(ano, anexo="msc-liquidado", filtro=se.compactar)
    faltam = [i for i in ibges if str(i) not in cache.dados]
    if consultar and faltam:
        print(f"MSC {ano}: {len(faltam)} cidades a consultar", flush=True)
    try:
        with ThreadPoolExecutor(paralelo) as ex:
            brutos = list(ex.map(lambda i: se.baixar_msc(cache, ano, i, consultar), ibges))
    finally:
        cache.salvar()
    resumos = {i: r for i, b in zip(ibges, brutos) if b and (r := se.resumir(b))}
    for i in se.conferir_dca(ano, resumos):
        del resumos[i]
    return {i: r["10"] for i, r in resumos.items() if "10" in r}


def main() -> None:
    p = argparse.ArgumentParser(prog="analise-os-saude", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--so-cache", action="store_true", help="não consulta a API; usa só o cache")
    p.add_argument("--paralelo", type=int, default=3)
    args = p.parse_args()

    mun = json.loads(MUNICIPIOS.read_text(encoding="utf-8"))
    faixas = mun["faixas"]
    cid = {x["ibge"]: x for x in mun["cidades"] if x["ibge"] != 5300108}   # o DF não é prefeitura

    # 2025, todas as cidades (do cache de saude-entidades).
    atual = resumos_do_ano(ANO, sorted(cid), False, args.paralelo)
    atual = {i: v for i, v in atual.items() if i in cid}
    total = sum(v[0] for v in atual.values())
    soma = lambda idx: sum(v[idx] for v in atual.values())
    painel = {
        "ano": ANO, "cidades": len(atual),
        "saude_bi": round(total / 1e9, 1),
        "privado_bi": round((soma(1) + soma(2) + soma(3)) / 1e9, 1),
        "entidades_bi": round(soma(1) / 1e9, 1), "os_bi": round(soma(2) / 1e9, 1), "empresas_bi": round(soma(3) / 1e9, 1),
        "servidores_bi": round(soma(5) / 1e9, 1),
        "mais_da_metade": sum(privado(v) > 0.5 for v in atual.values()),
        "mais_de_um_quarto": sum(privado(v) > 0.25 for v in atual.values()),
        "nenhum": sum(privado(v) < 0.005 for v in atual.values()),
    }
    painel["privado"] = round((soma(1) + soma(2) + soma(3)) / total, 4)

    # Por porte: quantas cidades, a parte privada da cidade do meio e a parte do dinheiro.
    por_porte = []
    for f, nome in enumerate(faixas):
        vs = [v for i, v in atual.items() if cid[i].get("faixa") == f]
        if not vs:
            continue
        t = sum(v[0] for v in vs)
        por_porte.append({
            "faixa": nome, "cidades": len(vs), "mediana": round(statistics.median(privado(v) for v in vs), 4),
            "parte_do_dinheiro": round(sum(v[1] + v[2] + v[3] for v in vs) / t, 4),
            "mais_da_metade": sum(privado(v) > 0.5 for v in vs),
            "mais_de_um_quarto": sum(privado(v) > 0.25 for v in vs),
        })

    # Por estado: a parte do dinheiro da saúde das prefeituras do estado que foi para o setor privado.
    por_uf_t: dict[str, list[float]] = defaultdict(lambda: [0.0, 0.0, 0])
    for i, v in atual.items():
        u = por_uf_t[cid[i]["uf"]]
        u[0] += v[0]; u[1] += v[1] + v[2] + v[3]; u[2] += 1
    por_uf = sorted(({"uf": uf, "cidades": n, "privado": round(pv / t, 4), "privado_bi": round(pv / 1e9, 2)}
                     for uf, (t, pv, n) in por_uf_t.items()), key=lambda x: -x["privado"])

    # As cidades: as que passam da metade e as que mais passam em reais.
    def linha(i: int, v: list[float]) -> dict:
        x = cid[i]
        return {"ibge": i, "nome": x["nome"], "uf": x["uf"], "pop": x["pop"], "saude": round(v[0]),
                "privado": round(privado(v), 4), "os": round(v[2]), "entidades": round(v[1]), "empresas": round(v[3]),
                "servidores": round(v[5])}
    mais_da_metade = sorted((linha(i, v) for i, v in atual.items() if privado(v) > 0.5), key=lambda x: -x["privado"])
    maiores_valores = sorted((linha(i, v) for i, v in atual.items()), key=lambda x: -(x["os"] + x["entidades"] + x["empresas"]))[:15]

    # Série 2019–2025: painel fixo das cidades com mais de 100 mil habitantes que têm todos os anos; e, à parte,
    # desde quando as que passam da metade em 2025 já passavam.
    grandes = sorted(i for i in cid if cid[i]["pop"] >= GRANDE)
    selecionadas = sorted(set(grandes) | {i for i, v in atual.items() if privado(v) > 0.25})
    anos: dict[int, dict[int, list[float]]] = {ANO: atual}
    for ano in ANOS_SERIE[:-1]:
        anos[ano] = resumos_do_ano(ano, selecionadas, not args.so_cache, args.paralelo)
    completas = [i for i in grandes if all(i in anos[a] for a in ANOS_SERIE)]
    # A série NÃO mede crescimento: até 2021 muitas prefeituras lançavam o pagamento à OS ou à Santa Casa como
    # "serviço contratado" (3.3.90.39, aplicação direta), e em 2022 passou a existir o elemento 85 (contrato de
    # gestão, modalidade 50). Por isso a série grava, ao lado, a parte dos serviços contratados: a soma das duas
    # mostra quanto da subida do "privado" é o mesmo dinheiro trocando de conta.
    serie = []
    servico_por_ano: dict[int, dict[int, float]] = {}
    for a in ANOS_SERIE:
        linhas = c.CacheAno(a, anexo="msc-liquidado", filtro=se.compactar).dados
        servico_por_ano[a] = {i: sum(v for f, _, n, v in linhas.get(str(i), []) if f == "10" and n == "39039")
                              for i in completas}
        vs = [anos[a][i] for i in completas]
        t = sum(v[0] for v in vs)
        priv = sum(v[1] + v[2] + v[3] for v in vs) / t if t else None
        serv = sum(servico_por_ano[a].values()) / t if t else None
        serie.append({"ano": a, "privado": round(priv, 4) if priv is not None else None,
                      "servicos_contratados": round(serv, 4) if serv is not None else None,
                      "mais_da_metade": sum(privado(v) > 0.5 for v in vs)})
    # O exemplo: a cidade do painel cuja parte privada mais subiu de 2019 a 2025, com o que ela lançava como
    # serviço contratado em 2019 e como entidade privada em 2025.
    exemplo = None
    if completas:
        i = max(completas, key=lambda i: privado(anos[ANO][i]) - privado(anos[ANOS_SERIE[0]][i]))
        v19, v25 = anos[ANOS_SERIE[0]][i], anos[ANO][i]
        exemplo = {"ibge": i, "nome": cid[i]["nome"], "uf": cid[i]["uf"],
                   "servicos_2019": round(servico_por_ano[ANOS_SERIE[0]][i]), "privado_2019": round(v19[1] + v19[2] + v19[3]),
                   "servicos_ultimo": round(servico_por_ano[ANO][i]), "privado_ultimo": round(v25[1] + v25[2] + v25[3]),
                   "saude_2019": round(v19[0]), "saude_ultimo": round(v25[0])}
    desde = []
    for x in mais_da_metade:
        hist = {a: round(privado(anos[a][x["ibge"]]), 4) for a in ANOS_SERIE if x["ibge"] in anos[a]}
        desde.append({"ibge": x["ibge"], "nome": x["nome"], "uf": x["uf"], "por_ano": hist})
    ja_em_2019 = sum(1 for d in desde if d["por_ano"].get(2019, 0) > 0.5)
    com_2019 = sum(1 for d in desde if 2019 in d["por_ano"])

    # Quem recebe, somando as cidades (12 estados com pagamentos por credor).
    quem = se.quem_recebe({i: {} for i in atual})
    por_raiz: dict[str, dict] = {}
    for ibge, (_, itens) in quem.items():
        for nome, cnpj, pago, tipo in itens:
            if tipo == "empresa":
                continue
            e = por_raiz.setdefault(cnpj[:8], {"nome": nome, "tipo": tipo, "pago": 0, "cidades": [], "ufs": set()})
            e["pago"] += pago
            if int(ibge) in cid:
                e["ufs"].add(cid[int(ibge)]["uf"])
            e["cidades"].append((f"{cid[int(ibge)]['nome']} ({cid[int(ibge)]['uf']})" if int(ibge) in cid else ibge, pago))
            if pago > e.get("maior", 0):
                e["maior"], e["nome"] = pago, nome
    todas = [{"nome": e["nome"], "raiz_cnpj": r, "tipo": e["tipo"], "pago": round(e["pago"]),
              "cidades": len(e["cidades"]), "ufs": sorted(e["ufs"]),
              "onde": [nome for nome, _ in sorted(e["cidades"], key=lambda x: -x[1])]}
             for r, e in por_raiz.items()]
    entidades = sorted(todas, key=lambda x: -x["pago"])[:20]
    # As que tocam a saúde de muitas prefeituras: Santas Casas de cidades pequenas que viraram gestoras.
    em_varias = sorted((e for e in todas if e["cidades"] >= 5), key=lambda x: -x["pago"])
    ufs_quem = sorted({cid[int(i)]["uf"] for i in quem if int(i) in cid})

    res = {
        "painel": painel, "por_porte": por_porte, "por_uf": por_uf, "mais_da_metade": mais_da_metade,
        "maiores_valores": maiores_valores,
        "serie": {"cidades": len(completas), "corte_habitantes": GRANDE, "anos": serie,
                  "mais_da_metade_ja_em_2019": ja_em_2019, "mais_da_metade_com_2019": com_2019, "desde": desde,
                  "exemplo_troca_de_conta": exemplo},
        "quem_recebe": {"ufs": ufs_quem, "cidades": len(quem), "entidades": entidades, "em_varias": em_varias},
    }
    texto = json.dumps(res, ensure_ascii=False, indent=1)
    for destino in (SAIDA, COPIA):
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(texto, encoding="utf-8")
    print(f"{painel['cidades']} cidades; privado {100 * painel['privado']:.1f}% (R$ {painel['privado_bi']} bi de {painel['saude_bi']} bi); "
          f"{painel['mais_da_metade']} acima da metade", flush=True)
    print("série (cidades grandes), privado e serviços contratados:",
          [(s["ano"], s["privado"], s["servicos_contratados"]) for s in serie], flush=True)
    if exemplo:
        print(f"exemplo: {exemplo['nome']}: serviços {exemplo['servicos_2019'] / 1e6:.0f} mi em 2019, "
              f"privado {exemplo['privado_ultimo'] / 1e6:.0f} mi em {ANO}", flush=True)
    print(f"saída: {SAIDA.relative_to(c.RAIZ)} e {COPIA.relative_to(c.RAIZ)}", flush=True)


if __name__ == "__main__":
    main()
