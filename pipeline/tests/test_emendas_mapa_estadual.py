"""O mapa das emendas dos deputados estaduais: nomes, somas, linhas guardadas e fotos."""

import io
import json
import tempfile
import unittest
import urllib.error
import zipfile
from pathlib import Path
from unittest import mock

from PIL import Image

from orcamento_pipeline import emendas_estaduais as ee
from orcamento_pipeline import emendas_mapa_estadual as m
from orcamento_pipeline import fotos_tse


def linha(**k) -> ee.Linha:
    return ee.Linha(**{"uf": "MG", "ano": 2025, "autor": "Fulana", "coletiva": False, "ibge": 3143302, "grupo": 0, "area": "Saúde", "pix": False,
                       "indicado": 100.0, "pago": 100.0, **k})


def jpg(tamanho=(161, 225)) -> bytes:
    b = io.BytesIO()
    Image.new("RGB", tamanho, "green").save(b, "JPEG")
    return b.getvalue()


class Nomes(unittest.TestCase):
    def nomes(self, linhas, pessoas=None):
        return m.nomes_dos_autores(linhas, pessoas or {})

    def test_mesmo_nome_em_dois_estados_leva_a_sigla(self):
        n = self.nomes([(linha(autor="João Paulo", uf="PE"), None), (linha(autor="João Paulo", uf="PB"), None), (linha(autor="Outra"), None)])
        self.assertEqual(n, {("PE", "João Paulo"): "João Paulo (PE)", ("PB", "João Paulo"): "João Paulo (PB)", ("MG", "Outra"): "Outra"})

    def test_emenda_coletiva_com_nome_de_deputado_nao_e_dele(self):
        pessoas = {"tse-1": {"nome": "Soldado Sampaio"}}
        n = self.nomes([(linha(autor="SAMPAIO", uf="RR"), "tse-1"), (linha(autor="Soldado Sampaio", uf="RR", coletiva=True), None)], pessoas)
        self.assertEqual(n[("RR", "tse-1")], "Soldado Sampaio")
        self.assertEqual(n[("RR", "+Soldado Sampaio")], "Soldado Sampaio (emenda coletiva)")

    def test_bloco_ganha_acento(self):
        n = self.nomes([(linha(autor="Bloco Avanca Minas", coletiva=True), None)])
        self.assertEqual(list(n.values()), ["Bloco Avança Minas"])

    def test_partido(self):
        self.assertEqual(m.partido({"partido": "UNIÃO", "partidoEleicao": "PSL"}), "União")
        self.assertEqual(m.partido({"partido": "S/ Partido"}), "sem partido")
        self.assertIsNone(m.partido({}))

    def test_quem_recebeu(self):
        n = m.nomes_de_quem_recebeu({"FUNDACAO DE SAUDE DILSON", "FMS DE CANARANA", "fundo municipal de saúde", "A SER DEFINIDO PELO ÓRGÃO", ""})
        self.assertEqual(n, {"FUNDACAO DE SAUDE DILSON": "Fundação de Saúde Dilson", "FMS DE CANARANA": "FMS de Canarana",
                             "fundo municipal de saúde": "Fundo municipal de saúde"})

    def test_acentuar_nao_inventa(self):
        self.assertEqual(m.acentuar("Associacao dos Pais de Florianopolis"), "Associação dos Pais de Florianópolis")
        self.assertEqual(m.acentuar("Secretaria para Maria"), "Secretaria para Maria")


class Somas(unittest.TestCase):
    def test_para_quando_nao_bate_com_as_paginas(self):
        doc = {"uf": {"MG": {"2025": {"v": 10e6}}}}
        m.conferir({("MG", 2025): 10e6 + 500}, doc)
        with self.assertRaisesRegex(SystemExit, "MG 2025"):
            m.conferir({("MG", 2025): 9e6}, doc)

    def test_o_pago_ou_o_indicado(self):
        ls = [linha(uf="SE", pago=None)] * 3 + [linha(uf="SE")] + [linha(uf="RJ", ano=2024, pago=None), linha(uf="RJ")]
        self.assertEqual(ee.anos_sem_pago(ls), {("SE", 2025), ("RJ", 2024)})


