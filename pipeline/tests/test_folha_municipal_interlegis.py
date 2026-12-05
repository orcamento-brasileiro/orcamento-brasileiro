"""Testes do robô das Câmaras com o Portal Modelo do Interlegis (folha_municipal/robos/interlegis.py), sem rede: um
site Plone falso com pastas e arquivos, e trechos de texto como os PDFs das Câmaras saem do leitor de PDF.

    uv run -q python -m unittest tests.test_folha_municipal_interlegis
"""

from __future__ import annotations

import unittest
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import interlegis as il

BASE = "https://www.exemplo.al.leg.br"
ORGAO = {"ibge": "2700000", "uf": "AL", "municipio": "Exemplo", "orgao": "camara", "empresa": "interlegis",
         "link": f"{BASE}/transparencia/recursos-humanos/folha-de-pagamento", "site": BASE}


def _pagina(links: list[tuple[str, str]], molduras: list[str] = (), titulo: str = "Página") -> bytes:
    a = "".join(f'<a href="{h}">{t}</a>' for t, h in links)
    i = "".join(f'<iframe src="{s}"></iframe>' for s in molduras)
    menu = f'<a href="{BASE}/institucional/noticias">Notícias</a><a href="https://facebook.com/x">f</a>'
    return (f'<html><head><title>{titulo} — Câmara</title></head><body><nav>{menu}</nav>'
            f'<div id="content"><div id="content-core">{a}{i}</div></div>'
            f'<div id="portal-footer">rodapé</div></body></html>').encode()


CSV_JAN = ('"CÂMARA MUNICIPAL DE EXEMPLO",,,,,,\n"MÊS JANEIRO/2026",,,,,,\n'
           '"160","ANA CAROLINA SILVA QUEIROZ","VEREADOR (A)","ELETIVO","9.901,91","3.389,55","6.512,36"\n'
           '"170","ICARO NATAN BARROS ABREU","ASSESSOR ESPECIAL DA PRESIDENCIA","COMISSIONADO","1.688,54","121,57",'
           '"1.566,97"\n').encode("cp1252")
CSV_FEV = CSV_JAN.replace(b"JANEIRO", b"FEVEREIRO")


class SiteFalso(il.Site):
    """Responde pelo endereço; guarda o que foi pedido."""

    def __init__(self, respostas: dict[str, tuple[str, bytes]]):
        self.respostas = respostas
        self.pedidos: list[str] = []

    def baixar(self, url):
        self.pedidos.append(url)
        if url not in self.respostas:
            return 404, "text/html", b"", url
        tipo, corpo = self.respostas[url]
        return 200, tipo, corpo, url


class Datar(unittest.TestCase):
    def d(self, titulo, url=f"{BASE}/transparencia/rh/arquivo/at_download/file"):
        a = il.datar(il.Arquivo(titulo=titulo, url=url))
        return (a.ano, a.mes) if a else None

    def test_formatos_de_mes(self):
        self.assertEqual(self.d("FOLHA DE PAG JANEIRO 2026"), (2026, 1))
        self.assertEqual(self.d("Folha de Pagamento - 5 - 2025.pdf"), (2025, 5))
        self.assertEqual(self.d("", f"{BASE}/rh/folha-de-pagamento-2026/folha-de-pagamento-2026-03.csv/at_download/file"),
                         (2026, 3))
        self.assertEqual(self.d("FOLHA DE PAGAMENTO 04_2025.pdf"), (2025, 4))
        self.assertEqual(self.d("09. Folha Mensal_SET-2025.pdf"), (2025, 9))
        self.assertEqual(self.d("Lista Nominal março 2026.pdf"), (2026, 3))
        self.assertEqual(self.d("", f"{BASE}/transparencia/Folha/2015/CSV/F201510.csv"), (2015, 10))

    def test_mes_da_pasta(self):
        # "sintetico 05.csv" na pasta 2026/maio: o mês vem da pasta, o ano da pasta de cima
        url = f"{BASE}/transparencia/folhas-de-pagamento/2026/maio/@@download/file/sintetico%2005.csv"
        self.assertEqual(self.d("sintetico 05.csv", url), (2026, 5))

    def test_o_titulo_vale_mais_que_a_pasta(self):
        # Rio das Flores guarda todos os meses numa pasta chamada "marco"
        url = f"{BASE}/remuneracao/marco/relatorio-de-remuneracao-de-servidores-junho-2026/at_download/file"
        self.assertEqual(self.d("Relatório de Remuneração de Servidores - JUNHO 2026.pdf", url), (2026, 6))

    def test_fora_da_folha(self):
        self.assertIsNone(self.d("FOLHA DE PAG 13º JANEIRO 2026"))
        self.assertIsNone(self.d("Transparencia Diária - março 2026.pdf"))
        self.assertIsNone(self.d("padrão remuneratório 2024.pdf"))
        self.assertIsNone(self.d("Organograma"))


