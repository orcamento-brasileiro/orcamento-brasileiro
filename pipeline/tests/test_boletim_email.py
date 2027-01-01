"""O e-mail mensal: o que é novo para cada pessoa e o que está escrito (.github/scripts/boletim_email.py)."""
import datetime as dt
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / ".github" / "scripts"))
import boletim_email as b  # noqa: E402

HOJE = dt.date(2026, 12, 27)
SECOES = [
    {"id": "andamento", "chave": "2026-10", "curto": "as contas até outubro", "pergunta": "", "numeros": [], "texto": None, "de100": [85, 70]},
    {"id": "contas", "chave": "2025", "curto": "as contas de 2025", "pergunta": "", "numeros": [], "texto": None},
    {"id": "emendas", "chave": "2025", "curto": "emendas", "pergunta": "Quanto mandaram?", "numeros": [{"valor": "R$ 50,2 mi"}, {"valor": "R$ 86"}], "texto": None},
    {"id": "contratos", "chave": "2026", "curto": "contratos", "pergunta": "O que a prefeitura contratou em 2026?", "numeros": [{"valor": "1.204"}, {"valor": "R$ 1,0 bi"}],
     "texto": "O maior gasto foi com serviços: R$ 28 milhões."},
    {"id": "capag", "chave": "setembro de 2026", "curto": "a nota do Tesouro", "pergunta": "A prefeitura consegue pegar empréstimo com juros baixos?", "numeros": [{"valor": "B"}], "texto": "Com nota A ou B…"},
]
R = {"alvo": "mun-1", "esfera": "mun", "nome": "Cidade <A>", "uf": "SC", "titulo": "Cidade <A>", "quem": "a prefeitura", "url": "https://orcamento.com.br/cidades/sc/a", "secoes": SECOES,
     "retrato": {"ano": 2025, "areas": [["Educação", 23], ["Saúde", 17], ["Administração", 14]], "total": 3e9, "totalTexto": "R$ 3 bilhões", "porMorador": "R$ 5.200", "mediana": "R$ 4.800"}}


def lic(titulo, valor=1.4e6, publicada="2026-12-10", prazo="2027-01-15", obra=True):
    return {"titulo": titulo, "valor": valor, "obra": obra, "publicada": publicada, "prazo": prazo, "url": "https://pncp.gov.br/app/editais/1/2026/1"}


def con(titulo, valor, publicado, quem="ALFA LTDA", pessoa=False):
    return {"titulo": titulo, "quem": quem, "pessoa": pessoa, "valor": valor, "publicado": publicado, "url": "https://pncp.gov.br/app/contratos/1/2026/1"}


def coleta(lics=(), cons=(), emendas=None):
    dias = {}
    for x in cons:
        d = dias.setdefault(x["publicado"], [0, 0.0])
        d[0], d[1] = d[0] + 1, d[1] + x["valor"]
    return {"desde": "2026-11-01", "ate": "2026-12-26", "mesEmendas": "2026-11",
            "lugares": {"mun-1": {"licitacoes": list(lics), "contratos": {"dias": dias, "maiores": list(cons)}, "emendas": emendas}}}


EMENDA = {"mes": "2026-11", "total": 305345, "n": 2, "maiores": [{"para": "Postos de saúde", "autor": "Fulana", "cargo": "senadora", "valor": 300000}]}


def test_depois_do_envio_nada_se_repete():
    n = coleta([lic("Obra")], [con("Vans", 5e5, "2026-12-20")], EMENDA)
    assert b.novidades(R, n, None, HOJE)
    assert b.novidades(R, n, b.novo_estado(R, n), HOJE) is None


