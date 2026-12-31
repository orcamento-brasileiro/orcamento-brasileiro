"""As entidades privadas que a planilha do FNS de 2017 traz no lugar do fundo: nas emendas contam como entidade, sem mudar o total;
na análise das emendas de saúde ficam com o fundo da prefeitura, que foi quem recebeu do FNS. E o CNPJ vale também na análise."""

import csv
import io
import json
import zipfile

import openpyxl
import pytest

from orcamento_pipeline import analise_emendas_saude as analise
from orcamento_pipeline import emendas, explorador_emendas, fns

FUNDO_MS, APAE = "03517102000177", "16739798000128"
VALADARES = "3127701"
HOSPITAL = (VALADARES, "MG", "GOVERNADOR VALADARES", "BENEFICENCIA SOCIAL BOM SAMARITANO", "22709109000135", fns.MUNICIPAL)   # como na referência
PREFEITURA = (VALADARES, "MG", "GOVERNADOR VALADARES", "FUNDO MUNICIPAL DE SAUDE", "11111111000111", fns.MUNICIPAL)


@pytest.mark.parametrize("nome", ["BENEFICENCIA SOCIAL BOM SAMARITANO", "FUNDACAO CRISTIANO VARELLA", "FUND HOSPITAL DA AGRO-IND DO ACUCAR E DO ALCOOL DE AL",
                                  "SANTA CASA DE MISERICORDIA DE LIMA DUARTE", "ASSOCIACAO DE PAIS E AMIGOS DOS EXCEPCIONAIS", "HOSPITAL MANOEL MARTINS DE SOUZA"])
def test_hospital_santa_casa_e_apae_sao_entidade(nome):
    assert fns._natureza(nome) == fns.ENTIDADE
    assert emendas.grupo(fns.ENTIDADE) == 2 and explorador_emendas.grupo(fns.ENTIDADE) == "Entidade sem fins lucrativos"


@pytest.mark.parametrize("nome", ["FUNDO DE SAUDE", "F. M. S - PREFEITURA MUN. PONTAL DO ARAGUAIA", "PMB/SEMSA/FMS", "ESTRELA DALVA FMS",
                                  "MUNCIPIO DE MUNDO NOVO - FMS", "FUNCO MUNICIPAL DE SAUDE DE BOA VENTURA", "MUNICIPIO DE BOA ESPERANCA"])
def test_fundo_da_prefeitura_com_nome_torto_continua_da_prefeitura(nome):
    assert fns._natureza(nome) == fns.MUNICIPAL


def test_quando_o_nome_engana_vale_o_cnpj():
    nome = "ASSOCIACAO DE PAIS E AMIGOS DOS EXCEPCIONAIS DO MUNICIPIO DE ARAPIRACA"
    assert fns._natureza(nome) == fns.MUNICIPAL and fns._natureza(nome, APAE) == fns.ENTIDADE
    assert fns._natureza("FUNDO ESPECIAL DE SAUDE", FUNDO_MS) == fns.ESTADUAL


def test_na_referencia_so_2017_tem_entidade():
    d = fns.Divisor(*fns._pesos_da_referencia())
    entidades = {(ano, p.cnpj) for (ano, _, _), partes in d._partes.items() for p in partes if p.natureza == fns.ENTIDADE}
    assert {ano for ano, _ in entidades} == {2017} and len(entidades) == 413
    assert {(2017, "22709109000135"), (2017, "00961315000103"), (2017, APAE)} <= entidades


def test_a_referencia_guarda_a_entidade(tmp_path, monkeypatch):
    monkeypatch.setattr(fns, "REFERENCIA", tmp_path / "fns-destinos.json.gz")
    pesos = {(2017, "Individual", "fulano"): {(*HOSPITAL[:5], fns.ENTIDADE): 75.0, PREFEITURA: 25.0}}
    fns.gravar_referencia(pesos, 0.0, 100.0)
    assert fns._pesos_da_referencia()[0] == pesos


