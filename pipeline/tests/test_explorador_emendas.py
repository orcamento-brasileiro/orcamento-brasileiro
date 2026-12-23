"""O plano de emenda Pix que o governo não liberou não aparece como destino do dinheiro."""

import json

import duckdb

from orcamento_pipeline import fichas_emendas as f
from orcamento_pipeline.explorador_emendas import NAO_LIBERADO, situacao_do_plano

FARIA_LEMOS = "18114280000124"


def test_situacao_oficial_do_plano():
    assert situacao_do_plano("CIENTE", "Aprovado") == ""
    assert situacao_do_plano("IMPEDIDO", "Enviado para Análise") == NAO_LIBERADO                      # a locomotiva de Faria Lemos
    assert situacao_do_plano("IMPEDIDO_REJEICAO_PLANO_TRABALHO", "Reprovado") == NAO_LIBERADO         # o monumento de Presidente Kennedy
    assert situacao_do_plano("IMPEDIDO", "Aprovado") == NAO_LIBERADO                                  # vale o plano de ação, não o de trabalho
    # Os cinco que receberam antes de a regra exigir o plano, e só depois foram impedidos.
    assert situacao_do_plano("IMPEDIDO_REJEICAO_PLANO_TRABALHO", "Legado ADPF 854 STF / NT - TCU") == ""
    # Sem situação, ou com uma que não conhecemos, não dizemos que o dinheiro não saiu.
    assert situacao_do_plano("", "") == situacao_do_plano("EM ANALISE", "") == ""


def test_fichas_so_mostram_o_plano_liberado(tmp_path):
    con = duckdb.connect()
    con.execute("""CREATE TABLE p (emenda VARCHAR, ano INTEGER, mes INTEGER, autor VARCHAR, tipo VARCHAR, favorecido VARCHAR, codigo VARCHAR,
        grupo VARCHAR, uf VARCHAR, municipio VARCHAR, ibge VARCHAR, area VARCHAR, valor DOUBLE)""")
    con.execute("INSERT INTO p VALUES ('202514050005', 2025, 12, 'Mario Heringer', 'Pix', 'MUNICIPIO DE FARIA LEMOS', ?, 'Prefeitura', 'MG', 'Faria Lemos', '3125309', '', 495000)", [FARIA_LEMOS])
    con.execute("""CREATE TABLE t (fonte VARCHAR, emenda VARCHAR, ano INTEGER, autor VARCHAR, beneficiario VARCHAR, codigo VARCHAR, uf VARCHAR,
        municipio VARCHAR, objeto VARCHAR, valor DOUBLE, situacao VARCHAR)""")
    for emenda, objeto, situacao in (("202514050005", "Centro de eventos", ""), ("202514050005", "Locomotiva", NAO_LIBERADO), ("202614050009", "Praça", NAO_LIBERADO)):
        con.execute("INSERT INTO t VALUES ('Plano de emenda Pix', ?, ?, 'Mario Heringer', 'MUNICIPIO DE FARIA LEMOS', ?, 'MG', '', ?, 495000, ?)",
                    [emenda, int(emenda[:4]), FARIA_LEMOS, objeto, situacao])
    for nome in "pt":
        con.execute(f"COPY {nome} TO '{tmp_path / nome}.parquet' (FORMAT parquet)")
    pasta = tmp_path / "fichas"
    pasta = pasta / f.gerar(tmp_path / "p.parquet", tmp_path / "t.parquet", pasta)
    le = lambda arq: json.loads((pasta / arq).read_text(encoding="utf-8"))
    objetos = lambda textos: [(x["objeto"], x.get("situacao", "")) for x in textos]
    assert objetos(le("emenda/20251405.json")["202514050005"]["textos"]) == [("Centro de eventos", "")]
    assert objetos(le("autor/mario-heringer.json")["Mario Heringer"]["porAno"]["2025"]["pix"]) == [("Centro de eventos", "")]
    assert objetos(le(f"entidade/{f.grupo_cnpj(FARIA_LEMOS)}.json")[FARIA_LEMOS]["textos"]) == [("Centro de eventos", "")]
    # A emenda que só tem plano não liberado mostra o plano, com a marca.
    assert objetos(le("emenda/20261405.json")["202614050009"]["textos"]) == [("Praça", NAO_LIBERADO)]
