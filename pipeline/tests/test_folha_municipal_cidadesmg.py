"""Testes do robô da cidadesmg, sem rede: um portal JSF falso com a aba "Agentes Políticos" no formato do real.

    uv run -q python -m unittest tests.test_folha_municipal_cidadesmg
"""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import cidadesmg

COLUNAS = ["Matricula", "Ano", "Mês", "Servidor", "Data Admissão", "Data Desligamento", "Cargo/Função", "Dpto",
           "Local", "Valor Bruto", "Valor Desconto", "Valor Liquido", "Ações"]


def _tabela(aba: str, linhas: list[list[str]], so_linhas=False, total: int | None = None) -> str:
    trs = "".join(
        f'<tr data-ri="{i}" class="ui-widget-content" role="row">'
        + "".join(f'<td role="gridcell" class="Wid20">{c}</td>' for c in r)
        + f'<td role="gridcell"><button id="tblLista{aba}:{i}:j_idt393" type="submit"><span>Visualizar</span></button>'
          f'<script id="x" type="text/javascript">$(function(){{PrimeFaces.cw("CommandButton","w",{{}});}});</script></td>'
          "</tr>" for i, r in enumerate(linhas))
    if so_linhas:
        return trs
    cab = "".join(f'<th id="tblLista{aba}:c{i}" class="ui-state-default" role="columnheader" aria-label="{c}" '
                  f'scope="col"><span class="ui-column-title">{c}</span></th>' for i, c in enumerate(COLUNAS))
    return (f'<div id="tblLista{aba}" class="ui-datatable"><table role="grid"><thead id="tblLista{aba}_head">'
            f'<tr role="row">{cab}</tr></thead><tbody id="tblLista{aba}_data">{trs}</tbody></table></div>'
            f'<script>PrimeFaces.cw("DataTable","widget_tblLista{aba}",{{id:"tblLista{aba}",'
            f'paginator:{{rows:10,rowCount:{len(linhas) if total is None else total},page:0}}}});</script>')


def _pagina(abas=("AgentesPoliticos",)) -> str:
    partes = []
    for i, aba in enumerate(abas):
        partes.append(
            f'<input id="ano{aba}_input" name="ano{aba}_input" type="text" value="2026" />'
            f'<button id="j_idt3{i}5" name="j_idt3{i}5" class="ui-button" onclick="PrimeFaces.ab({{s:&quot;j_idt3{i}5'
            f'&quot;,f:&quot;form1&quot;,u:&quot;ano{aba} panelExp2 tblLista{aba}&quot;}});return false;" '
            f'type="submit"><span>Pesquisar</span></button>' + _tabela(aba, []))
    return ('<html><head><title>Recursos Humanos</title></head><body>'
            '<form id="form1" name="form1" method="post" action="/portaltransparencia/publica/recursosHumanos/'
            'recursosHumanos.xhtml;jsessionid=abc.transp" enctype="application/x-www-form-urlencoded">'
            '<input type="hidden" name="form1" value="form1" />' + "".join(partes) +
            '<input type="hidden" name="javax.faces.ViewState" id="j_id1:javax.faces.ViewState:0" value="VS0" />'
            '</form></body></html>')


def _parcial(updates: dict[str, str]) -> bytes:
    corpo = "".join(f'<update id="{k}"><![CDATA[{v}]]></update>' for k, v in updates.items())
    return (f"<?xml version='1.0' encoding='UTF-8'?>\n<partial-response id=\"j_id1\"><changes>{corpo}"
            f'<update id="j_id1:javax.faces.ViewState:0"><![CDATA[VS1]]></update></changes></partial-response>').encode()


def _linha(ano, mes, nome, cargo, bruto, liquido, deslig=""):
    return ["0314", str(ano), str(mes), nome, "01/01/2025", deslig, cargo, "GABINETE", "GABINETE", bruto,
            "1,00", liquido]


