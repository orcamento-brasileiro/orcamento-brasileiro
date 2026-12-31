import http.client
import json
import urllib.error

import pytest

from orcamento_pipeline import populacao as p


@pytest.mark.parametrize("erro", [http.client.IncompleteRead(b"[{", 889057), urllib.error.URLError("fora do ar"), TimeoutError()])
def test_ibge_falhou_vale_a_copia_versionada(erro, tmp_path, monkeypatch):
    """A resposta cortada no meio também conta como falha: sem a cópia, a publicação para porque o arquivo sumiu."""
    def cai(*_):
        raise erro
    (tmp_path / "municipios.json").write_text(json.dumps({"cidades": [{"ibge": 3303500, "pop": 800_000}]}), encoding="utf-8")
    (tmp_path / "referencia.json").write_text('{"fonte":"x","anos":{"2024":{"33":1}}}', encoding="utf-8")
    monkeypatch.setattr(p, "POPULACAO", tmp_path / "municipios.json")
    monkeypatch.setattr(p, "REFERENCIA", tmp_path / "referencia.json")
    monkeypatch.setattr(p, "SAIDA", tmp_path / "site" / "populacao.json")
    monkeypatch.setattr(p, "consultar", cai)
    p.main()
    assert (tmp_path / "site" / "populacao.json").read_text(encoding="utf-8") == (tmp_path / "referencia.json").read_text(encoding="utf-8")
