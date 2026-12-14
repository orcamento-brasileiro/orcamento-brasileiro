"""Testes do robô sagresp (Sagres/TCE-PB) sem rede, com linhas recortadas de servidores-2026.zip (14/12/2026).

A coluna cpf_cnpj vem vazia; nos cargos que não são de mandato o nome foi trocado."""

import io
import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import sagresp

CSV = """﻿nome_municipio;codigo_unidade_gestora;descricao_unidade_gestora;cpf_cnpj;nome_servidor;tipo_cargo;descricao_cargo;valor_vantagem;data_admissao;matricula;ano_mes
Pedro Régis;101140;Câmara Municipal de Pedro Régis;;JOSEAN REGIS BARBOSA DE FARIAS;Função de confiança;00000302 - VEREADOR;5.500;;;202610
Pedro Régis;101140;Câmara Municipal de Pedro Régis;;HORACIO FERREIRA DA SILVA;Efetivos;00000012 - VEREADOR PRESIDENTE;8.250;;;202610
João Pessoa;101095;Câmara Municipal de João Pessoa;;DAMASIO FRANCA SEGUNDO NETO;Eletivos;10000049 - V E R E A D O R;26.000;;;202610
João Pessoa;101095;Câmara Municipal de João Pessoa;;VALDIR JOSE DOWSLEY;Eletivos;10000354 - PRESIDENTE;32.000;;;202610
João Pessoa;201095;Prefeitura Municipal de João Pessoa;;FULANO DE TAL;Cargo Comissionado;10040302 - DIRETOR PRESIDENTE;19.500;;;202610
João Pessoa;603095;Fundação Cultural de João Pessoa;;FULANO DE TAL;Cargo Comissionado;00020130 - PRESIDENTE DA CPL;5.000;;;202610
Pilar;101143;Câmara Municipal de Pilar;;JOSE JONAS MONTEIRO;Eletivos;10000002 - VERADOR PRESIDENTE;14.000;;;202610
Campina Grande;201050;Prefeitura Municipal de Campina Grande;;FULANA DE TAL;Eletivos;10000553 - CONSELHEIROA;6.484;;;202610
Campina Grande;201050;Prefeitura Municipal de Campina Grande;;ALCINDOR VILLARIM FILHO;Eletivos;00000111 - VICE-PREFEITO;24.152,45;;;202610
Campina Grande;201050;Prefeitura Municipal de Campina Grande;;FULANO DE TAL;Cargo Comissionado;00000163 - CHEFE DE GAB DO PREFEITO - SM1;24.152,45;;;202610
Campina Grande;201050;Prefeitura Municipal de Campina Grande;;FULANA DE TAL;Cargo Comissionado;00000175 - SECRETARIO EXEC. DO PREFEITO -;23.225,17;;;202610
Campina Grande;201050;Prefeitura Municipal de Campina Grande;;ALCINDOR VILLARIM FILHO;Cargo Comissionado;00000111 - VICE-PREFEITO;25.159,28;;;202608
Campina Grande;201050;Prefeitura Municipal de Campina Grande;;BRUNO CUNHA LIMA BRANCO;Eletivos;00000110 - PREFEITO;36.114,25;;;202610
Campina Grande;201050;Prefeitura Municipal de Campina Grande;;BRUNO CUNHA LIMA BRANCO;Cargo Comissionado;00000110 - PREFEITO;37.619,73;;;202608
Uiraúna;201218;Prefeitura Municipal de Uiraúna;;MARLON ARTHUR MOREIRA BASTOS;Eletivos;00000070 - VICEPREFEITOA;10.000;;;202610
Uiraúna;201218;Prefeitura Municipal de Uiraúna;;MARIA SULENE DANTAS SARMENTO;Eletivos;00000069 - PREFEITOA;20.000;;;202610
"""

HOJE = date(2026, 12, 14)


def _orgao(municipio, orgao, ibge="2504009"):
    return {"ibge": ibge, "uf": "PB", "municipio": municipio, "orgao": orgao, "empresa": "sagres-pb"}


