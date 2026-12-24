"""Mapa das emendas: o objeto mostrado é o do próprio favorecido, nunca o de outro da mesma emenda."""

import duckdb
import pytest

from orcamento_pipeline import emendas_mapa as m

BH, SANTANA, BETIM, SP, CURITIBA = "3106200", "3158953", "3106705", "3550308", "4106902"
PIX, CONVENIO = "202544390015", "202443680020"
ARMAS = "Aquisição de armamento para a Polícia Militar do Estado de Minas Gerais"
PONTE = "Construção de ponte e melhorias na mobilidade urbana"
ABONG = "ASSOCIACAO BRASILEIRA DE ORGANIZACOES NAO GOVERNAMENTAIS - ABONG"


def gravar(destino, colunas, linhas):
    con = duckdb.connect()
    con.execute(f"CREATE TABLE x ({colunas})")
    if linhas:
        con.executemany(f"INSERT INTO x VALUES ({', '.join('?' * len(linhas[0]))})", linhas)
    con.execute(f"COPY x TO '{destino}' (FORMAT parquet)")


@pytest.fixture
def linhas(tmp_path):
    """linhas(pagamentos, planos) → {(ibge, emenda, favorecido): linha do arquivo da cidade}."""
    def rodar(pagamentos, planos):
        p, t = tmp_path / "p.parquet", tmp_path / "t.parquet"
        gravar(p, "emenda VARCHAR, ano INTEGER, autor VARCHAR, tipo VARCHAR, favorecido VARCHAR, codigo VARCHAR, ibge VARCHAR, area VARCHAR, valor DOUBLE",
               [(e, ano[0] if ano else 2025, "Autor", "Pix", f, c, i, "Área", v) for e, f, c, i, v, *ano in pagamentos])
        gravar(t, "emenda VARCHAR, beneficiario VARCHAR, codigo VARCHAR, objeto VARCHAR, valor DOUBLE, situacao VARCHAR",
               [(*x, "") if len(x) == 5 else x for x in planos])
        regs = m.linhas_das_cidades(duckdb.connect(), p, t)
        saida = {(r[0], r[1], r[7]): r[1:] for r in regs}
        assert len(saida) == len(regs)
        return saida
    return rodar


def test_emenda_pix_santana_do_paraiso(linhas):
    """202544390015: a ponte de Santana do Paraíso aparecia como armamento, que é do plano do Estado."""
    r = linhas(
        [(PIX, "ESTADO DE MINAS GERAIS", "18715615000160", BH, 1980000.0),
         (PIX, "MUNICIPIO DE SANTANA DO PARAISO", "38515573000120", SANTANA, 990000.0),
         (PIX, "MUNICIPIO DE BETIM", "18715391000196", BETIM, 247500.0)],
        [(PIX, "ESTADO DE MINAS GERAIS", "18715615000160", ARMAS, 1980000.0),
         (PIX, "MUNICIPIO DE SANTANA DO PARAISO", "38515573000120", PONTE, 990000.0)])
    santana = r[SANTANA, PIX, "Municipio de Santana do Paraiso"]
    assert santana[5] == 990 and santana[8] == PONTE
    assert r[BH, PIX, "Estado de Minas Gerais"][8] == ARMAS
    assert r[BETIM, PIX, "Municipio de Betim"][8] is None   # sem plano próprio: não herda o de ninguém


def test_convenio_da_abong_nao_vale_para_sao_paulo_inteira(linhas):
    """202443680020: a cidade tem vários favorecidos; o convênio (sem CNPJ, só o nome) é só da Abong."""
    r = linhas(
        [(CONVENIO, ABONG, "68630623000181", SP, 986666.7),
         (CONVENIO, ABONG, "68630623000181", SP, 493333.3),
         (CONVENIO, "FUNDO POSITIVO", "21830217000107", SP, 500000.0),
         (CONVENIO, "FUNDACAO DE APOIO A UNIVERSIDADE FEDERAL DE SAO PAULO", "07437996000146", SP, 480553.48)],
        [(CONVENIO, "Associação Brasileira de Organizações Não Governamentais – ABONG", "", "Promover a cidadania", 1480000.0),
         (CONVENIO, "FUNDO POSITIVO", "", "Desenvolver competências empreendedoras", 500000.0),
         (CONVENIO, "CASA NEON CUNHA", "", "Convenio aguardando detalhamento das informações. Fonte: LC131.", 1440000.0)])
    assert {k[2]: (l[5], l[8]) for k, l in r.items()} == {
        m.titulo(ABONG): (1480, "Promover a cidadania"),
        "Fundo Positivo": (500, "Desenvolver competências empreendedoras"),
        "Fundacao de Apoio a Universidade Federal de Sao Paulo": (481, None)}