class PortalFalso:
    """Responde como o portal: GET da página, a lista de anos, a escolha do ano, a pesquisa (mês 0) e a paginação.

    Como o real, ignora o ano digitado na pesquisa e usa o ano escolhido na lista (pelo código, 1 = mais novo).
    """

    def __init__(self, dados: dict[str, dict[int, list[list[str]]]], pagina: str | None = None, status=200):
        self.dados, self.pagina, self.status = dados, pagina, status
        self.pedidos: list[tuple[str, dict | None]] = []
        self.ano: dict[str, int] = {}
        self.anos = sorted({a for d in dados.values() for a in d} | {2027, 2023}, reverse=True)

    def chamar(self, url, corpo=None, cabecalhos=None):
        self.pedidos.append((url, corpo))
        if self.status != 200:
            return self.status, b"<title>Attention Required! | Cloudflare</title> Sorry, you have been blocked"
        if corpo is None:
            return 200, (self.pagina or _pagina(tuple(self.dados))).encode()
        assert ";jsessionid=abc.transp" in url, url
        assert corpo["javax.faces.ViewState"] in ("VS0", "VS1")
        fonte = corpo["javax.faces.source"]
        if fonte.startswith("tblLista"):  # paginação
            aba = fonte[len("tblLista"):]
            linhas = self.dados[aba].get(self.ano.get(aba, self.anos[0]), [])
            ini, n = int(corpo[f"{fonte}_first"]), int(corpo[f"{fonte}_rows"])
            return 200, _parcial({fonte: _tabela(aba, linhas[ini:ini + n], so_linhas=True)})
        if fonte.startswith("ano"):
            aba = fonte[len("ano"):]
            if f"{fonte}_query" in corpo:  # a lista de anos
                itens = "".join(f'<tr class="ui-autocomplete-item" data-item-value="{i + 1}" data-item-label="{a}">'
                                f"<td>{a}</td></tr>" for i, a in enumerate(self.anos))
                return 200, _parcial({fonte: f"<table><tbody>{itens}</tbody></table>"})
            assert corpo["javax.faces.behavior.event"] == "itemSelect"
            self.ano[aba] = self.anos[int(corpo[f"{fonte}_itemSelect"]) - 1]
            return 200, _parcial({fonte: ""})
        aba = next(a for a in self.dados if f"ano{a}_input" in corpo)
        assert corpo[f"mes{aba}_input"] == "0"
        linhas = self.dados[aba].get(self.ano.get(aba, self.anos[0]), [])
        return 200, _parcial({f"ano{aba}": "", f"tblLista{aba}": _tabela(aba, linhas[:10], total=len(linhas))})


ORGAO = {"ibge": "3106507", "uf": "MG", "municipio": "Berilo", "orgao": "prefeitura",
         "link": "https://pmberilo.cidadesmg.com.br/portaltransparencia/index.xhtml"}
HOJE = date(2026, 12, 4)


def _ano(ano, meses):
    out = []
    for m in meses:
        out += [_linha(ano, m, "FULANA DE TAL", "PREFEITO MUNICIPAL", "16.743,41", "12.435,63"),
                _linha(ano, m, "BELTRANO", "VICE PREFEITO", "6.697,94", "4.576,85"),
                _linha(ano, m, "SICRANO", "SECRETARIO MUNICIPAL", "4.185,85", "2.600,75"),
                _linha(ano, m, "SICRANA", "SECRETARIO DO PREFEITO", "4.000,00", "3.000,00")]
    return out


