"""Testes do robô do transparencia-am.com.br, sem rede: trechos de TXT nos cinco formatos (nomes e números inventados).

    uv run -q python -m unittest tests.test_folha_municipal_transparenciaam
"""

from __future__ import annotations

import unittest
from dataclasses import asdict

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import transparenciaam as am

CPF = "12345678901"
PIS = "10987654321"

A = f"""CAMARA MUNICIPAL DE TESTE\r
\r
Folha de Pagamento\r
\r
Mês/Ano\r
04/2026\r
\r
Unidade: 010201 - CAMARA MUNICIPAL - VEREADORES\r
\r
Folha Mensal\r
\r
Matrícula\r
208-1\r
\r
Nome do Trabalhador\r
ANA DOS SANTOS SILVA\r
\r
QTD. DEP\r
0\r
\r
CPF:\r
{CPF}\r
\r
PIS:\r
{PIS}\r
\r
Admissão\r
01/01/2025\r
\r
Cargo\r
\r
0053 - VEREADOR(A)\r
\r
P 002  SUBSIDIO                30.00D  7.000,00    D 504  CONSIGNACAO CEF            43.00  \r
1.792,81\r
\r
Base FGTS\r
\r
0,00\r
\r
Proventos\r
7.000,00\r
\r
Descontos\r
3.629,06\r
\r
Líquido\r
3.370,94\r
\r
Matrícula\r
162-2\r
\r
Nome do Trabalhador\r
BRUNO LIMA\r
\r
CPF:\r
{CPF}\r
\r
Cargo\r
\r
0055 - VEREADOR(A) PRESIDENTE\r
\r
P 002  SUBSIDIO                30.00D  7.500,00\r
\r
Proventos\r
7.500,00\r
\r
Descontos\r
4.021,11\r
\r
Líquido\r
3.478,89\r
\r
Matrícula\r
9-2\r
\r
Nome do Trabalhador\r
CARLA VIGIA\r
\r
Cargo\r
\r
0100 - VIGIA\r
\r
Proventos\r
1.621,00\r
\r
Líquido\r
1.500,00\r
"""

# A com tabulações e rótulos numa linha e valores na seguinte (Careiro da Várzea, jan/2026).
A_TAB = f"""Folha de Pagamento\r
Mês/Ano\r
01/2026\r
Data Pagamento: 30/01/2026 - Folha Mensal\t\r
Matrícula\tNome do Trabalhador 137-1\tDORA ROCHA DA SILVA\tAdmissão Cargo 01/01/2025\t0210 - VEREADOR (A)\r
CPF {CPF}\r
Base FGTS\tValor FGTS\tBase Prev.\tBase IRRF\tProventos\tDescontos\t\tLíquido\r
0,00\t0,00\t8.300,00\t8.300,00\t8.300,00\t4.727,35\t\t3.572,65\r
Matrícula\tNome do Trabalhador\tAdmissão\tCargo\r
131-1\tEDU HOLANDA\t01/01/2025\t0210-VEREADOR(A)\r
P 001\tSALARIO BASE\t\t30.00D\t9.300,00\r
\tBase FGTS 0,00\tValor FGTS 0,00\tProventos 9.300,00\tDescontos 2.365,12\t\tLíquido 6.934,88\r
Matrícula\tNome do Trabalhador\tQTD. DEP\tCPF:\r
77-1\tFELIPE BEZERRA\t2\t{CPF}\t{PIS}\t01/01/2025\t0029-VEREADOR\r
P 002 SUBSIDIO\t30.00D\t8.200,00\tD 919 PREVIDÊNCIA - INSS\t11.58\t949,50\r
Base FGTS\tValor FGTS\tBase Prev.\tBase IRRF\tProventos\tDescontos\tLíquido\r
0,00\t0,00\t8.200,00\t8.200,00\t8.200,00\t1.930,38\t6.269,62\r
Total Unidade: 11\r
Base FGTS\tValor FGTS\tBase Prev.\tBase IRRF\tProventos\tDescontos\tLíquido\r
0,00\t0,00\t94.433,33\t94.433,33\t94.433,33\t24.024,56\t70.408,77\r
Total Subdivisão: 11\t\t\t\tProventos 94.433,33\tDescontos 24.024,56\tLíquido 70.408,77\r
"""

