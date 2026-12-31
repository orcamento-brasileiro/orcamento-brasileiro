"""O destino das emendas de comissão pagas pelo banco: a lista onde ela existe, a estimativa só no resto, nada em dobro."""

import csv
import datetime as dt
import io
import json
import zipfile

import pytest

from orcamento_pipeline import comissao_destino as m
from orcamento_pipeline import emendas, fns
from orcamento_pipeline.cpf import conferir_json

EMENDA, OUTRA = "202450410002", "202260000004"
A, B, C = "11111111000111", "22222222000122", "33333333000133"
JUNHO, DEZEMBRO = dt.date(2022, 6, 30), dt.date(2022, 12, 30)
LUGAR = {A: ("3304904", "M"), B: ("1302603", "M"), C: ("5002704", "E")}


def empenho(cnpj, pago, emenda=EMENDA, data=dt.date(2024, 6, 24)):
    return m.Empenho(emenda, cnpj, data, pago)


# ---------------------------------------------------------------- o ano

def test_emenda_paga_num_ano_so_e_daquele_ano():
    assert m.ano_pago(dt.date(2024, 12, 17), {2024}) == 2024
    assert m.ano_pago(None, {2024}) == 2024


def test_emenda_paga_em_dois_anos_o_de_dezembro_e_do_ano_seguinte():
    assert m.ano_pago(JUNHO, {2022, 2023}) == 2022
    assert m.ano_pago(DEZEMBRO, {2022, 2023}) == 2023
    assert m.ano_pago(dt.date(2024, 5, 2), {2022, 2023}) is None    # nenhum dos dois: não adivinha
    assert m.ano_pago(None, {2022, 2023}) is None


# ---------------------------------------------------------------- o destino certo

def test_o_que_o_portal_ja_mostra_no_nome_do_fundo_nao_conta_de_novo():
    # A recebeu 100: 30 aparecem no nome dele em 2025, então só 70 passaram pelo banco. B recebeu tudo direto.
    destinos = m.certos([empenho(A, 100.0), empenho(B, 50.0)], {(EMENDA, 2024): 80.0}, {(EMENDA, A): {2025: 30.0}, (EMENDA, B): {2025: 50.0}})
    assert destinos == {(EMENDA, 2024): {A: 70.0}}


def test_dois_anos_cada_empenho_no_seu_e_o_pago_direto_sai_do_mesmo_ano():
    lista = [empenho(A, 10.0, OUTRA, JUNHO), empenho(A, 20.0, OUTRA, DEZEMBRO), empenho(B, 5.0, OUTRA, DEZEMBRO)]
    banco = {(OUTRA, 2022): 10.0, (OUTRA, 2023): 20.0}
    assert m.certos(lista, banco, {(OUTRA, B): {2023: 5.0}}) == {(OUTRA, 2022): {A: 10.0}, (OUTRA, 2023): {A: 20.0}}


def test_a_lista_nunca_passa_do_que_foi_ao_banco():
    destinos = m.certos([empenho(A, 75.0), empenho(B, 25.0)], {(EMENDA, 2024): 50.0}, {})
    assert destinos == {(EMENDA, 2024): {A: 37.5, B: 12.5}}


def test_emenda_que_nao_passou_pelo_banco_fica_de_fora():
    assert m.certos([empenho(A, 10.0, "202550410002")], {(EMENDA, 2024): 50.0}, {}) == {}


# ---------------------------------------------------------------- a sobra

def test_sobra_e_o_que_o_fns_diz_e_a_lista_nao_tem():
    propostas = [m.Proposta(2024, A, dt.date(2024, 6, 21), 100.0), m.Proposta(2024, B, dt.date(2024, 6, 21), 40.0)]
    assert m.sobras(propostas, [empenho(A, 100.0), empenho(B, 15.0)], {(EMENDA, 2024): 200.0}, LUGAR.get) == {2024: {B: 25.0}}


