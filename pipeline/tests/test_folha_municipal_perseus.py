"""Robô da Perseus Data sem rede: página, listas do Drive e textos de PDF falsos (nomes e números inventados)."""

import json
import unittest
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import perseus

PAGINA = """<html><script>var UseyourDrive_vars = {"ajax_url":"https:\\/\\/www.perseusdata2.com\\/camarax\\/wp-admin\\/admin-ajax.php",
"refresh_nonce":"abc123","recaptcha":""};</script>
<div id='UseyourDrive-tok1' class='wpcp-module UseyourDrive files jsdisabled' data-list='files' data-token='tok1'
 data-account-id='999' data-id='' data-path='bnVsbA==' data-sort='name:asc'></div></html>"""


def pasta(eid, nome):
    return f"<div class='entry    folder ' data-id='{eid}' data-name='{nome}'>\n<div class='entry_block'></div></div>"


def arquivo(eid, nome, ext="pdf"):
    return (f"<div class='entry file  ' data-id='{eid}' data-name='{nome}'>\n<div class='entry_block'>"
            f"<a class='entry_link' data-name='{nome}.{ext}' title='{nome}.{ext} (94 KB)'>"
            f"<span>{nome}.{ext}</span></a></div></div>")


def lista(*itens, pai="raiz"):
    return "<div class='files'>" + f"<div class='entry folder pf' data-id='{pai}' data-name='..'></div>" + \
        "".join(itens) + "</div>"


# Câmara X: raiz → anos → meses → PDFs (como Barreirinha e Tefé).
PASTAS = {
    "": lista(pasta("a2019", "2019"), pasta("a2025", "2025"), pasta("a2026", "2026"),
              pasta("rel", "RELAÇÃO DE SERVIDORES"), arquivo("decl", "DECLARAÇÃO CONTRATO")),
    "a2025": lista(pasta("m1225", "12-Dezembro")),
    "a2026": lista(pasta("m0126", "01-Janeiro"), pasta("m0226", "02 FEVEREIRO"), pasta("m0326", "3. Março"),
                   pasta("m1126", "11 NOVEMBRO")),
    "m1225": lista(arquivo("f1225", "Folha Vereadores"), arquivo("r1225", "Resumo Vereadores"),
                   arquivo("c1225", "Folha Comissionados")),
    "m0126": lista(arquivo("f0126", "Folha Vereadores"), arquivo("e0126", "Folha Efetivos")),
    "m0226": lista(arquivo("f0226", "Folha Vereadores (1)"), pasta("d13", "13º Adiantamento")),
    "m0326": lista(arquivo("f0326", "Folha Vereador")),
    "m1126": lista(),   # pasta do mês criada, ainda vazia
    "d13": lista(arquivo("x13", "Folha Vereadores")),
    "rel": lista(arquivo("xrel", "Relação de servidores")),
}

EXTRATO = """ESTADO DO AMAZONAS Página: 1 / 1
Data: 21/09/2026
CAMARA MUNICIPAL DE X
Relatório de Extrato Mensal da Folha Folha: Mensal - Integral
Mês/Ano: {mes:02d}/{ano}
CódigoFuncionário C.P.F. Admissão Categoria Sal. Contrat Base Prev Base I.R.R.F F.G.T.S H.Mês
71ANA BATISTA DE SOUZA 1234567890101/01/2025 Mensalista 9.371,45 9.371,45 8.004,20 0,00220,00
Cargo:VEREADOR (A) Estrutura Organizacional VEREADORES Nível / Classe / Referência: VEREADORES - -
1HORAS NORMAIS 30,00 9.371,45 P 50 I.N.S.S. 14,00 988,07 D
Total Proventos: 9.371,45
260 EMPRESTIMO CONSIGNADO 0,00 3.280,00 D
Total Descontos: 5.560,49
Total Líquido: R$ 3.810,96
CódigoFuncionário C.P.F. Admissão Categoria Sal. Contrat Base Prev Base I.R.R.F F.G.T.S H.Mês
64BRUNO CÉSAR LIMA 98765432100 01/01/2025 Mensalista 9.371,45 9.371,45 7.625,02 0,00220,00
Cargo:VEREADOR PRESIDENTEEstrutura Organizacional VEREADORES Nível / Classe / Referência: VEREADORES - -
7HORAS LICENÇA SEM VENCIMENTOS 30,00 9.371,45 P 46 DESCONTO HORAS AFASTADO 30,00 9.371,45 D
Total Proventos: 9.371,45 Total Descontos: 9.371,45
Total Líquido: R$ 0,00
Desenvolvedor: BETHA SISTEMAS - DIRETORIA DE PRODUTOS Sistema: Folha
"""

