"""Robô do TCE-ES (dados abertos de Pessoal) sem rede: catálogo, ZIP de vantagens e CSV de vínculos falsos, com
linhas reais recortadas dos arquivos de 2026 (o CPF dos vínculos foi trocado por um valor falso mascarado)."""

import io
import json
import tempfile
import unittest
import zipfile
from datetime import date
from pathlib import Path
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import tcees

URL_VANT = "https://dados.es.gov.br/x/download/vantagens-descontos-2026_2.zip"
URL_VINC = "https://dados.es.gov.br/x/download/vinculo-2026-3.csv"
CAB_VANT = ("NomeEsferaAdministrativa;NomeUnidadeGestora;AnoReferencia;MesReferencia;NomeCargo;Vinculo;NaturezaVerba;"
            "TipoOperacao;NomeVantagemDesconto;Valor")
ELETIVO = "Cargo político derivado de mandato eletivo"
SERRA = "Serra;Câmara Municipal de Serra;2026;{m};VEREADOR - SERRA;" + ELETIVO + ";"
CB = "Conceição da Barra;Prefeitura Municipal de Conceição da Barra;2026;{m};{c};" + ELETIVO + ";"
VANT = [
    SERRA.format(m=7) + "Desconto;Desconto;Imposto de renda retido na fonte;-96723,85",
    SERRA.format(m=7) + "Remuneratória;Vantagem;Subsídio;477413,73",
    SERRA.format(m=7) + "Desconto;Desconto;Empréstimos consignados - desconto;-54285,26",
    SERRA.format(m=10) + "Remuneratória;Vantagem;Subsídio;477413,73",
    CB.format(m=8, c="PREFEITO") + "Desconto;Desconto;Contribuição previdenciária REGIME GERAL \x96 RGPS;-988,07",
    CB.format(m=8, c="PREFEITO") + "Desconto;Desconto;Desconto de adiantamentos;-7620,00",
    CB.format(m=8, c="PREFEITO") + "Desconto;Desconto;Imposto de renda retido na fonte;-4058,30",
    CB.format(m=8, c="PREFEITO") + "Remuneratória;Vantagem;Subsídio;26670,00",
    CB.format(m=9, c="PREFEITO") + "Remuneratória;Vantagem;13º salário - adiantamento;9525,00",
    CB.format(m=9, c="PREFEITO") + "Remuneratória;Vantagem;Subsídio;26670,00",
    CB.format(m=9, c="PREFEITO") + "Desconto;Desconto;Imposto de renda retido na fonte;-4058,30",
    CB.format(m=8, c="VICE-PREFEITO") + "Remuneratória;Vantagem;Subsídio;18263,00",
    # ex-prefeito aposentado no fundo de previdência: fica de fora
    "Cariacica;Instituto de Previdência dos Servidores Públicos do Município de Cariacica - Fundo Financeiro;2026;7;"
    "PREFEITO;Efetivo estatutário;Remuneratória;Vantagem;Vencimento base/ salário;17860,50",
    # vice lançado como comissionado
    "Muqui;Prefeitura Municipal de Muqui;2026;7;VICE PREFEITO MUNICIPAL;Comissionado (chefia);Remuneratória;Vantagem;"
    "Vencimento base/ salário;7000,00",
    # linha partida por uma quebra de linha dentro do cargo (Fundão, 07/2026)
    "Fundão;Secretaria Municipal de Trabalho, Habitação, Defesa e Assistência Social;2026;7;AUXILIAR O SECRETARIO "
    "MUNICIPAL NO EXERCICIO DE SUAS ATRIBUICOES",
    " REPRESENTAR NAS AUSENCIAS O SECRETARIO OU POR SUA DETERMINACAO EXPRESSA.;Comissionado (assessoramento);"
    "Remuneratória;Vantagem;Subsídio;3000,00",
    # ano fora do período do arquivo: fica de fora
    "Muqui;Prefeitura Municipal de Muqui;2025;7;PREFEITO;" + ELETIVO + ";Remuneratória;Vantagem;Subsídio;1,00",
]
VEREADORES_SERRA = (
    "ANDREA DOS SANTOS MOREIRA|ANTONIO CARLOS APRIJO|CLEBER LIMA PEREIRA|EVANDRO DE SOUZA FERREIRA BRAGA|"
    "GEORGE QUEIROZ VIEIRA|HENRIQUE LIMA DOS SANTOS|JEFFERSON FERNANDES SILVA|JENILSON MARQUES DOS SANTOS|"
    "LEANDRO DE OLIVEIRA FERRACO|LEANDRO RODRIGUES DOS SANTOS|LUIZ CLAUDIO GOMES DIAS JUNIOR|MARCELO SILVA LEAL ANIZIO|"
    "MARLON FRED OLIVEIRA MATOS|PAULO SERGIO FERREIRA DE SOUZA|RAFAEL SALVADOR GRACINDO DA SILVA|"
    "RAPHAELA MARIA DE OLIVEIRA MORAES VASQUES|RENATO RIBEIRO|RODRIGO MARCIO CALDEIRA|RURDINEY DA SILVA|"
    "SAULO MARIANO RODRIGUES NEVES JUNIOR|SERGIO ANACLETO PEIXOTO COSTA|STEFANO SBARDELOTTI DE ANDRADE|"
    "THIAGO LIMA PEIXOTO COSTA|VALTEILTON DE FREITAS VALIM|WELLINGTON BATISTA GUIZOLFE|WILIAN SILVAROLI|"
    "WILLIAM FERNANDO MIRANDA").split("|")
