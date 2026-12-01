from orcamento_pipeline.internacoes import CAUSAS, EVITAVEIS, _grupo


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
