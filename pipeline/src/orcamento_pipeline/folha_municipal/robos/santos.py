"""Robô da Prefeitura de Santos (SP): não há consulta usável da folha nominal (olhado em 05/12/2026).

A página "Funcionários, Cargos & Salários" (www.santos.sp.gov.br/?q=content/transparencia-cargos-salarios) só aponta
para painéis QlikView anônimos em folha.santos.sp.gov.br (`QvAJAXZfc/opendoc.htm?document=TRANSPARENCIA - SERVIDORES.qvw
&sheet=FOLHA`, COMISSIONADOS, QUADRO...). O painel só se desenha com o cliente AJAX do QlikView (sessão e mensagens XML
por objeto da tela) e não tem arquivo nem API simples para exportar. O portal de dados abertos
(egov.santos.sp.gov.br/dadosabertos) não tem a folha, e o GeoSIAP que ele cita (geosiap.santos.sp.gov.br) não existe
mais no DNS. Por isso o órgão fica sem consulta. Se a Prefeitura publicar a folha em arquivo ou API, é aqui que entra.
A Câmara está no robô asp.
"""

from __future__ import annotations

from ..comum import SemConsulta

EMPRESAS = ("santos",)
MOTIVO = ("a folha da Prefeitura de Santos só está num painel QlikView (folha.santos.sp.gov.br), sem exportação "
          "simples nem API")


def coletar(orgao: dict, meses: int) -> tuple[list, dict]:
    raise SemConsulta(MOTIVO)