RESUMO_BETHA = """ESTADO DO AMAZONAS Página: 1 / 2
PREFEITURA MUNICIPAL DE Y
02/2026 à 02/2026
Relatório de Resumo da Folha por Funcionário
Código Funcionário Salário contratual Salário família Total proventos Previdência/Assist. I.R.R.F. Total descontos Líquido
Cargo: 189-PROFESSOR(A)
10157 - 0 CARLA GOMES R$ 3.207,08 R$ 0,00 R$ 3.527,79 R$ 448,99 R$ 0,00 R$ 448,99 R$ 3.078,80
Cargo: PREFEITO
14371 - 0 DANIEL ROSÁRIO R$ 23.223,83 R$ 0,00 R$ 23.223,83 R$ 988,07 R$ 5.218,83 R$ 6.206,90 R$ 17.016,93
Total de registros da Secretaria: 1 Total: R$ 23.223,83 R$ 0,00 R$ 23.223,83 R$ 988,07 R$ 5.218,83 R$ 6.206,90 R$ 17.016,93
Cargo: SUBPREFEITO
14619 - 0 EDUARDO FREIRE R$ 8.159,72 R$ 0,00 R$ 8.159,72 R$ 943,86 R$ 1.088,36 R$ 2.032,22 R$ 6.127,50
Cargo: VICE-PREFEITO
14372 - 0 FABIANA BARBOSA R$ 17.135,42 R$ 0,00 R$ 17.135,42 R$ 988,07 R$ 3.544,52 R$ 8.113,58 R$ 9.021,84
"""

SINTETICA = """CAMARA MUNICIPAL DE Z
Folha Sintética
Março/2026-0
Departamento: 01.01.000 AGENTE POLITICOS
Divisão: 01.01.001 VEREADORES
Matric Nome Cargo Rem. Básica Outros Rend Total Rend Descontos Previdência I.R. Sal. Fam Líquido
265 GABRIEL RICA JUNIOR VEREADOR 12.495,27 0,00 12.495,27 4.373,00 988,07 2.151,48 0,00 4.982,72
NETO
270 HELENA LEMOS DE ALMEIDA VEREADOR 12.495,27 100,00 12.595,27 4.373,00 988,07 2.255,75 0,00 4.978,45
Total de Servidores: 2 24.990,54 0,00 24.990,54 8.746,00 1.976,14 4.407,23 0,00 9.961,17
"""

RELACAO = """CAMARA MUNICIPAL DE W
Página 1 de 1
Relação dos Funcionarios
Referencia : 10/2026 - Folha Mensal / Vinculo: Agente Político
Mat. Nome Cargo
Admissão Proventos Descontos Líquido
299 IVO LOPES DA SILVA 01/01/2025 VEREADOR 10.000,00 6.401,20 3.598,80
113 JULIA REGINA LEITE DE 01/01/2025 VEREADOR 10.000,00 6.005,48 3.994,52
OLIVEIRA
433 KARINA RAITZ 01/01/2025 PRESIDENTE 9.533,33 6.177,15 3.356,18
Quantidade Total: 3
Fiorilli S/C Software Ltda.
"""

NOMINAL = """CAMARA MUNICIPAL DE W
Mês/Ano
AV A, 1, Centro. W-AM 11/2025
Folha Mensal
Relação Nominal
Data Regime Situação Total Bruto Total do Mês Líquido
Nome Cargo/Função/Emprego
Admissão Jurídico Funcional (R$) (R$) (R$)
Órgão: CM W
KARINA RAITZ 01/01/2025 PRESIDENTE 11.000,00 11.000,00 4.445,94
IVO LOPES DA SILVA 01/01/2025 VEREADOR 10.000,00 10.000,00 3.625,23
Quantidade do Órgão: 2 21.000,00 21.000,00 8.071,17
"""

