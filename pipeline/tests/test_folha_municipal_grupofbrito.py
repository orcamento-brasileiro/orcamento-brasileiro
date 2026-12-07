"""Robô do Grupo F. Brito sem rede: página e respostas falsas do app uniGUI."""

import unittest
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import grupofbrito as g

PAGINA = (
    'uniVars._extVer="7.5.1";_S_ID="_S_ID=abcDEF123";Ext.appUri="/quadropessoal/apessoal.dll/HandleEvent";'
    'O39=new Ext.form.Label({id:"O39_id",split:true,text:"CAMARA MUNICIPAL DE OLHO DAGUA",style:"x"});'
    'O45=new Ext.form.Label({id:"O45_id",text:"Mês/Ano..:",style:"font-weight:bold"});'
    'O49=new Ext.button.Button({id:"O49_id",text:"Consultar",tabIndex:11});'
    'O4D=new Ext.form.field.Text({id:"O4D_id",uniInpMaskObj:{mask:"99/9999"},name:"O4D"});'
    'O71=new Ext.button.Button({id:"O71_id",text:"PDF",scale:"large"});'
)

CAB = ('<tr>    <th style=\\"width:300px\\" itemprop=\\"employeeName\\">Nome do Servidor</th>    '
       '<th itemprop=\\"identificationNumber\\">CPF</th>    <th itemprop=\\"employmentContractType\\">Tipo de vínculo</th>'
       '    <th itemprop=\\"employeePosition\\">Cargo</th>    <th>Carga Horária</th>    <th>Lotação</th>    '
       '<th>Data Admissão</th>    <th>Data Exoneração</th>    <th itemprop=\\"employeeSalary\\">Salário</th></tr>')


def pessoa(nome, vinculo, cargo, salario):
    return (f'<tr>    <td style=\\"width:400px\\" class=\\"Tabclinome\\" itemprop=\\"employeeName\\">{nome}</td>    '
            f'<td itemprop=\\"identificationNumber\\">***.123.456-**</td>    <td>{vinculo}</td>    <td>{cargo}</td>    '
            f'<td>40</td>    <td>SETOR: X</td>    <td>01/01/2025</td>    <td>-</td>    '
            f'<td style=\\"background:#D2DDFD; itemprop=\\"employeeSalary\\">{salario}</td></tr>')


def resposta(*linhas):
    return ('try{eval("uniSyncObj.xEncode(0x09CF71D0);")}catch(e){alert(e.message)};_rsov_(O4D,0);O69.update(" '
            '<table class=\\"Tabmcr\\" itemscope itemtype=\\"https://turmalina.tcepb.tc.br/documentation/'
            'EmployeeInformation\\">' + CAB + "".join(linhas) + '</table>\\n",true,null,"uniNullScope");')


def folha(mes):
    presidente = "9.270,00" if mes != "10/2026" else "9.000,00"
    return resposta(pessoa("JOAO BATISTA", "ELEITO", "VEREADOR PRESIDENTE", presidente),
                    pessoa("JOANA AVELINA", "ELEITO", "VEREADOR(A)", "6.950,00"),
                    pessoa("CARLA ASSESSORA", "COMISSIONADO", "ASSESSOR DE VEREADOR", "2.000,00"),
                    pessoa("JOSÉ D&#39;ÁVILA", "EFETIVO", "AUXILIAR", "1.621,00"))


class SessaoFalsa(g.Sessao):
    """Câmara de Olho d'Água: folha publicada até 11/2026, sem 09/2026."""

    def __init__(self, pagina=PAGINA, vazios=("12/2026", "09/2026"), ultimo=(2026, 11)):
        super().__init__("CMOD")
        self.pagina, self.vazios, self.ultimo, self.meses = pagina, set(vazios), ultimo, []

    def abrir(self):
        self.ler_pagina(self.pagina)

    def consultar(self, competencia):
        self.meses.append(competencia)
        m, a = map(int, competencia.split("/"))
        if competencia in self.vazios or (a, m) > self.ultimo:
            return resposta()
        return folha(competencia)


OLHO = {"uf": "PB", "municipio": "Olho d'Água", "orgao": "camara", "ibge": "2510402",
        "empresa": "outra:grupofbrito.com.br", "link": "https://sistema.grupofbrito.com.br//quadropessoal/?Ini=CMOD"}


