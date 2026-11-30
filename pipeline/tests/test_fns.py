from orcamento_pipeline import analise_emendas_saude as a
from orcamento_pipeline import fns


def test_chave_casa_o_apelido_do_fns_com_o_autor_do_portal():
    assert fns.chave("Dep. Antônia Lúcia") == fns.chave("ANTONIA LUCIA") == "antonia lucia"
    assert fns.chave("SENADOR ALAN RICK") == "alan rick"


def test_reais_le_os_dois_formatos_da_planilha():
    assert fns.reais("R$ 316.932,00") == 316932.0
    assert fns.reais("316932") == 316932.0   # o valor da proposta vem sem R$ nem centavos
    assert fns.reais(None) == 0.0
    assert fns.reais(1500) == 1500.0


def test_natureza_separa_o_fundo_do_estado_do_da_prefeitura():
    assert fns._natureza("FUNDO ESTADUAL DE SAUDE - FUNDES").endswith("Estadual")
    assert fns._natureza("FUNDO DE SAUDE DO DISTRITO FEDERAL").endswith("Estadual")
    assert fns._natureza("FUNDO MUNICIPAL DE SAUDE DE SOLEDADE").endswith("Municipal")
    # o nome tem de servir para o grupo() do Portal: "municipal" e "estadual" em minúsculas dentro do texto
    assert "municipal" in fns._natureza("FUNDO MUNICIPAL DE SAUDE").lower()


def partes(*pesos):
    destinos = {(f"110001{i}", "RO", f"CIDADE {i}", "FUNDO MUNICIPAL DE SAUDE", "", "x"): p for i, p in enumerate(pesos)}
    return fns.Divisor({(2024, "Individual", "fulano de tal"): destinos, (2024, "Comissão", ""): destinos}, 0.0, sum(pesos))


def test_divisor_rateia_pelo_peso_e_as_fracoes_somam_um():
    d = partes(300.0, 100.0)
    p = d.partes(2024, "Individual", "FULANO DE TAL")
    assert [round(x.fracao, 2) for x in p] == [0.75, 0.25]
    assert abs(sum(x.fracao for x in p) - 1) < 1e-9


def test_divisor_nao_inventa_destino():
    d = partes(1.0)
    assert d.partes(2024, "Individual", "OUTRO NOME") is None     # parlamentar sem planilha: fica como está
    assert d.partes(2023, "Individual", "FULANO DE TAL") is None  # outro ano
    assert d.partes(2024, "Bancada", "BANCADA DE RONDONIA") is None
    # a comissão vale pelo ano inteiro: o apelido do FNS não é o autor do Portal
    assert d.partes(2024, "Comissão", "COM. DA SAUDE") is not None


def test_objeto_em_quatro_grupos():
    assert a.objeto("INCREMENTO PAP") == a.objeto("INCREMENTO MAC") == "custeio"
    assert a.objeto("EQUIPAMENTO") == "equipamento"
    assert a.objeto("UBSREFORMA") == a.objeto("PAA - UBS CONSTRUCAO") == a.objeto("CAPS") == "obra"
    assert a.objeto("COVID-19") == "outros"


def test_inclinacao_acha_a_reta():
    b, ep = a.inclinacao([0.0, 1.0, 2.0, 3.0], [1.0, 1.7, 2.4, 3.1])
    assert round(b, 6) == 0.7 and ep < 1e-9


def test_dentro_do_grupo_tira_a_diferenca_entre_grupos():
    # Dois estados com níveis muito diferentes, mesma relação dentro de cada um: a inclinação é a de dentro.
    linhas = [{"g": g, "x": x, "y": base + 0.5 * x} for g, base in (("A", 0.0), ("B", 1000.0)) for x in range(6)]
    linhas += [{"g": "C", "x": 1.0, "y": 9e9}]   # grupo pequeno demais: fica de fora
    b, _ = a.dentro_do_grupo(linhas, lambda l: l["g"], "x", "y")
    assert round(b, 6) == 0.5


def test_em_quintos_corta_dentro_de_cada_porte():
    linhas = [{"faixa": f, "v": i} for f in (0, 1) for i in range(10)]
    q = a.em_quintos(linhas, lambda l: l["v"], lambda l: l["faixa"])
    assert [len(x) for x in q] == [4, 4, 4, 4, 4]
    assert {l["faixa"] for l in q[0]} == {0, 1} and max(l["v"] for l in q[0]) == 1
