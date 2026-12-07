"""Robô dos portais próprios de São Bernardo do Campo (SP): a Prefeitura e a Câmara.

Sem captcha nem login (achado em 05/12/2026).

Prefeitura: a página "Gastos com Pessoal" do site (www.saobernardo.sp.gov.br/web/transparencia/gastos-com-pessoal)
embute o sistema gcp.saobernardo.sp.gov.br/gastos-com-pessoal/, um formulário Spring:
- `GET relatorio`: o formulário, com a lista de competências ("202611" = Novembro/2026), o cookie da sessão e o
  `_csrf`;
- `GET cargos?ano=AAAA&mes=MM`: os nomes dos cargos do mês ("PREFEITO", "VICE PREFEITO", "SUBPREFEITO"...);
- `POST pesquisa` (codigoCompetencia, cargo, secretaria, nome, _csrf) guarda o filtro na sessão e redireciona para
  `pesquisa/1`; as outras páginas são `GET pesquisa/N` (25 por página, `totalDePaginas`). O filtro de cargo é por
  trecho: "PREFEITO" traz também assessores do prefeito e o subprefeito, que `comum.mandato` tira. Cada linha traz
  nome, CPF mascarado (não é lido), cargo, secretaria, salário mensal, retroativos, férias, 13º, outros, total
  bruto e líquido.
O bruto é o "Salário Mensal" (a remuneração do mês, sem retroativos, férias, 13º e outros). O líquido do portal é do
mês inteiro: quando há retroativo, férias ou 13º, fica vazio e a situação diz quanto.

Câmara: trp.camarasbc.sp.gov.br, o portal de transparência da Câmara, publica por mês a planilha "Cargos e Salários"
(PDF, Excel e CSV), uma lista de arquivos por ano:
- `POST exibe_anos_transparencia_adm.php` (idtipo_transparencia=1): os anos;
- `POST exibe_mes_transparencia_adm.php` (ano, idtipo_transparencia=1): os arquivos ("09-Setembro/2026 - Versao em
  CSV" -> arquivos/<hash>.csv);
- o CSV (latin-1, ";") tem seções (1. efetivos, 2. comissionados, 3. VEREADORES, 4. estagiários) com NOME, ADMISSÃO,
  CARGO/FUNÇÃO, LOTAÇÃO, TOTAL DE PAGAMENTOS, TOTAL DE DESCONTOS e LÍQUIDO RECEBIDO (a folha mensal) e, à parte,
  FÉRIAS, ADIANT. GRAT. NATAL, LICENÇA PRÊMIO e OBSERVAÇÃO (vai para a situação: "LICENÇA PARA INTERESSE
  PARTICULAR", e aí os valores vêm vazios). Sem CPF. O robô lê só o CSV, na memória, e guarda os vereadores.
"""

from __future__ import annotations

import csv
import io
import json
import re

from ..comum import SemConsulta, mandato
from ._mensal import Sessao, num, percorrer
from ._tabela import texto

EMPRESAS = ("saobernardo",)
GCP = "https://gcp.saobernardo.sp.gov.br/gastos-com-pessoal/"
FONTE_PREFEITURA = "https://www.saobernardo.sp.gov.br/web/transparencia/gastos-com-pessoal"
TRP = "https://trp.camarasbc.sp.gov.br/"
TIPO_CARGOS_E_SALARIOS = "1"


# --- Prefeitura ---

def csrf(pagina: str) -> str:
    m = re.search(r'name="_csrf"\s+value="([^"]+)"', pagina)
    return m.group(1) if m else ""


def competencias(pagina: str) -> set[str]:
    i = pagina.find('id="competencia"')
    return set(re.findall(r'<option value="(\d{6})"', pagina[i:pagina.find("</select>", i)] if i >= 0 else ""))


def total_paginas(pagina: str) -> int:
    m = re.search(r'id="totalDePaginas"\s+value="(\d+)"', pagina)
    return int(m.group(1)) if m else 1


def ler_prefeitura(pagina: str, ano: int, mes: int) -> list[dict]:
    out = []
    for tr in re.findall(r"<tr>(.*?)</tr>", pagina, re.S):
        c = {k: texto(v) for k, v in re.findall(r'<td[^>]*data-name="(\w+)"[^>]*>(.*?)</td>', tr, re.S)
             if k != "cpf"}   # o CPF (mascarado) nunca é lido
        if not c.get("nome") or c.get("ano") != str(ano) or int(c.get("mes") or 0) != mes:
            continue
        extras = sum(num(c.get(k)) or 0 for k in ("valorRetroativo", "valorFerias", "valor13Salario"))
        out.append({"nome": c["nome"], "cargo": c.get("cargo", ""), "bruto": num(c.get("valorSalario")),
                    "liquido": None if extras else num(c.get("valorLiquido")),
                    "situacao": (f"líquido com retroativos/férias/13º de R$ {extras:.2f}".replace(".", ",")
                                 if extras else "")})
    return out


