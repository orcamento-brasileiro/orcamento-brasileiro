"""Robô do portal Form/RemuneracaoServidores (Patrocínio, Monte Carmelo, Iguatama), sem rede."""

from __future__ import annotations

import unittest
import urllib.parse
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import formremuneracao as fr

URL = "http://abc.sn.mynetname.net:9595/Form/RemuneracaoServidores"
ORGAO = {"uf": "MG", "municipio": "Patrocínio", "orgao": "camara", "ibge": "3148103",
         "link": "http://abc.sn.mynetname.net:9595/Form/DespesaComPessoal"}


def pagina(rodape="C&#226;mara Municipal de Patroc&#237;nio", anos=(2026, 2025)):
    opts = "".join(f'<option value="{a}">{a}</option>' for a in anos)
    return (f'<form><input type="hidden" name="__VIEWSTATE" id="__VIEWSTATE" value="vs1" />'
            f'<input type="hidden" name="__EVENTVALIDATION" id="__EVENTVALIDATION" value="ev1" />'
            f'<select name="ctl00$MainContent$drpAno">{opts}</select>'
            f'<select name="ctl00$MainContent$drpMes"><option value="1">Janeiro</option></select>'
            f'<footer><p>&copy; 2026 - {rodape}</p></footer></form>')


CSV = {
    (2026, 11): "MATRICULA,NOME,FUNCAO,PROVENTOS,DESCONTOS,LIQUIDO\n"
                '1,ANA VEREADORA,VEREADOR PRESIDENTE,"10261,86","2652,63","7609,23"\n'
                '2,JOAO ASSESSOR,ASSESSOR PARLAMENTAR,"3000,00","300,00","2700,00"\n'
                '3,PEDRO PREF,PREFEITO,"20000,00","5000,00","15000,00"\n',
    (2026, 10): "MATRICULA,NOME,FUNCAO,PROVENTOS,DESCONTOS,LIQUIDO\n"
                '1,ANA VEREADORA,VEREADOR PRESIDENTE,"10261,86","2652,63","7609,23"\n'
                '4,LUIZ VEREADOR,VEREADOR,"10261,86","6164,36","4097,5"\n',
}


class SessaoFalsa:
    def __init__(self, csvs=CSV, pag=None):
        self.csvs, self.pag, self.pedidos, self._ultimo = csvs, pag or pagina(), [], None

    def pedir(self, url, form=None):
        self.pedidos.append((url, form))
        if form is None:
            return 200, "text/html", self.pag.encode()
        chave = (int(form["ctl00$MainContent$drpAno"]), int(form["ctl00$MainContent$drpMes"]))
        if "ctl00$MainContent$imgPesquisar" in form:
            self._ultimo = chave
            return 200, "text/html; charset=utf-8", self.pag.encode()
        assert self._ultimo == chave, "o CSV só vem depois da pesquisa do mesmo mês"
        return 200, "text/csv; charset=utf-8", self.csvs.get(chave, "").encode()


class Hoje(date):
    @classmethod
    def today(cls):
        return cls(2026, 12, 5)


@mock.patch.object(fr, "date", Hoje)
class TestFormRemuneracao(unittest.TestCase):
    def coletar(self, s, orgao=ORGAO, meses=12):
        return fr.coletar(orgao, meses, fr.Portal(fr.endereco(orgao["link"]), s))

    def test_endereco_vai_para_a_tela_de_remuneracao(self):
        self.assertEqual(fr.endereco(ORGAO["link"]), URL)
        with self.assertRaises(SemConsulta):
            fr.endereco("Form/RemuneracaoServidores")

    def test_camara_so_vereadores_e_meses_publicados(self):
        s = SessaoFalsa()
        linhas, resumo = self.coletar(s, meses=2)
        self.assertEqual([(x.competencia, x.nome, x.mandato) for x in linhas],
                         [("2026-11", "ANA VEREADORA", "vereador"), ("2026-10", "ANA VEREADORA", "vereador"),
                          ("2026-10", "LUIZ VEREADOR", "vereador")])
        self.assertEqual((linhas[0].bruto, linhas[0].liquido), (10261.86, 7609.23))
        self.assertEqual(linhas[2].liquido, 4097.5)
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["meses_publicados"], 2)
        self.assertIn("1 linhas de mandato do outro órgão", resumo["consulta"])   # o prefeito na folha da Câmara
        # dezembro vazio contou como não publicado; pediu pesquisa e CSV, só a folha mensal
        forms = [f for _, f in s.pedidos if f]
        self.assertTrue(all(f["ctl00$MainContent$drpTipoPagamento"] == "1" for f in forms))
        self.assertEqual(forms[0]["__VIEWSTATE"], "vs1")

    def test_para_depois_de_meses_vazios(self):
        s = SessaoFalsa()
        linhas, resumo = self.coletar(s, meses=12)
        self.assertEqual(resumo["meses_publicados"], 2)
        # 12/2026 vazio, 11 e 10 publicados, depois 6 vazios: 9 meses pedidos (2 pedidos cada) + a página inicial
        self.assertEqual(len(s.pedidos), 1 + 9 * 2)

    def test_outro_orgao_no_rodape(self):
        s = SessaoFalsa(pag=pagina("Prefeitura Municipal de Patroc&#237;nio"))
        with self.assertRaisesRegex(SemConsulta, "outro órgão"):
            self.coletar(s)

    def test_sem_folha(self):
        with self.assertRaisesRegex(SemConsulta, "nenhuma folha"):
            self.coletar(SessaoFalsa(csvs={}, pag=pagina(anos=(2026,))))

    def test_csv_sem_cpf_e_numeros(self):
        regs = fr.ler_csv("MATRICULA,NOME,FUNCAO,PROVENTOS,DESCONTOS,LIQUIDO\n"
                          '9,MARIA,VEREADORA,"1.234,56","0","1.000"\n'.encode())
        self.assertEqual(regs, [{"nome": "MARIA", "cargo": "VEREADORA", "bruto": 1234.56, "liquido": 1000.0}])


if __name__ == "__main__":
    unittest.main()