class Linhas(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.pasta = Path(pasta.name)
        troca = mock.patch.object(ee, "LINHAS", self.pasta)
        troca.start()
        self.addCleanup(troca.stop)

    def test_guardar_e_ler_de_volta(self):
        dela, bloco = linha(num="12", quem="APAE", que="REFORMA"), linha(autor="Bloco X", coletiva=True, pago=None, pix=True)
        ee.guardar_linhas([dela, bloco, linha(uf="SP")], {("MG", "Fulana"): "tse-9"}, {"MG"})
        self.assertEqual([p.name for p in self.pasta.iterdir()], ["MG.json"])
        lidas = [m.em_linha("MG", l) for l in m.linhas_do_estado("MG", {2025})]
        self.assertEqual([(l.autor, l.num, l.quem, l.que, l.pago, l.pix, k) for l, k in lidas],
                         [("Fulana", "12", "APAE", "REFORMA", 100.0, False, "tse-9"), ("Bloco X", "", "", "", None, True, None)])

    def test_ano_que_a_fonte_nao_traz_mais_vem_do_ar(self):
        ee.guardar_linhas([linha(ano=2026)], {}, {"MG"})
        velha = json.loads((self.pasta / "MG.json").read_text(encoding="utf-8"))["linhas"][0]
        with mock.patch.object(m, "_no_ar", return_value={"linhas": [[2025, *velha[1:]], [2026, "Velha", *velha[2:]]]}):
            lidas = m.linhas_do_estado("MG", {2025, 2026})
        self.assertEqual(sorted((l[0], l[1]) for l in lidas), [(2025, "Fulana"), (2026, "Fulana")])


class Fotos(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.pasta = Path(pasta.name)
        for alvo, nome, valor in ((fotos_tse, "CACHE", self.pasta), (m, "PRONTAS", self.pasta / "prontas")):
            troca = mock.patch.object(alvo, nome, valor)
            troca.start()
            self.addCleanup(troca.stop)

    def test_so_as_pedidas_do_zip(self):
        zipado = io.BytesIO()
        with zipfile.ZipFile(zipado, "w") as z:
            z.writestr("FMG130001_div.jpg", b"a")
            z.writestr("FMG130002_div.jpg", b"b")
        with mock.patch.object(fotos_tse, "ArquivoRemoto", lambda url: io.BytesIO(zipado.getvalue())), \
             mock.patch.object(io, "BufferedReader", lambda f, n: f):
            self.assertEqual(fotos_tse.baixar_do_estado("MG", {"130001", "130009"}), {"130009"})
        self.assertEqual([p.name for p in (self.pasta / "MG").iterdir()], ["130001.jpg"])

    def test_quadrada(self):
        origem = self.pasta / "a.jpg"
        origem.write_bytes(jpg())
        fotos_tse.quadrada(origem, self.pasta / "b" / "a.jpg", 240)
        with Image.open(self.pasta / "b" / "a.jpg") as im:
            self.assertEqual(im.size, (240, 240))

    def test_as_do_ar_nao_sao_pedidas_ao_tse(self):
        pessoas = {f"tse-{n}": {"uf": "MG"} for n in (1, 2, 3)}
        (self.pasta / "MG").mkdir()
        (self.pasta / "MG" / "1.jpg").write_bytes(jpg())      # já no cache
        resumo = self.pasta / "resumo.json"
        resumo.write_text(json.dumps({"base": "https://exemplo/v1"}), encoding="utf-8")
        pedidas = []

        def abrir(pedido, **_):
            pedidas.append(pedido.full_url)
            return io.BytesIO(b"foto")
        with mock.patch.object(m, "REFERENCIA_RESUMO", resumo), mock.patch.object(m.urllib.request, "urlopen", abrir), \
             mock.patch.object(m, "_no_ar", return_value={"B": {"foto": "fotos/2.jpg"}, "Bloco": {"foto": None}}), \
             mock.patch.object(fotos_tse, "baixar_do_estado", side_effect=lambda uf, ns: ns - {"1"}) as tse:
            self.assertEqual(m.baixar_fotos(pessoas, set(pessoas)), {"tse-1", "tse-2"})
        self.assertEqual(sorted(pedidas), ["https://exemplo/v1/fotos/2.jpg", "https://exemplo/v1/mini/2.jpg"])
        tse.assert_called_once_with("MG", {"1", "3"})

    def test_primeira_versao_ainda_fora_do_bucket(self):
        erro = urllib.error.HTTPError("u", 404, "não achei", None, None)
        with mock.patch.object(m, "_no_ar", side_effect=erro):
            self.assertEqual(m.trazer_do_ar({"tse-1"}), set())


if __name__ == "__main__":
    unittest.main()
