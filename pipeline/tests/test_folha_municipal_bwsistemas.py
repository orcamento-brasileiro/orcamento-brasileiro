"""Testes do robô do portal da BW Sistemas (PDFs da "BW Folha Pagamento"), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_bwsistemas
"""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import bwsistemas as bw

HOJE = date.today()
B = "http://138.117.167.193:6565"
CAM = {"ibge": "3515202", "uf": "SP", "municipio": "Estrela d'Oeste", "orgao": "camara", "empresa": "bwsistemas",
       "link": B + "/"}
PREF = {**CAM, "ibge": "3554755", "municipio": "Três Fronteiras", "orgao": "prefeitura", "link": B}

MENSAL = """CAMARA MUN DE ESTRELA D´OESTE Página: 1 de 1
BW Folha Pagamento
Portal da Transparência - Folha Mensal
Funcionário Orgão Cargo Situação Total Bruto Total Mês Total Líquido
18 - ADIMILSON PEREIRA DIAS 120 - CAMARA MUN DE ESTRELA D´OESTE VEREADOR Ativo R$ 4.644,34 R$ 0,00 R$ 4.192,64
52 - JENIFER LUANA 120 - CAMARA MUN DE ESTRELA D´OESTE DIRETOR GERAL Ativo R$ 12.215,78 R$ 0,00 R$ 8.767,46
32 - VICENTE APARECIDO ROMERO 120 - CAMARA MUN DE ESTRELA D´OESTE PRESIDENTE Ativo R$ 6.053,46 R$ 0,00 R$ 4.999,62
Total de Funcionários: 3"""
HOLERITES = """CAMARA MUN DE ESTRELA D´OESTE Página: 1 de 3
Folha de Pagamento Ano: 2026 / Mês: 4
18 - ADIMILSON PEREIRA DIAS Data Nascimento: 01/01/1970
25 - SUBSÍDIO 30 4.644,34 510 - INSS 14 451,70
LÍQUIDO A RECEBER: 4.192,64 VENCIMENTOS: 4.644,34 DESCONTOS: 451,70
SEÇÃO: 10100 - VEREADOR VÍNCULO: 97 JORNADA: 200
FUNÇÃO: 1 - VEREADOR FAIXA SALARIAL: I-A DATA DE ADMISSÃO: 01/01/2025
32 - VICENTE APARECIDO ROMERO Data Nascimento: 01/01/1960
LÍQUIDO A RECEBER: 4.999,62 VENCIMENTOS: 6.053,46 DESCONTOS: 1.053,84
SEÇÃO: 10100 - VEREADOR VÍNCULO: 97 JORNADA: 0
FUNÇÃO: 5 - PRESIDENTE FAIXA SALARIAL: II-A DATA DE ADMISSÃO: 01/01/2017"""
RELACAO = """PREFEITURA MUNICIPAL DE TRÊS FRONTEIRAS Página: 4 de 11
Releção de Líquido do Mês
1519 - FLAVIO LUIZ RENDA DE OLIVEIRA 188 - PREFEITO MUNICIPAL PREF 15.326,22 15.326,22 11.303,89
1352 - ADEMAR DA SILVA QUEIROZ 135 - PEDREIRO B-2 2.062,89 4.066,12 3.271,68
1242 - RUBENS DE MELLO 187 - VICE-PREFEITO I-2 3.375,63 5.004,48 4.502,36"""
RESUMIDA = """MUNIC. SAO JOAO DE IRACEMA Página: 1 de 6
Portal da Transparência - Folha Mensal
Funcionário Cargo
652 - LUIZ AUGUSTO TORRES PREFEITO(A)"""

INICIO = """<p class="elemento-subitens">Gestão Pessoal</p>
<a class="button-subitens btn btn-default" href="/G1/GA?idMenu=7&amp;idSubMenu=6&amp;tipo=GDP" role="button">
<p class="elemento-subitens">Estagiários</p> <a class="b" href="/G1/GA?idMenu=7&amp;idSubMenu=201&amp;tipo=318">"""


def linha(ano, mes, desc, arq):
    return (f'<tr class="grid-row "><td class="grid-cell" data-name="Exercicio">{ano}</td><td class="grid-cell" '
            f'data-name="Mes">{mes}</td><td class="grid-cell" data-name="Descricao">{desc}</td><td class="grid-cell" '
            f'data-name=""><a href="\\Content\\Arquivos\\GDP\\{ano}\\mes\\{arq}" target="_blank">')