class Cidadesmg(unittest.TestCase):
    def test_endereco(self):
        self.assertEqual(cidadesmg.endereco("pmolhosdagua.cidadesmg.com.br"),
                         "https://pmolhosdagua.cidadesmg.com.br" + cidadesmg.CAMINHO_RH)
        self.assertEqual(cidadesmg.endereco("https://cmx.cidadesmg.com.br/portaltransparencia/publica/"
                                            "execucaoOrcamentaria/diarias/diarias.xhtml"),
                         "https://cmx.cidadesmg.com.br" + cidadesmg.CAMINHO_RH)
        with self.assertRaises(SemConsulta):
            cidadesmg.endereco("https://outro.com.br/x")

    def test_coleta_agentes_politicos(self):
        # 2026 com 11 meses (44 linhas: passa da página de 10 e pede a paginação), 2025 completa o 12º mês
        portal = PortalFalso({"AgentesPoliticos": {2026: _ano(2026, range(1, 12)), 2025: _ano(2025, range(1, 13))}})
        linhas, resumo = cidadesmg.coletar(ORGAO, 12, http=portal, hoje=HOJE)
        self.assertEqual(resumo, {"consulta": "agentes-politicos", "meses_publicados": 12, "ultimo_mes": "2026-11",
                                  "cargos": "PREFEITO MUNICIPAL; VICE PREFEITO"})
        self.assertEqual(len(linhas), 24)  # 12 meses x prefeito e vice; secretários de fora
        self.assertEqual(sorted({l.competencia for l in linhas})[0], "2025-12")
        p = next(l for l in linhas if l.mandato == "prefeito" and l.competencia == "2026-11")
        self.assertEqual((p.nome, p.cargo, p.bruto, p.liquido, p.empresa, p.ibge, p.situacao),
                         ("FULANA DE TAL", "PREFEITO MUNICIPAL", 16743.41, 12435.63, "cidadesmg", 3106507, ""))
        self.assertEqual(p.fonte, "https://pmberilo.cidadesmg.com.br" + cidadesmg.CAMINHO_RH)
        escolhas = [c["anoAgentesPoliticos_input"] for _, c in portal.pedidos
                    if c and c.get("javax.faces.behavior.event") == "itemSelect"]
        self.assertEqual(escolhas, ["2026", "2025"])  # 2027 (futuro) fica de fora; 2023 nem é pedido

    def test_desligado(self):
        portal = PortalFalso({"AgentesPoliticos": {2026: [
            _linha(2026, 3, "FULANO", "VEREADOR", "5.000,00", "4.000,00", "15/03/2026")]}})
        linhas, resumo = cidadesmg.coletar(ORGAO | {"orgao": "camara"}, 1, http=portal, hoje=HOJE)
        self.assertEqual([(l.mandato, l.situacao, l.competencia) for l in linhas],
                         [("vereador", "desligado em 15/03/2026", "2026-03")])

    def test_sem_eleitos_na_aba_usa_a_folha(self):
        portal = PortalFalso({
            "AgentesPoliticos": {2026: [_linha(2026, 5, "SICRANO", "SECRETARIO MUNICIPAL", "4,00", "3,00")]},
            "FolhaPagamento": {2026: [_linha(2026, 5, "FULANA", "VEREADORA PRESIDENTE", "8.000,00", "6.000,00"),
                                      _linha(2026, 5, "OUTRO", "ASSESSOR DE VEREADOR", "3.000,00", "2.500,00")]}})
        linhas, resumo = cidadesmg.coletar(ORGAO | {"orgao": "camara"}, 12, http=portal, hoje=HOJE)
        self.assertEqual(resumo["consulta"], "folha")
        self.assertEqual([(l.nome, l.mandato, l.bruto) for l in linhas], [("FULANA", "vereador", 8000.0)])

    def test_sem_eleitos(self):
        portal = PortalFalso({"AgentesPoliticos": {
            2026: [_linha(2026, 5, "SICRANO", "SECRETARIO MUNICIPAL", "4,00", "3,00")]}})
        linhas, resumo = cidadesmg.coletar(ORGAO, 12, http=portal, hoje=HOJE)
        self.assertEqual((linhas, resumo["cargos"], resumo["ultimo_mes"], resumo["meses_publicados"]),
                         ([], "", "", 1))

    def test_nenhum_ano_publicado(self):
        portal = PortalFalso({"AgentesPoliticos": {}})
        portal.anos = []
        with self.assertRaisesRegex(SemConsulta, "nenhum ano"):
            cidadesmg.coletar(ORGAO, 12, http=portal, hoje=HOJE)

    def test_bloqueio_da_cloudflare(self):
        with self.assertRaisesRegex(SemConsulta, "Cloudflare"):
            cidadesmg.coletar(ORGAO, 12, http=PortalFalso({}, status=403), hoje=HOJE)

    def test_pagina_sem_formulario(self):
        with self.assertRaises(SemConsulta):
            cidadesmg.coletar(ORGAO, 12, http=PortalFalso({}, pagina="<html>outro sistema</html>"), hoje=HOJE)

    def test_erro_do_jsf(self):
        with self.assertRaises(ConnectionError):
            cidadesmg.atualizacoes("<partial-response><error><error-name>ViewExpiredException</error-name>"
                                   "<error-message><![CDATA[view expirou]]></error-message></error></partial-response>")


if __name__ == "__main__":
    unittest.main()