def test_so_o_que_saiu_depois_do_ultimo_email():
    enviado = b.novo_estado(R, {**coleta(), "ate": "2026-12-15", "mesEmendas": "2026-11"})
    n = coleta([lic("Antiga", publicada="2026-12-15"), lic("Nova", publicada="2026-12-16")], [con("A", 9e5, "2026-12-15"), con("B", 1e5, "2026-12-16")], EMENDA)
    x = b.novidades(R, n, enviado, HOJE)
    assert [o["titulo"] for o in x["obras"]] == ["Nova"] and x["contratos"]["n"] == 1 and x["contratos"]["total"] == 1e5
    assert x["emendas"] is None and not x["mudou"]


def test_o_dia_do_envio_fica_para_o_proximo():
    n = coleta([lic("De hoje", publicada="2026-12-27")])
    assert b.novidades(R, n, None, HOJE)["obras"] == []
    depois = {**n, "ate": "2027-01-26"}
    assert b.novidades(R, depois, b.novo_estado(R, n), dt.date(2027, 1, 27)) is None   # o prazo já passou
    n["lugares"]["mun-1"]["licitacoes"][0]["prazo"] = "2027-02-10"
    assert [o["titulo"] for o in b.novidades(R, depois, b.novo_estado(R, n), dt.date(2027, 1, 27))["obras"]] == ["De hoje"]


def test_primeiro_email_mostra_o_que_ainda_esta_aberto():
    n = coleta([lic("Aberta há meses", publicada="2026-08-01"), lic("Encerrada", publicada="2026-12-01", prazo="2026-12-20")])
    assert [o["titulo"] for o in b.novidades(R, n, None, HOJE)["obras"]] == ["Aberta há meses"]


def test_periodo_tem_limite():
    assert b.desde_de(None, HOJE) == dt.date(2026, 11, 27)
    assert b.desde_de({"novidades_ate": "2026-12-20"}, HOJE) == dt.date(2026, 12, 21)
    assert b.desde_de({"novidades_ate": "2026-03-01"}, HOJE) == HOJE - dt.timedelta(days=b.DIAS_MAXIMO)


def test_assuntos():
    n = coleta([lic("X"), lic("Y")], [con("Vans", 5e5, "2026-12-20")])
    primeiro = b.novidades(R, n, None, HOJE)
    mensal = b.novidades(R, n, {**b.novo_estado(R, n), "novidades_ate": "2026-11-27"}, HOJE)
    assert b.assunto([primeiro], HOJE) == "Cidade <A>: para onde vai o dinheiro da prefeitura"
    assert b.assunto([mensal], HOJE) == "Cidade <A>: 2 obras em licitação e 1 contrato novo"
    uf = {**mensal, "r": {**R, "esfera": "uf"}}
    assert b.assunto([mensal, uf], HOJE) == "Cidade <A> (cidade) e Cidade <A> (estado): as novidades de dezembro"


def test_assunto_com_qualquer_novidade_sozinha():
    base = b.novo_estado(R, coleta())
    for enviado, n in [({**base, "capag": "x"}, coleta()), ({**base, "contas": "2024"}, coleta()), ({**base, "emendas_mes": "2026-10"}, coleta(emendas=EMENDA)), ({**base, "emendas": "2024"}, coleta())]:
        x = b.novidades(R, n, enviado, HOJE)
        ass, doc, texto = b.documento([x], HOJE, "cid:m", [("A", "https://s")], "https://s")
        assert not ass.endswith(": ") and b.secoes_do(x) and texto