def test_nas_emendas_o_total_da_cidade_e_do_estado_nao_muda(tmp_path, monkeypatch):
    def tabela(linhas):
        f = io.StringIO()
        w = csv.DictWriter(f, fieldnames=linhas[0].keys(), delimiter=";")
        w.writeheader()
        w.writerows(linhas)
        return f.getvalue().encode("latin-1")
    portal = io.BytesIO()
    with zipfile.ZipFile(portal, "w") as z:
        z.writestr("EmendasParlamentares.csv", tabela([{"Código da Emenda": "201711110001", "Nome Função": "Saúde"}]))
        z.writestr("EmendasParlamentares_PorFavorecido.csv", tabela([
            {"Código da Emenda": "201711110001", "Tipo de Emenda": "Emenda Individual", "Nome do Autor da Emenda": "FULANO", "Código do Favorecido": fns.BANCO_DO_BRASIL,
             "Natureza Jurídica": "Sociedade de Economia Mista", "Município Favorecido": "BRASILIA", "UF Favorecido": "DF", "Ano/Mês": "201711", "Valor Recebido": "1000,00"}]))
    portal.seek(0)
    monkeypatch.setattr(emendas.c, "RAIZ", tmp_path)
    monkeypatch.setattr(emendas, "PASTA", tmp_path / "zip")
    monkeypatch.setattr(emendas, "SAIDA", tmp_path / "emendas.json")
    monkeypatch.setattr(emendas, "casador", lambda: lambda nome, uf: "5300108")
    monkeypatch.setattr(emendas.urllib.request, "urlopen", lambda *a, **k: portal)
    monkeypatch.setattr(emendas.fns, "ler", lambda: fns.Divisor({(2017, "Individual", "fulano"): {HOSPITAL: 75.0, PREFEITURA: 25.0}}, 0.0, 100.0))
    emendas.main()
    doc = json.loads((tmp_path / "emendas.json").read_text())
    # [total, prefeitura, entidades, estado e outros]
    assert doc["mun"][VALADARES]["2017"] == doc["uf"]["31"]["2017"] == [1000, 250, 750, 0]


def test_na_analise_o_fundo_de_ms_e_do_estado_e_a_entidade_fica_com_o_fundo_municipal(tmp_path, monkeypatch):
    def planilha(uf, ano, linhas):
        livro = openpyxl.Workbook()
        livro.active.append(["municipio", "entidade", "cnpj", "tipo", "valor_proposta", "valor_pago", "apelido", "valor_ind_objeto"])
        for municipio, entidade, cnpj, valor in linhas:
            livro.active.append([municipio, entidade, cnpj, "INCREMENTO MAC", str(valor), f"R$ {valor},00", "FULANO", f"R$ {valor},00"])
        fns.arquivo("INDIVIDUAL", uf, ano).parent.mkdir(parents=True, exist_ok=True)
        livro.save(fns.arquivo("INDIVIDUAL", uf, ano))
    monkeypatch.setattr(fns, "PASTA", tmp_path / "fns")
    monkeypatch.setattr(fns, "VAZIA", 0)
    monkeypatch.setattr(fns, "casador", lambda: lambda nome, uf: {"CAMPO GRANDE": "5002704", "GOVERNADOR VALADARES": VALADARES}[nome])
    planilha("MS", 2024, [("CAMPO GRANDE", "FUNDO ESPECIAL DE SAUDE", "03.517.102/0001-77", 900), ("CAMPO GRANDE", "FUNDO MUNICIPAL DE SAUDE", "11.111.111/0001-11", 100)])
    planilha("MG", 2017, [("GOVERNADOR VALADARES", HOSPITAL[3], "22.709.109/0001-35", 750), ("GOVERNADOR VALADARES", PREFEITURA[3], "22.222.222/0001-22", 250)])

    (tmp_path / "municipios.json").write_text(json.dumps({"faixas": ["todas"], "cidades": [{"ibge": 5002704, "nome": "Campo Grande", "uf": "MS", "faixa": 0, "capital": True}]}))
    (tmp_path / "2024.json").write_text(json.dumps({"5002704": {"pop": 10, "f": {"10": [0, 1000]}}}))
    monkeypatch.setattr(analise.c, "RAIZ", tmp_path)
    for nome, arquivo in (("MUNICIPIOS", "municipios.json"), ("GASTO", "2024.json"), ("SAIDA", "saida.json"), ("COPIA", "copia.json")):
        monkeypatch.setattr(analise, nome, tmp_path / arquivo)
    visto = {}

    def efeitos(municipal_por_ano):
        visto.update({k: dict(v) for k, v in municipal_por_ano.items()})
        coef = {"mesmo_estado_e_porte": {"coef": 0.0}}
        return {"soma_ou_substitui": coef, "repasse_regular": {"regular": coef, "serie": []}, "indicadores": {}}
    monkeypatch.setattr(analise, "efeitos", efeitos)
    monkeypatch.setattr("sys.argv", ["analise-emendas-saude"])
    analise.main()
    r = json.loads((tmp_path / "copia.json").read_text())
    assert (r["painel"]["municipal"], r["painel"]["estadual"]) == (0.55, 0.45)      # 1.100 e 900 de 2.000
    assert [(x["nome"], x["emenda"], x["fatia"]) for x in r["peso"]["capitais"]] == [("Campo Grande", 100, 0.1)]
    assert visto == {"5002704": {2024: 100.0}, VALADARES: {2017: 1000.0}}
