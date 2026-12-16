"""A conferência da coleta mensal da folha municipal (.github/scripts/folha_municipal_conferir.py)."""

from __future__ import annotations

import csv
import hashlib
import importlib.util
import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("conferir", RAIZ / ".github" / "scripts" / "folha_municipal_conferir.py")
conferir = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(conferir)

CAMPOS = ["ibge", "orgao", "competencia", "nome", "bruto", "coletado_em"]


def gravar(arq: Path, linhas: list[tuple]) -> str:
    arq.parent.mkdir(parents=True, exist_ok=True)
    with arq.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(CAMPOS)
        w.writerows(linhas)
    return hashlib.sha256(arq.read_bytes()).hexdigest()


class Conferir(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        self.no_ar, self.estado, self.coleta = d / "politicos", d / "estado", d / "coleta"
        self.estado.mkdir()
        for alvo, pasta in (("POLITICOS", self.no_ar), ("ESTADO", self.estado)):
            p = mock.patch.object(conferir, alvo, pasta)
            p.start()
            self.addCleanup(p.stop)
        self.robos = {}
        self.situacao_nova = "coletado"

    def tearDown(self):
        self.tmp.cleanup()

    def robo(self, nome, no_ar, novo, cpf=0, mexeram_no_bucket=False):
        antes = gravar(self.no_ar / f"{nome}.csv", no_ar)
        depois = gravar(self.coleta / "data" / "folha-municipal" / "politicos" / f"{nome}.csv", novo)
        est = self.coleta / "pipeline" / "referencia" / "folha-municipal" / "estado" / f"{nome}.csv"
        est.parent.mkdir(parents=True, exist_ok=True)
        est.write_text(f"uf,municipio,orgao,situacao\nSP,A,camara,{self.situacao_nova}\nSP,A,prefeitura,coletado\n")
        if mexeram_no_bucket:
            gravar(self.no_ar / f"{nome}.csv", [*no_ar, ("9999999", "camara", "2026-10", "Outro", "1", "2026-12-12")])
        self.robos[nome] = {"sha256_antes": antes, "sha256_depois": depois, "linhas_com_cpf": cpf}

    def rodar(self, fim="2026-12-10T20:00:00", agora=datetime(2026, 12, 11, 12)):
        resumo = {"inicio": "2026-12-10T01:00:00", "fim": fim, "robos": self.robos}
        arq = self.coleta / "data" / "folha-municipal" / "coleta.json"
        arq.parent.mkdir(parents=True, exist_ok=True)
        arq.write_text(json.dumps(resumo))
        return conferir.aplicar(self.coleta, agora)

    VELHO = [("1", "camara", "2026-08", "A", "10", "2026-11-10"), ("1", "camara", "2026-09", "A", "10", "2026-11-10")]
    NOVO = [*VELHO, ("1", "camara", "2026-10", "A", "10", "2026-12-10")]

    def test_mes_novo_entra(self):
        self.robo("betha", self.VELHO, self.NOVO)
        entraram, ficaram, _ = self.rodar()
        self.assertEqual((entraram, ficaram), (["betha"], {}))
        self.assertEqual(conferir.chaves(self.no_ar / "betha.csv"), {("1", "camara", m) for m in ("2026-08", "2026-09", "2026-10")})
        self.assertTrue((self.estado / "betha.csv").exists())

    def test_mes_que_sumiria_fica_a_copia_do_bucket(self):
        self.robo("betha", self.VELHO, self.NOVO[1:])
        entraram, ficaram, _ = self.rodar()
        self.assertEqual(entraram, [])
        self.assertIn("sumiriam 1 meses", ficaram["betha"])
        self.assertEqual(len(conferir.chaves(self.no_ar / "betha.csv")), 2)

    def test_cpf_fica_a_copia_do_bucket(self):
        self.robo("betha", self.VELHO, self.NOVO, cpf=2)
        _, ficaram, _ = self.rodar()
        self.assertIn("CPF", ficaram["betha"])

    def test_outra_publicacao_no_meio_fica_a_do_bucket(self):
        self.robo("betha", self.VELHO, self.NOVO, mexeram_no_bucket=True)
        _, ficaram, _ = self.rodar()
        self.assertIn("outra publicação", ficaram["betha"])
        self.assertEqual(len(conferir.chaves(self.no_ar / "betha.csv")), 3)   # a do bucket, com o 9999999

    def test_robo_novo_sem_copia_no_bucket_entra(self):
        self.robo("novo", [], self.NOVO)
        (self.no_ar / "novo.csv").unlink()
        self.robos["novo"]["sha256_antes"] = None
        entraram, _, _ = self.rodar()
        self.assertEqual(entraram, ["novo"])

    def test_orgao_coletado_que_falhou_agora_fica_coletado(self):
        (self.estado / "betha.csv").write_text("uf,municipio,orgao,situacao\nSP,A,camara,coletado\nSP,A,prefeitura,erro\n")
        self.situacao_nova = "sem-consulta"
        self.robo("betha", self.VELHO, self.NOVO)
        _, _, resumo = self.rodar()
        estado = {r["orgao"]: r["situacao"] for r in csv.DictReader((self.estado / "betha.csv").open())}
        self.assertEqual(estado, {"camara": "coletado", "prefeitura": "coletado"})
        self.assertEqual(resumo["recuos"], ["`betha` SP A (camara): sem-consulta"])

    def test_coleta_velha_para_tudo(self):
        self.robo("betha", self.VELHO, self.NOVO)
        with self.assertRaises(SystemExit):
            self.rodar(fim="2026-11-10T20:00:00")


if __name__ == "__main__":
    unittest.main()