class TestGrupoFBrito(unittest.TestCase):
    def test_codigo_do_link(self):
        self.assertEqual(g.codigo_do_link(OLHO["link"]), "CMOD")
        self.assertEqual(g.codigo_do_link("https://sistema.grupofbrito.com.br/quadropessoal/?ini=pmb&x=1"), "PMB")
        self.assertIsNone(g.codigo_do_link("https://camaraolhodagua.pb.gov.br/"))

    def test_le_pagina(self):
        s = g.Sessao("CMOD")
        s.ler_pagina(PAGINA)
        self.assertEqual((s.sid, s.botao, s.campo, s.titulo), ("abcDEF123", "O49", "O4D",
                                                               "CAMARA MUNICIPAL DE OLHO DAGUA"))
        with self.assertRaises(SemConsulta):
            s.ler_pagina("<html>erro</html>")

    def test_pedido_do_mes_com_contador_em_hexadecimal(self):
        s = g.Sessao("CMOD")
        s.ler_pagina(PAGINA)
        pedidos = []
        s._chamar = lambda url, corpo=None: pedidos.append((url, urllib.parse.parse_qs(corpo.decode()))) or ""
        for _ in range(12):
            s.consultar("10/2026")
        url, q = pedidos[0]
        self.assertEqual(url, g.EVENTO)
        self.assertEqual({k: v[0] for k, v in q.items()},
                         {"Ajax": "1", "IsEvent": "1", "Obj": "O49", "Evt": "click", "this": "O49",
                          "_S_ID": "abcDEF123", "_fp_": "&O4D=%020%02%0210%2F2026", "_seq_": "0", "_uo_": "O0"})
        self.assertEqual([p[1]["_seq_"][0] for p in pedidos][9:], ["9", "a", "b"])

    def test_tabela_sem_cpf(self):
        pessoas = g.ler_tabela(folha("11/2026"))
        self.assertEqual(len(pessoas), 4)
        self.assertEqual(pessoas[0], {"nome": "JOAO BATISTA", "cargo": "VEREADOR PRESIDENTE", "salario": "9.270,00",
                                      "vinculo": "ELEITO"})
        self.assertEqual(pessoas[3]["nome"], "JOSÉ D'ÁVILA")
        self.assertFalse(any("123.456" in v for p in pessoas for v in p.values()))
        self.assertEqual(g.ler_tabela(resposta()), [])          # mês sem folha: só o cabeçalho
        self.assertIsNone(g.ler_tabela('alert("Sessão expirada")'))

    def test_num(self):
        self.assertEqual(g._num("16.000,00"), 16000.0)
        self.assertEqual(g._num("R$ 1.621,5"), 1621.5)
        self.assertIsNone(g._num("-"))
        self.assertIsNone(g._num(""))

    def test_confere(self):
        self.assertTrue(g.confere("CAMARA MUNICIPAL DE OLHO DAGUA", OLHO))
        self.assertTrue(g.confere("CAMARA MUNICIPAL DE SAO JOSE DOS CORDEIROS",
                                  OLHO | {"municipio": "São José dos Cordeiros"}))
        self.assertFalse(g.confere("PREFEITURA MUNICIPAL DE OLHO DAGUA", OLHO))
        self.assertFalse(g.confere("CAMARA MUNICIPAL DE CUBATI", OLHO))
        self.assertFalse(g.confere("", OLHO))

    def test_coleta_vereadores_dos_ultimos_meses(self):
        s = SessaoFalsa()
        linhas, resumo = g.coletar(OLHO, 3, s, hoje=date(2026, 12, 5))
        self.assertEqual(s.meses, ["12/2026", "11/2026", "10/2026", "09/2026"])
        self.assertEqual(resumo, {"consulta": "Ini=CMOD", "ultimo_mes": "2026-11", "meses_publicados": 2,
                                  "cargos": "VEREADOR PRESIDENTE; VEREADOR(A)"})
        self.assertEqual(len(linhas), 4)   # 2 vereadores × 11 e 10/2026; o assessor e o auxiliar ficam de fora
        jb = {x.competencia: x for x in linhas if x.nome == "JOAO BATISTA"}
        self.assertEqual((jb["2026-11"].bruto, jb["2026-10"].bruto), (9270.0, 9000.0))
        x = jb["2026-11"]
        self.assertEqual((x.mandato, x.liquido, x.situacao, x.empresa, x.ibge, x.municipio),
                         ("vereador", None, "ELEITO", "grupofbrito", 2510402, "Olho d'Água"))
        self.assertEqual(x.fonte, "https://sistema.grupofbrito.com.br/quadropessoal/?Ini=CMOD")
        self.assertNotIn("cpf", vars(x))

    def test_sem_folha_em_nenhum_mes(self):
        s = SessaoFalsa(ultimo=(2020, 1))
        linhas, resumo = g.coletar(OLHO, 3, s, hoje=date(2026, 12, 5))
        self.assertEqual((linhas, resumo["ultimo_mes"], resumo["meses_publicados"]), ([], "", 0))
        self.assertEqual(len(s.meses), 15)

    def test_codigo_de_outro_orgao(self):
        with self.assertRaisesRegex(SemConsulta, "abre outro órgão"):
            g.coletar(OLHO | {"orgao": "prefeitura"}, 3, SessaoFalsa())
        with self.assertRaisesRegex(SemConsulta, "abre outro órgão"):   # Ini que não existe: rótulo vazio
            g.coletar(OLHO, 3, SessaoFalsa(pagina=PAGINA.replace("CAMARA MUNICIPAL DE OLHO DAGUA", "")))

    def test_link_sem_codigo(self):
        with self.assertRaisesRegex(SemConsulta, "sem o código"):
            g.coletar(OLHO | {"link": "https://camaraolhodagua.pb.gov.br/"}, 3)

    def test_resposta_sem_tabela_e_erro(self):
        s = SessaoFalsa()
        s.consultar = lambda comp: 'alert("Sessão expirada")'
        with self.assertRaises(ValueError):
            g.coletar(OLHO, 3, s, hoje=date(2026, 12, 5))


if __name__ == "__main__":
    unittest.main()
