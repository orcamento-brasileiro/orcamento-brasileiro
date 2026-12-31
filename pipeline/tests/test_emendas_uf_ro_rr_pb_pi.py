"""Emendas estaduais de RO, RR, PB e PI, sem rede: o que conta e o que não conta em cada portal."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from orcamento_pipeline import cidade_no_texto as ct
from orcamento_pipeline import emendas_estaduais as ee
from orcamento_pipeline.emendas_uf import UFS, pb, pi, ro, rr

CIDADES = {("PORTO VELHO", "RO"): 1100205, ("Bonfim", "RR"): 1400159}
ARIQUEMES, PATOS, SOUSA, TERESINA = 1100023, 2510808, 2516201, 2211001
MUN = {ARIQUEMES: ["Ariquemes", "RO"], 1100205: ["Porto Velho", "RO"], PATOS: ["Patos", "PB"], SOUSA: ["Sousa", "PB"],
       TERESINA: ["Teresina", "PI"], 1400159: ["Bonfim", "RR"]}


# A lista das cidades vem do mapa do site, que não fica no repositório: aqui, uma pequena, só para o teste.
def setUpModule():
    pasta = tempfile.TemporaryDirectory()
    unittest.addModuleCleanup(pasta.cleanup)
    arq = Path(pasta.name) / "nomes.json"
    arq.write_text(json.dumps({"mun": MUN}), encoding="utf-8")
    troca = mock.patch.object(ct, "NOMES", arq)
    troca.start()
    unittest.addModuleCleanup(troca.stop)
    ct._nomes.cache_clear()
    unittest.addModuleCleanup(ct._nomes.cache_clear)


def ibge_de(nome: str, uf: str) -> int | None:
    return CIDADES.get((nome, uf))


def csv(cab: list[str], *linhas: list[str]) -> bytes:
    return "\n".join(",".join(f'"{x}"' for x in l) for l in [cab, *linhas]).encode()


class Rondonia(unittest.TestCase):
    def test_so_conta_o_que_foi_empenhado(self):
        cab = ["Exercicio", "Cod_documento", "LocalidadeBeneficiada", "Descricao", "FormaRepasse", "Nome_fonte_detalhada",
               "Cod_natureza", "Descricao_funcao", "Maior_empenhar", "Pago", "Cod_emenda"]
        arquivo = csv(cab,
                      ["2025", "2025NE001", "PORTO VELHO - RO", "", "Convênio", "Ana", "444042", "Saúde", "100.000,00", "0,00", "77"],
                      ["2025", "2025PE002", "PORTO VELHO - RO", "", "Convênio", "Ana", "444042", "Saúde", "100.000,00", "0,00", "77"],      # só a reserva
                      ["2026", "2026NE003", "Estado de Rondônia", "Prefeitura Municipal de Ariquemes/RO", "Transferência Especial", "Bia",
                       "334041", "Saúde", "50.000,00", "20.000,00", "78"],
                      ["2022", "2022NE004", "PORTO VELHO - RO", "", "", "Ana", "444042", "Saúde", "1,00", "0", "79"])
        with mock.patch.object(ro, "exportar", return_value=arquivo):
            a, b = ro.ler(False, ibge_de)
        self.assertEqual((a.ano, a.ibge, a.grupo, a.indicado, a.pago), (2025, 1100205, 0, 100000, None))
        self.assertEqual((a.num, a.quem), ("77", ""))
        self.assertEqual((b.ano, b.ibge, b.pix, b.pago), (2026, ARIQUEMES, True, 20000))


class Roraima(unittest.TestCase):
    def test_linha(self):
        r = {"REGIÃO DE PLANEJAMENTO": "Bonfim", "OBJETO DA EMENDA": "x", "TIPO": "Finalidade definida", "DESTINO": "SAÚDE", "NATUREZA DE DESPESA": "3.3.50.41"}
        l = rr.linha(r, 2025, "Ana", False, 10.0, 5.0, ibge_de)
        self.assertEqual((l.ibge, l.grupo, l.pix), (1400159, 1, False))
        self.assertIsNone(rr.linha({**r, "REGIÃO DE PLANEJAMENTO": "Roraima"}, 2025, "Ana", False, 10.0, 5.0, ibge_de).ibge)


class Paraiba(unittest.TestCase):
    def test_a_retificacao_vale_mais_que_o_objeto(self):
        self.assertEqual(pb.cidade({"objeto": "Prefeitura Municipal de Patos", "retificacaoObjeto": "Prefeitura Municipal de Sousa"}), SOUSA)
        self.assertEqual(pb.cidade({"objeto": "Prefeitura Municipal de Patos", "retificacaoObjeto": "mudança do valor"}), PATOS)

    def test_soma_a_execucao_de_cada_emenda(self):
        dados = {"listagem_emendas": [{"emenda": "1", "nomeDeputado": "ANA", "objeto": "Prefeitura Municipal de Patos", "tipo": "", "valor": 100.0}],
                 "execucao_emendas": [{"emenda": "1", "modalidadeAplicacao": "TRANSFERÊNCIAS A MUNICÍPIOS", "funcao": "SAÚDE", "valorPago": v} for v in (30.0, 20.0)]}
        with mock.patch.object(pb, "consulta", lambda nome, ano, _: dados[nome] if ano == 2025 else []):
            (l,) = pb.ler(False, ibge_de)
        self.assertEqual((l.indicado, l.pago, l.grupo, l.area), (100, 50, 0, "Saúde"))


class Piaui(unittest.TestCase):
    def test_em_2026_so_conta_a_aprovada(self):
        cab = "Status;Modalidade;Parlamentar;Localidade Beneficiada;Valor da Emenda (R$)"
        novo = f"{cab}\nAprovada;Transferência Especial;Ana;Teresina;1000.50\nRejeitada;Convênio;Ana;Teresina;9\n".encode()
        velho = "Exercício;Autor da Emenda;Credor;Descrição;Ação;Função;Valor Empenhado (R$);Valor Pago (R$)\n".encode()
        with mock.patch.object(ee, "baixar", lambda url, *_: novo if "/2026/" in url else velho), \
                mock.patch.object(ee.dt, "date", mock.Mock(today=lambda: mock.Mock(year=2026))):
            (l,) = pi.ler(False, ibge_de)
        self.assertEqual((l.ibge, l.indicado, l.pago, l.pix), (TERESINA, 1000.5, None, True))


class Todos(unittest.TestCase):
    def test_todo_leitor_tem_o_que_o_extrator_pede(self):
        for uf, m in ee.modulos().items():
            with self.subTest(uf):
                self.assertTrue({"nome", "fonte", "url", "pago", "pix"} <= set(m.META))
                self.assertTrue(callable(m.ler))
                self.assertTrue(all(k == ee.chave_nome(k.replace("-", " ")) for k in m.APELIDOS), m.APELIDOS)
        self.assertEqual(len(ee.ESTADOS), 27)
        self.assertEqual(len(UFS), 14)


if __name__ == "__main__":
    unittest.main()
