"""Robô dos portais BW Informática (SP), sem rede: a sessão devolve páginas prontas e o texto do PDF é trocado."""

from __future__ import annotations

import unittest
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import bw

H = date.today()
ANT = (H.year - 1, 12) if H.month == 1 else (H.year, H.month - 1)
BASE = "http://45.160.254.46:6565"
ORGAO = {"uf": "SP", "municipio": "General Salgado", "orgao": "prefeitura", "ibge": "3516903",
         "link": BASE + "/G1?IDMENU=7", "empresa": "bw"}

CAB = """PM GENERAL SALGADO Página: 1 de 8
BW Folha Pagamento
Documento do Portal da Transparência Ano: 2026 / Mês: 10
Portal da Transparência - {tipo}
"""
LEIAUTE_1 = CAB + """Funcionário Cargo/Emprego/Função Salário Bruto Vantagens 1/3 Férias Descontos Obrigatórios Descontos \
Facultativos Salário Líquido
1539 - ADILSON JOSE DA SILVA MOTORISTA 2.050,55 393,02 0,00 195,60 692,00 1.555,97
111116 - FABIO ANDRE DA SILVA VICE PREFEITO 0,00 8.000,00 0,00 1.907,22 0,00 6.092,78
6820 - ROSIMEIRE BARBOSA SILVERIO PREFEITO MUNICIPAL 0,00 15.000,00 0,00 3.932,62 0,00 11.067,38
"""
LEIAUTE_2 = CAB.replace("PM GENERAL SALGADO", "CM PARANAPUA") + """Funcionário Orgão Cargo Situação Total Bruto \
Total Mês Total Líquido
10 - ANA LUCIA SOUZA 100 - CAMARA MUNICIPAL DE PARANAPUAVEREADOR Ativo R$ 4.000,00 R$ 4.000,00 R$ 3.500,00
11 - JOSE CARLOS LIMA 100 - CAMARA MUNICIPAL DE PARANAPUAPRESIDENTE Ativo R$ 5.000,00 R$ 5.000,00 R$ 4.200,00
12 - MARIA DAS DORES 100 - CAMARA MUNICIPAL DE PARANAPUAVXEERNE Ativo R$ 4.000,00 R$ 4.000,00 R$ 3.600,00
13 - PEDRO ROCHA 100 - CAMARA MUNICIPAL DE PARANAPUAAGENTE ADMINISTRATIVO Ativo R$ 2.000,00 R$ 2.000,00 R$ 1.800,00
"""
HOLERITE = """CAMARA MUNICIPAL DE IPIGUA Página: 1 de 3
BW Folha Pagamento
Folha de Pagamento
Período: 8/2026
1 - VEREADORES
FUNCIONÁRIO: 72025 - ALESSANDRA APARECIDA DE OLIVEIRA Data Nascimento: 01/01/1900
1 - SALARIO 30 2.543,98 501 - FINANCIAMENTO 890,00
510 - I.N.S.S. 9 204,63
LÍQUIDO A RECEBER: 1.449,35 VENCIMENTOS: 2.543,98 DESCONTOS: 1.094,63
SEÇÃO: 1 - VEREADORES VÍNCULO: 10 JORNADA: 200
FUNÇÃO: 1 - VEREADOR FAIXA SALARIAL: 001 DATA DE ADMISSÃO: 01/01/2025
FUNCIONÁRIO: 12025 - JOSÉ AUGUSTO FIORE Data Nascimento: 01/01/1900
1 - SALARIO 30 3.347,34 510 - I.N.S.S. 12 290,27
LÍQUIDO A RECEBER: 3.057,07 VENCIMENTOS: 3.347,34 DESCONTOS: 290,27
SEÇÃO: 1 - VEREADORES VÍNCULO: 10 JORNADA: 200
FUNÇÃO: 2 - PRES. DA CAMARA FAIXA SALARIAL: 002 DATA DE ADMISSÃO: 01/01/2025
FUNCIONÁRIO: 22025 - ANA SERVENTE Data Nascimento: 01/01/1900
LÍQUIDO A RECEBER: 1.000,00 VENCIMENTOS: 1.200,00 DESCONTOS: 200,00
FUNÇÃO: 5 - SERVENTE - SERVICOS GERAIS FAIXA SALARIAL: 5 DATA DE ADMISSÃO: 01/01/2025
"""
ORDINARIA = """CAMARA MUNIC DE GEN SALGADO Pagina: 1 de 1
Gera XML
Relação de Pagamento da Folha Ordinária
CPF Nome Função Aponsentado Vencimento Desconto Líquido Valor
000.000.000-00 CINÉZIO CRESCÊNCIO 1 N 3.040,07 258,51 2.781,56 0.00
000.000.000-00 MARCIA MAZARO 4 N 27.624,46 9.523,09 18.101,37 0.00
"""
MENU = """<a href="/G1/RevelaTipoGestao?idMenu=7&amp;idSubMenu=6&amp;tipo=GDP&amp;nomeTipoGestao=Gest%C3%A3o">GDP</a>
<a href="/G1/GA?idMenu=7&amp;idSubMenu=33&amp;tipo=300">Cargos</a>"""