def coletar_prefeitura(orgao: dict, meses: int, s: Sessao) -> tuple[list, dict]:
    pagina = s.texto(GCP + "relatorio")
    publicadas, token = competencias(pagina), csrf(pagina)
    if not publicadas:
        raise SemConsulta("o formulário de Gastos com Pessoal não tem competências")

    def buscar(ano: int, mes: int) -> list[dict]:
        nonlocal token
        comp = f"{ano}{mes:02d}"
        if comp not in publicadas:
            return []
        nomes = [c for c in json.loads(s.texto(f"{GCP}cargos?ano={ano}&mes={mes:02d}"))
                 if mandato(c) in ("prefeito", "vice-prefeito")]
        regs = []
        for cargo in nomes:
            p = s.texto(GCP + "pesquisa", {"codigoCompetencia": comp, "cargo": cargo, "secretaria": "", "nome": "",
                                           "_csrf": token})
            token = csrf(p) or token
            regs += ler_prefeitura(p, ano, mes)
            for n in range(2, total_paginas(p) + 1):
                regs += ler_prefeitura(s.texto(f"{GCP}pesquisa/{n}"), ano, mes)
        return regs

    return percorrer(orgao, "saobernardo", FONTE_PREFEITURA, meses, buscar)


# --- Câmara ---

def arquivos_csv(pagina: str) -> dict[tuple[int, int], str]:
    """{(ano, mês): caminho do CSV} da lista de arquivos de um ano (fica o primeiro de cada mês, o mais novo)."""
    out = {}
    for href, titulo in re.findall(r"href\s*=\s*'([^']+\.csv)'[^>]*title='([^']*)'", pagina, re.I):
        m = re.search(r"(\d{1,2})-\w+/(\d{4})\s+Versao em CSV", titulo, re.I)
        if m:
            out.setdefault((int(m.group(2)), int(m.group(1))), href)
    return out


def ler_camara(conteudo: bytes) -> list[dict]:
    try:
        txt = conteudo.decode("utf-8")
    except UnicodeDecodeError:
        txt = conteudo.decode("latin-1")
    out = []
    for c in csv.reader(io.StringIO(txt.lstrip("﻿")), delimiter=";"):
        if len(c) < 7 or not c[0].strip() or c[0].strip().upper() == "NOME":
            continue
        cargo = c[2].strip()
        if mandato(cargo) != "vereador":
            continue
        extras = sum(num(x) or 0 for x in c[7:9])   # férias e adiantamento do 13º, fora da folha mensal
        obs = [c[10].strip()] if len(c) > 10 and c[10].strip() else []   # "LICENÇA PARA INTERESSE PARTICULAR"
        if extras:
            obs.append(f"fora da folha: férias/13º de R$ {extras:.2f}".replace(".", ","))
        out.append({"nome": c[0].strip(), "cargo": cargo, "bruto": num(c[4]), "liquido": num(c[6]),
                    "situacao": "; ".join(obs)})
    return out


def coletar_camara(orgao: dict, meses: int, s: Sessao) -> tuple[list, dict]:
    form = {"idtipo_transparencia": TIPO_CARGOS_E_SALARIOS, "tipo_transparencia": "Cargos e Salários"}
    anos = sorted({int(a) for a in re.findall(r'ExibeTranspMesAdm\("(\d{4})"',
                                               s.texto(TRP + "exibe_anos_transparencia_adm.php", form))},
                  reverse=True)
    if not anos:
        raise SemConsulta("o portal da Câmara não lista anos de Cargos e Salários")
    lista: dict[tuple[int, int], str] = {}
    vistos: set[int] = set()

    def buscar(ano: int, mes: int) -> list[dict]:
        if ano not in anos:
            return []
        if ano not in vistos:
            vistos.add(ano)
            lista.update(arquivos_csv(s.texto(TRP + "exibe_mes_transparencia_adm.php", form | {"ano": str(ano)})))
        if (ano, mes) not in lista:
            return []
        st, _, corpo = s.pedir(TRP + lista[(ano, mes)])
        if st >= 400:
            raise ConnectionError(f"{TRP}{lista[(ano, mes)]}: {st}")
        return ler_camara(corpo)

    return percorrer(orgao, "saobernardo", TRP, meses, buscar)


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    s = s or Sessao(pausa=1.0, tempo=120)
    if orgao.get("orgao") == "camara":
        return coletar_camara(orgao, meses, s)
    return coletar_prefeitura(orgao, meses, s)