def test_documento():
    n = coleta([lic("Ponte & passarela", valor=None), *(lic(f"Obra {i}") for i in range(4)), lic("Pneus", obra=False)],
               [con("Show", 1.7e6, "2026-12-20", "BOIADEIRA MUSIC LTDA - ME"), con("Aula", 2e3, "2026-12-20", "Maria da Silva", True), con("Van", 1e5, "2026-12-21"), con("Van", 1e5, "2026-12-22")], EMENDA)
    ass, doc, texto = b.documento([b.novidades(R, n, None, HOJE)], HOJE, "cid:m", [("A", "https://s?t=1&a=2")], "https://s")
    assert "Cidade &lt;A&gt;" in doc and "<A>" not in doc and "Ponte &amp; passarela" in doc and "valor não informado" in doc
    assert "Boiadeira Music" in doc and "Maria da Silva" not in doc + texto          # o nome de uma pessoa não vai no e-mail
    assert "Alfa · 2 contratos" in doc and "Obra 3" not in doc                            # três itens por lista
    assert "**" not in doc + texto and "Além das obras, uma licitação de compra ou serviço está aberta." in texto
    assert "Postos de saúde: R$ 300 mil (Fulana, senadora)" in texto
    assert "R$ 46" in texto                                                          # o resto dos R$ 100
    assert "Em 2025, a cidade recebeu R$ 50,2 milhões em emendas" in texto and "Em novembro de 2026, a prefeitura recebeu R$ 305 mil, de duas emendas." in texto


def test_aviso_do_retrato_so_onde_existe():
    """No DF, o resumo traz o que a União paga direto e não está nas contas de lá."""
    df = {**R, "retrato": {**R["retrato"], "aviso": "Foram mais **R$ 6 bilhões** para a saúde."}}
    def escrito(r):
        return b.documento([b.novidades(r, coleta(), None, HOJE)], HOJE, "", [("A", "x")], "y")
    _, html, texto = escrito(df)
    assert "6&nbsp;bilhões</strong> para a saúde." in html and "Foram mais R$ 6 bilhões para a saúde." in texto
    _, html, texto = escrito(R)   # sem o campo, como nos resumos já publicados
    assert "para a saúde." not in html + texto and "None" not in html + texto


def test_do_da_de_antes_do_nome():
    def escrito(**r):
        return b.documento([b.novidades({**R, **r}, coleta(), None, HOJE)], HOJE, "", [(r["titulo"], "x")], "y")[2]
    df = escrito(titulo="Distrito Federal", esfera="uf", uf="DF", de="do")
    assert "DINHEIRO PÚBLICO DO DISTRITO FEDERAL" in df and "Ver a página do Distrito Federal:" in df and "Conhece alguém do Distrito Federal?" in df and "pediu para seguir o Distrito Federal." in df and "Parar de seguir o Distrito Federal: x" in df
    joinville = escrito(titulo="Joinville")   # sem o campo `de`
    assert "DINHEIRO PÚBLICO DE JOINVILLE" in joinville and "Parar de seguir Joinville: x" in joinville


@pytest.mark.parametrize("v, s", [(5.68e6, "R$ 5,7 milhões"), (1.4e6, "R$ 1,4 milhão"), (2e6, "R$ 2 milhões"), (836000, "R$ 836 mil"), (999_700, "R$ 1 milhão"), (999_960_000, "R$ 1 bilhão"), (940, "R$ 940"), (1.96e6, "R$ 2 milhões")])
def test_moeda(v, s):
    assert b.moeda(v) == s


@pytest.mark.parametrize("a, s", [("BOIADEIRA MUSIC LTDA - ME", "Boiadeira Music"), ("CONSTRUTORA RIO DO SUL S/A", "Construtora Rio do Sul"), ("Mallon Concessionária Ltda.", "Mallon Concessionária"),
                                  ("JJW ENGENHARIA EIRELI", "JJW Engenharia"), ("12.345.678 PADARIA BOA", "Padaria Boa"), ("LCM CONSTRUCAO E COMERCIO S.A.", "LCM Construcao e Comercio")])
def test_nome_empresa(a, s):
    assert b.nome_empresa(a) == s


def test_extenso():
    assert [b.extenso(x) for x in ("R$ 1,5 bi", "R$ 50,2 mi", "R$ 3,0 bi", "R$ 836 mil")] == ["R$ 1,5 bilhão", "R$ 50,2 milhões", "R$ 3 bilhões", "R$ 836 mil"]