def lista(*linhas):
    return "<table>" + "".join(
        f"<tr><td>{a}</td><td>{m}</td><td>{d}</td><td><a href='\\Content\\Arquivos\\{n}.pdf'>PDF</a></td></tr>"
        for a, m, d, n in linhas) + "</table>"


class SessaoFalsa:
    def __init__(self, paginas: dict):
        self.paginas = paginas
        self.pedidos = []

    def pedir(self, url, *a, **k):
        self.pedidos.append(url)
        if url not in self.paginas:
            return 404, "", b""
        v = self.paginas[url]
        return 200, "", v if isinstance(v, bytes) else v.encode()

    def texto(self, url, *a, **k):
        st, _, c = self.pedir(url)
        if st >= 400:
            raise ConnectionError(url)
        return c.decode()


def pdfs(textos: dict):
    """Troca o leitor de PDF: o corpo b"%PDF <nome>" vira o texto de `textos[nome]`."""
    return mock.patch.object(bw, "_texto_pdf", lambda corpo: textos[corpo.decode().split()[1]])


class TestPartes(unittest.TestCase):
    def test_listas_do_menu(self):
        self.assertEqual(bw.listas_do_menu(MENU, BASE), [
            BASE + "/G1/GA?idMenu=7&idSubMenu=6&tipo=GDP", BASE + "/G1/GA?idMenu=7&idSubMenu=33&tipo=300"])

    def test_itens_e_da_folha(self):
        u = BASE + "/G1/GA?idMenu=7&idSubMenu=6&tipo=GDP"
        its = bw.itens(lista((2026, 10, "Folha Mensal Outubro", "a"), (2026, 10, "Horas Extras Outubro", "b"),
                             (2026, 9, "RELAÇÃO DE CARGOS E SALÁRIOS", "c"), (2019, 1, "Folha Mensal", "d")), u)
        self.assertEqual(its[0], (2026, 10, "Folha Mensal Outubro", BASE + "/Content/Arquivos/a.pdf"))
        self.assertEqual([i[2] for i in bw.da_folha(its, hoje=date(2026, 12, 6))], ["Folha Mensal Outubro"])

    def test_itens_do_site(self):
        pg = """<a href="/portal/download/contas-publicas-1/qsxPLj/">12/11/2026 CARGOS E REMUNERAÇÕES - OUTUBRO DE
        2026</a><a href="/portal/download/x/">Remuneração - Novembro/2022 (Arquivo 1)</a>
        <a href="/portal/x">Licitações - MARÇO DE 2026</a>"""
        u = "https://www.planalto.sp.gov.br/portal/contas_publicas/1/98/0/0/0/0/"
        its = bw.itens_do_site(pg, u)
        self.assertEqual([(a, m) for a, m, _, _ in its], [(2026, 10), (2022, 11)])
        self.assertEqual(its[0][3], "https://www.planalto.sp.gov.br/portal/download/contas-publicas-1/qsxPLj/")

    def test_itens_do_site_com_o_mes_no_titulo(self):
        pg = """<a href="/portal/remuneracao">Remuneração individualizada</a> 54 registros
        <span>JULHO de 2026</span> Remuneração Individualizada Julho DOWNLOADS Arquivos
        <a href="/portal/download/contas-publicas-1/RsjTo/"><img alt="Julho (Arquivo I)"><span>Julho (Arquivo I)</span></a>
        <span>DEZEMBRO de 2022</span> Remuneração Individualizada 13º <a href="/portal/download/g/">13º dezembro 2022 (Arquivo I)</a>
        <span>MARÇO de 2026</span> Licitações <a href="/portal/download/l/">Março (Arquivo I)</a>"""
        u = "https://uniaopaulista.sp.gov.br/portal/contas_publicas/1/79/0/0/0/0/"
        its = bw.itens_do_site(pg, u)
        self.assertEqual([(a, m) for a, m, _, _ in its], [(2026, 7), (2022, 12)])
        self.assertEqual(its[0][3], "https://uniaopaulista.sp.gov.br/portal/download/contas-publicas-1/RsjTo/")
        self.assertEqual([i[:2] for i in bw.da_folha(its, hoje=date(2026, 12, 6), fora=bw._NAO_FOLHA_SITE)],
                         [(2026, 7)])

    def test_leiaute_1(self):
        regs = bw.ler_pdf(LEIAUTE_1.format(tipo="Folha Mensal"), ORGAO)
        self.assertEqual([(r["nome"], r["cargo"], r["bruto"], r["liquido"]) for r in regs], [
            ("FABIO ANDRE DA SILVA", "VICE PREFEITO", 8000.0, 6092.78),
            ("ROSIMEIRE BARBOSA SILVERIO", "PREFEITO MUNICIPAL", 15000.0, 11067.38)])
        self.assertIsNone(bw.ler_pdf(LEIAUTE_1.format(tipo="13º Salário"), ORGAO))
        with self.assertRaises(SemConsulta):
            bw.ler_pdf("Relação de Trabalhadores por Evento\n1 - A 1,00", ORGAO)

    def test_leiaute_2_com_o_orgao_colado_ao_cargo(self):
        camara = {**ORGAO, "municipio": "Paranapuã", "orgao": "camara"}
        with mock.patch.object(bw, "eleitos_2024", return_value=[("VEREADOR", "MARIA DAS DORES")]):
            regs = bw.ler_pdf(LEIAUTE_2.format(tipo="Folha Mensal"), camara)
        self.assertEqual([(r["nome"], r["cargo"], r["bruto"], r["liquido"]) for r in regs], [
            ("ANA LUCIA SOUZA", "VEREADOR", 4000.0, 3500.0),
            ("JOSE CARLOS LIMA", "PRESIDENTE DA CAMARA (no relatório: PRESIDENTE)", 5000.0, 4200.0),
            ("MARIA DAS DORES", "VEREADOR (pelo nome, TSE 2024)", 4000.0, 3600.0)])


    def test_holerite(self):
        camara = {**ORGAO, "municipio": "Ipiguá", "orgao": "camara"}
        regs = bw.ler_pdf(HOLERITE, camara)
        self.assertEqual([(r["nome"], r["cargo"], r["bruto"], r["liquido"]) for r in regs], [
            ("ALESSANDRA APARECIDA DE OLIVEIRA", "VEREADOR", 2543.98, 1449.35),
            ("JOSÉ AUGUSTO FIORE", "PRESIDENTE DA CAMARA (no relatório: PRES. DA CAMARA)", 3347.34, 3057.07)])
        self.assertNotIn("1900", repr(regs))

    def test_folha_ordinaria_pelo_nome_do_eleito(self):
        camara = {**ORGAO, "orgao": "camara"}
        with mock.patch.object(bw, "eleitos_2024", return_value=[("VEREADOR", "CINEZIO CRESCENCIO"),
                                                                 ("PREFEITO", "MARCIA MAZARO")]):
            regs = bw.ler_pdf(ORDINARIA, camara)
        self.assertEqual([(r["nome"], r["bruto"], r["liquido"]) for r in regs],
                         [("CINÉZIO CRESCÊNCIO", 3040.07, 2781.56)])
        self.assertTrue(regs[0]["cargo"].startswith("VEREADOR (pelo nome, TSE 2024"))
        self.assertNotIn("000.000", repr(regs))

    def test_mes_do_pdf_e_imagem(self):
        self.assertEqual(bw.mes_do_pdf(LEIAUTE_1), (2026, 10))
        with self.assertRaises(bw.PdfImagem):
            bw.ler_pdf("  \n", ORGAO)


