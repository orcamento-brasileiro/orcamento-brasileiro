"""O fundo de saúde do governo de Mato Grosso do Sul, que o nome não diz de quem é: o dinheiro é do estado, não da capital."""

import csv
import io
import json
import zipfile

from orcamento_pipeline import emendas, fns

FUNDO_MS = "03517102000177"      # FUNDO ESPECIAL DE SAUDE, do governo do estado, com sede em Campo Grande
MUNICIPAL, ESTADUAL = "Fundo Público da Administração Municipal", "Fundo Público da Administração Estadual"
DO_ESTADO = ("5002704", "MS", "CAMPO GRANDE", "FUNDO ESPECIAL DE SAUDE", FUNDO_MS, MUNICIPAL)      # como o nome sugere
DA_CAPITAL = ("5002704", "MS", "CAMPO GRANDE", "FUNDO MUNICIPAL DE SAUDE", "11111111000111", MUNICIPAL)


def naturezas(divisor):
    return {(p.cnpj, p.natureza) for partes in divisor._partes.values() for p in partes}


def test_vale_o_cnpj_e_o_fundo_da_capital_nao_muda():
    d = fns.Divisor({(2024, t, "fulano"): {DO_ESTADO: 75.0, DA_CAPITAL: 25.0} for t in ("Individual", "Bancada", "Relator", "Comissão")}, 0.0, 400.0)
    assert naturezas(d) == {(FUNDO_MS, ESTADUAL), (DA_CAPITAL[4], MUNICIPAL)}
    assert all([(p.cnpj, p.fracao) for p in partes] == [(FUNDO_MS, 0.75), (DA_CAPITAL[4], 0.25)] for partes in d._partes.values())


def test_outro_fundo_com_o_mesmo_nome_continua_municipal():
    outro = (*DO_ESTADO[:4], "22222222000122", MUNICIPAL)
    assert naturezas(fns.Divisor({(2024, "Individual", "fulano"): {outro: 1.0}}, 0.0, 1.0)) == {("22222222000122", MUNICIPAL)}


def test_na_referencia_ele_e_do_estado_em_todos_os_anos():
    d = fns.Divisor(*fns._pesos_da_referencia())
    dele = {(ano, p.natureza) for (ano, _, _), partes in d._partes.items() for p in partes if p.cnpj == FUNDO_MS}
    assert dele == {(ano, ESTADUAL) for ano in range(2016, 2025)}


def test_nas_emendas_o_dinheiro_vai_para_o_estado_e_o_total_nao_muda(tmp_path, monkeypatch):
    def tabela(linhas):
        f = io.StringIO()
        w = csv.DictWriter(f, fieldnames=linhas[0].keys(), delimiter=";")
        w.writeheader()
        w.writerows(linhas)
        return f.getvalue().encode("latin-1")
    portal = io.BytesIO()
    with zipfile.ZipFile(portal, "w") as z:
        z.writestr("EmendasParlamentares.csv", tabela([{"Código da Emenda": "201811110001", "Nome Função": "Saúde"}]))
        z.writestr("EmendasParlamentares_PorFavorecido.csv", tabela([
            {"Código da Emenda": "201811110001", "Tipo de Emenda": "Emenda Individual", "Nome do Autor da Emenda": "FULANO", "Código do Favorecido": fns.BANCO_DO_BRASIL,
             "Natureza Jurídica": "Sociedade de Economia Mista", "Município Favorecido": "BRASILIA", "UF Favorecido": "DF", "Ano/Mês": "201806", "Valor Recebido": "1000,00"}]))
    portal.seek(0)
    monkeypatch.setattr(emendas.c, "RAIZ", tmp_path)
    monkeypatch.setattr(emendas, "PASTA", tmp_path / "zip")
    monkeypatch.setattr(emendas, "SAIDA", tmp_path / "emendas.json")
    monkeypatch.setattr(emendas, "casador", lambda: lambda nome, uf: "5300108")
    monkeypatch.setattr(emendas.urllib.request, "urlopen", lambda *a, **k: portal)
    monkeypatch.setattr(emendas.fns, "ler", lambda: fns.Divisor({(2018, "Individual", "fulano"): {DO_ESTADO: 75.0, DA_CAPITAL: 25.0}}, 0.0, 100.0))
    emendas.main()
    doc = json.loads((tmp_path / "emendas.json").read_text())
    # [total, prefeitura, entidades, estado e outros]
    assert doc["mun"]["5002704"]["2018"] == doc["uf"]["50"]["2018"] == [1000, 250, 0, 750]