class SessaoFalsa:
    def __init__(self, lista, pdfs):
        self.lista, self.pdfs, self.urls = lista, pdfs, []

    def pedir(self, url, **kw):
        self.urls.append(url)
        if url.endswith("/G1?IDMENU=7"):
            return 200, "text/html", INICIO.encode()
        if "idSubMenu=6" in url:
            return 200, "text/html", ("<table>" + "".join(self.lista) + "</table><p>Página 1 de 1</p>").encode()
        if "idSubMenu=201" in url:
            raise AssertionError("a pasta dos estagiários não é lida")
        return 200, "application/pdf", self.pdfs[url.rsplit("/", 1)[1]].encode()


class TestBw(unittest.TestCase):
    def test_folha_mensal_tira_o_orgao_e_acha_o_presidente(self):
        r = bw.ler(MENSAL, "camara")
        self.assertEqual([(x["nome"], x["cargo"], x["bruto"], x["liquido"]) for x in r],
                         [("ADIMILSON PEREIRA DIAS", "VEREADOR", "4.644,34", "4.192,64"),
                          ("JENIFER LUANA", "DIRETOR GERAL", "12.215,78", "8.767,46"),
                          ("VICENTE APARECIDO ROMERO", "VEREADOR (PRESIDENTE)", "6.053,46", "4.999,62")])

    def test_holerites_sem_data_de_nascimento(self):
        r = bw.ler(HOLERITES, "camara")
        self.assertEqual([(x["nome"], x["cargo"], x["bruto"], x["liquido"]) for x in r],
                         [("ADIMILSON PEREIRA DIAS", "VEREADOR", "4.644,34", "4.192,64"),
                          ("VICENTE APARECIDO ROMERO", "VEREADOR (PRESIDENTE)", "6.053,46", "4.999,62")])
        self.assertNotIn("1960", str(r))

    def test_presidente_conta_como_vereador(self):
        lista = [linha(HOJE.year, HOJE.month, "FOLHA MENSAL", "m.pdf")]
        linhas, _ = bw.coletar(CAM, 1, SessaoFalsa(lista, {"m.pdf": MENSAL}), ler_pdf=lambda b: b.decode())
        self.assertEqual(sorted((x.nome, x.mandato) for x in linhas),
                         [("ADIMILSON PEREIRA DIAS", "vereador"), ("VICENTE APARECIDO ROMERO", "vereador")])

    def test_relacao_de_liquido(self):
        r = bw.ler(RELACAO, "prefeitura")
        self.assertEqual(r[0], {"nome": "FLAVIO LUIZ RENDA DE OLIVEIRA", "cargo": "PREFEITO MUNICIPAL",
                                "bruto": "15.326,22", "liquido": "11.303,89"})
        self.assertEqual(r[2]["cargo"], "VICE-PREFEITO")

    def test_resumida_sem_valor(self):
        self.assertIsNone(bw.ler(RESUMIDA, "prefeitura"))

    def test_coletar(self):
        lista = [linha(HOJE.year, HOJE.month, "FOLHA DE PAGAMENTO", "a-folha.pdf"),
                 linha(HOJE.year, HOJE.month, "Rela&#231;&#227;o de Cargos e Sal&#225;rios", "b-cargos.pdf")]
        s = SessaoFalsa(lista, {"a-folha.pdf": RELACAO})
        linhas, resumo = bw.coletar(PREF, 1, s, ler_pdf=lambda b: b.decode())
        self.assertEqual(sorted((x.nome, x.mandato, x.bruto) for x in linhas),
                         [("FLAVIO LUIZ RENDA DE OLIVEIRA", "prefeito", 15326.22),
                          ("RUBENS DE MELLO", "vice-prefeito", 5004.48)])
        self.assertFalse(any("b-cargos" in u for u in s.urls))   # a tabela de cargos não é baixada
        self.assertEqual(resumo["ultimo_mes"], f"{HOJE.year}-{HOJE.month:02d}")

    def test_so_pdf_sem_valor_fica_sem_consulta(self):
        s = SessaoFalsa([linha(HOJE.year, HOJE.month, "Relatório de Funcionários", "c.pdf")], {"c.pdf": RESUMIDA})
        with self.assertRaises(SemConsulta) as e:
            bw.coletar(PREF, 1, s, ler_pdf=lambda b: b.decode())
        self.assertIn("sem o valor", str(e.exception))


if __name__ == "__main__":
    unittest.main()
