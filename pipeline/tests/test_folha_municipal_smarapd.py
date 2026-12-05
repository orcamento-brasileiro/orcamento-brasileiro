"""Testes do robô da SMARapd, sem rede: um portal falso que responde como o `paiportalserver` de verdade.

    uv run -q python -m unittest tests.test_folha_municipal_smarapd
"""

from __future__ import annotations

import json
import unittest
from unittest import mock
import uuid

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import smarapd as sm

MENU = [
    {"Titulo": "Sobre o portal", "SubItens": [{"Titulo": "Início", "URI": "/fixo/portal/inicio", "SubItens": []}]},
    {"Titulo": "Pessoal", "SubItens": [
        {"Titulo": "Pagamento de Estagiários", "URI": "/dinamico/servidor/pagestagio", "SubItens": []},
        {"Titulo": "Receita Capitalㅤ", "URI": "/dinamico/folha_pagamento_detalhes/ReceitaCapital",
         "SubItens": []},
        {"Titulo": "Pagamentos a Servidoresㅤ", "URI": "/dinamico/cargos_e_salarios/pagamentoservidores",
         "SubItens": []},
        {"Titulo": "Subsídios dos Vereadores", "URI": "/dinamico/subsidio_vereadores/subsidiosvereadores",
         "SubItens": []},
    ]},
]

COLUNAS = {
    ("cargos_e_salarios", "pagamentoservidores"): [
        {"NomeColuna": "Exercício", "FonteDados": "Exercicio"}, {"NomeColuna": "Mês", "FonteDados": "Mes"},
        {"NomeColuna": "Nome", "FonteDados": "Nome"}, {"NomeColuna": "Matrícula", "FonteDados": "Matricula"},
        {"NomeColuna": "Cargo", "FonteDados": "Cargo"}, {"NomeColuna": "Tipo da Folha", "FonteDados": "TipoFolha"},
        {"NomeColuna": "Salário Base", "FonteDados": "SalarioBase"},
        {"NomeColuna": "Total de Vencimentos", "FonteDados": "TotalVencimentos"},
        {"NomeColuna": "Valor Líquido", "FonteDados": "SalarioLiquido"},
        {"FonteDados": "ID", "OcultoGridPortal": True}],
    ("subsidio_vereadores", "subsidiosvereadores"): [
        {"NomeColuna": "Nome", "FonteDados": "Nome"}, {"NomeColuna": "Vencimentos", "FonteDados": "VencimentosBruto"},
        {"NomeColuna": "Descontos", "FonteDados": "Descontos"},
        {"NomeColuna": "Vencimentos (LIQUIDO)", "FonteDados": "VencimentosLiq"}],
    ("servidor", "pagestagio"): [{"NomeColuna": "Nome", "FonteDados": "Nome"},
                                 {"NomeColuna": "Cargo", "FonteDados": "Cargo"}],
}


def _r(nome, cargo, folha, bruto, liquido):
    return {"Nome": nome, "Matricula": 1, "Cargo": cargo, "TipoFolha": folha, "SalarioBase": bruto,
            "TotalVencimentos": bruto, "SalarioLiquido": liquido}


# (ano, mês) -> linhas da folha de pagamentoservidores
FOLHA = {
    (2026, 12): [_r("ANA SERVIDORA", "AJUDANTE GERAL", "Adiantamento 13º Salário", "1.000,00", "900,00"),
                 _r("MARCELO PREFEITO", "** PREFEITO", "Adiantamento 13º Salário", "17.000,00", "12.000,00")],
    (2026, 11): [_r("ANA SERVIDORA", "AJUDANTE GERAL", "Folha Mensal", "3.309,97", "2.494,88"),
                 _r("MARCELO PREFEITO", "** PREFEITO", "Folha Mensal", "34.250,12", "21.521,90"),
                 _r("MARCELO PREFEITO", "** PREFEITO", "Férias", "11.000,00", "8.000,00"),
                 _r("DOUGLAS VICE", "VPP-001 VICE-PREFEIT", "Folha Mensal", "21.495,09", "15.776,32"),
                 _r("ROMULO ASSESSOR", "ASSESSOR ESPECIAL GABINETE DO PREFEITO", "Folha Mensal", "11.012,18",
                    "4.482,58"),
                 _r("CHEFE", "215 ASSESSOR DO PREFEITO", "Folha Mensal", "12.454,04", "9.963,23")],
    (2026, 10): [_r("MARCELO PREFEITO", "** PREFEITO", "Folha Mensal", "34.250,12", "21.521,90"),
                 _r("DOUGLAS VICE", "VPP-001 VICE-PREFEIT", "Folha Mensal", "21.495,09", "15.776,32")],
}
SUBSIDIOS = {(2026, 11): [{"Nome": "CICERO VEREADOR", "VencimentosBruto": "8.142,00", "Descontos": "2.012,82",
                           "VencimentosLiq": "6.129,18"}],
             (2026, 10): [{"Nome": "CICERO VEREADOR", "VencimentosBruto": "8.142,00", "Descontos": "2.012,82",
                           "VencimentosLiq": "6.129,18"}]}
