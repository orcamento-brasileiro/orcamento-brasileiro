"""Paraíba: a API de dados abertos do estado (api.dados.pb.gov.br), sem chave.

Duas consultas por ano, ligadas pelo número da emenda: `listagem_emendas` (deputado, objeto e valor indicado) e
`execucao_emendas` (função, modalidade e valor pago). A cidade só aparece no texto do objeto ("Prefeitura Municipal de
Patos-PB"); quando a emenda mudou de destino, vale o texto da retificação.
Os pareceres da listagem têm nomes de servidores: o arquivo bruto guarda só os campos usados aqui.
"""

from __future__ import annotations

import json
from collections import defaultdict

from .. import emendas_estaduais as ee
from ..cidade_no_texto import cidade_no_texto

API = "https://api.dados.pb.gov.br/api/v1/orcamento/{}?ano={}&per_page=500&page={}"
META = {"nome": "Paraíba", "fonte": "Governo da Paraíba, dados abertos: listagem e execução das emendas parlamentares",
        "url": "https://api.dados.pb.gov.br/swagger/", "pago": True, "pix": True}
NOTA = ("A Paraíba não diz a cidade numa coluna: ela foi tirada do texto de cada emenda. As que não citam uma cidade só ficam no "
        "total do estado, fora das páginas das cidades. A transferência especial só existe a partir de 2026.")
APELIDOS: dict[str, str] = {
    "tovar-correia-lima": "Tovar",
    "dra-paula": "Dr. Paula",
    "joao-paulo-segundo": "João Paulo",
    "dra-jane-panta": "Dr. Jane Panta",
    "jane-panta": "Dr. Jane Panta",
    "eduardo-brito": "Dr. Eduardo Brito",
    "dr-taciano-diniz": "Taciano Diniz",
    "wallber-virgulino": "Wallber Virgolino",
    "athaide-mendes-pedrosa": "Branco Mendes",
    "sebastiao-gomes-pereira": "Tiao Gomes",
    "camila-araujo-toscano-moraes": "Camila Toscano",
    "francisca-gomes-araujo-motta": "Francisca Motta",
}
CAMPOS = {"listagem_emendas": ("ano", "emenda", "nomeDeputado", "tipo", "objeto", "retificacaoObjeto", "beneficiarioFinal", "valor"),
          "execucao_emendas": ("ano", "emenda", "nomeAutor", "funcao", "modalidadeAplicacao", "valorEmenda", "valorPago")}


def consulta(nome: str, ano: int, forcar: bool) -> list[dict]:
    destino = ee.PASTA / "PB" / f"{nome}-{ano}.json"
    if destino.exists() and not forcar:
        return json.loads(destino.read_text(encoding="utf-8"))
    linhas, pagina = [], 1
    bruto = ee.PASTA / "PB" / "_pagina.json"
    while True:
        d = json.loads(ee.baixar(API.format(nome, ano, pagina), bruto, True))
        linhas += [{k: r.get(k) for k in CAMPOS[nome]} for r in d["dados"]]
        if pagina >= d["paginacao"]["pages"]:
            break
        pagina += 1
    bruto.unlink()
    ee.guardar_json(linhas, destino)
    return linhas


def grupo(modalidade: str) -> int:
    m = (modalidade or "").upper()
    return 0 if "MUNIC" in m else 1 if "PRIVADAS" in m else 2


def cidade(r: dict) -> int | None:
    # A retificação troca o destino; se ela não cita cidade, vale o objeto original.
    for t in (r.get("retificacaoObjeto"), r.get("objeto"), r.get("beneficiarioFinal")):
        achada = cidade_no_texto(t or "", "PB")
        if achada:
            return achada
    return None


def ler(forcar: bool, ibge_de) -> list[ee.Linha]:
    hoje = ee.dt.date.today().year
    saida = []
    for ano in range(ee.PRIMEIRO_ANO, hoje + 1):
        novo = forcar or ano >= hoje - 1
        execucao: dict[str, list[dict]] = defaultdict(list)
        for r in consulta("execucao_emendas", ano, novo):
            execucao[r["emenda"]].append(r)
        listadas = set()
        for r in consulta("listagem_emendas", ano, novo):
            ex = execucao.get(r["emenda"], [])
            listadas.add(r["emenda"])
            pix = (r.get("tipo") or "").upper() == "ESPECIAL"
            maior = max(ex, key=lambda x: x["valorPago"] or 0, default=None)
            saida.append(ee.Linha("PB", ano, r["nomeDeputado"] or "", False, cidade(r),
                                  0 if pix else grupo(maior["modalidadeAplicacao"]) if maior else None,
                                  "Transferência especial" if pix else ee.area(maior["funcao"]) if maior else "Não informado", pix,
                                  r["valor"] or 0.0, sum(x["valorPago"] or 0 for x in ex), r["emenda"], ee.recebedor(r.get("beneficiarioFinal")),
                                  ee.finalidade(r.get("retificacaoObjeto") or r.get("objeto"))))
        # As poucas que só aparecem na execução entram sem a cidade.
        for emenda, ex in execucao.items():
            if emenda not in listadas:
                saida += [ee.Linha("PB", ano, r["nomeAutor"] or "", False, None, grupo(r["modalidadeAplicacao"]), ee.area(r["funcao"]), False,
                                   r["valorEmenda"] or 0.0, r["valorPago"] or 0.0) for r in ex]
    return saida
