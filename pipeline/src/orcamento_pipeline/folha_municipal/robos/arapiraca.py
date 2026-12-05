"""Robô dos portais próprios da Prefeitura e da Câmara de Arapiraca (AL).

Prefeitura (transparencia.arapiraca.al.gov.br, Laravel, feito pela GTINFO da prefeitura), sem captcha nem login:
- `GET /servidores?nome=<nome>`: a lista de servidores com aquele nome (entidade, nome, CPF mascarado, matrícula e
  o link `/servidores/<id>/<id>`). A busca não filtra por cargo nem por mês;
- `GET /servidores/<id>/<id>/exportar/csv?exercicio=<ano>`: o ano inteiro do servidor, uma linha por mês e folha:
  Servidor, CPF, Matrícula, Competência ("07/2026"), Cargo, Lotação, Vínculo, Jornada, Afastamento, Salário Base,
  Salário Bruto, IRRF, Previdência, Outros Descontos, Total de Descontos, Salário Líquido (números como "2967.3").
  Em dezembro vêm duas linhas: a do 13º tem Salário Base 0 e fica de fora.
O robô procura o nome de cada prefeito e vice eleito em 2024 (comum.eleitos_2024, arquivo do TSE), abre os
servidores com o nome idêntico e fica com os meses em que o cargo é de mandato (comum.mandato). A coluna CPF do CSV
nunca é lida. Em 12/2026 a prefeitura publicava até 07/2026.

Câmara (transparencia.arapiraca.al.leg.br/servidores.php?sec=remuneracao): a página "Remuneração Nominal" tem
filtros e exportação (`&export=json`), mas em 12/2026 não tinha nenhum registro (servidores, estagiários e
terceirizados: 0). O robô pergunta à exportação do ano atual e do anterior: vazia, o órgão fica sem consulta; se
um dia vier com dados, o robô para com erro, para que alguém escreva a leitura.
"""

from __future__ import annotations

import csv
import io
import json
import re
import urllib.parse
from datetime import date

from ..comum import SemConsulta, eleitos_2024, so_letras
from ._mensal import Sessao, percorrer

EMPRESAS = ("arapiraca",)
PREFEITURA = "https://transparencia.arapiraca.al.gov.br/servidores"
CAMARA = "https://transparencia.arapiraca.al.leg.br/servidores.php"


def servidores(pagina: str) -> list[tuple[str, str]]:
    """[(nome, caminho /servidores/<id>/<id>)] da tabela da lista."""
    out = []
    for linha in re.findall(r"<tr data-grid-row>(.*?)</tr>", pagina, re.S):
        cel = [re.sub(r"<[^>]+>|\s+", " ", c).strip() for c in re.findall(r"<td[^>]*>(.*?)</td>", linha, re.S)]
        m = re.search(r'/servidores/(\d+/\d+)"', linha)
        if len(cel) >= 2 and m:
            out.append((cel[1], m.group(1)))
    return out


def _num(v) -> float | None:
    try:
        return float(str(v).strip())
    except ValueError:
        return None


def ler_csv(texto: str) -> list[dict]:
    """Uma linha por mês da folha mensal (a do 13º, com Salário Base 0, fica de fora)."""
    texto = texto.lstrip("﻿")
    sep = ";" if texto.split("\n", 1)[0].count(";") > texto.split("\n", 1)[0].count(",") else ","
    por_mes: dict[tuple[int, int], dict] = {}
    for r in csv.DictReader(io.StringIO(texto), delimiter=sep):
        m = re.fullmatch(r"(\d{2})/(\d{4})", str(r.get("Competência") or "").strip())
        if not m:
            continue
        chave = (int(m.group(2)), int(m.group(1)))
        base = _num(r.get("Salário Base")) or 0.0
        linha = {"ano": chave[0], "mes": chave[1], "nome": r.get("Servidor"), "cargo": r.get("Cargo"),
                 "bruto": _num(r.get("Salário Bruto")), "liquido": _num(r.get("Salário Líquido")),
                 "situacao": r.get("Vínculo") or "", "_base": base}
        if chave not in por_mes or (por_mes[chave]["_base"] <= 0 < base):
            por_mes[chave] = linha
    return [{k: v for k, v in x.items() if k != "_base"} for x in por_mes.values() if x["_base"] > 0]


def coletar_prefeitura(orgao: dict, meses: int, s: Sessao, hoje: date | None,
                       eleitos: list[tuple[str, str]] | None) -> tuple[list, dict]:
    eleitos = eleitos if eleitos is not None else eleitos_2024(orgao["uf"], orgao["municipio"])
    nomes = sorted({n for c, n in eleitos if c in ("PREFEITO", "VICE-PREFEITO")})
    if not nomes:
        raise SemConsulta("a busca do portal é só por nome, e não há a lista de eleitos do TSE")
    caminhos = []
    for n in nomes:
        pagina = s.texto(PREFEITURA + "?" + urllib.parse.urlencode({"nome": n}))
        caminhos += [c for nome, c in servidores(pagina) if so_letras(nome) == so_letras(n)]
    por_ano: dict[int, list[dict]] = {}

    def buscar(ano: int, mes: int) -> list[dict]:
        if ano not in por_ano:
            por_ano[ano] = []
            for c in dict.fromkeys(caminhos):
                por_ano[ano] += ler_csv(s.texto(f"{PREFEITURA}/{c}/exportar/csv?exercicio={ano}"))
        return [r for r in por_ano[ano] if r["mes"] == mes]

    return percorrer(orgao, "arapiraca", PREFEITURA + " (busca pelo nome dos eleitos de 2024)", meses, buscar,
                     hoje=hoje)


def coletar_camara(s: Sessao, hoje: date | None) -> tuple[list, dict]:
    hoje = hoje or date.today()
    for ano in (hoje.year, hoje.year - 1):
        dados = json.loads(s.texto(CAMARA + f"?sec=remuneracao&ano={ano}&export=json") or "[]")
        if dados:
            raise RuntimeError("a Câmara de Arapiraca começou a publicar a remuneração nominal: falta escrever "
                               "a leitura da exportação JSON")
    raise SemConsulta("a página de remuneração nominal da Câmara (transparencia.arapiraca.al.leg.br) não tem "
                      f"nenhum registro em {hoje.year - 1} e {hoje.year}")


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None,
            eleitos: list[tuple[str, str]] | None = None) -> tuple[list, dict]:
    s = s or Sessao()
    if orgao.get("orgao") == "camara":
        return coletar_camara(s, hoje)
    return coletar_prefeitura(orgao, meses, s, hoje, eleitos)
