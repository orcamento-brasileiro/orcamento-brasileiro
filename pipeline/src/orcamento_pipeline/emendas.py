"""Emendas parlamentares que chegaram a cada cidade e estado (CGU, Portal da Transparência).

    uv run emendas

Fonte: o arquivo único "Emendas Parlamentares" dos dados abertos da CGU (um zip com vários CSV).
Usa dois deles:
- EmendasParlamentares_PorFavorecido.csv: cada pagamento de uma emenda, com o autor, o mês e a
  cidade de quem recebeu. É o que dá a cidade: no arquivo principal, a maior parte do dinheiro
  tem como lugar "MÚLTIPLO". Os nomes de quem recebeu não são guardados: só o total por cidade,
  separado entre a prefeitura (o município e os fundos municipais), entidades e empresas, e
  órgãos do estado e outros.
- EmendasParlamentares.csv: a área (função) de cada emenda, ligada pelo código da emenda. O pagamento que a CGU publica sem
  esse código fica com a área "Área não informada".

Até 2024, a saúde paga pelo repasse fundo a fundo aparece como paga ao "BANCO DO BRASIL SA", em
Brasília, que é só o banco pagador. Nas emendas de comissão de 2022 a 2024, o destino vem da lista de apoio
da CGU (comissao_destino.py). Os outros pagamentos são rateados entre os fundos de saúde que de fato
receberam, pelas planilhas do Fundo Nacional de Saúde (fns.py): é uma estimativa.

Saída em site/public/data/indicadores/emendas.json:
    {"fonte", "anos": [...],
     "mun": {ibge: {ano: [total, prefeitura, entidades e empresas, estado e outros]}},
     "uf":  {código: {ano: [...]}},                  # soma das cidades do estado
     "autores": {ibge|código: {ano: [[autor, valor], ...]}},   # os 5 maiores, nos dois últimos anos (na cidade, sem os órgãos estaduais e federais)
     "areas":   {ibge|código: {ano: [[área, valor], ...]}}}    # as 3 maiores, nos dois últimos anos
"""

from __future__ import annotations

import csv
import io
import json
import urllib.request
import zipfile
from collections import defaultdict

from . import cidades as c
from . import comissao_destino, fns
from .fontes import CONTEXTO_TLS, USER_AGENT
from .rfb import casador

URL = "https://dadosabertos-download.cgu.gov.br/PortalDaTransparencia/saida/emendas-parlamentares/EmendasParlamentares.zip"
PASTA = c.RAIZ / "data" / "raw" / "cgu" / "emendas"
SAIDA = c.RAIZ / "site" / "public" / "data" / "indicadores" / "emendas.json"
FONTE = "Controladoria-Geral da União, Portal da Transparência: emendas parlamentares, pagamentos por favorecido"
PRIMEIRO_ANO = 2016
SEM_AREA = "Área não informada"
UF_SIGLA = {s: str(k) for k, s in c.SIGLAS.items()}


def numero(s: str) -> float:
    return float((s or "0").replace(".", "").replace(",", ".") or 0)


def grupo(natureza: str) -> int:
    """1 prefeitura, 2 entidades e empresas, 3 estado e outros (o índice em [total, ...])."""
    n = natureza.lower()
    if "municipal" in n or n.startswith("município") or n.startswith("municipio"):
        return 1
    if "estad" in n or "distrito federal" in n or "federal" in n or "autarquia" in n or "empresa pública" in n:
        return 3
    return 2


def linhas(z: zipfile.ZipFile, nome: str):
    with z.open(nome) as f:
        yield from csv.DictReader(io.TextIOWrapper(f, encoding="latin-1", newline=""), delimiter=";")


def emendas_por_codigo(z: zipfile.ZipFile) -> dict[str, dict[str, str]]:
    """As linhas do arquivo principal pelo código da emenda. As que a CGU publica sem código ("Sem informação", umas 18 mil)
    ficam de fora: são de emendas diferentes e, com a mesma chave, a última daria a sua área e o seu lugar a todas."""
    return {r["Código da Emenda"]: r for r in linhas(z, "EmendasParlamentares.csv") if r["Código da Emenda"].strip().isdigit()}