ANALITICA = """CAMARA MUNICIPAL DE V Mês/Ano
RUA A, 1, CENTRO. V-AM 07/2026
Página 1 de 1
Folha de Pagamento
Vínculo: 06 - AGENTE POLITICO
Matrícula Nome do Trabalhador QTD. DEP CPF: PIS: Admissão Cargo
92-1 LUIZ LAURENTINO DA SILVA 0 123.456.789-01 123.45678.90-1 01/01/2025 0041 - VEREADOR
P 002 SUBSIDIO 30.00D 9.200,00 D 504 CONSIGNACAO CEF 1.00 2.999,99
Base FGTS Valor FGTS Base Prev. Base IRRF Proventos Descontos Líquido
0,00 0,00 9.200,00 9.200,00 9.200,00 5.337,61 3.862,39
Matrícula Nome do Trabalhador QTD. DEP CPF: PIS: Admissão Cargo
525-1 MARTA GONÇALVES 1 123.456.789-01 123.45678.90-1 01/01/2025 0012 - VEREADOR 2º SECRETÁRIO
P 001 SALARIO BASE 30.00D 9.200,00
Base FGTS Valor FGTS Base Prev. Base IRRF Proventos Descontos Líquido
0,00 0,00 9.200,00 9.200,00 9.200,00 2.337,62 6.862,38
Matrícula Nome do Trabalhador QTD. DEP CPF: PIS: Admissão Cargo
5-1 NILO MONTEIRO PINTO 0 123.456.789-01 123.45678.90-1 01/01/2025 0090 - SECRETARIO LEGISLATIVO
P 001 SALARIO BASE 30.00D 4.401,50
Base FGTS Valor FGTS Base Prev. Base IRRF Proventos Descontos Líquido
4.401,50 352,12 4.401,50 4.401,50 4.401,50 356,76 4.044,74
Matrícula Nome do Trabalhador QTD. DEP CPF: PIS: Admissão Cargo
6-1 OTAVIO PIRES 0 123.456.789-01 123.45678.90-1 01/01/2025 0091 - TESOUREIRO
Base FGTS Valor FGTS Base Prev. Base IRRF Proventos Descontos Líquido
4.083,33 326,66 4.083,33 4.083,33 4.083,33 318,58 3.764,75
"""


class PortalFalso(perseus.Portal):
    def __init__(self, pastas=None, pagina=PAGINA, textos=None):
        super().__init__(pausa=0)
        self.pastas, self.html, self.pedidos, self.baixados = pastas or PASTAS, pagina, [], []
        self.textos = textos or {}

    def pedir(self, url, form=None):
        self.pedidos.append((url, form))
        if form is None:
            return 200, self.html.encode()
        assert form["action"] == "useyourdrive-get-filelist" and form["_ajax_nonce"] == "abc123", form
        assert form["listtoken"] == "tok1" and form["account_id"] == "999", form
        p = form["lastFolder"]
        return 200, json.dumps({"folderPath": (form["folderPath"] or "") + "/" + p, "html": self.pastas[p]}).encode()

    def baixar(self, modulo, arquivo_id):
        self.baixados.append(arquivo_id)
        return b"%PDF-" + arquivo_id.encode()


def texto_por_id(textos):
    def f(dados, apertado=False):
        return textos[dados[5:].decode()]
    return f


CAMARA = {"uf": "AM", "municipio": "X", "orgao": "camara", "ibge": "1300508", "empresa": "outra:perseusdata2.com",
          "link": "https://www.perseusdata2.com/camarax/servidores/#1FczUj6"}