def test_sobra_compara_o_lugar_e_nao_o_cnpj():
    # O fundo de A tem outro CNPJ na lista: é o mesmo dinheiro, não pode sobrar.
    novo = "44444444000144"
    lugar = (LUGAR | {novo: LUGAR[A]}).get
    assert m.sobras([m.Proposta(2024, A, None, 100.0)], [empenho(novo, 100.0)], {(EMENDA, 2024): 100.0}, lugar) == {}


def test_proposta_de_ano_sem_emenda_paga_pelo_banco_nao_entra():
    # O caso real de 2023: a única proposta de comissão era do governo da Paraíba, e o Portal a mostra paga direto, em 2024.
    banco = {(OUTRA, 2022): 10.0, (OUTRA, 2023): 20.0}
    propostas = [m.Proposta(2023, C, dt.date(2023, 12, 22), 21.0), m.Proposta(2022, B, DEZEMBRO, 20.0)]
    assert m.sobras(propostas, [], banco, LUGAR.get) == {2023: {B: 20.0}}


# ---------------------------------------------------------------- a cópia de referência

FUNDOS = [["3304904", "RJ", "SAO GONCALO", "FUNDO MUNICIPAL DE SAUDE", A, "M"], ["1302603", "AM", "MANAUS", "FUNDO MUNICIPAL DE SAUDE", B, "M"],
          ["5002704", "MS", "CAMPO GRANDE", "FUNDO ESPECIAL DE SAUDE", C, "E"]]
DOC = {"fundos": FUNDOS, "pagos": {f"{EMENDA}|2024": [100.0, [[0, 60.0], [1, 20.0]]]}, "sobra": {"2024": [[1, 3.0], [2, 1.0]]}}


def test_a_lista_onde_existe_e_a_estimativa_so_no_resto():
    partes = m.Destinos(DOC).partes(EMENDA, 2024)
    assert {p.municipio: round(p.fracao, 6) for p in partes} == {"SAO GONCALO": 0.6, "MANAUS": 0.35, "CAMPO GRANDE": 0.05}
    assert sum(p.fracao for p in partes) == pytest.approx(1)
    assert [emendas.grupo(p.natureza) for p in partes] == [1, 1, 3]      # o fundo do estado não vai para a prefeitura


def test_sem_destino_na_lista_vale_a_regra_de_fns():
    d = m.Destinos(DOC)
    assert d.partes(EMENDA, 2023) is None and d.partes("202450410099", 2024) is None


def test_avisa_se_a_cgu_mudar_o_que_foi_pago_ao_banco(capsys):
    d = m.Destinos(DOC)
    d.conferir({(EMENDA, 2024): 100.4})
    assert capsys.readouterr().out == ""
    d.conferir({(EMENDA, 2024): 90.0})
    assert "uv run comissao-destino" in capsys.readouterr().out


def test_o_portal_diz_se_o_fundo_e_do_estado():
    portal = {C: {"Favorecido": "FUNDO ESPECIAL DE SAUDE", "Natureza Jurídica": "Fundo Público da Administração Direta Estadual ou do Distrito Federal",
                  "Município Favorecido": "CAMPO GRANDE", "UF Favorecido": "MS"}}
    ibge = {("CAMPO GRANDE", "MS"): "5002704"}
    assert m.fundo(C, portal, {}, {}, lambda nome, uf: ibge.get((nome, uf))) == FUNDOS[2]
    with pytest.raises(SystemExit, match="sem cidade"):
        m.fundo(C, portal, {}, {}, lambda nome, uf: None)


def test_a_referencia_fecha_e_nao_tem_cpf():
    import gzip
    doc = json.loads(gzip.decompress(m.REFERENCIA.read_bytes()))
    conferir_json(doc, m.REFERENCIA.name)
    assert all(len(f[4]) == 14 and f[4].isdigit() and f[5] in "ME" and f[0] for f in doc["fundos"])
    assert len({f[4] for f in doc["fundos"]}) == len(doc["fundos"])
    parte = {}
    for ano in ("2022", "2023", "2024"):
        pagos = [x for k, x in doc["pagos"].items() if k.endswith(ano)]
        assert all(sum(v for _, v in certos) <= banco + 1 for banco, certos in pagos)
        parte[ano] = sum(v for _, certos in pagos for _, v in certos) / sum(banco for banco, _ in pagos)
    assert parte["2024"] > 0.97 and 0.35 < parte["2022"] < parte["2023"] < 0.45
    d = m.ler()
    assert {ano for _, ano in d.banco} == {2022, 2023, 2024}
    assert all(sum(p.fracao for p in d.partes(*k)) == pytest.approx(1) for k in d.banco)