class TestColeta(unittest.TestCase):
    def test_coleta_pelo_menu(self):
        gdp, cargos = BASE + "/G1/GA?idMenu=7&idSubMenu=6&tipo=GDP", BASE + "/G1/GA?idMenu=7&idSubMenu=33&tipo=300"
        s = SessaoFalsa({
            BASE + "/G1?IDMENU=7": MENU,
            gdp: lista((*ANT, "Folha Mensal", "mensal"), (*ANT, "Horas Extras", "horas"), (*ANT, "13º", "dec")),
            cargos: lista((*ANT, "Relação de cargos", "cargos")),
            BASE + "/Content/Arquivos/mensal.pdf": b"%PDF mensal",
        })
        with pdfs({"mensal": LEIAUTE_1.format(tipo="Folha Mensal")}):
            linhas, resumo = bw.coletar(ORGAO, 2, bw.Portal(ORGAO["link"], s))
        comp = "%d-%02d" % ANT
        self.assertEqual([(x.competencia, x.mandato, x.bruto) for x in linhas],
                         [(comp, "vice-prefeito", 8000.0), (comp, "prefeito", 15000.0)])
        self.assertEqual(resumo["consulta"], gdp)
        self.assertEqual(resumo["meses_publicados"], 1)
        self.assertNotIn(BASE + "/Content/Arquivos/horas.pdf", s.pedidos)

    def test_coleta_pelo_site_com_refresh(self):
        u = "https://www.planalto.sp.gov.br/portal/contas_publicas/1/98/0/0/0/0/"
        mes = bw.MESES[ANT[1] - 1]
        s = SessaoFalsa({
            u: f'<a href="/portal/download/1/a/">CARGOS E REMUNERAÇÕES - {mes} DE {ANT[0]}</a>'
               f'<a href="/portal/download/2/a/">Cargos e remunerações - {mes} de {ANT[0]}</a>',
            "https://www.planalto.sp.gov.br/portal/download/1/a/":
                '<meta http-equiv="refresh" content="0; url=/publicos/folha.pdf">',
            "https://www.planalto.sp.gov.br/portal/download/2/a/":
                '<meta http-equiv="refresh" content="0; url=/publicos/folha.pdf">',
            "https://www.planalto.sp.gov.br/publicos/folha.pdf": b"%PDF mensal",
        })
        o = {**ORGAO, "municipio": "Planalto", "link": u}
        with pdfs({"mensal": LEIAUTE_1.format(tipo="Folha Mensal")}):
            linhas, resumo = bw.coletar(o, 1, bw.Portal(u, s))
        self.assertEqual([x.nome for x in linhas], ["FABIO ANDRE DA SILVA", "ROSIMEIRE BARBOSA SILVERIO"])
        self.assertEqual(resumo["consulta"], u)

    def test_lista_dos_eletivos_e_mes_de_imagem(self):
        """Palestina: uma lista por vínculo; vale a dos ELETIVOS. Mês com o PDF escaneado conta como publicado."""
        menu = '<a href="/G1/GA?idMenu=7&amp;idSubMenu=21&amp;tipo=133">T</a>' \
               '<a href="/G1/GA?idMenu=7&amp;idSubMenu=172&amp;tipo=301">E</a>'
        ant2 = (ANT[0] - 1, 12) if ANT[1] == 1 else (ANT[0], ANT[1] - 1)
        s = SessaoFalsa({
            BASE + "/G1?IDMENU=7": menu,
            BASE + "/G1/GA?idMenu=7&idSubMenu=21&tipo=133": lista((*ANT, "TEMPORÁRIOS", "t1"), (*ant2, "TEMPORÁRIOS",
                                                                                                 "t2")),
            BASE + "/G1/GA?idMenu=7&idSubMenu=172&tipo=301": lista((*ANT, "ELETIVOS", "e1"), (*ant2, "ELETIVOS", "e2"),
                                                                   (*ANT, "ELETIVOS - 13º SALÁRIO", "e3")),
            BASE + "/Content/Arquivos/e1.pdf": b"%PDF e1", BASE + "/Content/Arquivos/e2.pdf": b"%PDF e2",
        })
        with pdfs({"e1": LEIAUTE_1.format(tipo="Folha Mensal"), "e2": ""}):
            linhas, resumo = bw.coletar(ORGAO, 2, bw.Portal(ORGAO["link"], s))
        self.assertEqual(resumo["consulta"], BASE + "/G1/GA?idMenu=7&idSubMenu=172&tipo=301")
        self.assertEqual(resumo["meses_publicados"], 2)
        self.assertEqual({x.competencia for x in linhas}, {"%d-%02d" % ANT})

    def test_site_sem_mes_no_texto_usa_o_cabecalho(self):
        u = "https://www.novaluzitania.sp.gov.br/portal/contas_publicas/"
        s = SessaoFalsa({
            u: f'<a href="/portal/download/1/a/">30/11/{ANT[0]} Remuneração Individualizada (Arquivo I)</a>'
               f'<a href="/portal/download/1/b/">15/12/{ANT[0]} Remuneração individualizada 13º (Arquivo I)</a>',
            "https://www.novaluzitania.sp.gov.br/portal/download/1/a/": b"%PDF mensal",
        })
        texto = LEIAUTE_1.format(tipo="Folha Mensal").replace("Ano: 2026 / Mês: 10", "Ano: %d / Mês: %d" % ANT)
        with pdfs({"mensal": texto}):
            linhas, resumo = bw.coletar({**ORGAO, "link": u}, 1, bw.Portal(u, s))
        self.assertEqual(resumo["ultimo_mes"], "%d-%02d" % ANT)
        self.assertEqual(len(linhas), 2)
        self.assertNotIn("https://www.novaluzitania.sp.gov.br/portal/download/1/b/", s.pedidos)

    def test_sem_lista_de_folha_e_sem_consulta(self):
        s = SessaoFalsa({BASE + "/G1?IDMENU=7": MENU,
                         BASE + "/G1/GA?idMenu=7&idSubMenu=6&tipo=GDP": lista((*ANT, "RELAÇÃO DE VÍNCULOS", "v")),
                         BASE + "/G1/GA?idMenu=7&idSubMenu=33&tipo=300": "<table></table>"})
        with self.assertRaises(SemConsulta):
            bw.coletar(ORGAO, 2, bw.Portal(ORGAO["link"], s))


if __name__ == "__main__":
    unittest.main()
