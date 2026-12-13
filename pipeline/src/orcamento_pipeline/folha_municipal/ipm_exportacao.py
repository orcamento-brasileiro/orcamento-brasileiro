"""Importa o CSV mensal “Relação Funcionário x Salário” exportado pelo portal da IPM."""

from __future__ import annotations

import csv
import io
import re
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

from . import comum
from .ipm_salario_base import UFS, valor_base


def valor_mensal(valor):
    if isinstance(valor, str):
        valor = valor.strip().removeprefix("R$").strip()
    return valor_base(valor)


def linha_mensal(orgao, competencia, fonte, hoje, nome, cargo, bruto, liquido):
    cargo = (cargo or "").strip()
    m = comum.mandato(cargo)
    if m and (m == "vereador") != (orgao["orgao"] == "camara"):
        return None
    nome = (nome or "").strip()
    if not nome or re.search(r"\d", nome):
        raise ValueError("nome inválido no relatório")
    bruto, liquido = valor_mensal(bruto), valor_mensal(liquido)
    if bruto is None and liquido is None:
        return None
    return {**{c: orgao[c] for c in ("ibge", "uf", "municipio", "orgao", "empresa")},
            "nome": nome, "cargo": cargo, "mandato": m or "", "competencia": competencia, "bruto": bruto,
            "liquido": liquido, "situacao": "", "fonte": fonte, "coletado_em": hoje}


def ler_exportacao(arquivo, orgao, competencia, fonte, hoje):
    if not re.fullmatch(r"[0-9]{4}-(?:0[1-9]|1[0-2])", competencia):
        raise ValueError("informe a competência no formato AAAA-MM")
    bruto = Path(arquivo).read_bytes()
    try:
        texto = bruto.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = bruto.decode("cp1252")
    leitor = csv.DictReader(io.StringIO(texto, newline=""), delimiter=";", strict=True)
    cab = {comum.sem_acento(c).strip(): c for c in leitor.fieldnames or []}
    if not {"CARGO", "NOME FUNCIONARIO"} <= cab.keys() or not {"SALARIO BRUTO", "SALARIO LIQUIDO"} & cab.keys():
        raise ValueError("o arquivo precisa do cabeçalho do relatório mensal, com nome, cargo e bruto ou líquido")
    linhas = []
    for r in leitor:
        if None in r or None in r.values():
            raise ValueError(f"linha {leitor.line_num} incompleta no CSV")
        try:
            linha = linha_mensal(orgao, competencia, fonte, hoje, r[cab["NOME FUNCIONARIO"]], r[cab["CARGO"]],
                                 r.get(cab.get("SALARIO BRUTO")), r.get(cab.get("SALARIO LIQUIDO")))
        except ValueError as exc:
            raise ValueError(f"linha {leitor.line_num}: {exc}") from exc
        if linha is not None:
            linhas.append(linha)
    if not linhas:
        raise ValueError("sem remuneração nominal do órgão no arquivo")
    return linhas


def importar(arquivo, ibge, tipo, competencia, fonte):
    mapa = [o for o in comum.ler_csv(comum.ORGAOS) if o["ibge"] == ibge and o["empresa"] == "ipm"]
    orgao = next((o for o in mapa if o["orgao"] == tipo), None)
    if not orgao:
        raise ValueError("órgão ausente do mapa da IPM")
    u = urlsplit(fonte)
    if (u.scheme != "https" or u.username or u.password or u.query or
            u.hostname not in {urlsplit(o[c]).hostname for o in mapa for c in ("link", "site")}):
        raise ValueError("use o link público do relatório no domínio do município, sem parâmetros de sessão")
    hoje = date.today().isoformat()
    dados = ler_exportacao(arquivo, orgao, competencia, fonte, hoje)
    return incorporar(dados, orgao, competencia, fonte, hoje)


def incorporar(dados, orgao, competencia, fonte, hoje):
    ibge, tipo = orgao["ibge"], orgao["orgao"]
    novas = {}
    demais = []
    for r in dados:
        if not r["mandato"]:
            demais.append(r)
            continue
        k = comum.so_letras(r["nome"]), r["mandato"]
        if k in novas:
            raise ValueError("mais de um vínculo para o mesmo eleito na exportação; confira os valores")
        novas[k] = r
    if demais:
        arq = comum.PASTA_DADOS / "ipm-servidores-mensal" / ibge / tipo / f"{competencia}.csv"
        presentes = {(r["nome"], r["cargo"]) for r in demais}
        anteriores = [r for r in comum.ler_csv(arq) if (r["nome"], r["cargo"]) not in presentes]
        comum.gravar_csv(arq, anteriores + demais, comum.CAMPOS)
    if not novas:
        return 0, len(demais)
    politicos, estado = comum.politicos_do_robo("ipm"), comum.estado_do_robo("ipm")
    # Pode ser uma exportação filtrada. Atualiza apenas as pessoas presentes na competência declarada.
    def mesmo_orgao(r):
        return r["ibge"] == ibge and r["orgao"] == tipo

    linhas = [r for r in comum.ler_csv(politicos)
              if not (mesmo_orgao(r) and r["competencia"] == competencia and
                      (comum.so_letras(r["nome"]), r["mandato"]) in novas)]
    linhas.extend(novas.values())
    linhas.sort(key=lambda r: (r["uf"], r["municipio"], r["orgao"], r["mandato"], r["nome"], r["competencia"]))
    estados = {comum.chave_orgao(r["uf"], r["municipio"], r["orgao"]): r for r in comum.ler_csv(estado)}
    k = comum.chave_orgao(orgao["uf"], orgao["municipio"], tipo)
    e = estados.setdefault(k, {c: orgao[c] for c in ("uf", "ibge", "municipio", "orgao", "empresa", "link")})
    do_orgao = [r for r in linhas if mesmo_orgao(r)]
    meses = {r["competencia"] for r in do_orgao}
    e.update(situacao="coletado", atualizado_em=hoje, erro="", ultimo_mes=max(meses | {e.get("ultimo_mes", "")}),
             linhas=len(do_orgao), meses_publicados=max(len(meses), int(e.get("meses_publicados") or 0)),
             cargos="; ".join(sorted({r["cargo"] for r in do_orgao})), consulta=fonte)
    comum.gravar_csv(politicos, linhas, comum.CAMPOS)
    comum.gravar_csv(estado, [estados[k] for k in sorted(estados)], comum.CAMPOS_ESTADO)
    return len(novas), len(demais)


def juntar_eleitos():
    """Reúne a folha dos órgãos do recorte original, inclusive quando o município muda de portal."""
    pasta = comum.PASTA_DADOS / "ipm-servidores-mensal"
    consultados = {(r["ibge"], r["orgao"]) for r in comum.ler_csv(pasta / "coleta.csv")}
    fontes = {}
    for o in comum.ler_csv(comum.ORGAOS):
        k = o["ibge"], o["orgao"]
        if o["uf"] in UFS and (o["empresa"] == "ipm" or k in consultados):
            fontes[k] = o["empresa"]
    linhas = []
    for empresa in sorted(set(fontes.values())):
        for r in comum.ler_csv(comum.politicos_do_robo(empresa)):
            if (fontes.get((r["ibge"], r["orgao"])) == empresa and r["mandato"] and r["nome"].strip()
                    and (r["bruto"] or r["liquido"])):
                linhas.append(r)
    linhas.sort(key=lambda r: (r["uf"], r["municipio"], r["orgao"], r["nome"], r["competencia"]))
    arquivo = pasta / "eleitos-pr-rs-mg.csv"
    comum.gravar_csv(arquivo, linhas, comum.CAMPOS)
    return arquivo