def main() -> None:
    PASTA.mkdir(parents=True, exist_ok=True)
    arquivo = PASTA / "EmendasParlamentares.zip"
    req = urllib.request.Request(URL, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=600, context=CONTEXTO_TLS) as resp:
        arquivo.write_bytes(resp.read())
    z = zipfile.ZipFile(arquivo)

    area_da_emenda = {codigo: r["Nome Função"] for codigo, r in emendas_por_codigo(z).items()}
    ibge_de = casador()
    mun: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(lambda: [0.0, 0.0, 0.0, 0.0]))
    por_autor: dict[str, dict[str, dict[str, float]]] = defaultdict(lambda: defaultdict(lambda: defaultdict(float)))
    por_area: dict[str, dict[str, dict[str, float]]] = defaultdict(lambda: defaultdict(lambda: defaultdict(float)))
    sem_cidade = 0.0
    divisor, comissao = fns.ler(), comissao_destino.ler()
    if not divisor:
        print("aviso: sem as planilhas do FNS (uv run fns), a saúde paga pelo Banco do Brasil fica em Brasília")
    for r in linhas(z, "EmendasParlamentares_PorFavorecido.csv"):
        ano = r["Ano/Mês"][:4]
        if not ano.isdigit() or int(ano) < PRIMEIRO_ANO:
            continue
        v = numero(r["Valor Recebido"])
        uf, cidade = r["UF Favorecido"].strip(), r["Município Favorecido"].strip()
        ibge = ibge_de(cidade, uf) if cidade and uf else None
        if not ibge:
            sem_cidade += v
            continue
        area = area_da_emenda.get(r["Código da Emenda"], "") or SEM_AREA
        # Saúde paga ao Banco do Brasil: o banco é só o pagador do fundo a fundo; o destino vem do FNS.
        destinos = [(ibge, grupo(r["Natureza Jurídica"]), v)]
        ao_banco = r["Código do Favorecido"].strip() == fns.BANCO_DO_BRASIL
        if de_comissao := ao_banco and comissao.partes(r["Código da Emenda"], int(ano)):
            destinos = [(p.ibge, grupo(p.natureza), v * p.fracao) for p in de_comissao]
        elif ao_banco and area == "Saúde":
            te = r["Tipo de Emenda"]
            tipo = ("Comissão" if "Comiss" in te else "Bancada" if "Bancada" in te else "Relator" if "Relator" in te
                    else "Individual" if "Individual" in te else "outro")
            partes = divisor.partes(int(ano), tipo, r["Nome do Autor da Emenda"], r["Código da Emenda"])
            if partes:
                destinos = [(p.ibge, grupo(p.natureza), v * p.fracao) for p in partes]
        for ibge_destino, g, valor in destinos:
            for chave in (ibge_destino, ibge_destino[:2]):
                t = mun[chave][ano]
                t[0] += valor
                t[g] += valor
                # Órgãos estaduais e federais ficam quase sempre na capital e atendem o estado inteiro: entram
                # nos autores e áreas do estado, não nos da cidade onde têm sede.
                if g == 3 and len(chave) == 7:
                    continue
                por_autor[chave][ano][r["Nome do Autor da Emenda"].strip() or "Sem informação"] += valor
                por_area[chave][ano][area] += valor

    anos = sorted({a for x in mun.values() for a in x})
    recentes = anos[-2:]
    topo = lambda d, n: [[k, round(v)] for k, v in sorted(d.items(), key=lambda x: -x[1])[:n] if v > 0]
    doc = {
        "fonte": FONTE, "anos": [int(a) for a in anos],
        "mun": {k: {a: [round(x) for x in t] for a, t in sorted(v.items())} for k, v in sorted(mun.items()) if len(k) == 7},
        "uf": {k: {a: [round(x) for x in t] for a, t in sorted(v.items())} for k, v in sorted(mun.items()) if len(k) == 2},
        "autores": {k: {a: topo(v[a], 5) for a in recentes if a in v} for k, v in por_autor.items()},
        "areas": {k: {a: topo(v[a], 3) for a in recentes if a in v} for k, v in por_area.items()},
    }
    texto = json.dumps(doc, ensure_ascii=False, separators=(",", ":"))
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    SAIDA.write_text(texto, encoding="utf-8")
    total = {a: sum(v.get(a, [0])[0] for k, v in doc["uf"].items()) for a in doc["anos"] for a in [str(a)]}
    print("total por ano (R$ bi): " + ", ".join(f"{a} {t / 1e9:.1f}" for a, t in total.items()), flush=True)
    print(f"{len(doc['mun'])} cidades; sem cidade reconhecida: R$ {sem_cidade / 1e6:.0f} mi")
    print(f"saída: {SAIDA.relative_to(c.RAIZ)} ({len(texto) / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
