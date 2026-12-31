import json

import pytest

from orcamento_pipeline import analise_emendas_saude as a
from orcamento_pipeline import fns, rfb
from orcamento_pipeline.autores_emendas import CODIGO_DE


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
    p = d.partes(2024, "Individual", "FULANO DE TAL", "202412340001")
    assert [round(x.fracao, 2) for x in p] == [0.75, 0.25]
    assert abs(sum(x.fracao for x in p) - 1) < 1e-9


def test_divisor_nao_inventa_destino():
    d = partes(1.0)
    assert d.partes(2024, "Individual", "OUTRO NOME", "202412340001") is None     # parlamentar sem planilha: fica como está
    assert d.partes(2023, "Individual", "FULANO DE TAL", "202312340001") is None  # outro ano
    assert d.partes(2024, "Bancada", "BANCADA DE RONDONIA", "202471230001") is None
    # a comissão vale pelo ano inteiro: o apelido do FNS não é o autor do Portal
    assert d.partes(2024, "Comissão", "COM. DA SAUDE", "202460060001") is not None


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


def item(conta, valor, coluna="Receitas Brutas Realizadas"):
    return {"coluna": coluna, "conta": f"{conta} - nome da conta", "valor": valor}


def test_sus_federal_nos_tres_planos_de_contas():
    # até 2017: uma conta só
    assert a.sus_federal([item("1.7.2.1.33.00.00", 100.0), item("2.4.7.1.01.00.00", 5.0)]) == 100.0
    # 2018–2021: blocos de custeio e de investimento, correntes e de capital; convênio fica fora
    antigos = [item("1.7.1.8.03.0.0", 80.0), item("1.7.1.8.03.1.0", 50.0), item("1.7.1.8.04.0.0", 3.0),
               item("2.4.1.8.03.0.0", 2.0), item("2.4.1.8.04.0.0", 1.0), item("1.7.1.8.10.1.0", 9.0)]
    assert a.sus_federal(antigos) == 86.0
    # 2022 em diante: o total da conta, ou a soma dos blocos quando a prefeitura só lança os blocos
    assert a.sus_federal([item("1.7.1.3.00.0.0", 110.0), item("1.7.1.3.50.0.0", 108.0), item("2.4.1.1.00.0.0", 2.0)]) == 112.0
    assert a.sus_federal([item("1.7.1.3.50.0.0", 70.0), item("1.7.1.3.51.0.0", 5.0)]) == 75.0
    # o que vem do estado (1.7.2.3) e as deduções não contam
    assert a.sus_federal([item("1.7.2.3.00.0.0", 16.0), item("1.7.1.3.00.0.0", 1.0, "Outras Deduções da Receita")]) is None


def test_referencia_dos_destinos_volta_igual(tmp_path, monkeypatch):
    monkeypatch.setattr(fns, "REFERENCIA", tmp_path / "fns-destinos.json.gz")
    fundo = ("1100015", "RO", "ALTA FLORESTA D'OESTE", "FUNDO MUNICIPAL DE SAUDE", "123", "Fundo Público da Administração Municipal")
    estado = ("1100205", "RO", "PORTO VELHO", "FUNDO ESTADUAL DE SAUDE", "456", "Fundo Público da Administração Estadual")
    pesos = {(2024, "Bancada", "bancada de rondonia"): {fundo: 300.0, estado: 100.0}}
    fns.gravar_referencia(pesos, 0.0, 400.0)
    volta, _, total = fns._pesos_da_referencia()
    assert volta == pesos and total == 400
    p = fns.Divisor(volta, 0.0, total).partes(2024, "Bancada", "BANCADA DE RONDONIA", "202471230001")
    assert [round(x.fracao, 2) for x in p] == [0.75, 0.25] and p[1].natureza.endswith("Estadual")


GO = ("5208707", "GO", "GOIANIA", "FUNDO MUNICIPAL DE SAUDE", "1", "Fundo Público da Administração Municipal")
MS = ("5002704", "MS", "CAMPO GRANDE", "FUNDO MUNICIPAL DE SAUDE", "2", "Fundo Público da Administração Municipal")


def test_homonimos_no_fns_pelo_apelido_e_pelo_partido():
    assert fns.autor_no_fns("PEDRO CHAVES", "PMDB") == "3672"             # o deputado de Goiás
    assert fns.autor_no_fns("PEDRO CHAVES", "PSC") == "3843"              # o senador de Mato Grosso do Sul, em 2017
    assert fns.autor_no_fns("PEDRO CHAVES SENADOR ", "PSC") == "3843"     # o mesmo senador, em 2018 e 2019
    assert fns.autor_no_fns("ATILA LIRA", "PP") == "atila lira"           # quem não tem homônimo continua pelo nome
    with pytest.raises(SystemExit, match="HOMONIMOS"):                    # partido novo: para, em vez de errar calado
        fns.autor_no_fns("PEDRO CHAVES", "PL")


