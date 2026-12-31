"""Gravar o arquivo de pagamentos de um estado e conferir os totais com o que cada prefeitura declarou ao Tesouro.

Usado pelos coletores do Amazonas e do Tocantins (pagamentos_am.py e pagamentos_to.py), que leem fontes
diferentes mas chegam ao mesmo resumo por município (pagamentos_qlik.resumir).

A conferência compara o pago de cada cidade com o pago da DCA do mesmo ano (site/public/data/cidades/
municipios.json, gerado por cidades.py), como a página da cidade faz: algumas prefeituras declaram as
operações entre as próprias unidades, outras não, e vale a mais próxima das duas contas.
"""

from __future__ import annotations

import json
import re
from collections import Counter

from . import cidades as c
from . import fonte_recurso as fr
from . import pagamentos as pb
from . import pagamentos_qlik as pq
from .cpf import conferir_json

MUNICIPIOS_DCA = c.RAIZ / "site" / "public" / "data" / "cidades" / "municipios.json"
# Contas de folha que algumas prefeituras usam como credor, às vezes fora do grupo de pessoal (diaristas,
# prestadores do SUS, ajudas de custo): é dinheiro que vai para pessoas, não para um fornecedor. Os coletores
# põem essas linhas no grupo de pessoal (folha).
FOLHA_NOME = re.compile(r"^(FOPAG|FOLHA\s+(DE\s+)?PAGAMENTO)\b")
# Um CPF inteiro ou um número de 11 dígitos no nome: nunca pode ir para o arquivo.
CPF_NO_NOME = pb.CPF_NO_NOME


def conferir_credores(uf: str, mun: dict) -> None:
    """Para a carga se alguma lista de fornecedores tem um CPF no nome, inteiro ou cortado, ou um CNPJ que não confere.
    Só a contagem: o nome pode ser o de uma pessoa."""
    ruins = Counter(lista for resumo in mun.values() for lista in pq.LISTAS for credor in resumo.get(lista, [])
                    if pb.nome_com_cpf(credor[0], credor[1]) or not pb.cnpj_valido(credor[1]))
    if ruins:
        raise SystemExit(f"{uf}: credores que parecem pessoa física entre os fornecedores ({dict(ruins)}); nada foi gravado")


def gravar(uf: str, fonte: str, ano: int, mun: dict, so: list[str] | None) -> None:
    """Põe nome nos fornecedores que vieram só com o CNPJ e grava pagamentos-{uf}.json (site e referência).
    Numa carga de algumas cidades, junta com as que já estavam no arquivo do mesmo ano."""
    if sem_nome := pq.completar_nomes(mun):
        print(f"  {sem_nome} fornecedores sem nome nem no cadastro de CNPJ: aparecem pelo CNPJ")
    conferir_credores(uf, mun)
    destino, referencia = pq.saida(uf)
    if so and referencia.exists():
        antigo = json.loads(referencia.read_text(encoding="utf-8"))
        if antigo.get("ano") == ano:
            mun = {**antigo["mun"], **mun}
    doc = {"fonte": fonte, "ano": ano, "uf": uf, "tipos": pb.TIPOS, **fr.rotulos(uf, mun), "mun": dict(sorted(mun.items()))}
    conferir_json(doc, referencia.name)
    texto = json.dumps(doc, ensure_ascii=False, separators=(",", ":"))
    for arq in (destino, referencia):
        arq.parent.mkdir(parents=True, exist_ok=True)
        arq.write_text(texto, encoding="utf-8")
    pago = sum(m["pago"] for m in mun.values())
    print(f"{uf} {ano}: {len(mun)} municípios, pago R$ {pq.br(pago / 1e9, 2)} bi")
    print(f"saída: {destino.relative_to(c.RAIZ)} ({len(texto) / 1e3:.0f} KB) e {referencia.relative_to(c.RAIZ)}")
    conferir(uf, ano, mun)


def diferenca(resumo: dict, dca: float) -> float:
    """A diferença para o pago declarado ao Tesouro, com e sem as operações internas: vale a menor."""
    return min((resumo["pago"] / dca - 1, (resumo["pago"] + resumo["intra"]) / dca - 1), key=abs)


def conferir(uf: str, ano: int, mun: dict, tolerancia: float = 0.05) -> None:
    if not MUNICIPIOS_DCA.exists():
        print(f"  sem {MUNICIPIOS_DCA.relative_to(c.RAIZ)}: não deu para conferir com o Tesouro")
        return
    dcas = {str(x["ibge"]): x for x in json.loads(MUNICIPIOS_DCA.read_text(encoding="utf-8"))["cidades"] if x["uf"] == uf}
    batem, destoam, sem_dca = [], [], []
    for ibge, resumo in sorted(mun.items()):
        x = dcas.get(ibge)
        if not x or x.get("ano") != ano or not x.get("total") or not x["total"][1]:
            sem_dca.append(x["nome"] if x else ibge)
            continue
        d = diferenca(resumo, x["total"][1])
        (batem if abs(d) < tolerancia else destoam).append((x["nome"], d, resumo["pago"], x["total"][1]))
    print(f"  conferência com a DCA {ano} (pago): {len(batem)} de {len(batem) + len(destoam)} cidades a menos de "
          f"{tolerancia:.0%}; sem DCA de {ano}: {len(sem_dca)}")
    for nome, d, pago, dca in sorted(destoam, key=lambda t: t[1]):
        print(f"    {nome}: {d:+.1%} (TCE R$ {pq.br(pago / 1e6, 1)} mi, Tesouro R$ {pq.br(dca / 1e6, 1)} mi)")
    if sem_dca:
        print(f"    sem DCA de {ano}: {', '.join(sem_dca)}")
