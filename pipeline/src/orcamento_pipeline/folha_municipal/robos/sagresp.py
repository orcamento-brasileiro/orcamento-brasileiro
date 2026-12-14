"""Robô da folha mensal dos municípios da Paraíba nos dados abertos do Sagres (TCE-PB).

O TCE-PB publica um ZIP por ano com a folha de todos os 223 municípios:
`https://download.tce.pb.gov.br/dados-abertos/dados-consolidados/servidores/servidores-<ano>.zip`. É o mesmo arquivo
que o `supersalarios_municipios` já lê para o teto do prefeito. O CSV (separado por `;`) tem uma linha por vínculo e
mês: `nome_municipio`, `nome_servidor`, `tipo_cargo`, `descricao_cargo`, `valor_vantagem`, `ano_mes` (AAAAMM), entre
outras. O CPF (`cpf_cnpj`) existe na base, mas o robô lê o CSV por índice de coluna e nunca toca nele.

A prefeitura de Campina Grande não põe prefeito e vice na lista de servidores do portal próprio, e a Publicsoft não
integra a folha; o Sagres é onde os dois aparecem. O robô filtra `tipo_cargo == "Eletivos"`, reconhece prefeito, vice e
vereador por `comum.mandato` e lê o `valor_vantagem` como bruto do mês. O Sagres traz um valor só por vínculo e mês (o
total das vantagens), sem separar 13º/férias nem os descontos: por isso o líquido fica vazio (`None`), e não se
inventa. Quando a mesma pessoa aparece mais de uma vez no mês, vale o maior valor (como o teto do supersalários).

O ZIP é grande (~85 MB por ano) e muda ao longo do mês; ele fica em `data/folha-municipal/sagres-pb/` e é baixado de
novo se tiver mais de 12 horas. O robô só lê os anos necessários para os últimos `meses` meses.
"""

from __future__ import annotations

import csv
import io
import os
import re
import time
import unicodedata
import urllib.request
import zipfile
from datetime import date

from ..comum import PASTA_DADOS, Linha, SemConsulta, UA, mandato
from ._mensal import num

EMPRESAS = ("sagres-pb",)
EMPRESA = "sagres-pb"
URL = "https://download.tce.pb.gov.br/dados-abertos/dados-consolidados/servidores/servidores-{ano}.zip"
PASTA = PASTA_DADOS / "sagres-pb"
VALIDADE = 12 * 3600   # segundos: um ZIP mais velho que isso é baixado de novo
DO_ORGAO = {"prefeitura": {"prefeito", "vice-prefeito"}, "camara": {"vereador"}}
# Colunas que o robô lê. CPF/cnpj nunca entra (a leitura é por índice, não por DictReader).
COLUNAS = ("nome_municipio", "nome_servidor", "tipo_cargo", "descricao_cargo", "valor_vantagem", "ano_mes")


def _chave(s: str) -> str:
    return re.sub(r"[^A-Z]", "", unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().upper())


def _baixar(ano: int) -> "os.PathLike[str]":
    PASTA.mkdir(parents=True, exist_ok=True)
    arq = PASTA / f"servidores-{ano}.zip"
    if arq.exists() and time.time() - arq.stat().st_mtime < VALIDADE and arq.stat().st_size > 1_000_000:
        return arq
    tmp = arq.with_suffix(".tmp")
    req = urllib.request.Request(URL.format(ano=ano), headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=1800) as r, tmp.open("wb") as f:
            while True:
                bloco = r.read(1 << 20)
                if not bloco:
                    break
                f.write(bloco)
        tmp.replace(arq)
    finally:
        tmp.unlink(missing_ok=True)
    return arq


def _linhas(ano: int, municipio: str):
    """As linhas de um município, lidas direto do ZIP, sem carregar o CSV inteiro na memória."""
    arq = _baixar(ano)
    alvo = _chave(municipio)
    with zipfile.ZipFile(arq) as z, z.open(z.namelist()[0]) as bruto:
        leitor = csv.reader(io.TextIOWrapper(bruto, encoding="utf-8-sig", errors="replace"), delimiter=";")
        cab = next(leitor)
        i = {c: cab.index(c) for c in COLUNAS}
        for r in leitor:
            if _chave(r[i["nome_municipio"]]) != alvo:
                continue
            yield {c: r[i[c]] for c in COLUNAS}


def _anos(hoje: date, meses: int) -> list[int]:
    n = hoje.year * 12 + hoje.month - 1 - (meses - 1)
    return list(range(n // 12, hoje.year + 1))


def coletar(orgao: dict, meses: int, hoje: date | None = None) -> tuple[list[Linha], dict]:
    hoje = hoje or date.today()
    quero = DO_ORGAO[orgao["orgao"]]
    municipio = orgao["municipio"]
    # (competência AAAA-MM) -> {(nome, cargo): maior bruto}
    por_mes: dict[str, dict[tuple[str, str], float | None]] = {}
    for ano in _anos(hoje, max(meses, 1)):
        for r in _linhas(ano, municipio):
            if (r["tipo_cargo"] or "").strip() != "Eletivos":
                continue
            cargo = re.sub(r"\s+", " ", r["descricao_cargo"] or "").strip()
            m = mandato(cargo)
            if not m or m not in quero:
                continue
            nome = re.sub(r"\s+", " ", r["nome_servidor"] or "").strip()
            mes = (r["ano_mes"] or "").strip()
            if not nome or len(mes) != 6 or not mes.isdigit():
                continue
            comp = f"{mes[:4]}-{mes[4:]}"
            bruto = num(r["valor_vantagem"])
            if not bruto or bruto <= 0:
                continue
            atual = por_mes.setdefault(comp, {}).get((nome, cargo))
            if (nome, cargo) not in por_mes[comp] or (bruto or 0) > (atual or 0):
                por_mes[comp][(nome, cargo)] = bruto

    if not por_mes:
        raise SemConsulta(f"o Sagres do TCE-PB não traz folha de eleitos para {municipio}")
    competencias = sorted(por_mes, reverse=True)[:meses]
    out: list[Linha] = []
    cargos: set[str] = set()
    for comp in competencias:
        for (nome, cargo), bruto in sorted(por_mes[comp].items()):
            m = mandato(cargo)
            cargos.add(cargo)
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa=EMPRESA, mandato=m, nome=nome,
                cargo=cargo, competencia=comp, bruto=bruto, liquido=None, situacao="Eletivos",
                fonte=URL.format(ano=int(comp[:4])), coletado_em=hoje.isoformat()))
    return out, {"consulta": f"Sagres/TCE-PB, dados abertos: {URL.format(ano=int(competencias[0][:4]))}",
                 "ultimo_mes": competencias[0], "meses_publicados": len(competencias),
                 "cargos": "; ".join(sorted(cargos))}