class TestPerseus(unittest.TestCase):
    def test_coleta_camara_pelas_pastas_do_drive(self):
        textos = {i: EXTRATO.format(ano=a, mes=m) for i, a, m in
                  (("f1225", 2025, 12), ("f0126", 2026, 1), ("f0226", 2026, 2), ("f0326", 2026, 3))}
        p = PortalFalso()
        with mock.patch.object(perseus, "_texto_pdf", texto_por_id(textos)):
            linhas, resumo = perseus.coletar(CAMARA, 3, p, hoje=date(2026, 12, 5))
        # só a folha dos vereadores; nada de 13º, resumo, comissionados, efetivos, relação ou ano velho
        self.assertEqual(p.baixados, ["f0326", "f0226", "f0126"])
        self.assertEqual(resumo["ultimo_mes"], "2026-03")
        self.assertEqual(resumo["meses_publicados"], 3)
        self.assertEqual(resumo["consulta"], "https://www.perseusdata2.com/camarax/servidores/")
        self.assertEqual(resumo["cargos"], "VEREADOR (A); VEREADOR PRESIDENTE")
        self.assertEqual(len(linhas), 6)
        ana = next(x for x in linhas if x.competencia == "2026-02" and x.nome.startswith("ANA"))
        self.assertEqual((ana.nome, ana.mandato, ana.bruto, ana.liquido, ana.empresa, ana.ibge),
                         ("ANA BATISTA DE SOUZA", "vereador", 9371.45, 3810.96, "perseus", 1300508))
        bruno = next(x for x in linhas if x.competencia == "2026-02" and x.nome.startswith("BRUNO"))
        self.assertEqual((bruno.nome, bruno.cargo, bruno.bruto, bruno.liquido),
                         ("BRUNO CÉSAR LIMA", "VEREADOR PRESIDENTE", 9371.45, 0.0))
        # a pasta "a2019" (ano velho) nem é aberta
        self.assertNotIn("a2019", [f["lastFolder"] for _, f in p.pedidos if f])

    def test_nenhum_cpf_nem_data_nas_linhas(self):
        textos = {"f0326": EXTRATO.format(ano=2026, mes=3)}
        with mock.patch.object(perseus, "_texto_pdf", texto_por_id(textos)):
            linhas, _ = perseus.coletar(CAMARA, 1, PortalFalso(), hoje=date(2026, 12, 5))
        for x in linhas:
            for v in vars(x).values():
                self.assertNotRegex(str(v), r"\d{9,}|\d{2}/\d{2}/\d{4}|\d{3}\.\d{3}\.\d{3}")

    def test_mes_do_cabecalho_vale_mais_que_a_pasta(self):
        textos = {"f0326": EXTRATO.format(ano=2026, mes=4)}
        with mock.patch.object(perseus, "_texto_pdf", texto_por_id(textos)):
            linhas, resumo = perseus.coletar(CAMARA, 1, PortalFalso(), hoje=date(2026, 12, 5))
        self.assertEqual({x.competencia for x in linhas}, {"2026-04"})
        self.assertIn("diz 2026-04", resumo["obs"])

    def test_sem_drive_na_pagina(self):
        with self.assertRaises(SemConsulta):
            perseus.coletar(CAMARA, 3, PortalFalso(pagina="<html>nada</html>"), hoje=date(2026, 12, 5))

    def test_sem_arquivo_de_folha(self):
        pastas = {"": lista(pasta("a2026", "2026")), "a2026": lista(pasta("m", "01"), arquivo("t", "Tabela cargos")),
                  "m": lista()}
        with self.assertRaises(SemConsulta):
            perseus.coletar(CAMARA, 3, PortalFalso(pastas=pastas), hoje=date(2026, 12, 5))

    def test_link_de_outra_empresa(self):
        with self.assertRaises(SemConsulta):
            perseus.coletar(CAMARA | {"link": "https://exemplo.am.gov.br/"}, 3, PortalFalso())


