"""Robô dos sites de Câmara da Siscam, sem rede: a sessão e o leitor de PDF são trocados por falsos."""

from __future__ import annotations

import unittest
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import siscam

H = date.today()
ANT = (H.year - 1, 12) if H.month == 1 else (H.year, H.month - 1)
MESES_PT = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
            "novembro", "dezembro"]

COLABORADORES = """Câmara Municipal de Ipeúna Competência de novembro de 2025
Colaborador Função Admissão Demissão Bruto Liquido
Ademir de Almeida Barros Contador 02/07/1998 12.728,64 8.895,14
Adriana Aparecida Belotti Vereador 01/01/2025 4.800,00 2.666,36
Valdeci Reis Pina Presidente da Câmara 01/01/2025 5.600,00 3.656,71
Fulano Saiu Vereador 01/01/2021 31/12/2024 1.000,00 900,00
"""
BW = """CAMARA MUNICIPAL DE NIPOA Página: 1 de 1
BW Folha Pagamento
Documento do Portal da Transparência Ano: 2026 / Mês: 9
Portal da Transparência - Folha Mensal
Período : 9 / 2026
Funcionário Cargo/Emprego/Função Salário Bruto Descontos Obrigatórios Descontos Facultativos Salário Líquido
11 - ALINE MENEGASSI CAPOBIANCO VEREADOR 2.647,93 213,99 0,00 2.433,94
129 - ANTONIO RODRIGO RUIZ PRESIDENTE DA CAMARA 3.971,90 365,21 1.191,57 2.415,12
3 - CELIO PARANHOS SANTANA DIRETOR JURIDICO 23.748,44 6.213,88 0,00 17.534,56
Total de Funcionários: 3
"""
BLOCOS = """CÂMARA MUNICIPAL DE IRACEMÁPOLIS NOVEMBRO
2026
10601.1 - JEAN CARLOS FERREIRA
Verba Subsídios Descontos
20 - SUBSÍDIO VEREADOR 9.777,66
178 - INSS 988,07
2001 - TOTAL VENCIMENTO 9.777,66
2002 - TOTAL DESCONTOS 4.635,18
2003 - TOTAL LIQUIDO 5.142,48
10557.1 - CARLOS EDUARDO DE SOUZA SILVA
Verba Subsídios Descontos
353 - DESCONTO AUTORIZADO
2001 - TOTAL VENCIMENTO 6.469,96
2003 - TOTAL LIQUIDO 5.308,12
"""
CAMARA = {"uf": "SP", "municipio": "Iracemápolis", "orgao": "camara", "ibge": "3521408", "empresa": "siscam"}


class SessaoFalsa:
    def __init__(self, corpos):
        self.corpos, self.pedidos = corpos, []

    def pedir(self, url, *a, **k):
        self.pedidos.append(url)
        return (200, "", self.corpos[url]) if url in self.corpos else (404, "", b"")


