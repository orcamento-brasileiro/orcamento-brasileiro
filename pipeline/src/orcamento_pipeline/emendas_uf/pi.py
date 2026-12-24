"""Piauí: a API da Controladoria (api.transparencia.pi.gov.br), sem chave. São duas bases:

- até 2025, uma linha por empenho, com o autor, o credor, a descrição e o pago. Não há o valor indicado: no lugar dele vai
  o empenhado. A cidade sai do credor ("MUNICÍPIO DE BATALHA") ou, se ele não diz, da descrição.
- de 2026 em diante, uma linha por indicação, com a localidade em texto livre e só o valor indicado; as canceladas e as
  que esperam análise ficam de fora.
"""

from __future__ import annotations

import re

from .. import emendas_estaduais as ee
from ..cidade_no_texto import cidade_da_coluna, cidade_no_texto

API = "https://api.transparencia.pi.gov.br/api/v1/emendas-estaduais/"
META = {"nome": "Piauí", "fonte": "Portal da Transparência do Piauí: emendas parlamentares estaduais", "url": "https://api.transparencia.pi.gov.br/docs/",
        "pago": True, "pix": True}
NOTA = ("Até 2025, o Piauí publica o que foi empenhado e pago, não o valor indicado; em 2026, só o indicado. A cidade foi tirada do "
        "texto de cada emenda, e as que não citam uma cidade só ficam no total do estado.")
APELIDOS: dict[str, str] = {
    "janaina-marques": "Janainna Marques",
    "flavio-nogueira-junior": "Flávio Júnior",
}
EMPRESA = re.compile(r"\b(LTDA|EIRELI|EIRELE|LIMITADA|S/?A|ME|EPP)\b")


def ler(forcar: bool, ibge_de) -> list[ee.Linha]:
    hoje = ee.dt.date.today().year
    saida = []
    for ano in range(ee.PRIMEIRO_ANO, 2026):
        url = f"{API}2025-e-anteriores/download/{ano}/?filetype=csv"
        for r in ee.ler_csv(ee.baixar(url, ee.PASTA / "PI" / f"{ano}.csv", forcar or ano >= hoje - 1), ";"):
            credor = re.sub(r"^\d+\s*-\s*", "", r["Credor"])
            pix = "TRANSFERÊNCIAS ESPECIAIS" in r["Ação"].upper()
            # Uma empresa contratada pelo estado (shows, obras) não é uma entidade da cidade: conta como gasto do estado.
            grupo = 0 if pix else 2 if EMPRESA.search(credor.upper()) else ee.grupo_pelo_nome(credor)
            saida.append(ee.Linha("PI", int(r["Exercício"]), re.sub(r"^\d+\s*-\s*", "", r["Autor da Emenda"]), False,
                                  cidade_no_texto(credor, "PI") or cidade_no_texto(r["Descrição"], "PI"), grupo,
                                  "Transferência especial" if pix else ee.area(r["Função"]), pix,
                                  ee.numero(r["Valor Empenhado (R$)"].replace(".", ",")), ee.numero(r["Valor Pago (R$)"].replace(".", ",")),
                                  "", ee.recebedor(r["Credor"]), ee.finalidade(r["Descrição"])))
    for ano in range(2026, hoje + 1):
        for r in ee.ler_csv(ee.baixar(f"{API}{ano}/download/?filetype=csv", ee.PASTA / "PI" / f"{ano}.csv", True), ";"):
            if r["Status"] not in ("Aprovada", "Atualizada"):
                continue
            pix = "especial" in r["Modalidade"].lower()
            grupo = 0 if pix or "Munic" in r["Modalidade"] else 1 if "OSC" in r["Modalidade"] else 2 if "Direta" in r["Modalidade"] else None
            saida.append(ee.Linha("PI", ano, r["Parlamentar"], False, cidade_da_coluna(r["Localidade Beneficiada"], "PI", ibge_de), grupo,
                                  "Transferência especial" if pix else "Não informado", pix,
                                  ee.numero(r["Valor da Emenda (R$)"].replace(".", ",")), None, r.get("Número da Emenda", ""),
                                  ee.recebedor(r.get("Beneficiário")), ee.finalidade(r.get("Objetivo"))))
    return saida
