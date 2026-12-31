"""Testes do leitor do Amazonas (emendas_uf/am.py)."""

from __future__ import annotations

import base64
import json
import tempfile
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from orcamento_pipeline import cidade_no_texto as ct
from orcamento_pipeline.emendas_uf import am

MUN = {"1300680": ["Boa Vista do Ramos", "AM"], "1303809": ["São Gabriel da Cachoeira", "AM"], "1303403": ["Parintins", "AM"],
       "1304203": ["Tefé", "AM"]}


class Amazonas(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        arq = Path(self.pasta.name) / "nomes.json"
        arq.write_text(json.dumps({"mun": MUN}), encoding="utf-8")
        self.troca = mock.patch.object(ct, "NOMES", arq)
        self.troca.start()
        ct._nomes.cache_clear()

    def tearDown(self):
        self.troca.stop()
        ct._nomes.cache_clear()
        self.pasta.cleanup()

    def test_parametros_abrem_com_a_chave_privada(self):
        privada = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        publica = base64.b64encode(privada.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo))
        q = urllib.parse.parse_qs(am.parametros({"exercicio": 2025}, publica.decode()))
        chave = bytes.fromhex(privada.decrypt(base64.b64decode(q["ek"][0]), padding.PKCS1v15()).decode())
        dados = base64.b64decode(q["ed"][0])
        aberto = Cipher(algorithms.AES(chave), modes.CBC(dados[:16])).decryptor()
        claro = aberto.update(dados[16:]) + aberto.finalize()
        self.assertEqual(json.loads(claro[:-claro[-1]]), {"exercicio": 2025})

    def test_cidade(self):
        for texto, ibge in [("recurso ao município de BOA VISTA DOS RAMOS", 1300680),
                            ("ao FUNDO MUNICIPAL E SAÚDE DE SÃO GABRIEL DA CACHOEIRA", 1303809),
                            ("A SER TRANSFERIDO AO MUNCIPIO DE PARINTINS, NA MODALIDADE FUNDO A FUNDO", 1303403),
                            ("TRANSFERÊNCIA FUNDO A FUNDO A TEFÉ, PARA CUSTEIO", 1304203),
                            ("Contrato de Gestão com a Agência Amazonense de Desenvolvimento Cultural", None)]:
            self.assertEqual(am.cidade(texto), ibge, msg=texto)

    def test_grupo_e_area(self):
        self.assertEqual(am.grupo("Prefeitura Municipal de Coari"), 0)
        self.assertEqual(am.grupo("firmar termo de fomento com o Instituto X"), 1)
        self.assertIsNone(am.grupo("aquisição de medicamentos"))
        self.assertEqual(am.area_am("SECRETARIA DE ESTADO DE PESCA E AQUICULTURA"), "Agricultura")
        self.assertEqual(am.area_am("SPA DANILO CORREA"), "Saúde")


if __name__ == "__main__":
    unittest.main()
