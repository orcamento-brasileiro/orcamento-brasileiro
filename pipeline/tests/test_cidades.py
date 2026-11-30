from orcamento_pipeline.cidades import IBGE_DF, municipios_de


def test_brasilia_municipal_fica_de_fora():
    """O SICONFI lista o DF (53, "D") e, desde 2026, também Brasília (5300108, "M"); o site só tem uma página."""
    entes = [
        {"cod_ibge": 1, "esfera": "U"},
        {"cod_ibge": 35, "esfera": "E"},
        {"cod_ibge": IBGE_DF, "esfera": "D"},
        {"cod_ibge": 3550308, "esfera": "M"},
        {"cod_ibge": 5300108, "esfera": "M"},
    ]
    assert [e["cod_ibge"] for e in municipios_de(entes)] == [IBGE_DF, 3550308]