class LerTabela(unittest.TestCase):
    def test_sem_cabecalho_bruto_e_liquido_pela_conta(self):
        achados = il.ler_tabela(il.tabela(CSV_JAN, "csv"))
        self.assertEqual(len(achados), 1)
        a = achados[0]
        self.assertEqual((a.nome, a.cargo, a.bruto, a.liquido),
                         ("ANA CAROLINA SILVA QUEIROZ", "VEREADOR (A)", 9901.91, 6512.36))

    def test_cabecalho_e_presidente_eletivo(self):
        csv = ("NOME,FORMA DE INGRESSO,ADMISSAO,CARGO,SITUACAO,SALARIO,PREVIDENCIA,DESCONTOS\n"
               "ALAN OLIVEIRA DO AMARAL,CARGO ELETIVO,01/01/2025,PRESIDENTE,ATIVO,10200,988.08,5372.4\n"
               "AUGUSTO CALISSON DE ALMEIDA,CARGO ELETIVO,01/01/2025,VEREADOR,ATIVO,9500,988.08,1327.77\n"
               "MARIA DA SILVA SOUZA,COMISSIONADO,01/01/2025,CHEFE DE GABINETE,ATIVO,5000,,\n").encode()
        achados = il.ler_tabela(il.tabela(csv, "csv"))
        self.assertEqual([(a.nome, a.bruto, a.liquido) for a in achados],
                         [("ALAN OLIVEIRA DO AMARAL", 10200.0, None), ("AUGUSTO CALISSON DE ALMEIDA", 9500.0, None)])

    def test_coluna_total_e_nao_a_deducao_do_teto(self):
        csv = ("Vereadores;Tipo de Vínculo;Cargo/Função;Sálario/ Subsídio;TOTAL;Desconto Previd.;TOTAL;"
               "Dedução Teto Remuneratório R$17.501,86 (*);Remunera-ção Líquida\n"
               "Carlos Pinto da Paixão;Agente Político;Vereador; 8.500,00 ; 9.007,00 ; 988,07 ; 2.145,12 ; -   ;"
               " 6.861,88 \n").encode()
        a = il.ler_tabela(il.tabela(csv, "csv"))[0]
        self.assertEqual((a.nome, a.bruto, a.liquido), ("Carlos Pinto da Paixão", 9007.0, 6861.88))

    def test_sem_coluna_de_cargo_eletivo_na_camara(self):
        csv = ('"MATRÍCULA","SERVIDOR","SITUAÇÃO","BRUTO","DESCONTOS","LIQUÍDO"\n'
               '"66","GENIVAL PEDRO DA SILVA","ELETIVO","8.000,00","4.198,67","3.801,33"\n'
               '"104","ADAIR JOSE DOS SANTOS","COMISSIONADO CELETISTA","1.621,00","121,57","1.499,43"\n').encode()
        a = il.ler_tabela(il.tabela(csv, "csv"), "camara")
        self.assertEqual([(x.nome, x.cargo, x.mandato, x.bruto, x.liquido) for x in a],
                         [("GENIVAL PEDRO DA SILVA", "ELETIVO", "vereador", 8000.0, 3801.33)])
        self.assertEqual(il.ler_tabela(il.tabela(csv, "csv"), "prefeitura"), [])

    def test_lotacao_de_gabinete_nao_e_vereador(self):
        csv = ("Matrícula;Nome;Cargo;Lotação;Valor bruto\n"
               "1;ADRIANA ALVES DOS SANTOS;CHEFE DE GABINETE PARLAMENTAR;GABINETE DE VEREADOR;14589,05\n"
               "2;ALECSANDRO DE MELO;VEREADOR;VEREADORES ATIVOS;22865,16\n").encode()
        self.assertEqual([a.nome for a in il.ler_tabela(il.tabela(csv, "csv"))], ["ALECSANDRO DE MELO"])

    def test_bloco_do_decimo_terceiro_fica_de_fora(self):
        csv = ("Competência: DEZEMBRO/2025;;;;\n"
               "Vereadores;Tipo de Vínculo;Cargo/Função;Sálario/ Subsídio;TOTAL;Remunera-ção Líquida\n"
               "Fernanda Felix Bitencourt;Agente Político;Vereador; 8.500,00 ; 10.756,66 ; 5.458,80 \n"
               ";;;;\nCompetência:13º SALÁRIO/2025;;;;\n"
               "Vereadores;Tipo de Vínculo;Cargo/Função;Sálario/ Subsídio;TOTAL;Remunera-ção Líquida\n"
               "Fernanda Felix Bitencourt;Agente Político;Vereador; 8.500,00 ; 8.500,00 ; 6.537,72 \n").encode()
        a = il.ler_tabela(il.tabela(csv, "csv"))
        self.assertEqual([(x.nome, x.bruto, x.liquido) for x in a], [("Fernanda Felix Bitencourt", 10756.66, 5458.8)])


