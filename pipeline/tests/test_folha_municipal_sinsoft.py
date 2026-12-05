"""Robô da Sinsoft sem rede: respostas falsas do portal ASP.NET (DevExpress)."""

import unittest

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import sinsoft

PAGINA = """<form method="post" action="./Pessoal_Legislativo.ASPX" id="ctl01">
<input type="hidden" name="__VIEWSTATE" id="__VIEWSTATE" value="abc&amp;1" />
<input type="hidden" name="__EVENTVALIDATION" id="__EVENTVALIDATION" value="xyz" />
<input class="dxb-hb" value="Site Prefeitura" type="submit" name="ctl00$ASPxFormLayout1$ASPxButton3" />
<select name="ctl00$ASPxFormLayout1$WebUserMesAno2$Dp_mes"><option value="1">JANEIRO</option>
<option selected="selected" value="12">DEZEMBRO</option></select>
<input id="MainContent_ASPxComboBox1_VI" name="MainContent_ASPxComboBox1_VI" type="hidden" value="11/2026" />
<input class="dxeEditArea dxeEditAreaSys" name="ctl00$MainContent$ASPxComboBox1" value="11/2026" id="x" />
<input id="MainContent_ASPxComboBox2_VI" name="MainContent_ASPxComboBox2_VI" type="hidden" value="F" />
<input type="image" name="ctl00$MainContent$ASPxPageControl1$ImageButton6" src="IMAGENS/txt.jpg" />
<script>
var dxo = new ASPxClientListBox('MainContent_ASPxComboBox1_DDD_L');
dxo.itemsValue=['11/2026','10/2026','09/2026','12/2025','12/2025','11/2025'];
var dxo = new ASPxClientListBox('MainContent_ASPxComboBox2_DDD_L');
dxo.itemsValue=['F','D'];
</script></form>"""


def csv_mes(linhas):
    cab = ('"Rio Grande do Sul\r\nMUNIC\xcdPIO DE CIDADE TESTE";;;;;;;;;\r\n'
           "NOME;ADMISS\xc3O;FUN\xc7\xc3O;HORAS;PADRAO;SETOR;CONTRATUAL;Total de Proventos;Total de Descontos;\r\n")
    corpo = "".join(f"{n};01/01/2025;{c};20;TP_J50;CAMARA;{b};{b};{d};\r\n" for n, c, b, d in linhas)
    return (cab + corpo).encode("cp1252")


class SessaoFalsa:
    def __init__(self, status_pagina=200):
        self.pedidos, self.status_pagina = [], status_pagina
        self.por_mes = {
            "11/2026": [("ANA DA SILVA", "VEREADOR", "3404,08", "297,07"),
                        ("JOÃO PRESIDENTE", "PRESIDENTE CAMA", "5.250,00", "937,01"),
                        ("MARIA ASSESSORA", "ASSESSSOR JURIDICO DA CAMARA DE VEREADOR", "5860,65", "955,59")],
            "10/2026": [("ANA DA SILVA", "VEREADOR  ", "3404,08", "")],
        }

    def pedir(self, url, form=None):
        self.pedidos.append((url, form))
        if url.endswith("WebPessoal.aspx"):
            return 200, "text/html; charset=utf-8", b"<html>Executivo</html>"
        if form is None:
            return self.status_pagina, "text/html; charset=utf-8", PAGINA.encode()
        assert form["__VIEWSTATE"] == "abc&1"
        assert form["ctl00$MainContent$ASPxPageControl1$ImageButton6.x"]
        assert form["MainContent_ASPxComboBox2_VI"] == "F"
        mes = form["ctl00$MainContent$ASPxComboBox1"]
        assert form["MainContent_ASPxComboBox1_VI"] == mes
        return 200, "text/csv", csv_mes(self.por_mes.get(mes, []))


CAMARA = {"ibge": "4300059", "uf": "RS", "municipio": "Cidade Teste", "orgao": "camara",
          "empresa": "outra:sinsoft.com.br",
          "link": "https://sistema.sinsoft.com.br/portal.camara.cidadeteste-rs/Inicio_.aspx"}