def test_varios_planos_vao_todos_com_o_valor_de_cada_um(linhas):
    bh = "18715383000140"
    r = linhas(
        [(PIX, "MUNICIPIO DE BELO HORIZONTE", bh, BH, 776227.32), (PIX, "MUNICIPIO DE BELO HORIZONTE", bh, BH, 346500.0)],
        [(PIX, "MUNICIPIO DE BELO HORIZONTE", bh, "Aquisição de drones", 346500.0),
         (PIX, "MUNICIPIO DE BELO HORIZONTE", bh, "Sem informação", 562320.0),
         (PIX, "MUNICIPIO DE BELO HORIZONTE", bh, "Base de segurança itinerante", 776227.0)])
    assert r[BH, PIX, "Municipio de Belo Horizonte"][8] == [
        ["Base de segurança itinerante", 776], [None, 562], ["Aquisição de drones", 346]]


def test_plano_nao_liberado_nao_e_o_destino_do_dinheiro(linhas):
    """202542750006: Presidente Kennedy (TO) pediu um monumento, que foi recusado; recebeu pela praça, em outro plano."""
    kennedy = (PIX, "MUNICIPIO DE PRESIDENTE KENNEDY", "01785492000130")
    r = linhas([(*kennedy, "1718402", 396000.0)],
               [(*kennedy, "Praça do Cristo", 396000.0), (*kennedy, "Monumento do Cristo Redentor", 396000.0, "Não liberado")])
    assert r["1718402", PIX, "Municipio de Presidente Kennedy"][8] == "Praça do Cristo"


def test_objeto_repetido_e_um_so(linhas):
    r = linhas([(PIX, "MUNICIPIO DE BETIM", "18715391000196", BETIM, 300.0e3)],
               [(PIX, "MUNICIPIO DE BETIM", "18715391000196", "Compra de vans", 100.0e3),
                (PIX, "MUNICIPIO DE BETIM", "18715391000196", "COMPRA DE VANS.", 200.0e3)])
    assert isinstance(r[BETIM, PIX, "Municipio de Betim"][8], str)


def test_plano_que_nao_cobre_o_pago_vai_com_o_valor_dele(linhas):
    r = linhas([(PIX, "ESTADO DO ACRE", "63606479000124", BH, 384235.29)],
               [(PIX, "ESTADO DO ACRE", "63606479000124", "Compra de vans", 150000.0)])
    assert r[BH, PIX, "Estado do Acre"][8] == [["Compra de vans", 150]]


def test_nome_repetido_nao_liga_o_convenio(linhas):
    """O convênio só traz o nome; "Fundo Municipal de Saúde" pode ser de qualquer cidade."""
    fms = "FUNDO MUNICIPAL DE SAUDE"
    plano = [(CONVENIO, fms, "", "Reforma do hospital", 200000.0)]
    # Dois favorecidos da mesma emenda com o mesmo nome.
    r = linhas([(CONVENIO, fms, "11111111000100", SP, 100000.0), (CONVENIO, fms, "22222222000100", CURITIBA, 100000.0)], plano)
    assert [l[8] for l in r.values()] == [None, None]
    # Um só nesta emenda, mas o nome existe em outra: vale se o convênio cobre o que foi pago...
    outra = (PIX, fms, "22222222000100", CURITIBA, 5.0)
    r = linhas([(CONVENIO, fms, "11111111000100", SP, 200000.0), outra], plano)
    assert r[SP, CONVENIO, "Fundo Municipal de Saude"][8] == "Reforma do hospital"
    # ...e não vale se foi pago mais do que ele.
    r = linhas([(CONVENIO, fms, "11111111000100", SP, 900000.0), outra], plano)
    assert r[SP, CONVENIO, "Fundo Municipal de Saude"][8] is None


def test_pagamento_sem_numero_nao_ganha_objeto(linhas):
    r = linhas([(m.SEM_NUMERO, "MUNICIPIO DE BETIM", "18715391000196", BETIM, 1000.0)],
               [(m.SEM_NUMERO, "MUNICIPIO DE BETIM", "18715391000196", "Compra de vans", 1000.0)])
    assert r[BETIM, m.SEM_NUMERO, "Municipio de Betim"][8] is None