class Numero(unittest.TestCase):
    def test_formatos(self):
        self.assertEqual(il.numero("9.901,91"), 9901.91)
        self.assertEqual(il.numero("R$ 13.000,00"), 13000.0)
        self.assertEqual(il.numero("988.08"), 988.08)
        self.assertEqual(il.numero("9.901.91"), 9901.91)   # ponto no lugar da vírgula, como saiu num CSV
        self.assertIsNone(il.numero(" -   "))


class LerTexto(unittest.TestCase):
    def test_uma_linha_por_pessoa(self):
        texto = ("CAMARA MUNICIPAL DE VALENCA\nRELATÓRIO POR TIPO DE VINCULO\n"
                 "30518 EDUARDO LIMA SANTANA DE AVILA 01/01/2021 AGENTE POLITICO VEREADOR VER 13.000,00\n"
                 "30600 JOAO PEREIRA DOS SANTOS 01/01/2021 ASSESSOR DE VEREADOR CC1 3.000,00\n")
        a = il.ler_texto(texto)
        self.assertEqual([(x.nome, x.bruto, x.liquido) for x in a], [("EDUARDO LIMA SANTANA DE AVILA", 13000.0, None)])

    def test_legislador_municipal_e_vereador(self):
        texto = ("MATRICULA NOME CARGO/FUNÇÃO REMUNERAÇÃO BRUTA DESCONTOS LÍQUIDOS\n"
                 "1572 MARCOS ROBERTO SILVA LEGISLADOR MUNICIPAL 14.255,30 0,00 0,00 3.701,40 10.553,90\n"
                 "627 MYCHAJLO HALAJKO JUNIOR PENSÃO JUDICIAL 7.127,65 0,00 0,00 1.211,31 5.916,34\n")
        a = il.ler_texto(texto)
        self.assertEqual([(x.nome, x.cargo, x.bruto, x.liquido) for x in a],
                         [("MARCOS ROBERTO SILVA", "LEGISLADOR MUNICIPAL", 14255.3, 10553.9)])

    def test_varios_valores_bruto_maior_e_liquido_pela_conta(self):
        texto = ("Funcionário Salário Cargo: Salário Total proventos Previdência I.R.R.F. Total descontos Líquido\n"
                 "CARLOS EDUARDO TEIXEIRA CABANEZ R$ 7.151,34 VEREADOR R$ 0,00 R$ 7.151,34 R$ 802,68 R$ 810,70 "
                 "R$ 4.473,05 R$ 2.678,29\n")
        a = il.ler_texto(texto)[0]
        self.assertEqual((a.nome, a.cargo, a.bruto, a.liquido), ("CARLOS EDUARDO TEIXEIRA CABANEZ", "VEREADOR",
                                                                  7151.34, 2678.29))

    def test_so_liquido_quando_o_cabecalho_diz(self):
        texto = ("RELATÓRIO DE PESSOAL, CARGOS E SALÁRIOS - 08/2025\n"
                 "SERVIDOR MATRÍCULA ADMISSÃO CARGO/FUNÇÃO REMUNERAÇÃO LÍQUIDA FÉRIAS 1/3 RESCISÃO\nVEREADORES\n"
                 "1ALESSANDRO FERREIRA DE MACEDO 2258-6/1 01/01/2025 VEREADORES - R$ 7.012,06 R$ - R$ - R$ -\n")
        a = il.ler_texto(texto)[0]
        self.assertEqual((a.nome, a.bruto, a.liquido), ("ALESSANDRO FERREIRA DE MACEDO", None, 7012.06))

    def test_totais_na_linha_de_baixo(self):
        texto = ("Matrícula Nome do Trabalhador Admissão Cargo\n"
                 "62-1 ANDERSON RIBEIRO MARTINS 01/01/2025 0002 - VEREADOR(A)\n"
                 "P 002 SUBSIDIO 30.00D 3.892,00 D 008 EMPRESTIMO BANCO 1.00 1.188,59\n"
                 "Base FGTS Valor FGTS Base Prev. Base IRRF Proventos Descontos Líquido\n"
                 "0,00 0,00 3.892,00 3.892,00 3.892,00 1.544,21 2.347,79\n")
        a = il.ler_texto(texto)[0]
        self.assertEqual((a.nome, a.cargo, a.bruto, a.liquido), ("ANDERSON RIBEIRO MARTINS", "VEREADOR(A)",
                                                                  3892.0, 2347.79))

    def test_rotulos_e_cpf_nunca_sai(self):
        texto = ("Serv.: 1843/6 - ARI FERREIRA BONILHA CPF :123.456.789-09 Fx./Niv.:2008 / 000002\n"
                 "Lotação:01001 - GABINETE DO PRESIDENTE Cargo :2008 - VEREADOR Função:\n"
                 "PIS:190.04376.18-9 Nacs. : 16/02/1951\n"
                 "Total de Rendimentos è 7.952,91 Total de Descontos è 4.176,97 Total Líquido è 3.775,94\n")
        a = il.ler_texto(texto)
        self.assertEqual([(x.nome, x.cargo, x.bruto, x.liquido) for x in a],
                         [("ARI FERREIRA BONILHA", "VEREADOR", 7952.91, 3775.94)])
        self.assertNotIn("123", repr(a))

    def test_nome_com_letras_misturadas_fica_de_fora(self):
        # nome em duas linhas na célula: o PDF mistura as letras das duas
        texto = ("Vereadores Tipo de Vínculo Cargo/Função Admissão Subsídio TOTAL Líquida\n"
                 "J F o il s h é o Gonçalves Osório Agente Político Vereador 01.01.2025 8.500,00 9.486,00 5.329,60\n"
                 "José Rubens Tavares Agente Político Vereador 01.01.2025 8.500,00 9.486,00 6.575,97\n")
        self.assertEqual([x.nome for x in il.ler_texto(texto)], ["José Rubens Tavares"])