class TestLeitores(unittest.TestCase):
    def ler(self, texto, orgao="camara", nome="Folha.pdf"):
        with mock.patch.object(perseus, "_texto_pdf", lambda d, apertado=False: texto):
            return perseus.ler_arquivo(b"%PDF-1", nome, orgao)

    def test_betha_resumo_prefeito_e_vice(self):
        achados, comp, _, _ = self.ler(RESUMO_BETHA, "prefeitura")
        self.assertEqual(comp, (2026, 2))
        self.assertEqual([(a.mandato, a.nome, a.cargo, a.bruto, a.liquido) for a in achados],
                         [("prefeito", "DANIEL ROSÁRIO", "PREFEITO", 23223.83, 17016.93),
                          ("vice-prefeito", "FABIANA BARBOSA", "VICE-PREFEITO", 17135.42, 9021.84)])

    def test_infortread_sintetica_com_nome_sobreposto(self):
        achados, comp, _, _ = self.ler(SINTETICA)
        self.assertEqual(comp, (2026, 3))
        self.assertEqual([(a.nome, a.bruto, a.liquido) for a in achados],
                         [("GABRIEL RICA JUNIOR", 12495.27, 4982.72),
                          ("HELENA LEMOS DE ALMEIDA NETO", 12595.27, 4978.45)])

    def test_fiorilli_relacao_nome_em_duas_linhas_e_presidente(self):
        achados, comp, vinculo, _ = self.ler(RELACAO, nome="01.FOPAG - VEREADORES - REF. OUTUBRO DE 2026.pdf")
        self.assertEqual((comp, vinculo), ((2026, 10), "Agente Político"))
        self.assertEqual([(a.mandato, a.nome, a.cargo, a.bruto, a.liquido) for a in achados],
                         [("vereador", "IVO LOPES DA SILVA", "VEREADOR", 10000.0, 3598.8),
                          ("vereador", "JULIA REGINA LEITE DE OLIVEIRA", "VEREADOR", 10000.0, 3994.52),
                          ("vereador", "KARINA RAITZ", "PRESIDENTE", 9533.33, 3356.18)])

    def test_fiorilli_relacao_nominal(self):
        achados, comp, _, _ = self.ler(NOMINAL, nome="01.FOPAG - VEREADORES - REF. NOVEMBRO DE 2025.pdf")
        self.assertEqual(comp, (2025, 11))
        self.assertEqual([(a.mandato, a.nome, a.cargo, a.bruto, a.liquido) for a in achados],
                         [("vereador", "KARINA RAITZ", "PRESIDENTE", 11000.0, 4445.94),
                          ("vereador", "IVO LOPES DA SILVA", "VEREADOR", 10000.0, 3625.23)])

    def test_fiorilli_analitica_sem_servidores_da_camara(self):
        achados, comp, vinculo, _ = self.ler(ANALITICA, nome="JULHO.pdf")
        self.assertEqual(comp, (2026, 7))
        self.assertEqual(vinculo, "AGENTE POLITICO")
        self.assertEqual([(a.nome, a.cargo, a.bruto, a.liquido) for a in achados],
                         [("LUIZ LAURENTINO DA SILVA", "VEREADOR", 9200.0, 3862.39),
                          ("MARTA GONÇALVES", "VEREADOR 2º SECRETÁRIO", 9200.0, 6862.38)])

    def test_pdf_so_imagem(self):
        achados, _, _, obs = self.ler("   ")
        self.assertEqual((achados, obs), ([], "PDF só com imagem"))

    def test_pdf_com_fonte_sem_mapa(self):
        achados, _, _, obs = self.ler("(cid:1)(cid:2)" * 40)
        self.assertEqual(achados, [])
        self.assertIn("ilegível", obs)

    def test_limpar_apaga_cpf_pis_e_datas(self):
        l = perseus.limpar("71ANA SOUZA 1234567890101/01/2025 Mensalista 9.371,45\n"
                           "92-1 LUIZ 0 123.456.789-01 123.45678.90-1 01/01/2025 0041 - VEREADOR 1.234.567,89")
        self.assertNotRegex(" ".join(l), r"\d{5,}|/20|\d{3}\.\d{3}\.\d{3}")
        self.assertIn("9.371,45", l[0])
        self.assertIn("1.234.567,89", l[1])


class TestDatar(unittest.TestCase):
    def test_datas(self):
        casos = [
            (("01.FOPAG.PUBLICAÇÃO - VEREADORES - REF. MARÇO DE 2026.pdf", ("2026", "03")), (2026, 3)),
            (("Folha Vereadores (1).pdf", ("2026", "08 AGOSTO")), (2026, 8)),
            (("Folha Vereadores.pdf", ("2025", "9. Setembro")), (2025, 9)),
            (("01 - Folha de Pagamentos - Janeiro 2025.pdf", ("2025", "Folhas de Pagamentos - 2025")), (2025, 1)),
            (("Folha Pagamento_Fev_2025.pdf", ("2025", "02")), (2025, 2)),
            (("JAN2025.pdf", ("2025", "01")), (2025, 1)),
            (("JUNHO.pdf", ("2026", "06")), (2026, 6)),
            (("Folha de Pagamento - Abril.pdf", ("2026", "4")), (2026, 4)),
            (("x.pdf", ("2026", "01", "PASTA 01")), (2026, 1)),
            (("Folha.pdf", ("2026",)), None),
        ]
        for (nome, caminho), esperado in casos:
            self.assertEqual(perseus.datar(nome, caminho), esperado, nome)

    def test_escolher_prefere_vereadores(self):
        a = [perseus.Arquivo(str(i), n, ("2026", "01"), 2026, 1, {}) for i, n in
             enumerate(["01 - JANEIRO 2026.pdf", "Folha Vereadores.pdf"])]
        b = [perseus.Arquivo("9", "01 - FEVEREIRO 2026.pdf", ("2026", "02"), 2026, 2, {})]
        e = perseus.escolher(a + b)
        self.assertEqual([x.nome for x in e[(2026, 1)]], ["Folha Vereadores.pdf"])
        self.assertEqual([x.nome for x in e[(2026, 2)]], ["01 - FEVEREIRO 2026.pdf"])

    def test_entradas_com_extensao(self):
        e = perseus.entradas(lista(pasta("p1", "2026"), arquivo("f1", "Folha Vereadores (1)")))
        self.assertEqual([(x.id, x.nome, x.pasta) for x in e],
                         [("p1", "2026", True), ("f1", "Folha Vereadores (1).pdf", False)])


if __name__ == "__main__":
    unittest.main()