MESES = {m: i + 1 for i, m in enumerate(sm.MESES)}


class PortalFalso(sm.Smarapd):
    """Responde às chamadas do paiportalserver: menu, colunas, anos, e a busca paginada com filtro "contém"."""

    def __init__(self, exercicios=({"Exercicio": 2026, "UltimoMes": 12},), por_pagina=2, menu=MENU):
        super().__init__("https://transparencia-teste.smarapd.com.br")
        self.exercicios, self.por_pagina, self._menu, self.pedidos = list(exercicios), por_pagina, menu, []

    def api(self, caminho, corpo=None):
        self.pedidos.append((caminho, corpo))
        if caminho == "MenuPortal":
            return self._menu
        if caminho.startswith("modulovisao/") and caminho.endswith("/configuracao"):
            _, mod, vis, _ = caminho.split("/")
            if (mod, vis) not in COLUNAS:
                raise ConnectionError("404")
            return {"VisaoColunas": COLUNAS[(mod, vis)]}
        if caminho.startswith("modulo/"):
            return {"Exercicios": self.exercicios,
                    "Periodicidades": [{"Id": "MENSAL"}, {"Id": "ANUAL"}]}
        if caminho == "modulovisao/filter":
            return self.filtrar(corpo)
        raise AssertionError(caminho)

    def filtrar(self, corpo):
        chave = (corpo["Exercicio"], MESES[corpo["Periodo"]])
        base = SUBSIDIOS if corpo["ChaveModulo"] == "subsidio_vereadores" else FOLHA
        linhas = base.get(chave, [])
        campos = [f["Campo"] for f in corpo["Filtros"]]
        if len(campos) != len(set(campos)):
            raise ConnectionError("500")   # o portal de verdade não aceita dois filtros no mesmo campo
        for f in corpo["Filtros"]:
            linhas = [r for r in linhas if f["Valor"].upper() in str(r.get(f["Campo"]) or "").upper()]
        # o portal manda um Id novo a cada resposta
        linhas = [r | {"Id": str(uuid.uuid4())} for r in linhas]
        n = corpo["QuantidadeRegistros"]
        n = min(n, self.por_pagina)
        p = corpo["Pagina"]
        return {"QuantidadeRegistros": len(linhas), "QuantidadePaginas": -(-len(linhas) // n),
                "Valores": linhas[(p - 1) * n:p * n]}


ORGAO = {"ibge": "3506359", "uf": "SP", "municipio": "Bertioga", "orgao": "prefeitura", "empresa": "smarapd",
         "link": "https://transparencia-teste.smarapd.com.br/#/dinamico/cargos_e_salarios/pagamentoservidores"
                 "?periodicidade=MENSAL&periodo=ABRIL&exercicio=2026"}


class TesteSmarapd(unittest.TestCase):
    def test_coleta_prefeito_e_vice(self):
        p = PortalFalso()
        linhas, resumo = sm.coletar(ORGAO, 12, p)
        por = {(x.competencia, x.mandato): x for x in linhas}
        self.assertEqual(len(linhas), 4)   # nov e out, prefeito e vice; assessores e férias fora
        pref = por[("2026-11", "prefeito")]
        self.assertEqual((pref.nome, pref.cargo, pref.bruto, pref.liquido), ("MARCELO PREFEITO", "** PREFEITO",
                                                                             34250.12, 21521.90))
        self.assertEqual(pref.situacao, "Folha Mensal")
        self.assertEqual(pref.fonte, "https://transparencia-teste.smarapd.com.br/#/dinamico/cargos_e_salarios/"
                                     "pagamentoservidores")
        self.assertEqual(por[("2026-10", "vice-prefeito")].cargo, "VPP-001 VICE-PREFEIT")
        # dezembro só tem o adiantamento do 13º: não conta como mês publicado
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["meses_publicados"], 2)
        self.assertEqual(resumo["cargos"], "** PREFEITO; VPP-001 VICE-PREFEIT")
        self.assertIn("2 linhas de 13º", resumo["consulta"])

    def test_a_mesma_linha_achada_por_duas_palavras_entra_uma_vez(self):
        FOLHA[(2026, 9)] = [_r("ISRAEL PRESIDENTE", "VEREADOR PRESIDENTE", "Folha Mensal", "12.900,00", "9.597,02")]
        try:
            linhas, _ = sm.coletar(ORGAO | {"orgao": "camara"}, 12, PortalFalso())
        finally:
            del FOLHA[(2026, 9)]
        self.assertEqual([x.nome for x in linhas if x.competencia == "2026-09"], ["ISRAEL PRESIDENTE"])

    def test_meses_limitados(self):
        linhas, resumo = sm.coletar(ORGAO, 1, PortalFalso())
        self.assertEqual({x.competencia for x in linhas}, {"2026-11"})
        self.assertEqual(resumo["meses_publicados"], 1)

    def test_filtro_por_cargo_uma_palavra_por_busca(self):
        p = PortalFalso()
        sm.coletar(ORGAO, 1, p)
        buscas = [c for k, c in p.pedidos if k == "modulovisao/filter" and c["Filtros"]]
        self.assertTrue(buscas)
        self.assertTrue(all(len(c["Filtros"]) == 1 and c["Filtros"][0]["Campo"] == "Cargo" for c in buscas))
        self.assertEqual({c["Filtros"][0]["Valor"] for c in buscas}, set(sm.PALAVRAS))
        self.assertIn("PREF", sm.PALAVRAS)

    def test_camara_com_consulta_so_de_vereadores(self):
        orgao = ORGAO | {"orgao": "camara", "link": "https://transparencia-teste.smarapd.com.br/#/"}
        menu = [{"Titulo": "Pessoal", "SubItens": [
            {"Titulo": "Subsídios dos Vereadores", "URI": "/dinamico/subsidio_vereadores/subsidiosvereadores",
             "SubItens": []}]}]
        linhas, resumo = sm.coletar(orgao, 12, PortalFalso(menu=menu))
        self.assertEqual([(x.competencia, x.cargo, x.bruto, x.liquido) for x in linhas],
                         [("2026-11", "VEREADOR", 8142.0, 6129.18), ("2026-10", "VEREADOR", 8142.0, 6129.18)])
        self.assertIn("só de vereadores", resumo["consulta"])

    def test_estagiarios_e_titulos_de_outra_coisa_ficam_fora(self):
        cands = sm.candidatos(PortalFalso(), "https://x.smarapd.com.br/#/", "prefeitura")
        self.assertEqual([(m, v) for _, m, v in cands], [("cargos_e_salarios", "pagamentoservidores"),
                                                         ("subsidio_vereadores", "subsidiosvereadores")])

    def test_sem_eleitos(self):
        orgao = ORGAO | {"orgao": "camara"}
        velho = dict(FOLHA)
        FOLHA.clear()
        FOLHA[(2026, 11)] = [_r("ANA SERVIDORA", "AJUDANTE GERAL", "Folha Mensal", "3.309,97", "2.494,88")]
        try:
            linhas, resumo = sm.coletar(orgao, 12, PortalFalso(menu=[{"Titulo": "Pessoal", "SubItens": MENU[1]["SubItens"][:3]}]))
        finally:
            FOLHA.clear()
            FOLHA.update(velho)
        self.assertEqual(linhas, [])
        self.assertEqual(resumo["cargos"], "")
        self.assertEqual(resumo["ultimo_mes"], "2026-11")

    def test_so_pdf_e_sem_consulta(self):
        orgao = ORGAO | {"link": "https://transparencia-teste.smarapd.com.br/#/fixo/contas_publicas/folhapagamento"}
        menu = [{"Titulo": "Folha de Pagamento", "URI": "/fixo/contas_publicas/folhapagamento", "SubItens": []}]
        with self.assertRaises(SemConsulta) as e:
            sm.coletar(orgao, 12, PortalFalso(menu=menu))
        self.assertIn("PDF", str(e.exception))

    def test_link_de_outro_portal(self):
        with self.assertRaises(SemConsulta):
            sm.coletar(ORGAO | {"link": "https://exemplo.com.br/folha"}, 12, PortalFalso())

    def test_pai_em_dominio_proprio(self):
        # o PAI no domínio da prefeitura vale pela rota; o cliente recebe o mesmo endereço
        orgao = ORGAO | {"link": "https://transparencia.x.sp.gov.br/#/dinamico/servidor/remuneracao?exercicio=2026"}
        with mock.patch.object(sm, "Smarapd") as cls:
            cls.return_value = PortalFalso()
            try:
                sm.coletar(orgao, 12)
            except SemConsulta:
                pass
        cls.assert_called_once_with("https://transparencia.x.sp.gov.br")

    def test_campos(self):
        bauru = [{"NomeColuna": "Nome do Servidor", "FonteDados": "nomefuncionario"},
                 {"NomeColuna": "Descrição do Cargo", "FonteDados": "DescrCargoCompleto"},
                 {"NomeColuna": "Remuneração Cargo", "FonteDados": "RemuneracaoCargo"},
                 {"NomeColuna": "Total de Rendimentos Brutos (8)", "FonteDados": "TotaldeRendimentosBrutos"},
                 {"NomeColuna": "Rendimento líquido total (13)", "FonteDados": "SalarioLiquido"}]
        c = sm.campos(bauru)
        self.assertEqual((c["nome"], c["cargos"], c["bruto"], c["liquido"]),
                         ("nomefuncionario", ["DescrCargoCompleto"], "TotaldeRendimentosBrutos", "SalarioLiquido"))
        americana = [{"NomeColuna": "Nome", "FonteDados": "NomeServidor"},
                     {"NomeColuna": "Cargo", "FonteDados": "Cargo"},
                     {"NomeColuna": "Valor Bruto", "FonteDados": "ValorBruto"},
                     {"NomeColuna": "Líquido Férias", "FonteDados": "LiquidadoFerias"}]
        c = sm.campos(americana)
        self.assertEqual((c["bruto"], c["liquido"]), ("ValorBruto", None))
        jaboticabal = [{"FonteDados": "NomeServidor", "NomeColuna": "Nome"},
                       {"FonteDados": "CargoFuncao", "NomeColuna": "Cargo/Função"},
                       {"FonteDados": "Funcao", "NomeColuna": "Função"},
                       {"FonteDados": "Cargo", "NomeColuna": "Cargo"},
                       {"FonteDados": "TotalVencimentos", "NomeColuna": "Total de Vencimentos"}]
        self.assertEqual(sm.campos(jaboticabal)["cargos"], ["CargoFuncao", "Cargo"])
        sertaozinho = [{"FonteDados": "Nome", "NomeColuna": "Nome"}, {"FonteDados": "Cargo", "NomeColuna": "Cargo"},
                       {"FonteDados": "SalarioBase", "NomeColuna": "Remuneração Bruta/Subsídio"},
                       {"FonteDados": "RemuneracoesEvetuais", "NomeColuna": "Remuneração Eventual"},
                       {"FonteDados": "SalarioLiquido", "NomeColuna": "Valor Líquido"}]
        c = sm.campos(sertaozinho)
        self.assertEqual((c["bruto"], c["extras"]), ("SalarioBase", ["RemuneracoesEvetuais"]))
        self.assertEqual(sm._bruto({"SalarioBase": "13.260,83", "RemuneracoesEvetuais": "6.630,42"}, c), 19891.25)

    def test_mandato_do_cargo(self):
        self.assertEqual(sm.mandato_do_cargo("** PREFEITO"), "prefeito")
        self.assertEqual(sm.mandato_do_cargo("VPP-001 VICE-PREFEIT"), "vice-prefeito")
        self.assertEqual(sm.mandato_do_cargo("VEREADOR(A)"), "vereador")
        self.assertEqual(sm.mandato_do_cargo("PPP-001 PREF.MUNIC."), "prefeito")
        self.assertEqual(sm.mandato_do_cargo("VICE PREF. MUNICIPAL"), "vice-prefeito")
        self.assertEqual(sm.mandato_do_cargo("PREFEITO MUNICIPAL"), "prefeito")
        self.assertIsNone(sm.mandato_do_cargo("PREFEITURA - AUXILIAR"))
        self.assertIsNone(sm.mandato_do_cargo("215 ASSESSOR DO PREFEITO"))
        self.assertIsNone(sm.mandato_do_cargo("CHEFIA EXECUTIVA DE GABINETE DO PREFEITO"))

    def test_meses_sem_anos_no_modulo(self):
        lista = sm.meses_do_modulo({})
        self.assertEqual(len(lista), 36)
        self.assertEqual(sm.meses_do_modulo({"Periodicidades": [{"Id": "ANUAL"}],
                                             "Exercicios": [{"Exercicio": 2025, "UltimoMes": 12}]}), [])

    def test_cabecalho_referer(self):
        class Http:
            def __init__(self):
                self.cab = None

            def chamar(self, url, corpo=None, cabecalhos=None):
                self.url, self.cab = url, cabecalhos
                return 200, json.dumps([]).encode()

        h = Http()
        sm.Smarapd("https://transparencia-teste.smarapd.com.br", h).api("MenuPortal")
        self.assertEqual(h.url, "https://transparencia-teste.smarapd.com.br/paiportalserver/MenuPortal")
        self.assertEqual(h.cab["Referer"], "https://transparencia-teste.smarapd.com.br/")


if __name__ == "__main__":
    unittest.main()
