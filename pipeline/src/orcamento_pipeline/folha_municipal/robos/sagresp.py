"""Robô da folha mensal dos municípios da Paraíba nos dados abertos do Sagres (TCE-PB).

O TCE-PB publica um ZIP por ano com a folha de todos os 223 municípios:
`https://download.tce.pb.gov.br/dados-abertos/dados-consolidados/servidores/servidores-<ano>.zip`. É o mesmo arquivo
que o `supersalarios_municipios` já lê para o teto do prefeito. (Há também um ZIP por município em
`dados-por-municipio/<código>/servidores/`, mas um arquivo só para o estado inteiro é mais gentil com o servidor.) O CSV
(separado por `;`) tem uma linha por vínculo e mês: `nome_municipio`, `codigo_unidade_gestora`,
`descricao_unidade_gestora`, `nome_servidor`, `tipo_cargo`, `descricao_cargo`, `valor_vantagem`, `ano_mes` (AAAAMM),
entre outras. O CPF (`cpf_cnpj`) existe na base, mas o robô lê o CSV por índice de coluna e nunca toca nele.

Prefeitura e Câmara estão no mesmo arquivo, em unidades gestoras diferentes: o código começa por 2 na Prefeitura
Municipal (201050 em Campina Grande) e por 1 na Câmara Municipal (101050). O robô só pega da Prefeitura o prefeito e o
vice e só da Câmara os vereadores.

O cargo é reconhecido pela `descricao_cargo` (`comum.mandato`), e não pelo `tipo_cargo`: em Campina Grande o prefeito e
o vice vêm como "Cargo Comissionado" até 08/2026, e em Pedro Régis os vereadores vêm como "Função de confiança"; já os
"Eletivos" das Prefeituras trazem também os conselheiros tutelares. Antes de `mandato`, a descrição passa por
`_cargo_pb`, que acerta as grafias do Sagres que o `mandato` não reconhece ("PREFEITOA", "VICEPREFEITOA",
"VICE PREFEIT0(A)", "P R E F E I T A", "V E R E A D O R", "VEREADORE (A)", "VERADOR PRESIDENTE"). Na Câmara, um cargo
"Eletivos" chamado só "PRESIDENTE" (ou "SUPLENTE DE VEREADOR EM EXERCICIO") também é vereador.

O Sagres traz um valor só por vínculo e mês (o total das vantagens), sem separar 13º/férias nem os descontos: ele é o
bruto do mês, o líquido fica vazio (`None`), e não se inventa. Quando a mesma pessoa aparece mais de uma vez no mês,
vale o maior valor (como o teto do supersalários).

O ZIP é grande (~85 MB por ano) e muda ao longo do mês; ele fica em `data/folha-municipal/sagres-pb/` (fora do git) e
é baixado de novo se tiver mais de 12 horas. Cada ZIP é lido uma vez por execução: na primeira consulta o robô guarda na
memória só as linhas de mandato do estado inteiro, e os outros órgãos usam esse índice.
"""

from __future__ import annotations

import csv
import io
import os
import re
import threading
import time
import unicodedata
import urllib.request
import zipfile
from datetime import date

from ..comum import PASTA_DADOS, Linha, SemConsulta, UA, mandato, sem_acento
from ._mensal import num

EMPRESAS = ("sagres-pb",)
EMPRESA = "sagres-pb"
URL = "https://download.tce.pb.gov.br/dados-abertos/dados-consolidados/servidores/servidores-{ano}.zip"
PASTA = PASTA_DADOS / "sagres-pb"
VALIDADE = 12 * 3600   # segundos: um ZIP mais velho que isso é baixado de novo
DO_ORGAO = {"prefeitura": {"prefeito", "vice-prefeito"}, "camara": {"vereador"}}
# 1º dígito do código da unidade gestora e começo da descrição de cada órgão
UG = {"camara": ("1", "CAMARA"), "prefeitura": ("2", "PREFEITURA")}
# Colunas que o robô lê. CPF/cnpj nunca entra (a leitura é por índice, não por DictReader).
COLUNAS = ("nome_municipio", "codigo_unidade_gestora", "descricao_unidade_gestora", "nome_servidor", "tipo_cargo",
           "descricao_cargo", "valor_vantagem", "ano_mes")

_TRAVA = threading.Lock()
# arquivo (caminho, mtime) -> {(município, órgão): [(competência, nome, cargo, tipo, bruto)]}
_INDICE: dict[tuple[str, float], dict[tuple[str, str], list[tuple[str, str, str, str, float]]]] = {}


def _chave(s: str) -> str:
    return re.sub(r"[^A-Z]", "", unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().upper())


def _cargo_pb(cargo: str) -> str:
    """A descrição do cargo com as grafias do Sagres acertadas para o `comum.mandato`."""
    c = sem_acento(re.sub(r"\s+", " ", cargo or "")).strip()
    c = re.sub(r"\b(?:[A-Z] ){3,}[A-Z]\b", lambda m: m.group(0).replace(" ", ""), c)   # "V E R E A D O R"
    c = re.sub(r"PREFEIT0", "PREFEITO", c)
    c = re.sub(r"\bVICE[\s\-]*(PREFEIT)", r"VICE-\1", c)
    c = re.sub(r"\bPREFEIT(?:OA|AO)\b", "PREFEITO", c)
    c = re.sub(r"\bVERE?ADORE?S?(?=\s|\(|$|PRESIDENTE)", "VEREADOR", c)
    c = re.sub(r"\bVEREADORPRESIDENTE\b", "VEREADOR PRESIDENTE", c)
    return c