class TestPartes(unittest.TestCase):
    def test_listas(self):
        antiga = ('<a href="../Visualizar?idtipo=938&amp;ano=2025">2025</a>'
                  '<a href="../Visualizar?idtipo=938&amp;ano=2024">2024</a>')
        self.assertEqual(siscam.anos(antiga, False), [2025, 2024])
        nova = '<a href="/ContasPublicas/File?tipoId=10&amp;ano=2026">2026</a>'
        self.assertEqual(siscam.anos(nova, True), [2026])
        ano_antigo = ('<a href="/Arquivos/ContasPublicas/1-804.pdf"><img alt="novembro"></a>'
                      '<a href="/Arquivos/ContasPublicas/1-804.pdf"><span>novembro</span></a>'
                      '<a href="/Arquivos/ContasPublicas/2-1.pdf">2ª parcela do 13º salário</a>')
        self.assertEqual(siscam.itens(ano_antigo, False), [("/Arquivos/ContasPublicas/1-804.pdf", "novembro"),
                                                         ("/Arquivos/ContasPublicas/2-1.pdf",
                                                          "2ª parcela do 13º salário")])
        ano_novo = ('<div><i class="fas fa-file-alt text-secondary me-2"></i>Demonstrativo - Novembro - Vereadores '
                    '</div> <a href="/ContasPublicas/File?id=3031&amp;handler=Imagem" class="btn">Baixar</a>')
        self.assertEqual(siscam.itens(ano_novo, True),
                         [("/ContasPublicas/File?id=3031&handler=Imagem", "Demonstrativo - Novembro - Vereadores")])
        self.assertTrue(siscam.da_folha("FOLHA SETEMBRTTO 2026"))
        for nome in ("2ª parcela do 13º salário", "Novembro - 2026 - Servidores - Adiantamento do 13º",
                     "Abril - Estagiários", "Demonstrativo - Abril - Servidores"):
            self.assertFalse(siscam.da_folha(nome), nome)

    def test_mes_do_pdf(self):
        self.assertEqual(siscam.mes_do_pdf(COLABORADORES), (2025, 11))
        self.assertEqual(siscam.mes_do_pdf(BW), (2026, 9))
        self.assertEqual(siscam.mes_do_pdf(BLOCOS), (2026, 11))

    def test_relatorios(self):
        o = {**CAMARA, "municipio": "Ipeúna"}
        self.assertEqual([(r["nome"], r["cargo"], r["bruto"], r["liquido"]) for r in siscam.ler_pdf(COLABORADORES, o)
                          if r["cargo"]],
                         [("Adriana Aparecida Belotti", "Vereador", 4800.0, 2666.36),
                          ("Valdeci Reis Pina", "Presidente da Câmara", 5600.0, 3656.71),
                          ("Fulano Saiu", "Vereador", 1000.0, 900.0)])
        self.assertEqual([(r["nome"], r["bruto"], r["liquido"]) for r in siscam.ler_pdf(BW, o)],
                         [("ALINE MENEGASSI CAPOBIANCO", 2647.93, 2433.94), ("ANTONIO RODRIGO RUIZ", 3971.9, 2415.12)])
        with mock.patch.object(siscam, "eleitos_2024", lambda uf, m: [("VEREADOR", "CARLOS EDUARDO DE SOUZA SILVA")]):
            self.assertEqual([(r["nome"], r["cargo"], r["bruto"], r["liquido"]) for r in siscam.ler_pdf(BLOCOS, CAMARA)],
                             [("JEAN CARLOS FERREIRA", "VEREADOR", 9777.66, 5142.48),
                              ("CARLOS EDUARDO DE SOUZA SILVA", "VEREADOR (pelo nome, TSE 2024)", 6469.96, 5308.12)])
        with self.assertRaises(SemConsulta):
            siscam.ler_pdf("Balancete\n1 2 3", CAMARA)
        with self.assertRaises(SemConsulta):
            siscam.Portal("https://www.camaraipeuna.sp.gov.br/")


class TestColeta(unittest.TestCase):
    def test_lista_nova(self):
        raiz = "https://www.camarairacemapolis.sp.gov.br"
        link = raiz + "/ContasPublicas/Anos?tipoId=10"
        ano = ('<i class="fas fa-file-alt"></i>Despesas Com Pessoal - Mes - Vereadores </div>'
               '<a href="/ContasPublicas/File?id=1&amp;handler=Imagem">Baixar</a>'
               '<i class="fas fa-file-alt"></i>Despesas Com Pessoal - Mes - Servidores </div>'
               '<a href="/ContasPublicas/File?id=2&amp;handler=Imagem">Baixar</a>')
        s = SessaoFalsa({link: f'<a href="File?tipoId=10&amp;ano={ANT[0]}">x</a>'.encode(),
                         f"{raiz}/ContasPublicas/File?tipoId=10&ano={ANT[0]}": ano.encode(),
                         f"{raiz}/ContasPublicas/File?id=1&handler=Imagem": b"%PDF-1.7"})
        texto = BLOCOS.replace("NOVEMBRO\n2026", f"{MESES_PT[ANT[1] - 1].upper()}\n{ANT[0]}")
        with mock.patch.object(siscam, "_texto_pdf", lambda corpo: texto), \
                mock.patch.object(siscam, "eleitos_2024", lambda uf, m: []):
            out, resumo = siscam.coletar({**CAMARA, "link": link}, 1, siscam.Portal(link, s))
        self.assertEqual([(x.competencia, x.nome, x.mandato, x.bruto) for x in out],
                         [("%d-%02d" % ANT, "JEAN CARLOS FERREIRA", "vereador", 9777.66)])
        self.assertEqual(resumo["ultimo_mes"], "%d-%02d" % ANT)
        self.assertNotIn(f"{raiz}/ContasPublicas/File?id=2&handler=Imagem", s.pedidos)   # "Servidores" não baixa


if __name__ == "__main__":
    unittest.main()
