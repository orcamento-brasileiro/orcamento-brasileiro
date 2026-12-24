"""Emendas estaduais do RN: a emenda repetida conta uma vez, e o que não cabe na cota de um deputado fica fora."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from orcamento_pipeline import cidade_no_texto as ct
from orcamento_pipeline.emendas_uf import rn

MUN = {2402006: ["Caicó", "RN"], 2408102: ["Natal", "RN"]}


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


def linha(**mudar) -> dict:
    return {"Exercicio": "2025", "Codigo Emenda": "1/2024", "Tipo de autoria": "Individual", "Tipo de Emenda": "Transferências Fundo a Fundo",
            "Nome Deputado Padronizado": "Fulana", "Orgao": "Saúde", "Area temática": "Saúde", "Natureza da Despesa": "Contribuições",
            "Localidade beneficiada": "CAICÓ/RN", "Valor alocado": 100.0, "ibge": 2402006, "grupo": 0, **mudar}


class Rn(unittest.TestCase):
    def test_repetida_conta_uma_vez(self):
        ls = rn.montar([linha(), linha(), linha(ibge=None), linha(**{"Valor alocado": 50.0})])
        self.assertEqual(sorted((l.indicado, l.ibge) for l in ls), [(50.0, 2402006), (100.0, 2402006)])

    def test_repetida_em_duas_cidades_fica_sem_cidade(self):
        self.assertEqual([l.ibge for l in rn.montar([linha(), linha(ibge=2408102)])], [None])

    def test_fora_da_cota(self):
        grande = {"Valor alocado": 50_000_000.0}
        self.assertEqual(rn.montar([linha(**grande), linha(**{"Tipo de Emenda": ""})]), [])
        self.assertEqual([l.coletiva for l in rn.montar([linha(**grande, **{"Tipo de autoria": "Coletivo"})])], [True])

    def test_cidade_do_texto(self):
        self.assertIsNone(rn.uma_cidade("Emenda para o município de Nova Cruz e o Hospital de Natal"))
        self.assertIsNone(rn.uma_cidade("Emenda para o município de TODO ESTADO, Mun. São Tomé"))
        self.assertEqual(rn.uma_cidade("Emenda destinada ao município de CAICÓ"), 2402006)

    def test_grupo(self):
        fim = "Transferências com Finalidade Definida"
        self.assertEqual(rn.grupo("Transferências Especiais", "", ""), 0)
        self.assertEqual(rn.grupo(fim, "Contribuições", "FUNDAÇÃO JOSÉ AUGUSTO"), 2)
        self.assertEqual(rn.grupo(fim, "Contribuições", "ASSOCIAÇÃO NOSSA SENHORA DAS DORES DO ESTADO DO RN"), 1)
        self.assertEqual(rn.grupo(fim, "Outros Serviços de Terceiros - Pessoa Jurídica", "EMPRESA X LTDA"), 2)
        self.assertEqual(rn.grupo(fim, "Outros Serviços de Terceiros - Pessoa Jurídica", "INSTITUTO BONITAS"), 1)
        self.assertIsNone(rn.grupo(fim, "Contribuições", "EM PROCESSO DE COLETA DE INFORMAÇÕES"))


if __name__ == "__main__":
    unittest.main()
