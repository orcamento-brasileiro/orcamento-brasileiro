"""O que a publicação faz quando uma fonte falha (.github/scripts/referencia.sh): vale a versão que está no ar,
se ela for pelo menos tão nova quanto a cópia de referência; senão, a cópia.

Cada teste monta um repositório de mentira (com a cópia commitada) e um "site no ar" servido de uma pasta."""

from __future__ import annotations

import functools
import http.server
import json
import os
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
SCRIPT = RAIZ / ".github" / "scripts" / "referencia.sh"
REF = "pipeline/referencia/capag.json"
DEST = "site/public/data/indicadores/capag.json"
COPIA = {"versao": "cópia do repositório"}
BAIXADO = {"versao": "baixado numa publicação que deu certo"}


class Silencioso(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):   # sem registro de acesso no meio da saída dos testes
        pass


class QuandoAFonteFalha(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.repo, self.no_ar = Path(pasta.name) / "repo", Path(pasta.name) / "no-ar"
        (self.repo / REF).parent.mkdir(parents=True)
        self.no_ar.mkdir()
        self.git("init", "-q")
        self.gravar_copia(COPIA)
        servidor = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Silencioso, directory=str(self.no_ar)))
        threading.Thread(target=servidor.serve_forever, daemon=True).start()
        self.addCleanup(servidor.server_close)
        self.addCleanup(servidor.shutdown)
        self.site = f"http://127.0.0.1:{servidor.server_address[1]}"

    def git(self, *args: str) -> str:
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=self.repo,
                              check=True, capture_output=True, text=True).stdout.strip()

    def gravar_copia(self, conteudo: dict) -> str:
        """Commita a cópia de referência e devolve a marca dela."""
        (self.repo / REF).write_text(json.dumps(conteudo, ensure_ascii=False), encoding="utf-8")
        self.git("add", REF)
        self.git("commit", "-q", "-m", "cópia")
        return self.git("rev-parse", f"HEAD:{REF}")

    def publicar(self, conteudo: object, marca: str | None) -> None:
        """Põe no "site no ar" o arquivo e, se houver, a marca."""
        destino = self.no_ar / DEST.removeprefix("site/public/")
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(conteudo if isinstance(conteudo, str) else json.dumps(conteudo, ensure_ascii=False), encoding="utf-8")
        if marca is not None:
            Path(f"{destino}.ref").write_text(marca + "\n", encoding="utf-8")

    def rodar(self, comando: str) -> subprocess.CompletedProcess:
        return subprocess.run(["bash", "-c", f'source "{SCRIPT}"; com_referencia "{REF}" "{DEST}" {comando}'],
                              cwd=self.repo, env=os.environ | {"SITE_NO_AR": self.site},
                              capture_output=True, text=True)

    def saiu(self) -> dict:
        return json.loads((self.repo / DEST).read_text(encoding="utf-8"))

    def marca_gravada(self) -> str:
        return (self.repo / f"{DEST}.ref").read_text(encoding="utf-8").strip()

    def test_se_a_fonte_responde_fica_o_que_ela_deu_e_a_marca_da_copia(self):
        marca = self.git("rev-parse", f"HEAD:{REF}")
        r = self.rodar(f"""bash -c 'mkdir -p "$(dirname {DEST})" && echo "{{\\"versao\\": \\"da fonte\\"}}" > {DEST}'""")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.saiu(), {"versao": "da fonte"})
        self.assertEqual(self.marca_gravada(), marca)

    def test_fonte_falha_e_a_copia_nao_mudou_desde_a_ultima_publicacao_vale_o_que_esta_no_ar(self):
        marca = self.git("rev-parse", f"HEAD:{REF}")
        self.publicar(BAIXADO, marca)
        r = self.rodar("false")
        self.assertEqual(r.returncode, 3)
        self.assertEqual(self.saiu(), BAIXADO)
        self.assertIn("última versão publicada", r.stdout)
        self.assertEqual(self.marca_gravada(), marca)

    def test_fonte_falha_e_a_copia_foi_atualizada_depois_vale_a_copia(self):
        self.publicar(BAIXADO, self.git("rev-parse", f"HEAD:{REF}"))
        nova = {"versao": "cópia atualizada à mão depois"}
        marca_nova = self.gravar_copia(nova)
        r = self.rodar("false")
        self.assertEqual(r.returncode, 3)
        self.assertEqual(self.saiu(), nova)
        self.assertIn("cópia de referência", r.stdout)
        self.assertEqual(self.marca_gravada(), marca_nova)

    def test_sem_marca_no_ar_vale_a_copia(self):
        self.publicar(BAIXADO, None)
        r = self.rodar("false")
        self.assertEqual((r.returncode, self.saiu()), (3, COPIA))

    def test_o_site_fora_do_ar_nao_atrapalha(self):
        r = subprocess.run(["bash", "-c", f'source "{SCRIPT}"; com_referencia "{REF}" "{DEST}" false'], cwd=self.repo,
                           env=os.environ | {"SITE_NO_AR": "http://127.0.0.1:9"},
                           capture_output=True, text=True)
        self.assertEqual((r.returncode, self.saiu()), (3, COPIA))

    def test_o_que_esta_no_ar_e_uma_pagina_e_nao_o_arquivo_vale_a_copia(self):
        # o site responde 200 com a página inicial para endereço que não existe
        self.publicar("<!doctype html><title>Orçamento Brasileiro</title>", self.git("rev-parse", f"HEAD:{REF}"))
        r = self.rodar("false")
        self.assertEqual((r.returncode, self.saiu()), (3, COPIA))
        self.publicar(BAIXADO, "<!doctype html><title>Orçamento Brasileiro</title>")
        r = self.rodar("false")
        self.assertEqual((r.returncode, self.saiu()), (3, COPIA))

    def test_a_marca_e_a_da_copia_commitada_mesmo_que_o_programa_regrave_a_copia(self):
        marca = self.git("rev-parse", f"HEAD:{REF}")
        r = self.rodar(f"""bash -c 'mkdir -p "$(dirname {DEST})" && echo "{{}}" > {DEST} && echo "{{\\"regravada\\": 1}}" > {REF}'""")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.marca_gravada(), marca)

    def test_sem_copia_e_com_a_fonte_falhando_o_passo_falha(self):
        r = subprocess.run(["bash", "-c", f'source "{SCRIPT}"; com_referencia pipeline/referencia/nao-existe.json "{DEST}" false'],
                           cwd=self.repo, env=os.environ | {"SITE_NO_AR": self.site},
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 1)
        self.assertFalse((self.repo / DEST).exists())


if __name__ == "__main__":
    unittest.main()