# A da prefeitura: o prefeito aparece de novo só com diárias.
A_PREF = """Mês/Ano
03/2026
Unidade: 020103 - PREFEITO
Nome do Trabalhador
JOAO PREFEITO TESTE
Cargo
0223 - PREFEITO
P 001  SUBSIDIO              30.00D  25.000,00
Proventos
25.000,00
Líquido
18.317,38
Nome do Trabalhador
JOAO PREFEITO TESTE
Cargo
0223 - PREFEITO
P 004  DIARIAS DE VIAGEM            10 D  5.000,00
Proventos
5.000,00
Líquido
5.000,00
Nome do Trabalhador
MARIA CHEFE
Cargo
0091 - CHEFE DE GABINETE DO PREFEITO
Proventos
4.000,00
Líquido
3.500,00
"""

B = f"""CAMARA MUNCIPAL DE TESTE\r
Mês/Ano\r
09/2026\r
RESUMO DA FOLHA DE PAGAMENTO\r
Página 1 de 1\r
Matrícula Nome\r
Cargo             Vínculo\r
Admissão\r
Provento   Desconto  Líquido\r
357-1 FABIO JOSE VIANA\r
352-2 GABI RODRIGUES\r
Vereador       AGENTE POLITICO\r
Assessor de Gabinete CC - 4   CARGO EM COMISSAO\r
{CPF}\r
{CPF}\r
10.000,00\r
1.800,00\r
5.553,15\r
137,68\r
4.446,85\r
1.662,32\r
353-1 HELIO PIRES\r
360-1 IARA BAPTISTAChefe do Arquivo CC-7  CARGO EM COMISSAO\r
Vereador Presidente   AGENTE POLITICO\r
{CPF}\r
{CPF}\r
12.000,00\r
2.000,00\r
6.000,00\r
200,00\r
6.000,00\r
1.800,00\r
Qtde Total: 4      306.775,75\r
"""

C = f"""CAMARA MUNICIPAL DE TESTE
Folha de Pagamento Analítica
Outubro/2026 - Seq.: 0
Servidor/Descrição do Evento                        Ref.       Vencimentos    Descontos    Líquido
45 - JULIO DIAS DE MATOS                Cargo: VEREADOR
Local:
CH Mensal: 100Dt Adm.: 01/01/2025
Banco: Banco Teste S.A.
Agência: 0001  Conta: 99999
CPF: {CPF}   PIS/PASEP: {PIS}
0001  SALARIO BASE                            30        10.432,00
Base Prev: 10.432,00  Base IRRF: 9.000,00     Qtde. Dep.: 0                 10.432,00      2.500,00
7.932,00
Servidor/Descrição do Evento                        Ref.       Vencimentos    Descontos    Líquido
11 - KATIA COELHO                Cargo: AGENTE ADMINISTRATIVO
CPF: {CPF}   PIS/PASEP: {PIS}
Base Prev: 1.924,60  Base IRRF: 1.317,40     Qtde. Dep.: 0                 1.924,60      261,71
1.662,89
"""

D = f"""FOLHA DE PAGAMENTO : BASE [ 04/2026 ]
DEPTO : 0001.01-PRESIDENTE
0297   LUIZ BARBOSA DE SOUZA                CTPS: 1234/AM MATRÍCULA: 297 CPF:
{CPF}
: Vereador
: R$ 8.757,84
TOTAL VENCIMENTOS            8.757,84 TOTAL DESCONTOS             2.059,62
LÍQUIDO DO RECIBO            6.698,22
DEPTO : 0001.02-VEREADORES
0294   MARIO MONTEIRO RAMOS                     CTPS: 4321/AM MATRÍCULA: 294 CPF:
{CPF}
: Vereador
TOTAL VENCIMENTOS            6.464,12 TOTAL DESCONTOS             1.211,01
LÍQUIDO DO RECIBO            5.253,11
DEPTO : 0002.01-ADMINISTRACAO
0300   NINA TERÇO                      CTPS: 1/AM CPF:
: Diretora
TOTAL VENCIMENTOS            3.000,00 TOTAL DESCONTOS             300,00
LÍQUIDO DO RECIBO            2.700,00
"""

E = """Folha Sintética - Folha de Pagamento
Empresa: CAMARA MUNICIPAL DE TESTE - CNPJ: 00.000.000/0001-00
                      Fortes Pessoal 8.19.0
Mês/Ano: 06/2026
001 - VEREADORES
FRANCISCO GOIS                          8.433,33
"""


def _pagina(arquivos):
    links = "".join(f'<a href="https://WWW.ANCWEB.COM.BR/TESTE/CM/FOLHA_REMUNERACAO/{a[-4:]}/{a}">x</a>'
                    for a in arquivos)
    return f"<html><body>{links}</body></html>"


