"""Ceará: o painel da Assembleia com as emendas aprovadas na lei do orçamento (Power BI público), só do ano corrente.

O painel está na página "Transparência e Rastreabilidade de Emendas" da Assembleia e tem autor, número, ação e valor. Ele não diz o
ano nem guarda os anteriores: o que está lá hoje é o orçamento de 2026. Isso foi conferido em 24/12/2026 com o Diário Oficial de
30/12/2025 (235 de 237 ações com o mesmo valor) e com os convênios da API do estado (38 de 39 emendas de 2026). Quando a
Assembleia trocar o painel, a emenda de conferência some e a leitura para, em vez de pôr o ano errado: aí é conferir e mudar ANO.

A cidade sai do nome da ação ("Custeio Hospitalar para o município de Cariré").
O pago não entra. O Ceará Transparente, que diz a execução, responde com um desafio contra robôs. A API de dados abertos só mostra o
pago das emendas que viraram convênio, sem o deputado: são 39 das mais de 500 de 2026.
"""

from __future__ import annotations

import json

from .. import emendas_estaduais as ee
from .. import powerbi
from ..cidade_no_texto import cidade_no_texto

PAGINA = "https://transparencia.al.ce.gov.br/pagina/transparencia-e-rastreabilidade-de-emendas"
PAINEL = "ee36c7a0-1004-4de8-b6cf-2f7be247c6c6"
ANO = 2026
CONFERENCIA = ("0193", "Cariré")      # número e cidade de uma emenda que o estado confirma, num convênio, ser de 2026
META = {"nome": "Ceará", "fonte": "Assembleia Legislativa do Ceará: emendas aprovadas na lei do orçamento", "url": PAGINA, "pago": False, "pix": False}
NOTA = ("No Ceará só há dados de 2026, e o valor é o que o deputado indicou na lei do orçamento, não o que foi pago. O governo não é "
        "obrigado a pagar essas emendas. A cidade foi tirada do texto de cada emenda; as que não citam uma cidade ficam só no total do estado.")
# Carmelo Neto mudou o nome parlamentar em agosto de 2025; os outros dois são conhecidos pelos dois nomes (perfil na Assembleia).
APELIDOS = {"carmelo-bolsonaro": "Carmelo Neto", "julio-cesar-filho": "Julinho", "missias-dias": "Missias do Mst"}
COLUNAS = ["Autor", "Nº Emenda", "Caráter", "Ação Destino", "Dotação Destino", "Valor abs"]
# A função é a segunda parte da dotação: "24200014.10.302.…" é 10, saúde.
FUNCOES = {"02": "Justiça", "03": "Justiça", "04": "Administração", "06": "Segurança pública", "08": "Assistência social", "10": "Saúde",
           "11": "Trabalho", "12": "Educação", "13": "Cultura", "14": "Direitos da cidadania", "15": "Urbanismo", "16": "Habitação",
           "17": "Saneamento", "18": "Meio ambiente", "19": "Ciência e tecnologia", "20": "Agricultura", "21": "Organização agrária",
           "22": "Indústria", "23": "Comércio e serviços", "26": "Transporte", "27": "Esporte e lazer"}


def area(dotacao: str) -> str:
    partes = (dotacao or "").split(".")
    return FUNCOES.get(partes[1], "Não informado") if len(partes) > 1 else "Não informado"


def cidade(acao: str) -> int | None:
    """A cidade citada na ação; senão, a que vem sozinha depois da última barra ("Custeio da Saúde / Maranguape")."""
    achada = cidade_no_texto(acao, "CE")
    if achada or "/" not in acao:
        return achada
    return cidade_no_texto("município de " + acao.rsplit("/", 1)[1], "CE")


def conferir(linhas: list[dict]) -> None:
    numero, lugar = CONFERENCIA
    if not any(r["Nº Emenda"] == numero and lugar in (r["Ação Destino"] or "") for r in linhas):
        raise ValueError(f"CE: a emenda {numero} ({lugar}) saiu do painel; confira de que ano ele é antes de mudar ANO ({ANO})")


def ler(forcar: bool, ibge_de) -> list[ee.Linha]:
    destino = ee.PASTA / "CE" / f"{ANO}.json"
    if forcar or not destino.exists():
        linhas = powerbi.consultar(PAINEL, powerbi.modelo(PAINEL), "Emendas_Origem", COLUNAS)
        conferir(linhas)
        ee.guardar_json(linhas, destino)
    return [ee.Linha("CE", ANO, r["Autor"] or "", False, cidade(r["Ação Destino"] or ""), None, area(r["Dotação Destino"]), False,
                     ee.num(r["Valor abs"]), None, r["Nº Emenda"] or "", "", ee.finalidade(r["Ação Destino"])) for r in json.loads(destino.read_text(encoding="utf-8"))]
