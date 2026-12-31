from orcamento_pipeline.internacoes import CAUSAS, EVITAVEIS, _grupo, recebidas


def nome(cid, grupos):
    i = _grupo(cid, grupos)
    return grupos[i][0] if i < len(grupos) else "outras"


def test_causas():
    assert nome("O80", CAUSAS) == "Gravidez e parto"
    assert nome("I64", CAUSAS) == "Coração, AVC e circulação"
    assert nome("S72", CAUSAS) == "Acidentes, quedas e violência"
    assert nome("D25", CAUSAS) == "Câncer"
    assert nome("D50", CAUSAS) == "outras"          # anemia não é câncer
    assert nome("Z30", CAUSAS) == "Laqueadura e vasectomia"
    assert nome("Z51", CAUSAS) == "outras"


def test_evitaveis():
    assert nome("I64", EVITAVEIS) == "AVC"
    assert nome("I50", EVITAVEIS) == "Insuficiência do coração"
    assert nome("N39", EVITAVEIS) == "Infecção urinária"
    assert nome("A09", EVITAVEIS) == "Diarreia"
    assert nome("E11", EVITAVEIS) == "Diabetes"
    assert nome("E86", EVITAVEIS) == "Desnutrição e desidratação"
    assert nome("H66", EVITAVEIS) == "Garganta e ouvido"


def test_recebidas():
    # A mora em "1"; B em "2"; os hospitais h1 e h2 ficam em "1"; h9 não tem cidade no CNES.
    d = {"1": {"hosp": {"h1": 10, "h9": 3}}, "2": {"hosp": {"h1": 4, "h2": 6, "h3": 2}}}
    cidade_do = {"h1": "1", "h2": "1", "h3": "2"}
    r = recebidas(d, cidade_do)
    assert r["1"] == (20, 10, {"2": 10})     # 10 dos moradores e 10 de quem mora em "2"
    assert r["2"] == (2, 0, {})              # só moradores
    assert "9" not in r