class HttpFalso:
    def __init__(self, pagina: str | None, arquivos: dict[str, str]):
        self.pagina, self.arquivos, self.pedidos = pagina, arquivos, []

    def chamar(self, url, corpo=None, cabecalhos=None):
        self.pedidos.append(url)
        if url.startswith(am.PORTAL):
            return (200, self.pagina.encode()) if self.pagina is not None else (404, b"nao encontrada")
        assert url.startswith("https://www.ancweb.com.br/"), url   # host em minúsculas
        nome = url.rsplit("/", 1)[1]
        if nome in self.arquivos:
            return 200, self.arquivos[nome].encode("utf-8")
        return 404, b""


ORGAO = {"ibge": "1300102", "uf": "AM", "municipio": "Teste", "orgao": "camara",
         "link": "https://transparencia-am.com.br/a2049g107/"}


class TestTransparenciaAm(unittest.TestCase):
    def test_pagina_remuneracao(self):
        self.assertEqual(am.pagina_remuneracao("http://transparencia-am.com.br/a2049g107/"),
                         "https://transparencia-am.com.br/a2049g106/")
        self.assertEqual(am.pagina_remuneracao("https://transparencia-am.com.br/a2001g106/"),
                         "https://transparencia-am.com.br/a2001g106/")
        self.assertEqual(am.pagina_remuneracao(
            "https://www.ancweb.com.br/PAUINI/CM/FOLHA_REMUNERACAO/2026/FOLPAG-01-2026.PDF"),
            "https://transparencia-am.com.br/a2044g106/")
        with self.assertRaises(SemConsulta):
            am.pagina_remuneracao("https://www.ancweb.com.br/OUTRA/PM/FOLHA_REMUNERACAO/2026/FOLPAG-01-2026.PDF")
        with self.assertRaises(SemConsulta):
            am.pagina_remuneracao("https://camaratonantins.am.gov.br/")

    def test_arquivos_mensais(self):
        pag = _pagina(["FOLPAG-04-2026.TXT", "FOLPAG-04-2026.PDF", "FOLPAG-13-2025.TXT",
                       "FOLPAG-13-2025-FINAL.TXT", "FOLPAG-01-2025-RESCISAO.TXT", "FOLPAG-12-2025.TXT"])
        a = am.arquivos_mensais(pag)
        self.assertEqual(sorted(a), ["2025-12", "2026-04"])
        self.assertTrue(a["2026-04"].startswith("https://www.ancweb.com.br/TESTE/CM/"))

    def test_competencia_e_formato(self):
        self.assertEqual((am.formato(A), am.competencia(A)), ("A", "2026-04"))
        self.assertEqual((am.formato(A_TAB), am.competencia(A_TAB)), ("A", "2026-01"))
        self.assertEqual((am.formato(B), am.competencia(B)), ("B", "2026-09"))
        self.assertEqual((am.formato(C), am.competencia(C)), ("C", "2026-10"))
        self.assertEqual((am.formato(D), am.competencia(D)), ("D", "2026-04"))
        self.assertEqual((am.formato(E), am.competencia(E)), ("E", "2026-06"))
        self.assertIsNone(am.formato("um relatório qualquer"))

    def test_ler_a(self):
        r = am.ler_a(A)
        self.assertEqual([(x["nome"], x["cargo"], x["bruto"], x["liquido"]) for x in r],
                         [("ANA DOS SANTOS SILVA", "VEREADOR(A)", 7000.0, 3370.94),
                          ("BRUNO LIMA", "VEREADOR(A) PRESIDENTE", 7500.0, 3478.89),
                          ("CARLA VIGIA", "VIGIA", 1621.0, 1500.0)])

    def test_ler_a_tabulado(self):
        r = am.ler_a(A_TAB)
        self.assertEqual([(x["nome"], x["cargo"], x["bruto"], x["liquido"]) for x in r],
                         [("DORA ROCHA DA SILVA", "VEREADOR (A)", 8300.0, 3572.65),
                          ("EDU HOLANDA", "VEREADOR(A)", 9300.0, 6934.88),
                          ("FELIPE BEZERRA", "VEREADOR", 8200.0, 6269.62)])   # não o total da unidade

    def test_ler_a_diarias(self):
        r = am.ler_a(A_PREF)
        self.assertEqual([x.get("tipo") for x in r], [None, "diárias de viagem", None])

    def test_ler_b(self):
        r = am.ler_b(B)
        self.assertEqual([(x["nome"], x["cargo"], x["bruto"], x["liquido"]) for x in r],
                         [("FABIO JOSE VIANA", "Vereador", 10000.0, 4446.85),
                          ("GABI RODRIGUES", "Assessor de Gabinete CC - 4", 1800.0, 1662.32),
                          ("HELIO PIRES", "Vereador Presidente", 12000.0, 6000.0),
                          ("IARA BAPTISTA", "Chefe do Arquivo CC-7", 2000.0, 1800.0)])

    def test_ler_b_bloco_que_nao_fecha(self):
        torto = B.replace("4.446,85", "4.000,00")
        self.assertEqual([x["nome"] for x in am.ler_b(torto)], ["HELIO PIRES", "IARA BAPTISTA"])

    def test_ler_c(self):
        r = am.ler_c(C)
        self.assertEqual([(x["nome"], x["cargo"], x["bruto"], x["liquido"]) for x in r],
                         [("JULIO DIAS DE MATOS", "VEREADOR", 10432.0, 7932.0),
                          ("KATIA COELHO", "AGENTE ADMINISTRATIVO", 1924.6, 1662.89)])

    def test_ler_d(self):
        r = am.ler_d(D)
        self.assertEqual([(x["nome"], x["cargo"], x["bruto"], x["liquido"]) for x in r],
                         [("LUIZ BARBOSA DE SOUZA", "Vereador (depto. PRESIDENTE)", 8757.84, 6698.22),
                          ("MARIO MONTEIRO RAMOS", "Vereador", 6464.12, 5253.11),
                          ("NINA TERÇO", "Diretora", 3000.0, 2700.0)])

    def test_coletar(self):
        # O arquivo de 08/2026 traz a folha de 09/2026 (como em Benjamin Constant): vale o mês escrito dentro.
        arqs = {"FOLPAG-08-2026.TXT": B, "FOLPAG-04-2026.TXT": D, "FOLPAG-03-2026.TXT": E}
        h = HttpFalso(_pagina(arqs), arqs)
        linhas, resumo = am.coletar(ORGAO, 12, http=h)
        self.assertEqual(h.pedidos[0], "https://transparencia-am.com.br/a2049g106/")
        self.assertEqual(sorted((l.competencia, l.nome, l.mandato) for l in linhas),
                         [("2026-04", "LUIZ BARBOSA DE SOUZA", "vereador"), ("2026-04", "MARIO MONTEIRO RAMOS", "vereador"),
                          ("2026-09", "FABIO JOSE VIANA", "vereador"), ("2026-09", "HELIO PIRES", "vereador")])
        self.assertEqual(resumo["ultimo_mes"], "2026-09")
        self.assertEqual(resumo["meses_publicados"], 2)
        for l in linhas:
            d = asdict(l)
            self.assertNotIn(CPF, str(d))
            self.assertNotIn(PIS, str(d))
            self.assertEqual(d["empresa"], "transparenciaam")

    def test_coletar_limite_de_meses(self):
        arqs = {"FOLPAG-04-2026.TXT": A, "FOLPAG-01-2026.TXT": A_TAB}
        linhas, resumo = am.coletar(ORGAO, 1, http=HttpFalso(_pagina(arqs), arqs))
        self.assertEqual({l.competencia for l in linhas}, {"2026-04"})
        self.assertEqual(len(linhas), 2)

    def test_coletar_prefeitura(self):
        arqs = {"FOLPAG-03-2026.TXT": A_PREF}
        org = ORGAO | {"orgao": "prefeitura"}
        linhas, _ = am.coletar(org, 12, http=HttpFalso(_pagina(arqs), arqs))
        self.assertEqual([(l.mandato, l.bruto, l.situacao) for l in linhas],
                         [("prefeito", 25000.0, "folha mensal"), ("prefeito", 5000.0, "diárias de viagem")])

    def test_sem_pagina(self):
        with self.assertRaises(SemConsulta):
            am.coletar(ORGAO, 12, http=HttpFalso(None, {}))

    def test_sem_arquivos(self):
        with self.assertRaises(SemConsulta):
            am.coletar(ORGAO, 12, http=HttpFalso("<html>nada</html>", {}))

    def test_so_fortes(self):
        arqs = {"FOLPAG-06-2026.TXT": E}
        with self.assertRaisesRegex(SemConsulta, "Fortes"):
            am.coletar(ORGAO, 12, http=HttpFalso(_pagina(arqs), arqs))

    def test_mandato_do_cargo(self):
        self.assertEqual(am.mandato_do_cargo("Vereador (depto. PRESIDENTE)", True), "vereador")
        self.assertEqual(am.mandato_do_cargo("PRESIDENTE", True), "vereador")
        self.assertIsNone(am.mandato_do_cargo("PRESIDENTE", False))
        self.assertIsNone(am.mandato_do_cargo("CHEFE DE GABINETE DO PREFEITO", False))


if __name__ == "__main__":
    unittest.main()