CPF_FALSO = "***.000.000-**"


def _vinc(nome, muni, ug, cargo, tipo, mes):
    return [nome, CPF_FALSO, muni, ug, cargo, "2025-01-01 00:00:00", tipo, "", "2026", str(mes)]


VINC = ([_vinc(n, "Serra", "Câmara Municipal de Serra", "VEREADOR - SERRA", "Eletivo", 7) for n in VEREADORES_SERRA]
        + [_vinc("JOSE ERIVAN TAVARES DE MORAES", "Conceição da Barra", "Prefeitura Municipal de Conceição da Barra",
                 "PREFEITO", "Eletivo", m) for m in (8, 9)]
        + [_vinc("MARCOS ANTONIO MARTINS DOS SANTOS", "Conceição da Barra",
                 "Prefeitura Municipal de Conceição da Barra", "VICE-PREFEITO", "Eletivo", 8)]
        + [_vinc("DULCE MARTINS PRUDENCIO", "Cariacica", "Instituto de Previdência dos Servidores Públicos do "
                 "Município de Cariacica - Fundo Financeiro", "PREFEITO", "Efetivo estatutário", 7)]
        + [_vinc("JOSE MARCOS DE CASTRO", "Muqui", "Prefeitura Municipal de Muqui", "VICE PREFEITO MUNICIPAL",
                 "Comissionado (chefia)", 7)])


def _zip_vant() -> bytes:
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("vantagens-descontos-2026_2.csv", ("\r\n".join([CAB_VANT] + VANT) + "\r\n").encode("latin-1"))
    return b.getvalue()


def _csv_vinc() -> bytes:
    cab = ["NomeServidor", "CPFServidor", "Município", "NomeUnidadeGestora", "NomeCargo", "DataInicio", "TipoVinculo",
           "Cessão", "AnoReferencia", "MesReferencia"]
    linhas = [";".join(f'"{c}"' for c in r) for r in [cab] + VINC]
    return ("\r\n".join(linhas) + "\r\n").encode("latin-1")


CATALOGO = {"result": {"resources": [
    {"name": "Vantagens e descontos 2026 - 2º semestre", "url": URL_VANT, "last_modified": "2026-12-13T10:02:41"},
    {"name": "Vínculo 2026 - 3º trimestre", "url": URL_VINC, "last_modified": "2026-12-13T09:31:56"},
    {"name": "Afastamentos 2026 - 2º semestre", "url": "https://x/afast.zip", "last_modified": "x"},
]}}


def _orgao(muni, orgao):
    return {"uf": "ES", "municipio": muni, "orgao": orgao, "ibge": "3200000", "empresa": "tcees",
            "link": tcees.CONJUNTO}