def mandato_pb(cargo: str, tipo: str, orgao: str) -> str | None:
    """prefeito | vice-prefeito | vereador, ou None. `orgao` é "prefeitura" ou "camara" (a unidade gestora)."""
    c = _cargo_pb(cargo)
    m = mandato(c)
    if not m and orgao == "camara" and (tipo or "").strip() == "Eletivos":
        sem_codigo = re.sub(r"^\s*\d[\d\s\-]*-\s*", "", c)
        if re.match(r"(PRESIDENTE\b|SUPLENTE DE VEREADOR)", sem_codigo):
            m = "vereador"
    return m if m in DO_ORGAO.get(orgao, ()) else None


def _orgao_da_ug(codigo: str, descricao: str) -> str | None:
    d = sem_acento(descricao or "").strip()
    for orgao, (digito, inicio) in UG.items():
        if (codigo or "").strip().startswith(digito) and d.startswith(inicio):
            return orgao
    return None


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


def indexar(fonte) -> dict[tuple[str, str], list[tuple[str, str, str, str, float]]]:
    """As linhas de mandato de um CSV do Sagres (arquivo de texto aberto), por (município, órgão)."""
    leitor = csv.reader(fonte, delimiter=";")
    cab = next(leitor)
    i = {c: cab.index(c) for c in COLUNAS}
    vistos: dict[tuple[str, str, str], str | None] = {}
    out: dict[tuple[str, str], list[tuple[str, str, str, str, float]]] = {}
    for r in leitor:
        if len(r) < len(cab):
            continue
        orgao = _orgao_da_ug(r[i["codigo_unidade_gestora"]], r[i["descricao_unidade_gestora"]])
        if not orgao:
            continue
        cargo = re.sub(r"\s+", " ", r[i["descricao_cargo"]] or "").strip()
        tipo = (r[i["tipo_cargo"]] or "").strip()
        k = (cargo, tipo, orgao)
        if k not in vistos:
            vistos[k] = mandato_pb(cargo, tipo, orgao)
        if not vistos[k]:
            continue
        nome = re.sub(r"\s+", " ", r[i["nome_servidor"]] or "").strip()
        mes = (r[i["ano_mes"]] or "").strip()
        bruto = num(r[i["valor_vantagem"]])
        if not nome or len(mes) != 6 or not mes.isdigit() or not bruto or bruto <= 0:
            continue
        out.setdefault((_chave(r[i["nome_municipio"]]), orgao), []).append(
            (f"{mes[:4]}-{mes[4:]}", nome, cargo, tipo, bruto))
    return out


def _indice(ano: int):
    with _TRAVA:
        arq = _baixar(ano)
        chave = (str(arq), arq.stat().st_mtime)
        if chave not in _INDICE:
            with zipfile.ZipFile(arq) as z, z.open(z.namelist()[0]) as bruto:
                _INDICE[chave] = indexar(io.TextIOWrapper(bruto, encoding="utf-8-sig", errors="replace"))
        return _INDICE[chave]


def _anos(hoje: date, meses: int) -> list[int]:
    n = hoje.year * 12 + hoje.month - 1 - (meses - 1)
    return list(range(n // 12, hoje.year + 1))


def montar(orgao: dict, linhas, meses: int, hoje: date) -> tuple[list[Linha], dict]:
    """As `Linha`s dos últimos `meses` meses a partir das linhas de mandato do órgão (ver `indexar`)."""
    # (competência AAAA-MM) -> {(nome, cargo): (maior bruto, tipo)}
    por_mes: dict[str, dict[tuple[str, str], tuple[float, str]]] = {}
    for comp, nome, cargo, tipo, bruto in linhas:
        atual = por_mes.setdefault(comp, {}).get((nome, cargo))
        if atual is None or bruto > atual[0]:
            por_mes[comp][(nome, cargo)] = (bruto, tipo)
    if not por_mes:
        raise SemConsulta(f"o Sagres do TCE-PB não traz folha de eleitos para {orgao['municipio']} ({orgao['orgao']})")
    competencias = sorted(por_mes, reverse=True)[:meses]
    out: list[Linha] = []
    cargos: set[str] = set()
    for comp in competencias:
        for (nome, cargo), (bruto, tipo) in sorted(por_mes[comp].items()):
            cargos.add(cargo)
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa=EMPRESA,
                mandato=mandato_pb(cargo, tipo, orgao["orgao"]), nome=nome, cargo=cargo, competencia=comp,
                bruto=bruto, liquido=None, situacao=tipo, fonte=URL.format(ano=int(comp[:4])),
                coletado_em=hoje.isoformat()))
    return out, {"consulta": f"Sagres/TCE-PB, dados abertos: {URL.format(ano=int(competencias[0][:4]))}",
                 "ultimo_mes": competencias[0], "meses_publicados": len(competencias),
                 "cargos": "; ".join(sorted(cargos))}


def coletar(orgao: dict, meses: int, hoje: date | None = None) -> tuple[list[Linha], dict]:
    hoje = hoje or date.today()
    if orgao["orgao"] not in DO_ORGAO:
        raise SemConsulta(f"órgão {orgao['orgao']} não está no Sagres")
    chave = (_chave(orgao["municipio"]), orgao["orgao"])
    linhas = []
    for ano in _anos(hoje, max(meses, 1)):
        linhas += _indice(ano).get(chave, [])
    return montar(orgao, linhas, max(meses, 1), hoje)