def test_emenda_paga_em_varios_anos_vem_repartida(linhas):
    """Sem isso, a lista de 2026 somava também o que foi pago nos outros anos (Goiânia: 78% a mais que o total do ano)."""
    betim = ("MUNICIPIO DE BETIM", "18715391000196", BETIM)
    r = linhas([(PIX, *betim, 100.0e3, 2023), (PIX, *betim, 50.4e3, 2026), (PIX, *betim, 20.2e3, 2026), (CONVENIO, *betim, 10.0e3, 2026)], [])
    pix = r[BETIM, PIX, "Municipio de Betim"]
    assert pix[3:6] == (2023, 2026, 171) and pix[9] == {"2023": 100, "2026": 71}
    assert r[BETIM, CONVENIO, "Municipio de Betim"][9] is None   # um ano só: vale o total


def test_formato_novo_muda_a_versao(monkeypatch):
    """Sem isso, os arquivos corrigidos cairiam na pasta que já está no cache da Cloudflare."""
    monkeypatch.setattr(m, "versao", lambda *a: "e0fcfb7afe")
    antes = m.versao_do_mapa()
    monkeypatch.setattr(m, "FORMATO", m.FORMATO + 1)
    assert "e0fcfb7afe" != antes != m.versao_do_mapa()


def test_o_rosto_e_o_do_ano_escolhido():
    """O mapa de 2026 mostrava quem mais mandou na soma de 2014 a 2026: o rosto tem de ser o do ano, com o valor da pessoa."""
    con = duckdb.connect()
    con.execute("CREATE TABLE p (autor VARCHAR, tipo VARCHAR, ano INTEGER, uf VARCHAR, ibge VARCHAR, valor DOUBLE)")
    con.executemany("INSERT INTO p VALUES (?, ?, ?, ?, ?, ?)", [
        ("Antiga", "Individual", 2025, "MG", BH, 900e3), ("Nova", "Pix", 2026, "MG", BETIM, 200e3), ("Nova", "Individual", 2026, "MG", BH, 150e3),
        ("Antiga", "Individual", 2026, "MG", BH, 300e3), ("Sem Foto", "Pix", 2026, "MG", BH, 5e6),
        ("Comissão de Saúde", "Comissão", 2026, "MG", BH, 9e6), ("Nova", "Pix", 2026, "DF", m.DF, 700e3)])
    uf, mun = (m.rostos(con, nivel, {"Antiga", "Nova"}, [2025, 2026]) for nivel in ("uf", "mun"))
    quem = lambda r, lugar, tipo: [[(r["autores"][i], v) for i, v in ano] for ano in r["lugares"][lugar][tipo]]
    assert quem(uf, "MG", "") == [[("Antiga", 900)], [("Nova", 350), ("Antiga", 300)], [("Antiga", 1200), ("Nova", 350)]]
    assert quem(uf, "MG", "Pix") == [[], [("Nova", 200)], [("Nova", 200)]]
    assert quem(mun, BH, "") == [[("Antiga", 900)], [("Antiga", 300)], [("Antiga", 1200)]]
    assert "DF" not in uf["lugares"] and quem(mun, m.DF, "")[1] == [("Nova", 700)]


def test_o_estado_do_senador_vem_do_mandato_quando_falta():
    assert m.uf_do_mandato({"Mandatos": {"Mandato": {"UfParlamentar": "CE"}}}) == "CE"
    assert m.uf_do_mandato({"Mandatos": {"Mandato": [{}, {"UfParlamentar": "PI"}]}}) == "PI"
    assert m.uf_do_mandato({}) is None


def test_camara_fora_do_ar_usa_o_mapa_no_ar(monkeypatch):
    """A Câmara sem resposta não para a carga: os deputados vêm do mapa no ar, e os senadores continuam vindo do Senado."""
    def sem_resposta():
        raise TimeoutError("timed out")
    monkeypatch.setattr(m, "da_camara", sem_resposta)
    monkeypatch.setattr(m, "do_senado", lambda: {"beltrana": {"nome": "Beltrana", "casa": "Senado"}})
    monkeypatch.setattr(m, "do_mapa_no_ar", lambda casa: {"fulano": {"nome": "Fulano", "casa": casa}})
    assert {k: r["casa"] for k, r in m.cadastro().items()} == {"fulano": "Câmara", "beltrana": "Senado"}