class TestTcees(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.pedidos = []
        respostas = {tcees.CATALOGO: json.dumps(CATALOGO).encode(), URL_VANT: _zip_vant(), URL_VINC: _csv_vinc()}

        def abrir(url):
            self.pedidos.append(url)
            return io.BytesIO(respostas[url])

        self.patches = [mock.patch.object(tcees, "PASTA", Path(self.tmp.name)),
                        mock.patch.object(tcees, "_abrir", abrir),
                        mock.patch.object(tcees, "_dados", None)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def test_politico(self):
        self.assertEqual(tcees.politico("VICE-PREF.", "Prefeitura Municipal de Presidente Kennedy"), "vice-prefeito")
        self.assertEqual(tcees.politico("VICE-PREF.MUNICIPAL", "Prefeitura Municipal de Água Doce do Norte"),
                         "vice-prefeito")
        self.assertEqual(tcees.politico("PRESIDENTE", "Câmara Municipal de Guarapari"), "vereador")
        self.assertEqual(tcees.politico("Presidente(a) da Câmara", "Câmara Municipal de São Domingos do Norte"),
                         "vereador")
        self.assertIsNone(tcees.politico("PRESIDENTE CONSELHO TUTELAR", "Prefeitura Municipal de Água Doce do Norte"))
        self.assertIsNone(tcees.politico("CHEFE DE GABINETE DO VICE-PREFEITO", "Prefeitura Municipal de Domingos"))

    def test_vereadores_serra_divide_o_total(self):
        linhas, resumo = tcees.coletar(_orgao("Serra", "camara"), 12, hoje=date(2026, 12, 14))
        self.assertEqual(len(linhas), 27)
        self.assertEqual({x.competencia for x in linhas}, {"2026-07"})
        self.assertEqual({x.bruto for x in linhas}, {17681.99})
        self.assertEqual({x.liquido for x in linhas}, {None})   # descontos são de cada um
        self.assertEqual({x.mandato for x in linhas}, {"vereador"})
        self.assertIn("÷ 27 nomes", linhas[0].situacao)
        self.assertNotIn("média", linhas[0].situacao)
        self.assertEqual(resumo["ultimo_mes"], "2026-07")
        self.assertIn("10/2026", resumo["consulta"])           # outubro tem valor e não tem nomes
        self.assertEqual(linhas[0].fonte, URL_VANT)

    def test_prefeito_e_vice_com_13o_fora_do_bruto(self):
        linhas, resumo = tcees.coletar(_orgao("Conceição da Barra", "prefeitura"), 12, hoje=date(2026, 12, 14))
        por = {(x.competencia, x.mandato): x for x in linhas}
        self.assertEqual(set(por), {("2026-08", "prefeito"), ("2026-08", "vice-prefeito"), ("2026-09", "prefeito")})
        p8 = por[("2026-08", "prefeito")]
        self.assertEqual((p8.nome, p8.bruto, p8.liquido), ("JOSE ERIVAN TAVARES DE MORAES", 26670.0, 14003.63))
        self.assertEqual(p8.situacao, "Eletivo")
        p9 = por[("2026-09", "prefeito")]
        self.assertEqual((p9.bruto, p9.liquido), (26670.0, None))
        self.assertIn("13º salário - adiantamento R$ 9.525,00", p9.situacao)
        self.assertEqual(resumo["ultimo_mes"], "2026-09")
        self.assertEqual(resumo["cargos"], "PREFEITO; VICE-PREFEITO")

    def test_vice_comissionado_entra_e_aposentado_nao(self):
        linhas, _ = tcees.coletar(_orgao("Muqui", "prefeitura"), 12, hoje=date(2026, 12, 14))
        self.assertEqual([(x.nome, x.mandato, x.bruto) for x in linhas],
                         [("JOSE MARCOS DE CASTRO", "vice-prefeito", 7000.0)])
        with self.assertRaises(SemConsulta):
            tcees.coletar(_orgao("Cariacica", "prefeitura"), 12)
        with self.assertRaises(SemConsulta):
            tcees.coletar(_orgao("Muqui", "camara"), 12)

    def test_cache_sem_cpf_e_baixa_uma_vez(self):
        tcees.coletar(_orgao("Serra", "camara"), 12)
        tcees.coletar(_orgao("Muqui", "prefeitura"), 12)
        self.assertEqual(self.pedidos.count(URL_VINC), 1)
        arquivos = list(Path(self.tmp.name).iterdir())
        self.assertTrue(arquivos)
        for a in arquivos:
            texto = a.read_text(encoding="utf-8")
            self.assertNotIn("000.000", texto)
            self.assertNotIn("CPF", texto)
        # nova execução com o mesmo catálogo: usa o recorte, não baixa de novo
        with mock.patch.object(tcees, "_dados", None):
            tcees.coletar(_orgao("Serra", "camara"), 12)
        self.assertEqual(self.pedidos.count(URL_VINC), 1)

    def test_linha_partida(self):
        texto = io.StringIO("\r\n".join([CAB_VANT] + VANT[-4:-1]) + "\r\n")
        linhas = list(tcees._linhas_vantagens(texto))[1:]
        self.assertEqual(len(linhas), 2)
        self.assertTrue(linhas[1][4].startswith("AUXILIAR O SECRETARIO"))
        self.assertTrue(linhas[1][4].endswith("EXPRESSA."))
        self.assertEqual(linhas[1][-1], "3000,00")


if __name__ == "__main__":
    unittest.main()