class SagresTest(unittest.TestCase):
    def setUp(self):
        self.idx = sagresp.indexar(io.StringIO(CSV.lstrip("﻿")))

    def coletar(self, municipio, orgao, meses=12):
        linhas = self.idx.get((sagresp._chave(municipio), orgao), [])
        return sagresp.montar(_orgao(municipio, orgao), linhas, meses, HOJE)

    def test_campina_grande_prefeito_e_vice_mesmo_como_comissionado(self):
        linhas, resumo = self.coletar("Campina Grande", "prefeitura")
        got = {(l.competencia, l.mandato, l.nome, l.bruto) for l in linhas}
        self.assertEqual(got, {
            ("2026-10", "prefeito", "BRUNO CUNHA LIMA BRANCO", 36114.25),
            ("2026-10", "vice-prefeito", "ALCINDOR VILLARIM FILHO", 24152.45),
            ("2026-08", "prefeito", "BRUNO CUNHA LIMA BRANCO", 37619.73),
            ("2026-08", "vice-prefeito", "ALCINDOR VILLARIM FILHO", 25159.28),
        })
        self.assertTrue(all(l.liquido is None for l in linhas))
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertEqual(resumo["meses_publicados"], 2)

    def test_meses_corta_os_mais_antigos(self):
        linhas, resumo = self.coletar("Campina Grande", "prefeitura", meses=1)
        self.assertEqual({l.competencia for l in linhas}, {"2026-10"})

    def test_camara_grafias_do_sagres(self):
        jp, _ = self.coletar("João Pessoa", "camara")
        self.assertEqual({(l.nome, l.bruto) for l in jp},
                         {("DAMASIO FRANCA SEGUNDO NETO", 26000.0), ("VALDIR JOSE DOWSLEY", 32000.0)})
        self.assertTrue(all(l.mandato == "vereador" for l in jp))
        pilar, _ = self.coletar("Pilar", "camara")
        self.assertEqual([(l.nome, l.bruto) for l in pilar], [("JOSE JONAS MONTEIRO", 14000.0)])
        pr, _ = self.coletar("Pedro Régis", "camara")   # vereador como "Função de confiança" e "Efetivos"
        self.assertEqual(len(pr), 2)

    def test_prefeitoa_e_viceprefeitoa(self):
        linhas, _ = self.coletar("Uiraúna", "prefeitura")
        self.assertEqual({(l.mandato, l.bruto) for l in linhas}, {("prefeito", 20000.0), ("vice-prefeito", 10000.0)})

    def test_presidente_fora_da_camara_nao_entra(self):
        with self.assertRaises(SemConsulta):
            self.coletar("João Pessoa", "prefeitura")

    def test_mandato_pb(self):
        self.assertEqual(sagresp.mandato_pb("00001373 - P R E F E I T A", "Eletivos", "prefeitura"), "prefeito")
        self.assertEqual(sagresp.mandato_pb("08230000 - VICE PREFEIT0(A)", "Eletivos", "prefeitura"), "vice-prefeito")
        self.assertEqual(sagresp.mandato_pb("10006001 - VEREADORE (A)", "Eletivos", "camara"), "vereador")
        self.assertEqual(sagresp.mandato_pb("00000005 - VEREADORPRESIDENTE", "Eletivos", "camara"), "vereador")
        self.assertEqual(sagresp.mandato_pb("00000041 - SUPLENTE DE VEREADOR EM EXERCICIO", "Eletivos", "camara"),
                         "vereador")
        self.assertIsNone(sagresp.mandato_pb("00000005 - PRESIDENTE", "Cargo Comissionado", "camara"))
        self.assertIsNone(sagresp.mandato_pb("00000001 - VEREADOR", "Eletivos", "prefeitura"))
        self.assertIsNone(sagresp.mandato_pb("04020103 - CONSELHEIRO TUTELAR", "Eletivos", "prefeitura"))
        self.assertIsNone(sagresp.mandato_pb("00000046 - ASSESSOR PARLAMENTAR ESPECIAL DE GABINETE DE VEREA",
                                             "Função de confiança", "camara"))


if __name__ == "__main__":
    unittest.main()
