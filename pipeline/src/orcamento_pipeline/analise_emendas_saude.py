"""Análise: a emenda de saúde compra o posto ou paga a conta do mês?

    uv run analise-emendas-saude     # lê as planilhas do FNS já baixadas (uv run fns) e calcula

Insumos:
- as planilhas de propostas do Fundo Nacional de Saúde (fns.py): cada emenda de saúde paga de 2016 a
  2024 (individuais) e as de comissão de 2024, com o fundo que recebeu, a cidade e o objeto
  ("INCREMENTO PAP", "EQUIPAMENTO", "UBS"…);
- o que cada prefeitura gastou em saúde no último ano (despesa liquidada na função 10, do SICONFI,
  o mesmo número da página de cada cidade: site/src/gerado/gasto/municipios/<ano>.json).

O que sai:
- para quê, ano a ano: custeio (os "incrementos" do teto da atenção básica e da média e alta
  complexidade, que pagam o funcionamento do que já existe), equipamento e obra;
- quem recebe: o fundo da prefeitura ou o do governo do estado;
- quanto pesa: a emenda paga ao fundo municipal frente ao que a prefeitura gastou em saúde no ano,
  cidade por cidade, por porte e por estado. O fundo estadual fica fora dessa conta: ele tem sede na
  capital, mas não é dinheiro da prefeitura da capital.

Limites: o ano da planilha é o da proposta, não o do pagamento; as emendas de bancada não estão nas
planilhas; a despesa da prefeitura é a liquidada no ano, de todas as fontes. A fatia é uma medida de
tamanho, não a prova de que a emenda pagou aquela despesa.

Saída: data/analises/emendas-saude/resultados.json, com cópia em analises/emendas-saude/resultados.json.
"""

from __future__ import annotations

import argparse
import json
import statistics
from collections import defaultdict

from . import cidades as c
from . import fns

ANO = 2024   # o último ano em que o Portal registra o Banco do Brasil; a partir de 2025 a cidade já vem no Portal
SAIDA = c.RAIZ / "data" / "analises" / "emendas-saude" / "resultados.json"
COPIA = c.RAIZ / "analises" / "emendas-saude" / "resultados.json"
MUNICIPIOS = c.RAIZ / "site" / "public" / "data" / "cidades" / "municipios.json"
GASTO = c.RAIZ / "site" / "src" / "gerado" / "gasto" / "municipios" / f"{ANO}.json"
CORTES = (0.05, 0.10, 0.20, 0.25, 0.50)
GRANDE = 50_000
DF = "5300108"   # o Distrito Federal não é prefeitura


def objeto(o: str) -> str:
    """O objeto da proposta em quatro grupos."""
    if o.startswith("INCREMENTO"):
        return "custeio"
    if o == "EQUIPAMENTO":
        return "equipamento"
    if any(p in o for p in ("UBS", "CAPS", "ACADEMIA", "CONSTRU", "REFORMA", "AMPLIA", "UPA", "OBRA")):
        return "obra"
    return "outros"


