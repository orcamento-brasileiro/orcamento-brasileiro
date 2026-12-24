"""Emendas estaduais do TO: a cidade, o tipo de quem recebe e a área saem de textos escritos à mão."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from orcamento_pipeline import cidade_no_texto as ct
from orcamento_pipeline.emendas_uf import to

MUN = {1716208: ["Paranã", "TO"], 1714203: ["Natividade", "TO"], 1721000: ["Palmas", "TO"]}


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
    return {"PARANA": 1716208, "NATIVIDADE": 1714203}.get(nome)


class To(unittest.TestCase):
    def test_cidade(self):
        self.assertEqual(to.cidade("PREFEITURA MINICIPAL DE PALMAS", "", ibge_de), 1721000)
        self.assertEqual(to.cidade("FUNDO MUNICIPAL DE SAUDE DE PARANÃ TOCANTINS", "", ibge_de), 1716208)
        self.assertEqual(to.cidade("FUNDO MUNICIPAL DE SAÚDE NATIVIDADE", "", ibge_de), 1714203)
        self.assertEqual(to.cidade("DUAS RODAS MOTOCLUBE", "ETAPA MOTOCROSS NO MUNICÍPIO DE PALMAS.", ibge_de), 1721000)
        self.assertIsNone(to.cidade("SECRETARIA DO TURISMO", "PROMOÇÃO DO TURISMO EM TODO O ESTADO DO TOCANTINS.", ibge_de))

    def test_painel_dormindo(self):
        """A página de espera não traz o número da sessão: o leitor tenta de novo e, se não abrir, diz por quê."""
        class Resposta:
            def __enter__(self): return self
            def __exit__(self, *_): return False
            def read(self): return b"<html>Please Wait</html>"
        with mock.patch.object(to.time, "sleep") as espera, mock.patch.object(to.urllib.request, "build_opener") as abridor:
            abridor.return_value.open.return_value = Resposta()
            with self.assertRaisesRegex(RuntimeError, "não abriu"):
                to.baixar_csv()
        self.assertEqual(espera.call_count, 6)

    def test_grupo_e_area(self):
        self.assertEqual([to.grupo(n) for n in ("PREFEITURA MINICIPAL DE PALMAS", "FMS DE PEIXE", "SINDICATO RURAL DE COLMEIA",
                                                "SECRETARIA DO TURISMO")], [0, 0, 1, 2])
        fundo = "FUNDO DE RECURSOS DE EMENDA PARLAMENTAR INDIVIDUAL"
        self.assertEqual(to.area(fundo, "FUNDO MUNICIPAL DE SAÚDE DE PEIXE"), "Saúde")
        self.assertEqual(to.area(fundo, "PREFEITURA MUNICIPAL DE PEIXE"), "Não informado")
        self.assertEqual(to.area("SECRETARIA DA SAÚDE", "SECRETARIA DA SAÚDE"), "Saúde")


if __name__ == "__main__":
    unittest.main()