# ---------------------------------------------------------------- o programa inteiro

def zip_do_portal(pagamentos):
    """Um arquivo da CGU com estes pagamentos: (emenda, tipo, área, CNPJ, natureza, município, UF, mês, valor)."""
    def tabela(linhas):
        f = io.StringIO()
        w = csv.DictWriter(f, fieldnames=linhas[0].keys(), delimiter=";")
        w.writeheader()
        w.writerows(linhas)
        return f.getvalue().encode("latin-1")
    saida = io.BytesIO()
    with zipfile.ZipFile(saida, "w") as z:
        z.writestr("EmendasParlamentares.csv", tabela([{"Código da Emenda": p[0], "Nome Função": p[2]} for p in pagamentos]))
        z.writestr("EmendasParlamentares_PorFavorecido.csv", tabela([
            {"Código da Emenda": em, "Tipo de Emenda": tipo, "Nome do Autor da Emenda": "COM. DA SAUDE", "Código do Favorecido": cnpj, "Natureza Jurídica": nat,
             "Município Favorecido": mun, "UF Favorecido": uf, "Ano/Mês": mes, "Valor Recebido": f"{v:.2f}".replace(".", ",")}
            for em, tipo, _, cnpj, nat, mun, uf, mes, v in pagamentos]))
    saida.seek(0)
    return saida


def test_emendas_troca_o_banco_pelo_destino_sem_mudar_o_total(tmp_path, monkeypatch):
    banco = (fns.BANCO_DO_BRASIL, "Sociedade de Economia Mista", "BRASILIA", "DF")
    fundo = (A, "Fundo Público da Administração Direta Municipal", "SAO GONCALO", "RJ")
    portal = zip_do_portal([
        (EMENDA, "Emenda de Comissão", "Múltiplo", *banco, "202406", 700.0),        # a área não importa: quem pagou foi o FNS
        (EMENDA, "Emenda de Comissão", "Múltiplo", *banco, "202407", 300.0),
        (EMENDA, "Emenda de Comissão", "Múltiplo", *fundo, "202505", 50.0),         # pago direto em 2025: fica como está
        ("202499990001", "Emenda de Comissão", "Urbanismo", *banco, "202406", 10.0)])   # não é do FNS: continua em Brasília
    ibge = {"BRASILIA": "5300108", "SAO GONCALO": "3304904"}
    monkeypatch.setattr(emendas.c, "RAIZ", tmp_path)
    monkeypatch.setattr(emendas, "PASTA", tmp_path / "zip")
    monkeypatch.setattr(emendas, "SAIDA", tmp_path / "emendas.json")
    monkeypatch.setattr(emendas, "casador", lambda: lambda nome, uf: ibge.get(nome))
    monkeypatch.setattr(emendas.urllib.request, "urlopen", lambda *a, **k: portal)
    monkeypatch.setattr(emendas.fns, "ler", lambda: fns.Divisor({}, 0.0, 0.0))
    monkeypatch.setattr(emendas.comissao_destino, "ler", lambda: m.Destinos(DOC))
    emendas.main()
    doc = json.loads((tmp_path / "emendas.json").read_text())
    assert {k: v["2024"] for k, v in doc["mun"].items()} == {
        "3304904": [600, 600, 0, 0], "1302603": [350, 350, 0, 0], "5002704": [50, 0, 0, 50], "5300108": [10, 0, 10, 0]}
    assert doc["mun"]["3304904"]["2025"] == [50, 50, 0, 0]
    assert sum(v["2024"][0] for v in doc["uf"].values()) == 1010
