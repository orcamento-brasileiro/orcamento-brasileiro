from orcamento_pipeline import emendas_notas as m


def test_soma_filiais_e_marca_a_nota():
    q = m.quem_recebeu([("Loja SA", "11111111000191", 10, "2026-05-02", None), ("Loja SA", "11111111000272", 5, "2026-06-02", "371"), ("", "99999990110440", 30, "2026-06-19", None)])
    assert q == [["", 30, "2026-06", 0], ["Loja SA", 15, "2026-06", 1]]


def test_o_informado_nao_passa_do_repasse():
    linha = lambda rep, valor, informado: ("202500010001", 3106200, "Belo Horizonte", "MG", rep, 7, "Ponte", valor, "mostra", "2025-09-09", informado)
    d = m.montar([linha(1, 100.0, 250.0), linha(2, 300.0, 50.0)], [(1, "Obra", "22222222000100", 250.0, "2026-01-01", "")])["202500010001"]
    assert (d["v"], d["m"]) == (400, 150)
    assert [r[3] for r in d["r"]] == [2, 1] and d["r"][1][10] == [["Obra", 250, "2026-01", 1]]


def test_o_estado_vem_sem_codigo_de_cidade():
    d = m.montar([("202500010001", 31, "Minas Gerais", "BR", 1, 0, None, 10.0, "sem", "2025-09-09", 0)], [])["202500010001"]
    assert d["r"][0][:3] == ["", "Minas Gerais", ""] and d["r"][0][5] == ""


def test_corta_o_texto_numa_palavra():
    assert m.cortar("uma ponte nova", 11) == "uma ponte…"


def test_tira_onze_digitos_seguidos():
    assert m.cortar("CRAS Sede nº 31186000123; van") == "CRAS Sede nº …; van"
    assert m.cortar("Emenda 202544390015") == "Emenda 202544390015"