def test_homonimos_no_portal_pelo_numero_da_emenda():
    assert fns.autor_no_portal("PEDRO CHAVES", "201836720001") == "3672"
    assert fns.autor_no_portal("PEDRO CHAVES", "201838430001") == "3843"
    assert fns.autor_no_portal("PEDRO CHAVES DOS SANTOS FILHO", "201838430001") == "3843"   # o outro nome do senador
    assert fns.autor_no_portal("JOSE SILVA", "201812340001") == "jose silva"
    assert fns.autor_no_portal("PEDRO CHAVES", "Sem informação") == "pedro chaves"          # sem número, ninguém adivinha


def test_divisor_separa_homonimos():
    d = fns.Divisor({(2018, "Individual", "3672"): {GO: 100.0}, (2018, "Individual", "3843"): {MS: 300.0}}, 0.0, 400.0)
    ufs = lambda autor, emenda: [p.uf for p in d.partes(2018, "Individual", autor, emenda) or []]
    assert ufs("PEDRO CHAVES", "201836720001") == ["GO"]
    assert ufs("PEDRO CHAVES", "201838430001") == ufs("PEDRO CHAVES DOS SANTOS FILHO", "201838430001") == ["MS"]
    assert ufs("PEDRO CHAVES", "Sem informação") == []       # fica no Banco do Brasil
    # o código só vale para a emenda individual: a de bancada tem outra numeração
    assert d.partes(2018, "Bancada", "BANCADA DE GOIAS", "201836720001") is None


def test_os_codigos_dos_homonimos_sao_os_do_resto_do_site():
    assert set(fns.HOMONIMOS.values()) == {codigo for _, codigo in CODIGO_DE}


def test_na_referencia_cada_pedro_chaves_tem_as_suas_cidades():
    pesos, _, _ = fns._pesos_da_referencia()
    ufs = lambda codigo: {ano: {d[1] for d in ds} for (ano, _, autor), ds in pesos.items() if autor == codigo}
    assert ufs("3672") == {a: {"GO"} for a in (2016, 2017, 2018, 2019)}
    assert ufs("3843") == {2017: {"MS"}, 2018: {"MS", "SP"}, 2019: {"MS", "SP"}}
    assert not any(autor.startswith("pedro chaves") for _, _, autor in pesos)


@pytest.mark.parametrize("no_fns, uf, ibge", [("JANUARIO CICCO", "RN", "2405306"), ("AREZ", "RN", "2401206"), ("SAO LUIZ DO ANAUA", "RR", "1400605")])
def test_cidade_que_o_fns_escreve_com_outro_nome(tmp_path, monkeypatch, no_fns, uf, ibge):
    nomes = {"2405306": ["Boa Saúde", "RN"], "2401206": ["Arês", "RN"], "1400605": ["São Luiz", "RR"], "2401107": ["Areia Branca", "RN"]}
    (tmp_path / "nomes.json").write_text(json.dumps({"mun": nomes}), encoding="utf-8")
    monkeypatch.setattr(rfb, "NOMES", tmp_path / "nomes.json")
    assert rfb.casador()(no_fns, uf) == ibge
    pesos, sem_ibge, _ = fns._pesos_da_referencia()
    assert any(d[0] == ibge for ds in pesos.values() for d in ds)      # e a cópia de referência já a traz
    assert sem_ibge == 0                                               # nenhuma proposta paga fica sem cidade


def test_com_controle_tira_o_ponto_de_partida():
    # Quem parte de baixo sobe mais (y = −0,5 z), e por acaso recebe mais (x = −z + ruído): sem controlar z,
    # x parece ajudar; controlando, o efeito de x é zero.
    linhas = []
    for i in range(40):
        z = float(i % 10)
        x = -z + (0.5 if i % 3 == 0 else -0.5 if i % 3 == 1 else 0.0)
        linhas.append({"g": "A", "x": x, "z": z, "y": 10 - 0.5 * z, "w": 1 + i % 4})
    b, ep = a.com_controle(linhas, lambda l: l["g"], "x", "z", "y", "w")
    assert abs(b) < 1e-9
    b_sem, _ = a.dentro_do_grupo(linhas, lambda l: l["g"], "x", "y")
    assert b_sem > 0.3


def test_lista_das_internacoes_sensiveis_a_atencao_primaria():
    sim = ["I10", "I110", "E119", "J45", "J181", "N390", "A09", "K920", "O230", "A150", "B54"]
    # J18.9 (pneumonia sem especificação) fica fora da portaria: só a J18.1 entra
    nao = ["J189", "J180", "N39", "N391", "I21", "S720", "O80", "C50", "A20", "K930", "J15"]
    assert all(a.sensivel_a_atencao_primaria(x) for x in sim), [x for x in sim if not a.sensivel_a_atencao_primaria(x)]
    assert not any(a.sensivel_a_atencao_primaria(x) for x in nao), [x for x in nao if a.sensivel_a_atencao_primaria(x)]
