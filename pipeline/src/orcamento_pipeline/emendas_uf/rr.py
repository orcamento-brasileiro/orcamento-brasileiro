"""Roraima: a planilha Google que o painel de emendas da Seplan-RR (emendas.seplan.net.br) publica em "Acessar Base de Dados".

- 2023 a 2025: a aba "MAPA EMENDAS GERAL", uma linha por empenho, com o valor da emenda já repartido entre as linhas.
- 2026 em diante: as abas "EMENDAS" (quem indicou) e "MOVIMENTAÇÕES" (para onde; vale a última versão de cada emenda). A
  planilha quase não traz os pagamentos desse ano, então o pago fica vazio e a página mostra o indicado.

A aba "PAGAMENTOS" tem o CPF ou o CNPJ de quem recebeu: não é lida.
"""

from __future__ import annotations

import io

import openpyxl

from .. import emendas_estaduais as ee
from ..cidade_no_texto import cidade_no_texto

URL = "https://docs.google.com/spreadsheets/d/18oIHhc-BPJ-YNLtT-TNwFlAxT7t4mZorfzXy5nbWkMU/export?format=xlsx"
META = {"nome": "Roraima", "fonte": "Secretaria de Planejamento de Roraima, painel e planilha das emendas parlamentares",
        "url": "https://emendas.seplan.net.br/", "pago": True, "pix": True}
NOTA = ("Em Roraima, a maior parte do dinheiro das emendas é da Comissão de Orçamento da Assembleia, não de um deputado. "
        "A planilha do estado ainda não traz o que foi pago em 2026; para esse ano, o valor é o indicado.")
APELIDOS: dict[str, str] = {
    "odilon-filho": "Odilon",
}

# O destino é o órgão do estado que executa; "OE" (operações especiais) são os repasses às prefeituras.
AREAS = {"SESAU": "Saúde", "SEED": "Educação", "UERR": "Educação", "IERR": "Educação", "SEINF": "Infraestrutura", "SECULT": "Cultura",
         "SETRABES": "Assistência social", "SEADI": "Agricultura", "ADERR": "Agricultura", "IATER": "Agricultura", "SEAPA": "Agricultura",
         "SESP": "Segurança pública", "PMRR": "Segurança pública", "PCRR": "Segurança pública", "CBMRR": "Segurança pública",
         "SEJUC": "Segurança pública", "DETRAN": "Transporte", "FEMARH": "Meio ambiente", "SETUR": "Turismo", "IDEFER": "Esporte e lazer"}


def tabela(wb, aba: str) -> list[dict]:
    linhas = wb[aba].iter_rows(values_only=True)
    cab = [str(x).strip() if x else "" for x in next(linhas)]
    return [dict(zip(cab, r)) for r in linhas if any(x is not None for x in r)]


def valor(x) -> float:
    return float(x) if isinstance(x, (int, float)) else ee.numero(x)


def linha(r: dict, ano: int, autor: str, coletiva: bool, indicado: float, pago: float | None, ibge_de) -> ee.Linha:
    regiao = str(r.get("REGIÃO DE PLANEJAMENTO") or "").strip()
    objeto = str(r.get("OBJETO DA EMENDA") or "")
    ibge = ibge_de(regiao, "RR") if regiao not in ("", "-", "Roraima") else cidade_no_texto(objeto, "RR")
    pix = "especial" in str(r.get("TIPO") or "").lower()
    destino = str(r.get("DESTINO") or "").strip().upper()
    # Natureza x.x.40/41: repasse a município; x.x.50: a entidade sem fins lucrativos.
    modalidade = str(r.get("NATUREZA DE DESPESA") or "").replace(" ", "").split(".")[2:3]
    grupo = 0 if pix or modalidade in (["40"], ["41"]) else 1 if modalidade == ["50"] else 2
    return ee.Linha("RR", ano, autor, coletiva, ibge, grupo, "Transferência especial" if pix else AREAS.get(destino, "Outros"), pix,
                    indicado, pago, str(r.get("EMENDA") or "").strip(), "", ee.finalidade(objeto))


def ler(forcar: bool, ibge_de) -> list[ee.Linha]:
    wb = openpyxl.load_workbook(io.BytesIO(ee.baixar(URL, ee.PASTA / "RR" / "base.xlsx", True)), read_only=True, data_only=True)
    saida = []
    for r in tabela(wb, "MAPA EMENDAS GERAL"):
        ano = int(valor(r.get("EXERCÍCIO")))
        if ano < ee.PRIMEIRO_ANO:
            continue
        saida.append(linha(r, ano, str(r.get("INDICAÇÃO") or "").strip(), r.get("AUTORIA") != "Individual",
                           valor(r.get("VALOR DA EMENDA")), valor(r.get("VALOR PAGO")), ibge_de))
    # "2026.001" → quem indicou
    donos = {str(r["EMENDA"]).strip(): r for r in tabela(wb, "EMENDAS") if r.get("INDICAÇÃO") and str(r.get("EMENDA") or "")[:2] == "20"}
    for r in tabela(wb, "MOVIMENTAÇÕES"):
        dono = donos.get(".".join(str(r.get("EMENDA") or "").split(".")[:2]))
        if not dono or valor(r.get("VERSÃO DA EMENDA")) != valor(r.get("ÚLTIMA VERSÃO DA EMENDA")):
            continue
        saida.append(linha(r, int(valor(r["EXERCÍCIO"])), str(dono["INDICAÇÃO"]).strip(), dono.get("AUTORIA") != "Individual",
                           valor(r.get("VALOR")), None, ibge_de))
    return saida