def main() -> None:
    argparse.ArgumentParser(prog="analise-emendas-saude", description=__doc__,
                            formatter_class=argparse.RawDescriptionHelpFormatter).parse_args()
    mun = json.loads(MUNICIPIOS.read_text(encoding="utf-8"))
    faixas = mun["faixas"]
    cid = {str(x["ibge"]): x for x in mun["cidades"]}
    gasto = json.loads(GASTO.read_text(encoding="utf-8"))

    por_ano: dict[int, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    por_tipo: dict[int, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    quem: dict[str, float] = defaultdict(float)
    objetos: dict[str, float] = defaultdict(float)
    cidades_com_emenda: set[str] = set()
    municipal: dict[str, float] = defaultdict(float)           # ibge → emenda ao fundo municipal, no ANO
    municipal_custeio: dict[str, float] = defaultdict(float)
    sem_cidade = 0.0
    for p in fns.propostas():
        g = objeto(p.objeto)
        por_ano[p.ano][g] += p.valor
        por_tipo[p.ano][p.tipo] += p.valor
        objetos[p.objeto] += p.valor
        estadual = p.natureza.endswith("Estadual")
        quem["estadual" if estadual else "municipal"] += p.valor
        if not p.ibge:
            sem_cidade += p.valor
            continue
        cidades_com_emenda.add(p.ibge)
        if p.ano == ANO and not estadual and p.ibge != DF:
            municipal[p.ibge] += p.valor
            if g == "custeio":
                municipal_custeio[p.ibge] += p.valor
    if not por_ano:
        raise SystemExit("faltam as planilhas do FNS: rode `uv run fns` antes")

    anos = sorted(por_ano)
    total = sum(sum(v.values()) for v in por_ano.values())
    parte = lambda d, k: round(d[k] / sum(d.values()), 4)
    para_que = [{"ano": a, "total_bi": round(sum(por_ano[a].values()) / 1e9, 2),
                 **{g: parte(por_ano[a], g) for g in ("custeio", "equipamento", "obra", "outros")},
                 "comissao_bi": round(por_tipo[a].get("Comissão", 0) / 1e9, 2)} for a in anos]

    # Quanto pesa: a emenda ao fundo municipal frente ao que a prefeitura gastou em saúde no ano.
    linhas = []
    for ibge, v in municipal.items():
        g, x = gasto.get(ibge), cid.get(ibge)
        saude = ((g or {}).get("f", {}).get("10") or [0, 0])[1]
        if not x or not g or not g.get("pop") or saude <= 0:
            continue
        linhas.append({"ibge": int(ibge), "nome": x["nome"], "uf": x["uf"], "pop": g["pop"], "faixa": x.get("faixa"),
                       "capital": bool(x.get("capital")), "emenda": round(v), "saude": round(saude),
                       "fatia": round(v / saude, 4), "por_morador": round(v / g["pop"], 1),
                       "custeio": round(municipal_custeio[ibge] / v, 3)})
    fatias = [l["fatia"] for l in linhas]
    soma_e, soma_s = sum(l["emenda"] for l in linhas), sum(l["saude"] for l in linhas)

    por_porte = []
    for f, nome in enumerate(faixas):
        g = [l for l in linhas if l["faixa"] == f]
        if g:
            por_porte.append({"faixa": nome, "cidades": len(g), "mediana": round(statistics.median(l["fatia"] for l in g), 4),
                              "por_morador": round(statistics.median(l["por_morador"] for l in g)),
                              "dez_ou_mais": sum(l["fatia"] >= 0.10 for l in g)})
    por_uf_t: dict[str, list] = defaultdict(list)
    for l in linhas:
        por_uf_t[l["uf"]].append(l)
    por_uf = sorted(({"uf": uf, "cidades": len(g), "mediana": round(statistics.median(l["fatia"] for l in g), 4),
                      "por_morador": round(sum(l["emenda"] for l in g) / sum(l["pop"] for l in g)),
                      "no_conjunto": round(sum(l["emenda"] for l in g) / sum(l["saude"] for l in g), 4)}
                     for uf, g in por_uf_t.items()), key=lambda x: -x["mediana"])
    curta = lambda l: {k: l[k] for k in ("ibge", "nome", "uf", "pop", "emenda", "saude", "fatia", "por_morador", "custeio")}
    grandes = sorted((l for l in linhas if l["pop"] >= GRANDE), key=lambda l: -l["fatia"])

    primeiro, ultimo = para_que[0], para_que[-1]
    res = {
        "painel": {
            "primeiro_ano": anos[0], "ultimo_ano": anos[-1], "total_bi": round(total / 1e9, 1),
            "cidades": len(cidades_com_emenda), "sem_cidade_mi": round(sem_cidade / 1e6),
            "custeio_primeiro": primeiro["custeio"], "custeio_ultimo": ultimo["custeio"],
            "equipamento_primeiro": primeiro["equipamento"], "equipamento_ultimo": ultimo["equipamento"],
            "obra_primeiro": primeiro["obra"], "obra_ultimo": ultimo["obra"],
            "total_primeiro_bi": primeiro["total_bi"], "total_ultimo_bi": ultimo["total_bi"],
            "municipal": parte(quem, "municipal"), "estadual": parte(quem, "estadual"),
        },
        "para_que": para_que,
        "objetos": [{"objeto": o, "bi": round(v / 1e9, 2), "grupo": objeto(o)} for o, v in sorted(objetos.items(), key=lambda x: -x[1])[:12]],
        "peso": {
            "ano": ANO, "cidades": len(linhas), "mediana": round(statistics.median(fatias), 4),
            "no_conjunto": round(soma_e / soma_s, 4), "emenda_bi": round(soma_e / 1e9, 1), "saude_bi": round(soma_s / 1e9),
            "por_morador_mediana": round(statistics.median(l["por_morador"] for l in linhas)),
            "cortes": [{"corte": k, "cidades": sum(f >= k for f in fatias)} for k in CORTES],
            "por_porte": por_porte, "por_uf": por_uf,
            "corte_habitantes": GRANDE, "onde_mais_pesa": [curta(l) for l in grandes[:15]],
            "capitais": [curta(l) for l in sorted((l for l in linhas if l["capital"]), key=lambda l: -l["fatia"])],
        },
    }
    texto = json.dumps(res, ensure_ascii=False, indent=1)
    for destino in (SAIDA, COPIA):
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(texto, encoding="utf-8")
    p_ = res["painel"]
    print(f"R$ {p_['total_bi']} bi de {anos[0]} a {anos[-1]}, {p_['cidades']} cidades; custeio {100 * p_['custeio_primeiro']:.0f}% → "
          f"{100 * p_['custeio_ultimo']:.0f}%; fundo municipal {100 * p_['municipal']:.0f}%", flush=True)
    print(f"{ANO}: {len(linhas)} cidades, mediana {100 * res['peso']['mediana']:.1f}% da saúde; "
          + ", ".join(f"{k['cidades']} com {int(k['corte'] * 100)}%+" for k in res["peso"]["cortes"]), flush=True)
    print(f"saída: {SAIDA.relative_to(c.RAIZ)} e {COPIA.relative_to(c.RAIZ)}", flush=True)


if __name__ == "__main__":
    main()
