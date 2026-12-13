"""Folha dos demais servidores de um município que publica fichas financeiras na Elotech."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import date
from urllib.parse import urlencode

from . import comum
from .robos import elotech


def linhas_mensais(orgao, pessoa, detalhe, desde, ate, fonte, hoje):
    cargo = (pessoa.get("descricaoCargo") or "").strip()
    nome = (pessoa.get("nome") or "").strip()
    if not nome or re.search(r"\d", nome) or not cargo:
        raise ValueError("ficha sem nome ou cargo válido")
    dados = detalhe.get("dadosFinanceiros")
    if not isinstance(dados, list):
        raise ValueError("ficha sem a tabela financeira")
    linhas = []
    for (ano, mes), (bruto, desconto, _) in elotech.por_mes(dados).items():
        competencia = f"{ano}-{mes:02d}"
        if desde <= competencia <= ate and bruto:
            linhas.append({**{c: orgao[c] for c in ("ibge", "uf", "municipio", "orgao", "empresa")},
                           "mandato": "", "nome": nome, "cargo": cargo, "competencia": competencia,
                           "bruto": f"{bruto:.2f}", "liquido": f"{bruto - desconto:.2f}",
                           "situacao": detalhe.get("situacao") or pessoa.get("situacao") or "",
                           "fonte": fonte, "coletado_em": hoje})
    return linhas


def consultar_ano(e, orgao, ent, ano, desde, ate, hoje, db, pasta=None):
    fonte = f"{e.base}/portaltransparencia/{ent}/servidores"
    pagina, total, vistos = 0, None, set()
    incompletas = 0
    while True:
        params = {"entidade": ent, "exercicio": ano, "estagioVigente": "true", "admissaoExcepcional": "false",
                  "size": elotech.POR_PAGINA, "page": pagina, "sort": "matricula,asc"}
        r = e.api("/servidores?" + urlencode(params), ent, ano)
        if total is None:
            total = r["totalElements"]
            print(orgao["orgao"], ano, total, "vínculos no cadastro", flush=True)
        if r.get("number") != pagina or r["totalElements"] != total or (not r["content"] and total):
            raise ValueError("paginação do cadastro mudou durante a consulta")
        for pessoa in r["content"]:
            # A lista anual inclui vínculos desligados. A remuneração vem do detalhe, exercício a exercício.
            ids = [pessoa.get(c) for c in ("vinculo", "matricula", "entidade")]
            if ids[1] is None:
                incompletas += 1
                continue
            chave = hashlib.sha256(json.dumps(ids).encode()).hexdigest()
            if chave in vistos:
                continue
            vistos.add(chave)
            if elotech.mandato_do_cargo(pessoa.get("descricaoCargo"), orgao["orgao"]):
                continue
            if db.execute("SELECT 1 FROM fichas WHERE ent=? AND ano=? AND chave=?", (fonte, ano, chave)).fetchone():
                continue
            detalhe = e.detalhe(ent, ano, pessoa)
            if detalhe is None:
                incompletas += 1
                continue
            try:
                linhas = linhas_mensais(orgao, pessoa, detalhe, max(desde, f"{ano}-01"), min(ate, f"{ano}-12"),
                                        fonte, hoje)
            except ValueError:
                incompletas += 1
                continue
            with db:
                db.execute("INSERT INTO fichas VALUES (?,?,?,?)",
                           (fonte, ano, chave, json.dumps(linhas, ensure_ascii=False)))
        if pasta is not None:
            gravar_resultado(pasta, db)
        print(orgao["orgao"], ano, len(vistos), "de", total, flush=True)
        if r["last"]:
            break
        pagina += 1
    if len(vistos) != total or incompletas:
        raise ValueError(f"{len(vistos)} vínculos distintos para {total} anunciados e {incompletas} fichas incompletas")


def gravar_resultado(pasta, db):
    linhas = []
    for (dados,) in db.execute("SELECT linhas FROM fichas ORDER BY ent, ano, chave"):
        linhas.extend(json.loads(dados))
    linhas.sort(key=lambda r: (r["orgao"], r["nome"], r["cargo"], r["competencia"]))
    arquivo = pasta / "servidores.csv"
    comum.gravar_csv(arquivo, linhas, comum.CAMPOS)
    return arquivo


def coletar(ibge, desde, ate):
    if not all(re.fullmatch(r"\d{4}-(?:0[1-9]|1[0-2])", s) for s in (desde, ate)) or desde > ate:
        raise ValueError("informe um intervalo válido de competências AAAA-MM")
    orgaos = [o for o in comum.ler_csv(comum.ORGAOS) if o["ibge"] == ibge and o["empresa"] == "elotech"]
    if not orgaos:
        raise ValueError("município sem órgão Elotech no mapa")
    hoje = date.today().isoformat()
    pasta = comum.PASTA_DADOS / "elotech-servidores-mensal" / ibge / f"{desde}_{ate}" / hoje
    falhas = []
    estados = []
    campos_estado = ["orgao", "ano", "situacao", "detalhe", "fonte", "consultado_em"]
    with comum.trava_gravacao(pasta, ".lock"):
        db = sqlite3.connect(pasta / ".progresso.sqlite")
        try:
            db.execute("CREATE TABLE IF NOT EXISTS fichas (ent TEXT, ano INTEGER, chave TEXT, linhas TEXT, "
                       "PRIMARY KEY(ent,ano,chave))")
            for o in sorted(orgaos, key=lambda o: o["orgao"]):
                base, do_link = elotech.ler_link(o["link"])
                e = elotech.Elotech(base)
                ent = elotech.escolher_entidade(e.entidades(), o["orgao"], do_link)
                for ano in range(int(ate[:4]), int(desde[:4]) - 1, -1):
                    est = {"orgao": o["orgao"], "ano": ano, "situacao": "em-coleta", "detalhe": "",
                           "fonte": f"{base}/portaltransparencia/{ent}/servidores", "consultado_em": hoje}
                    estados.append(est)
                    comum.gravar_csv(pasta / "estado.csv", estados, campos_estado)
                    try:
                        consultar_ano(e, o, ent, ano, desde, ate, hoje, db, pasta)
                        est["situacao"] = "coletado"
                    except (OSError, ValueError, KeyError, comum.SemConsulta) as exc:
                        # Erros HTTP podem incluir o caminho da ficha individual.
                        motivo = str(exc) if isinstance(exc, ValueError) else type(exc).__name__
                        est.update(situacao="parcial", detalhe=motivo)
                        falhas.append(f"{o['orgao']} {ano}: {motivo}")
                        print(falhas[-1], flush=True)
                    finally:
                        comum.gravar_csv(pasta / "estado.csv", estados, campos_estado)
                        arquivo = gravar_resultado(pasta, db)
        finally:
            db.close()
    if falhas:
        raise RuntimeError(f"coleta parcial em {arquivo}: " + " / ".join(falhas))
    return arquivo
