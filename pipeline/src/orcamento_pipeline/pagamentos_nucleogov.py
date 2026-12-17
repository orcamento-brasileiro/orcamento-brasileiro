"""Pagamentos das prefeituras de Goiás pelos portais da Núcleo Gov (Megasoft e Centi), no formato da página da cidade.

O robô `despesa-municipal coletar nucleogov` (despesa_municipal/robos/nucleogov.py) lê os empenhos do ano nos portais
acessoainformacao.* de cada prefeitura, com a fonte do recurso e quem recebeu, e grava
data/despesa-municipal/nucleogov-<ano>.csv (fora do git e do bucket; pessoa física sai sem nome nem CPF). Este módulo
junta esse arquivo no mesmo resumo por município dos tribunais (pagamentos_qlik.Resumo) e grava
pagamentos-go.json, com "fontes" e "deEmenda" como em São Paulo.

    uv run despesa-municipal coletar nucleogov --uf GO --ano 2025   # a carga (horas)
    uv run pagamentos-nucleogov --ano 2025                          # este resumo

Escolhas:
- Só Goiás. No Tocantins o tribunal já cobre todas as cidades (pagamentos_to.py), e o Mato Grosso tem uma só
  prefeitura na Núcleo Gov.
- Só as cidades com a despesa inteira ("coletado"). Nas cidades grandes o portal (sgdespesas) só deixou ler as fontes
  de emenda ("só emendas"): o total sairia errado, então ficam de fora daqui.
- O ano é o do empenho, como o pago que a prefeitura declara ao Tesouro (DCA): o pago dos empenhos de 2025.
- O portal junta a prefeitura, a Câmara, os fundos e as autarquias (SAAE, instituto de previdência). O repasse entre
  essas unidades (modalidade de aplicação 91) não entra no pago, como nos tribunais: vai para "intra".
- Pessoa física vem sem documento, então não dá para contar quantas pessoas são: "pessoas" fica 0 e a página mostra só
  o valor.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import defaultdict
from datetime import date

from . import cidades as c
from . import fonte_recurso as fr
from . import pagamentos_qlik as pq
from . import pagamentos_saida as saida

UF = "GO"
FONTE = "Portais de transparência das prefeituras (Núcleo Gov: Megasoft e Centi)"
MINIMO_DA_DCA = 0.5
ESTADO = c.RAIZ / "pipeline" / "referencia" / "despesa-municipal" / "estado" / "nucleogov.csv"


def arquivo(ano: int):
    return c.RAIZ / "data" / "despesa-municipal" / f"nucleogov-{ano}.csv"


def linha(r: dict) -> pq.Linha | None:
    """Uma linha do CSV do robô -> pagamentos_qlik.Linha. O elemento traz a natureza inteira ("449051 - OBRAS…" ou
    "3.1.90.11.00 - VENCIMENTOS…"): categoria, grupo, modalidade de aplicação e elemento."""
    d = re.sub(r"\D", "", r["elemento"].split(" - ")[0])
    if len(d) < 6:
        return None
    pago = float(r["pago"] or 0)
    pessoa = r["tipo_credor"] != "empresa"
    return pq.Linha(
        chave=r["empenho"], unidade=r["unidade"], doc="" if pessoa else r["cnpj"].zfill(14),
        nome="" if pessoa else " ".join(r["credor"].split()), pessoa_fisica=pessoa,
        grupo=d[1], modalidade=d[2:4], elemento=d[4:6],
        empenhado=float(r["empenhado"] or 0), pago=pago, fontes={fr.FONTES.index(r["origem"]): pago},
    )


def cidades_completas(ano: int) -> set[str]:
    with ESTADO.open(encoding="utf-8") as f:
        return {r["ibge"] for r in csv.DictReader(f) if r["uf"] == UF and r["situacao"] == "coletado" and r["ano"] == str(ano)}


def resumir(ano: int) -> dict[str, dict]:
    completas = cidades_completas(ano)
    resumos: dict[str, pq.Resumo] = defaultdict(pq.Resumo)
    sem_natureza = 0
    with arquivo(ano).open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r["ibge"] not in completas:
                continue
            l = linha(r)
            if l is None:
                sem_natureza += 1
                continue
            resumos[r["ibge"]].somar(l)
    if sem_natureza:
        print(f"  {sem_natureza} empenhos sem a natureza da despesa: fora do resumo")
    dca = {}
    if saida.MUNICIPIOS_DCA.exists():
        dca = {str(x["ibge"]): x["total"][1] for x in json.loads(saida.MUNICIPIOS_DCA.read_text(encoding="utf-8"))["cidades"]
               if x["uf"] == UF and x.get("ano") == ano and x.get("total") and x["total"][1]}
    mun = {}
    for ibge, r in resumos.items():
        m = r.fechar()
        m["pessoas"] = 0   # pessoa física vem sem documento
        # O portal que entregou menos da metade do que a prefeitura declarou ao Tesouro (Campos Verdes, 2025: 4%) não
        # foi lido por inteiro: fica de fora em vez de aparecer com um total errado.
        if ibge in dca and m["pago"] < MINIMO_DA_DCA * dca[ibge]:
            print(f"  {ibge}: pago R$ {m['pago'] / 1e6:.1f} mi, menos da metade do declarado ao Tesouro "
                  f"(R$ {dca[ibge] / 1e6:.1f} mi): fora")
            continue
        mun[ibge] = m
    return mun


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--ano", type=int, default=date.today().year - 1)
    a = p.parse_args()
    if not arquivo(a.ano).exists():
        raise SystemExit(f"falta {arquivo(a.ano)}: rode antes `uv run despesa-municipal coletar nucleogov --uf GO --ano {a.ano}`")
    mun = resumir(a.ano)
    saida.gravar(UF, FONTE, a.ano, mun, None)


if __name__ == "__main__":
    main()