class Coletar(unittest.TestCase):
    def site(self, extra=None):
        pasta = ORGAO["link"]
        r = {
            pasta: ("text/html", _pagina([("Ano-2026", f"{pasta}/2026"), ("Ano-2019", f"{pasta}/2019")])),
            f"{pasta}/2026": ("text/html", _pagina([
                ("", f"{pasta}/2026/folha-2026-01.csv/at_download/file"),
                ("", f"{pasta}/2026/folha-2026-01.pdf/at_download/file"),
                ("FOLHA FEVEREIRO 2026", f"{pasta}/2026/folha-fevereiro/view"),
                ("13º SALÁRIO 2026", f"{pasta}/2026/decimo-terceiro/at_download/file")])),
            f"{pasta}/2019": ("text/html", _pagina([])),
            f"{pasta}/2026/folha-2026-01.csv/at_download/file": ("text/csv", CSV_JAN),
            f"{pasta}/2026/folha-fevereiro": ("text/csv", CSV_FEV),
        }
        r.update(extra or {})
        return SiteFalso(r)

    def test_coleta_um_arquivo_por_mes(self):
        s = self.site()
        linhas, resumo = il.coletar(ORGAO, 12, s)
        self.assertEqual(sorted((x.competencia, x.nome, x.bruto, x.liquido) for x in linhas),
                         [("2026-01", "ANA CAROLINA SILVA QUEIROZ", 9901.91, 6512.36),
                          ("2026-02", "ANA CAROLINA SILVA QUEIROZ", 9901.91, 6512.36)])
        self.assertTrue(all(x.mandato == "vereador" and x.empresa == "interlegis" for x in linhas))
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-02", 2))
        # o PDF de janeiro e o 13º não são baixados (o CSV do mesmo mês basta)
        self.assertFalse([u for u in s.pedidos if u.endswith(".pdf/at_download/file") or "decimo" in u])

    def test_meses_pede_so_os_ultimos(self):
        linhas, resumo = il.coletar(ORGAO, 1, self.site())
        self.assertEqual({x.competencia for x in linhas}, {"2026-02"})

    def test_sem_arquivo_e_link_para_fora(self):
        s = SiteFalso({ORGAO["link"]: ("text/html", _pagina([("Tabela de cargos", f"{BASE}/x/tabela.pdf")],
                                                              molduras=["https://folha.outra.com.br/t?cnpj=1"]))})
        with self.assertRaisesRegex(SemConsulta, "folha.outra.com.br"):
            il.coletar(ORGAO, 12, s)

    def test_arquivo_no_sapl_da_camara(self):
        pasta = ORGAO["link"]
        sapl = "https://sapl.exemplo.al.leg.br/media/sapl/public/documentoacessorioadministrativo/1/folha_janeiro_2026.csv"
        s = SiteFalso({pasta: ("text/html", _pagina([("Texto/CSV", sapl)])), sapl: ("text/csv", CSV_JAN)})
        linhas, _ = il.coletar(ORGAO, 12, s)
        self.assertEqual([(x.competencia, x.fonte) for x in linhas], [("2026-01", sapl)])

    def test_arquivos_com_mes_mas_sem_vereador(self):
        pasta = ORGAO["link"]
        s = SiteFalso({pasta: ("text/html", _pagina([("estrutura-organizacional 09 03 2026.csv",
                                                       f"{pasta}/estrutura/@@download/file/estrutura.csv")])),
                       f"{pasta}/estrutura/@@download/file/estrutura.csv": ("text/csv", b"Cargo;Nome\nDiretor;Fulano\n")})
        with self.assertRaisesRegex(SemConsulta, "nenhum arquivo com mês traz cargo de mandato"):
            il.coletar(ORGAO, 12, s)

    def test_folha_antiga_nao_entra(self):
        pasta = ORGAO["link"]
        s = SiteFalso({pasta: ("text/html", _pagina([("Folha Outubro 2020.csv", f"{pasta}/2020/out.csv")])),
                       f"{pasta}/2020/out.csv": ("text/csv", CSV_JAN)})
        with self.assertRaisesRegex(SemConsulta, "só há folha antiga .até 2020-10."):
            il.coletar(ORGAO, 12, s)

    def test_mes_listado_que_nao_abre_nao_conta(self):
        # o site lista links de meses ainda não publicados (404): conta só o que abre
        pasta = ORGAO["link"]
        s = SiteFalso({pasta: ("text/html", _pagina([("Folha Março 2026.csv", f"{pasta}/mar.csv"),
                                                       ("Folha Janeiro 2026.csv", f"{pasta}/jan.csv")])),
                       f"{pasta}/jan.csv": ("text/csv", CSV_JAN)})
        linhas, resumo = il.coletar(ORGAO, 12, s)
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-01", 1))
        self.assertEqual({x.competencia for x in linhas}, {"2026-01"})

    def test_na_camara_so_vereador(self):
        # sobrenome "PREFEITO" de uma assessora (Santo Antônio de Pádua) não vira mandato de prefeito
        pdf_txt = ("RELATÓRIO DE PESSOAL, CARGOS E SALÁRIOS - 04/2026\n"
                   "2ANA MARIA BARBOZA DA COSTA PREFEITO 2281-0/1 06/04/2026 ASSESSOR PARLAMENTAR R$ 6.156,58\n"
                   "3BRUNO LIMA NOVATO 2268-3/1 01/01/2025 VEREADOR R$ 7.075,66\n")
        pasta = ORGAO["link"]
        s = SiteFalso({pasta: ("text/html", _pagina([("Folha abril 2026", f"{pasta}/folha-04-2026.pdf")])),
                       f"{pasta}/folha-04-2026.pdf": ("application/pdf", b"%PDF-1.4 falso")})
        with mock.patch.object(il, "texto_do_pdf", return_value=pdf_txt):
            linhas, _ = il.coletar(ORGAO, 12, s)
        self.assertEqual([(x.nome, x.mandato) for x in linhas], [("BRUNO LIMA NOVATO", "vereador")])

    def test_pasta_da_folha_pede_login(self):
        pasta = ORGAO["link"]
        login = (b'<html><body><div id="content-core"><form id="login_form" action="/login_form">'
                 b'<a href="https://camara.exemplo.leg.br/mail_password_form?userid=">nova senha</a>'
                 b'</form></div></body></html>')
        s = SiteFalso({pasta: ("text/html", _pagina([("Folha de pagamento", f"{pasta}/folha-de-pagamento")])),
                       f"{pasta}/folha-de-pagamento": ("text/html", login)})
        with self.assertRaisesRegex(SemConsulta, "pede login"):
            il.coletar(ORGAO, 12, s)

    def test_link_para_empresa_com_robo(self):
        # não chama o robô da outra empresa (o mapa é que muda): fica sem-consulta dizendo qual é
        s = SiteFalso({ORGAO["link"]: ("text/html", _pagina(
            [("Salários por Colaborador", "https://webapp1-exemplo.cidade360.cloud/pronimtb_cm/index.asp?acao=4")]))})
        with self.assertRaisesRegex(SemConsulta, "link aponta para outra:cidade360.cloud"):
            il.coletar(ORGAO, 12, s)
        self.assertFalse([u for u in s.pedidos if "cidade360" in u])

    def test_pdf_so_imagem(self):
        pasta = ORGAO["link"]
        s = SiteFalso({pasta: ("text/html", _pagina([("Folha Janeiro 2026.pdf", f"{pasta}/jan/at_download/file")])),
                       f"{pasta}/jan/at_download/file": ("application/pdf", b"%PDF-1.4 imagem")})
        with mock.patch.object(il, "texto_do_pdf", return_value=""):
            with self.assertRaisesRegex(SemConsulta, "imagem"):
                il.coletar(ORGAO, 12, s)


if __name__ == "__main__":
    unittest.main()
