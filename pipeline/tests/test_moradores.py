"""A população dos valores por morador: a do IBGE para o ano das contas, de 2024 em diante (moradores.py)."""

from __future__ import annotations

import io
import json
import struct
import tempfile
import unittest
import urllib.error
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from orcamento_pipeline import cidades, mapa, moradores as m, rreo, seguranca

ANOS = {"2024": {"14": 716_793, "1400100": 470_169}, "2025": {"14": 738_772, "1400100": 485_477, "5101837": 7_000}}


class DoAno(unittest.TestCase):
    def test_de_2024_em_diante_vale_a_do_ibge_do_mesmo_ano(self):
        self.assertEqual(m.do_ano(1400100, 2024, 408_157, ANOS), 470_169)
        self.assertEqual(m.do_ano("1400100", 2025, 408_157, ANOS), 485_477)
        self.assertEqual(m.do_ano(14, 2025, 634_805, ANOS), 738_772)

    def test_antes_de_2024_fica_a_das_contas(self):
        self.assertEqual(m.do_ano(1400100, 2023, 436_591, ANOS), 436_591)

    def test_ano_sem_estimativa_ainda_usa_a_ultima(self):
        self.assertEqual(m.do_ano(1400100, 2026, 408_157, ANOS), 485_477)

    def test_lugar_sem_estimativa_ate_o_ano_fica_com_a_das_contas(self):
        self.assertEqual(m.do_ano(5101837, 2024, 5_500, ANOS), 5_500)   # criado depois: não usa a de um ano futuro
        self.assertIsNone(m.do_ano(9999999, 2025, None, ANOS))


class Carregar(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.bruto, self.ref = Path(pasta.name) / "raw" / "m.json", Path(pasta.name) / "ref" / "m.json"

    def carregar(self, **consulta):
        with mock.patch.object(m, "consultar", **consulta), redirect_stdout(io.StringIO()) as saida:
            return m.carregar(self.bruto, self.ref), saida.getvalue()

    def gravar(self, caminho: Path, anos: dict):
        caminho.parent.mkdir(parents=True, exist_ok=True)
        caminho.write_text(json.dumps({"fonte": m.FONTE, "anos": anos}), encoding="utf-8")

    def test_o_download_bom_grava_as_duas_copias(self):
        cheio = {"2024": {str(i): 1 for i in range(m.MINIMO_DE_LUGARES)}}
        self.assertEqual(self.carregar(return_value=cheio)[0], cheio)
        self.assertEqual(json.loads(self.ref.read_text())["anos"], cheio)
        self.assertEqual(self.bruto.read_text(), self.ref.read_text())

    def test_se_o_ibge_recusa_vale_a_copia_mais_recente(self):
        self.gravar(self.bruto, {"2024": ANOS["2024"]})
        self.gravar(self.ref, ANOS)
        anos, saida = self.carregar(side_effect=urllib.error.URLError("403"))
        self.assertEqual(anos, ANOS)
        self.assertIn("vai até 2025", saida)

    def test_resposta_pela_metade_nao_substitui_a_copia(self):
        self.gravar(self.ref, ANOS)
        self.assertEqual(self.carregar(return_value={"2026": {"14": 1}})[0], ANOS)
        self.assertEqual(json.loads(self.ref.read_text())["anos"], ANOS)

    def test_sem_download_e_sem_copia_para(self):
        with self.assertRaises(urllib.error.URLError):
            self.carregar(side_effect=urllib.error.URLError("403"))

    def test_a_copia_do_repositorio_tem_todos_os_lugares(self):
        anos = json.loads(m.REFERENCIA.read_text(encoding="utf-8"))["anos"]
        self.assertGreaterEqual(set(anos), {"2024", "2025", "2026"})
        for ano, lugares in anos.items():
            self.assertEqual(sum(len(k) == 2 for k in lugares), 27, ano)
            self.assertGreaterEqual(sum(len(k) == 7 for k in lugares), 5_570, ano)


DESPESA = [{"coluna": col, "conta": cidades.CONTA_TOTAL, "valor": 1000, "populacao": 408_157}
           for col in (cidades.COL_EMPENHADO, cidades.COL_PAGO)]
RREO = [{"cod_conta": conta, "coluna": col, "valor": 1000, "populacao": 408_157}
        for (conta, col), campo in rreo.VALORES.items() if campo in ("receita", "empenhado")]


class NosProgramas(unittest.TestCase):
    """As páginas, o mapa e o ano em andamento usam a mesma população."""

    def setUp(self):
        troca = mock.patch.object(m, "_anos", return_value=ANOS)
        troca.start()
        self.addCleanup(troca.stop)

    def test_paginas(self):
        with mock.patch.object(cidades, "CacheAno"), mock.patch.object(cidades, "baixar_dca", return_value=DESPESA), \
                redirect_stdout(io.StringIO()):
            resumos, _ = cidades.baixar_lote([{"cod_ibge": 1400100}], [2023, 2025], 1, "teste")
        self.assertEqual([resumos[a][1400100]["pop"] for a in (2023, 2025)], [408_157, 485_477])

    def test_mapa(self):
        self.assertEqual(mapa.registro("1400100", 2025, DESPESA, None)[0][0], 485_477)
        self.assertEqual(mapa.registro("1400100", 2023, DESPESA, None)[0][0], 408_157)

    def test_ano_em_andamento(self):
        self.assertEqual(rreo.para_o_mapa("14", 2026, RREO)[0][0], 738_772)


class CidadesDosHomicidios(unittest.TestCase):
    POP = {"1": 60_000, "2": 40_000, "3": 90_000}
    ANTES = {"mun": {"2024": {"1": [1, 0, 0], "2": [2, 0, 0]}}}

    def test_a_lista_so_muda_quando_todos_os_anos_sao_recontados(self):
        self.assertEqual(seguranca.a_contar(self.ANTES, self.POP, self.POP, False), ["1", "2"])
        self.assertEqual(seguranca.a_contar(self.ANTES | {"cidades": ["1"]}, self.POP, self.POP, False), ["1"])
        self.assertEqual(seguranca.a_contar(self.ANTES, self.POP, self.POP, True), ["1", "3"])

    def test_sem_copia_vale_o_tamanho(self):
        self.assertEqual(seguranca.a_contar({}, self.POP, self.POP, False), ["1", "3"])

    def test_le_so_as_colunas_pedidas_do_arquivo_final(self):
        campos = [("ORIGEM", 1), ("CAUSABAS", 4), ("CODMUNRES", 7)]
        regs = [b" 1X954150618 ", b" 1I219355030 "]
        inicio = 32 + 32 * len(campos) + 1
        dbf = b"\x03" + bytes(3) + struct.pack("<IHH", len(regs), inicio, len(regs[0])) + bytes(20)
        for nome, tam in campos:
            dbf += nome.encode().ljust(11, b"\0") + b"C" + bytes(4) + bytes([tam]) + bytes(15)
        lidas = list(seguranca.ler_dbf(dbf + b"\r" + b"".join(regs), ("CAUSABAS", "CODMUNRES")))
        self.assertEqual(lidas, [{"CAUSABAS": "X954", "CODMUNRES": "150618"}, {"CAUSABAS": "I219", "CODMUNRES": "355030"}])


if __name__ == "__main__":
    unittest.main()
