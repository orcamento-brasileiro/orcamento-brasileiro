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


class QuemRecebeu(unittest.TestCase):
    """Ter CNPJ não basta: a firma individual tem CNPJ e o nome do dono."""

    def test_nome_do_dono_nao_aparece(self):
        for nome in ("FULANO DE TAL", "FULANA BELTRANA DE TAL-ME", "F DE T SILVA", "FULANO DE TAL EIRELI", "12.345.678 FULANA DE TAL",
                     "FULANO DE TAL PRODUCOES E EVENTOS - ME", "FULANA DE TAL CONFECÇÃO", "FULANO VILA LIRA CAMARA"):
            self.assertEqual(ee.recebedor(nome, "12.345.678/0001-90"), "", nome)

    def test_entidade_orgao_e_empresa_aparecem(self):
        for nome in ("ASSOCIACAO DE MORADORES DO BAIRRO", "VILA VICENTINA DE TAL", "3º GP - LAGOA GRANDE", "BPCHQ/CPE - GAMELEIRA", "ROTARY CLUB DA CIDADE",
                     "FULANO & CIA LTDA", "CONSELHO DA ESCOLA FULANO DE TAL", "SEMEAR"):
            self.assertEqual(ee.recebedor(nome, "12.345.678/0001-90"), nome)
        self.assertEqual(ee.recebedor("SEMEAR"), "")                       # sem CNPJ e sem palavra de entidade
        self.assertEqual(ee.recebedor("X Y Z LIMITADA - FULANA DE TAL", "12.345.678/0001-90"), "X Y Z LIMITADA")

    def test_linha_guardada_de_carga_antiga_e_limpa(self):
        velha = [2024, "DEP", None, 0, 1100015, 1, "Cultura", 0, 10.0, 10.0, "7", "FULANO DE TAL", "FESTA. - 12.345.678 FULANO DE TAL (12.345.678/0001-90)"]
        self.assertEqual(m.limpar([velha]), [[*velha[:11], "", "FESTA. - …"]])

    def test_firma_do_empresario_do_artista(self):
        texto = "apresentação da banda, contratado através de seu empresário exclusivo, empresa {}, NO EVENTO ANIVERSÁRIO"
        self.assertEqual(ee.finalidade(texto.format("FULANO DE TAL")), texto.format("X").replace(", empresa X", ""))
        self.assertEqual(ee.finalidade(texto.format("FULANO SHOWS LTDA")), texto.format("FULANO SHOWS LTDA"))

    def test_atleta_sem_nome(self):
        self.assertEqual(ee.finalidade("CUSTEIO DA ATLETA DE ALTO RENDIMENTO FULANA DE TAL NO PROJETO X"), "CUSTEIO DA ATLETA DE ALTO RENDIMENTO NO PROJETO X")
        for texto in ("APOIO AO ATLETA PROFISSIONAL DO ESTADO", "AQUISIÇÃO DE MATERIAL PARA O PROGRAMA ATLETA CIDADÃO REALIZADO NO GINÁSIO"):
            self.assertEqual(ee.finalidade(texto), texto)

    def test_texto_sem_telefone_nem_email(self):
        self.assertEqual(ee.finalidade("CUSTEIO DA UBS, TELEFONE (15) 3222-0000, E-MAIL ubs@cidade.gov.br"), "CUSTEIO DA UBS, TELEFONE …, E-MAIL …")
        self.assertEqual(ee.finalidade("Pesquisa sobre as famílias (1800-1900), processo 1234/2024-55"), "Pesquisa sobre as famílias (1800-1900), processo 1234/2024-55")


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