class TestSinsoft(unittest.TestCase):
    def test_pasta(self):
        self.assertEqual(sinsoft.pasta("https://sistemas.sinsoft.com.br/portal.trespalmeiras-rs/Pessoal_Executivo.ASPX"),
                         "portal.trespalmeiras-rs")
        self.assertEqual(sinsoft.pasta("http://sistema.sinsoft.com.br/portal.nonoai-rs/PESSOAL/2026/JANEIRO/F.pdf"),
                         "portal.nonoai-rs")
        with self.assertRaises(SemConsulta):
            sinsoft.pasta("https://www.cidade.rs.gov.br/")

    def test_meses_sem_repetir_e_so_do_combo_do_periodo(self):
        self.assertEqual(sinsoft.lista_meses(PAGINA),
                         [(2026, 11), (2026, 10), (2026, 9), (2025, 12), (2025, 11)])
        self.assertEqual(sinsoft.lista_meses("<html></html>"), [])

    def test_campos_sem_botoes(self):
        c = sinsoft.campos(PAGINA)
        self.assertEqual(c["__VIEWSTATE"], "abc&1")
        self.assertEqual(c["ctl00$ASPxFormLayout1$WebUserMesAno2$Dp_mes"], "12")
        self.assertNotIn("ctl00$ASPxFormLayout1$ASPxButton3", c)
        self.assertNotIn("ctl00$MainContent$ASPxPageControl1$ImageButton6", c)

    def test_presidente_cortado_so_na_camara(self):
        self.assertEqual(sinsoft.mandato_sinsoft("PRESIDENTE CAMA", "camara"), "vereador")
        self.assertIsNone(sinsoft.mandato_sinsoft("PRESIDENTE CAMA", "prefeitura"))
        self.assertIsNone(sinsoft.mandato_sinsoft("CC3 - SUB-PREFEITO", "prefeitura"))
        self.assertEqual(sinsoft.mandato_sinsoft("PREFEITO MUNIC.", "prefeitura"), "prefeito")

    def test_coletar(self):
        s = SessaoFalsa()
        linhas, resumo = sinsoft.coletar(CAMARA, 2, sinsoft.Sinsoft(s))
        self.assertEqual(s.pedidos[0][0], "https://sistema.sinsoft.com.br/portal.camara.cidadeteste-rs/WebPessoal.aspx")
        self.assertEqual(s.pedidos[1][0],
                         "https://sistema.sinsoft.com.br/portal.camara.cidadeteste-rs/Pessoal_Legislativo.ASPX")
        self.assertEqual(len(s.pedidos), 4)   # entrada, página e um CSV por mês
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["meses_publicados"], 2)
        self.assertEqual(resumo["cargos"], "PRESIDENTE CAMA; VEREADOR")
        self.assertEqual([(x.competencia, x.nome, x.mandato) for x in linhas],
                         [("2026-11", "ANA DA SILVA", "vereador"), ("2026-11", "JOÃO PRESIDENTE", "vereador"),
                          ("2026-10", "ANA DA SILVA", "vereador")])
        self.assertEqual((linhas[0].bruto, linhas[0].liquido), (3404.08, 3107.01))
        self.assertEqual((linhas[1].bruto, linhas[1].liquido), (5250.0, 4312.99))
        self.assertEqual((linhas[2].bruto, linhas[2].liquido, linhas[2].cargo), (3404.08, None, "VEREADOR"))
        self.assertEqual(linhas[0].empresa, "sinsoft")
        self.assertEqual(linhas[0].ibge, 4300059)

    def test_pagina_quebrada_vira_sem_consulta(self):
        with self.assertRaises(SemConsulta):
            sinsoft.coletar(CAMARA, 2, sinsoft.Sinsoft(SessaoFalsa(status_pagina=500)))

    def test_csv_ignora_colunas_a_mais(self):
        corpo = "NOME;CPF;FUNÇÃO;Total de Proventos;Total de Descontos\r\nX;111.222.333-44;PREFEITO;10,00;1,00\r\n"
        r = sinsoft.ler_csv(corpo.encode("cp1252"))
        self.assertEqual(r[0]["FUNCAO"], "PREFEITO")
        self.assertEqual(r[0]["TOTAL DE PROVENTOS"], "10,00")


if __name__ == "__main__":
    unittest.main()
