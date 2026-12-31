"""Nenhum arquivo público sai com CPF (cpf.py): o texto fica sem o número, e a geração para se algum sobrar.

Os CPFs daqui são inventados: só a conta dos dois últimos dígitos fecha."""

import gzip
import json
import re
import zipfile
from pathlib import Path

import duckdb
import pytest

from orcamento_pipeline import (contratos, espelho, estado_pb, explorador_contratos, explorador_emendas, obras_tcesp, pagamentos_mg,
                                pagamentos_qlik, pagamentos_saida)
from orcamento_pipeline import fonte_recurso as fr
from orcamento_pipeline import pagamentos as pb
from orcamento_pipeline.cpf import conferir_json, conferir_parquet, limpar_zip, nome_sem_cpf, tem_cpf, texto_sem_cpf

CPF = "12345678909"
CRAS = "35123456789"   # 11 dígitos que não fecham a conta
REFERENCIA = Path(__file__).parents[1] / "referencia"


@pytest.mark.parametrize("texto, fica", [
    (f"FULANO DE TAL {CPF}", "FULANO DE TAL"),
    ("Fulano de Tal - CPF. 123.456.789-09", "Fulano de Tal"),
    ("FULANO DE TAL 123.456.789.09 - ME", "FULANO DE TAL - ME"),
    ("FULANO DE TAL 123 456 789 09", "FULANO DE TAL"),
    ("FULANO DE TAL 123.456.789/09", "FULANO DE TAL"),
    ("FULANO DE TAL 123,456,789-09", "FULANO DE TAL"),
    (f"FULANO DE TAL{CPF}", "FULANO DE TAL"),
    (f"Reforma do CRAS {CRAS}, no centro", f"Reforma do CRAS {CRAS}, no centro"),
    ("EMPRESA LTDA 12.345.678/0001-95", "EMPRESA LTDA 12.345.678/0001-95"),
    ("no valor de R$ 123.456.789,09", "no valor de R$ 123.456.789,09"),   # dinheiro, mesmo quando a conta fecha
    ("Código 11111111111", "Código 11111111111"),
    # Depois da palavra CPF, sai também o cortado e o digitado errado; sem ela, com sinais e espaços no meio, só o que confere.
    ("Fulano de Tal cpf 123.456.789 - 00", "Fulano de Tal"),
    ("Fulano de Tal cpf nº 123 456 789,00", "Fulano de Tal"),
    ("Fulano de Tal CPF 123456789", "Fulano de Tal"),
    ("Fulano de Tal CPF 123.456.7890 12", "Fulano de Tal"),
    ("Fulano de Tal 123 - 456 - 789 - 09", "Fulano de Tal"),
    ("CPF/CNPJ 12.345.678/0001-95", "CPF/CNPJ 12.345.678/0001-95"),
    ("Processo SEI 1234567.123.456.789-09", "Processo SEI 1234567.123.456.789-09"),
    # Depois de outro número com barra ou traço, ainda é um CPF.
    ("Fulano de Tal, matrícula 12-3/123.456.789-09", "Fulano de Tal, matrícula 12-3/"),
    (f"Fulano de Tal, RG 1234567-{CPF}", "Fulano de Tal, RG 1234567"),
    ("Fulano de Tal 123-456-789-09", "Fulano de Tal"),
    ("Fulano de Tal 123. 456.789 – 09", "Fulano de Tal"),
    ("Fulano de Tal 123456789 - 09", "Fulano de Tal"),
    # Dois números diferentes, um ao lado do outro, cujos dígitos juntos fecham a conta.
    ("Contrato 123456. 78909 pano de chão", "Contrato 123456. 78909 pano de chão"),
    ("Protocolo 123456(78909,00)", "Protocolo 123456(78909,00)"),
    ("Itens 123456, 78909 e 5", "Itens 123456, 78909 e 5"),
    ("Memorando 123 (45678909)/TAL", "Memorando 123 (45678909)/TAL"),
    # O CPF que se compra: o número que vem depois é de um papel, e não de alguém.
    ("Certificado digital e-CPF, pregão 90001/2026", "Certificado digital e-CPF, pregão 90001/2026"),
    ("Certificado digital A3 E-CPF. PROCESSO 12345.123456/2026-12", "Certificado digital A3 E-CPF. PROCESSO 12345.123456/2026-12"),
    ("Certificado e-CPF, convênio nº 123456789", "Certificado e-CPF, convênio nº 123456789"),
    ("Certificado e-CPF 123456/2026", "Certificado e-CPF 123456/2026"),
    ("Certificado e-CPF para Fulano de Tal, CPF 123.456.789-00", "Certificado e-CPF para Fulano de Tal"),
    ("Inscrito no CPF sob o nº 12.345.678-90, no centro", "Inscrito no CPF sob o nº , no centro"),
    # Sem o primeiro número, o segundo fica perto da palavra.
    ("CPF sob o nº 1234567890 e 9876543210, no centro", "CPF sob o nº  e , no centro"),
])
def test_tira_o_cpf_e_deixa_os_outros_numeros(texto, fica):
    assert texto_sem_cpf(texto) == fica
    assert not tem_cpf(fica)


@pytest.mark.parametrize("nome, fica", [
    ("FULANO DE TAL 123456789", "FULANO DE TAL"),
    ("FULANO DE TAL - 1234567890", "FULANO DE TAL"),
    ("123.456.789 FULANO DE TAL", "FULANO DE TAL"),
    ("FULANO DE TAL (123456789-0", "FULANO DE TAL"),
    ("COMERCIO DE TAL PIX TEL 912345678", "COMERCIO DE TAL"),
    ("12.345.678 FULANO DE TAL", "12.345.678 FULANO DE TAL"),   # a raiz do CNPJ do microempreendedor
    ("EMPRESA LTDA 12.345.678/0001-95", "EMPRESA LTDA 12.345.678/0001-95"),
])
def test_no_nome_sai_tambem_o_cpf_cortado(nome, fica):
    assert nome_sem_cpf(nome) == fica


def test_objeto_cortado_nao_vira_cpf():
    # 14 dígitos que o corte em 600 letras deixaria com 11, e os 11 fecham a conta.
    assert not tem_cpf(explorador_emendas.objeto("x" * 588 + " " + CPF + "123"))


def test_emendas_param_com_cpf_e_nao_deixam_arquivo(tmp_path):
    destino, colunas = tmp_path / "p.parquet", {"favorecido": "VARCHAR", "valor": "DOUBLE"}
    with pytest.raises(SystemExit) as erro:
        explorador_emendas.gravar([{"favorecido": f"FULANO DE TAL {CPF}", "valor": 1.0}], destino, colunas, "valor")
    assert not destino.exists()
    assert "favorecido" in str(erro.value) and CPF not in str(erro.value) and "FULANO" not in str(erro.value)
    explorador_emendas.gravar([{"favorecido": explorador_emendas.limpo(f"FULANO  DE TAL {CPF}"), "valor": 1.0},
                               {"favorecido": f"CRAS {CRAS}", "valor": 2.0}], destino, colunas, "valor")
    assert duckdb.sql(f"SELECT favorecido FROM '{destino}' ORDER BY valor").fetchall() == [("FULANO DE TAL",), (f"CRAS {CRAS}",)]


@pytest.mark.parametrize("texto", [CPF, "123.456.789-09", "123 456 789 09", "123.456.789/09", f"TAL{CPF}"])
def test_a_trava_do_parquet_pega_todas_as_escritas(tmp_path, texto):
    arq = tmp_path / "x.parquet"
    duckdb.sql(f"COPY (SELECT 1 AS n, 'FULANO {texto}' AS nome) TO '{arq}' (FORMAT parquet)")
    with pytest.raises(SystemExit):
        conferir_parquet(arq)


def test_a_trava_do_json_olha_textos_e_chaves_mas_nao_valores():
    conferir_json({"valor": int(CPF), "nomes": ["FULANO DE TAL", CRAS]}, "x.json")
    for ruim in ({"a": [["FULANO " + CPF]]}, {CPF: 1}):
        with pytest.raises(SystemExit):
            conferir_json(ruim, "x.json")


def test_contrato_sem_cpf_no_nome_no_objeto_nem_no_lugar_do_cnpj():
    r = {"id": "x", "fornecedor": f"FULANO DE TAL {CPF}", "objeto": "Show de Fulano, CPF nº 123.456.789-09, na praça", "cnpj": CPF}
    assert explorador_contratos.sem_cpf(r) == {"id": "x", "fornecedor": "FULANO DE TAL", "objeto": "Show de Fulano, na praça", "cnpj": ""}
    assert explorador_contratos.sem_cpf(r | {"cnpj": "12345678000195"})["cnpj"] == "12345678000195"
    assert explorador_contratos.sem_cpf(r | {"fornecedor": CPF})["fornecedor"] == "Nome não informado"
    assert contratos.nome_empresa(f"FULANO  DE TAL {CPF}") == "FULANO DE TAL"
    # O portal traz pessoas cadastradas como empresa: o número delas não é guardado, nem em parte.
    assert contratos.cnpj_do_fornecedor({"tipoPessoa": "PJ", "niFornecedor": CPF}) == ""
    assert contratos.cnpj_do_fornecedor({"tipoPessoa": "PF", "niFornecedor": CPF}) == ""
    assert contratos.cnpj_do_fornecedor({"tipoPessoa": "PJ", "niFornecedor": "12345678000195"}) == "12345678000195"


CNPJ = "06981180000116"
ESCRITAS = [CPF, "123.456.789-09", "123.456.789.09", "123 456 789 09", "123.456.789 - 09", "123.456.789/09"]


@pytest.mark.parametrize("cpf", ESCRITAS)
def test_microempreendedor_com_cpf_no_nome_conta_como_pessoa(cpf):
    """Nas contas das prefeituras, o nome do microempreendedor é o de uma pessoa: entra só no total, sem nome."""
    nome = f"FULANO DE TAL {cpf}"
    linhas = [pagamentos_qlik.Linha("1", "PREFEITURA", CNPJ, nome, False, "3", "90", "39", 10.0, 10.0),
              pagamentos_mg.linha("2", ["02", "2", "3.3.90.39.99 - X", CNPJ, nome, 5.0, 5.0, None])]
    resumo, _ = pagamentos_qlik.resumir(linhas)
    assert resumo["credores"] == [] and resumo["tipos"][pb.PESSOA] == 15
    assert "FULANO" not in json.dumps(resumo)


# O nome cortado num tamanho fixo: do CPF do fim fica só o começo.
CORTADOS = ["FULANO DE TAL 1234567890", "FULANO DE TAL - 123456789", "FULANO DE TAL (123456789-0", "FULANO DE TAL1234567890", "FULANO DE TAL 123.456.7",
            "FULANO DE TAL 12345", "FULANO DE TAL DA SILVA SOU 123", "Fulano de Tal da Conceição de Souza 1234"]
OUTROS_NUMEROS = ["FULANO DE TAL 06981180", "FULANO DE TAL 06.981.180", "FULANO DE TAL 12.345.678", "FULANO E TAL PIX TEL 912345678", "FULANO DE TAL CONTA 123456",
                  "FULANO DE TAL 1234-5", "TAL E TAL 12/2025", "TAL E TAL 1234/2025", "HOSPITAL DE TAL 12345", "ASSOCIAÇÃO DE TAL 123456789", "TAL ENERGIA SA -123456",
                  "TAL SERVICOS LTDA 123456", "AUTO POSTO 2000", "CONSORCIO AG DE TAL 101"]


@pytest.mark.parametrize("nome", CORTADOS)
def test_microempreendedor_com_o_cpf_cortado_no_nome_conta_como_pessoa(nome):
    resumo, _ = pagamentos_qlik.resumir([pagamentos_qlik.Linha("1", "PREFEITURA", CNPJ, nome, False, "3", "90", "39", 10.0, 10.0, {fr.EMENDA_UNIAO: 10.0})])
    assert (resumo["pago"], resumo["tipos"][pb.PESSOA], resumo["credores"], resumo["deEmenda"]) == (10, 10, [], [])
    assert "FULANO" not in json.dumps(resumo).upper()


@pytest.mark.parametrize("nome", OUTROS_NUMEROS)
def test_numero_que_nao_e_cpf_cortado_fica(nome):
    """O começo do próprio CNPJ, um telefone, uma conta, um contrato, um número no nome de uma empresa ou entidade."""
    mun = {"1": {"credores": [[nome, CNPJ, 1, 1]]}}
    pagamentos_saida.conferir_credores("XX", mun)
    resumo, _ = pagamentos_qlik.resumir([pagamentos_qlik.Linha("1", "PREFEITURA", CNPJ, nome, False, "3", "90", "39", 10.0, 10.0)])
    assert resumo["credores"] == [[nome, CNPJ, 10, 1]]


@pytest.mark.parametrize("nome", ["EMPRESA LTDA 12.345.678/0001-95", "EMPRESA LTDA 2025", "RADIO 0800 123 4567 LTDA"])
def test_nome_de_empresa_com_outros_numeros_continua_fornecedor(nome):
    resumo, _ = pagamentos_qlik.resumir([pagamentos_qlik.Linha("1", "PREFEITURA", CNPJ, nome, False, "3", "90", "39", 10.0, 10.0)])
    assert resumo["credores"] == [[nome, CNPJ, 10, 1]]


@pytest.mark.parametrize("nome", ["FULANO DE TAL 123.456.789.09", *CORTADOS])
@pytest.mark.parametrize("lista", pagamentos_qlik.LISTAS)
def test_a_carga_dos_pagamentos_para_sem_dizer_o_nome(lista, nome):
    with pytest.raises(SystemExit) as erro:
        pagamentos_saida.conferir_credores("XX", {"1": {"credores": [], lista: [[nome, CNPJ, 1]]}})
    assert lista in str(erro.value) and "FULANO" not in str(erro.value) and "123" not in str(erro.value)


@pytest.mark.parametrize("nome", [f"FULANO DE TAL {CPF}", *CORTADOS])
def test_nome_com_cpf_sai_das_listas(tmp_path, monkeypatch, nome):
    """O que já veio com o nome e o que só ganhou nome no cadastro; os totais da cidade não mudam."""
    monkeypatch.setattr(pagamentos_qlik, "CACHE_CNPJ", tmp_path / "nomes.json")
    monkeypatch.setattr(pagamentos_qlik, "nome_do_cnpj", lambda cnpj, cache: nome)
    mun = {"1": {"pago": 9, "credores": [["", CNPJ, 5, 1], ["EMPRESA LTDA", CNPJ, 3, 1]], "deEmenda": [["", CNPJ, 5]], "semLicitacao": [[nome, CNPJ, 1, 0]]}}
    pagamentos_qlik.completar_nomes(mun)
    assert mun == {"1": {"pago": 9, "credores": [["EMPRESA LTDA", CNPJ, 3, 1]], "deEmenda": [], "semLicitacao": []}}


@pytest.mark.parametrize("arquivo", sorted(REFERENCIA.glob("pagamentos*.json")), ids=lambda a: a.stem)
def test_nenhum_estado_tem_cpf_cortado_nas_listas(arquivo):
    pagamentos_saida.conferir_credores(arquivo.stem, json.loads(arquivo.read_text(encoding="utf-8"))["mun"])


def test_obra_sem_descricao_fica_sem_o_cpf_de_quem_faz(monkeypatch):
    monkeypatch.setattr(obras_tcesp, "_municipios", dict)
    def linha(nome, objeto):
        return ["Exemplo", "Em execução - no prazo", "MUNICIPAL", 1.0, nome, "", "Prefeitura Municipal de Exemplo", 2025, objeto]
    tabela = [linha(f"FULANO DE TAL {CPF}", ""), linha(CPF, None), linha("X LTDA", "Reforma da praça, CPF 123.456.789-09")]
    doc = obras_tcesp.montar({"periodo": [["1", "Data Base: 17/10/2026"]], "municipios": [["3500000", "Exemplo"]], "tabela": tabela, "fontes": {}})
    assert sorted(o[0] for o in doc["obras"]) == ["Obra sem descrição", "Obra sem descrição, contratada com Fulano de Tal", "Reforma da praça"]
    doc["obras"][0][0] += f" {CPF}"
    with pytest.raises(SystemExit):
        obras_tcesp.juntar({"uf": {}, "setores": [], "quem_paga": []}, doc)


@pytest.mark.parametrize("nome", ["contratos.json", "contratos-resumo.json", "emendas-explorador-resumo.json", "emendas-mapa-resumo.json",
                                  "emendas-notas.json", "emendas-pix-notas.json", "obras-tcesp.json", "pagamentos-mg.json",
                                  "pagamentos-sp.json"])
def test_as_copias_que_o_site_le_estao_sem_cpf(nome):
    conferir_json(json.loads((REFERENCIA / nome).read_text(encoding="utf-8")), nome)


def _gz(arquivo, linhas):
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.write_bytes(gzip.compress(json.dumps(linhas, ensure_ascii=False).encode()))


def _ler_gz(arquivo):
    return json.loads(gzip.decompress(arquivo.read_bytes()))


def _do_portal(**muda):
    return {"numeroControlePNCP": "a", "orgaoEntidade": {"esferaId": "M"}, "unidadeOrgao": {"codigoIbge": "3550308", "ufSigla": "SP"},
            "tipoPessoa": "PJ", "niFornecedor": "12345678000195", "nomeRazaoSocialFornecedor": f"FULANO DE TAL {CPF}",
            "objetoContrato": "Show de Fulano, CPF nº 123.456.789-09, na praça", "valorGlobal": 10} | muda


def test_o_download_do_pncp_guarda_o_dia_sem_cpf():
    assert contratos.resumir_registro(_do_portal())[5:8] == ["12345678", "FULANO DE TAL", "Show de Fulano, na praça"]
    assert contratos.registro_completo(_do_portal())[11:14] == ["12345678000195", "FULANO DE TAL", "Show de Fulano, na praça"]
    assert contratos.registro_completo(_do_portal(niFornecedor=CPF, nomeRazaoSocialFornecedor=CPF))[11:13] == ["", "Nome não informado"]
    # O corte em 220 letras deixaria 11 dígitos que fecham a conta.
    assert not tem_cpf(contratos.resumir_registro(_do_portal(objetoContrato="x" * 208 + " " + CPF + "123"))[7])


def test_limpa_os_dias_antigos_do_pncp(tmp_path, monkeypatch):
    raw = tmp_path / "data" / "raw" / "pncp"
    monkeypatch.setattr(contratos.c, "RAIZ", tmp_path)
    monkeypatch.setattr(contratos, "PASTA", raw / "contratos")
    monkeypatch.setattr(contratos, "PASTA_TODOS", raw / "contratos-todos")
    dia, inteiro = raw / "contratos" / "20260102.json.gz", raw / "contratos-todos" / "20260102.json.gz"
    limpo = raw / "contratos" / "20260103.json.gz"
    def curto(i, doc, nome="EMPRESA LTDA", obj="Obra", tipo="PJ"):
        return [i, "3550308", "2026", 2, tipo, doc, nome, obj, 10]

    def completo(i, doc, nome="EMPRESA LTDA", obj="Obra", tipo="PJ"):
        return [i, "M", "E", "3550308", "SP", "1" * 14, "ORGAO", "UNIDADE", "2026-01-02", 2, tipo, doc, nome, obj, 10, "2026-01-02"]
    _gz(dia, [curto("a", "12345678", f"FULANO DE TAL {CPF}"), curto("b", CPF[:8]), curto("c", CPF[:8], tipo="PF"), curto("d", "12345678", obj=f"CPF {CPF}, show"),
               curto("f", "12345678", obj="Show de Fulano, CPF nº 123.456.7")])
    _gz(inteiro, [completo("a", "12345678000195", f"FULANO DE TAL {CPF}"), completo("b", CPF), completo("c", "", tipo="PF"), completo("d", "12345678000195")])
    _gz(limpo, [curto("e", "12345678", obj=f"Reforma do CRAS {CRAS} ")])
    antes = limpo.read_bytes()

    contratos.limpar_cpf()
    assert [r[5:8] for r in _ler_gz(dia)] == [["12345678", "FULANO DE TAL", "Obra"], ["", "EMPRESA LTDA", "Obra"], ["", "EMPRESA LTDA", "Obra"],
                                              ["12345678", "EMPRESA LTDA", ", show"], ["12345678", "EMPRESA LTDA", "Show de Fulano"]]
    assert [r[11] for r in _ler_gz(inteiro)] == ["12345678000195", "", "", "12345678000195"]
    assert limpo.read_bytes() == antes

    # Um dia antigo que volta do cache depois que o arquivo completo já foi limpo também perde o CPF.
    _gz(dia, [curto("b", CPF[:8])])
    contratos.limpar_cpf()
    assert _ler_gz(dia)[0][5] == ""
    depois = dia.read_bytes(), inteiro.read_bytes()
    contratos.limpar_cpf()
    assert (dia.read_bytes(), inteiro.read_bytes()) == depois


def test_pessoa_no_lugar_da_empresa_nao_vira_empresa_na_pagina(tmp_path, monkeypatch):
    monkeypatch.setattr(contratos, "PASTA", tmp_path)
    for nome in ("CONFERIDOS", "MUNICIPIOS", "ESTADOS"):
        monkeypatch.setattr(contratos, nome, tmp_path / "nao-existe.json")
    _gz(tmp_path / "20260102.json.gz", [["a", "3550308", "2026", 2, "PJ", "", "FULANO", "Show", 70], ["b", "3550308", "2026", 2, "PJ", "", "BELTRANO", "Show", 80],
                                        ["c", "3550308", "2026", 2, "PJ", "12345678", "EMPRESA LTDA", "Obra", 50]])
    m = contratos.agregar(2026, consultar=False)["mun"]["3550308"]
    assert m["empresas"] == [["EMPRESA LTDA", 50, 1, "12345678"]] and m["pessoas"] == 150


def test_paraiba_guarda_so_cnpj():
    linha = {"cpfCnpjCredor": CPF, "nomeCredor": f"FULANO DE TAL {CPF}", "valorPago": 3.5, "municipio": None}
    assert estado_pb.sem_cpf(linha) == {"cpfCnpjCredor": "", "nomeCredor": "FULANO DE TAL", "valorPago": 3.5, "municipio": None}
    assert estado_pb.sem_cpf(linha | {"cpfCnpjCredor": "12.345.678/0001-95"})["cpfCnpjCredor"] == "12.345.678/0001-95"
    assert estado_pb.sem_cpf(linha | {"cpfCnpjCredor": None})["cpfCnpjCredor"] is None


def test_a_pagina_da_paraiba_sai_sem_cpf_mesmo_com_os_meses_antigos_guardados(tmp_path, monkeypatch):
    monkeypatch.setattr(estado_pb, "PASTA_BRUTO", tmp_path / "pb")
    monkeypatch.setattr(estado_pb, "SAIDA", tmp_path / "saida")
    monkeypatch.setattr(estado_pb, "baixar_entes", lambda: [{"ente": "Patos", "cod_ibge": 2510808, "esfera": "M", "uf": "PB"}])
    monkeypatch.setattr("sys.argv", ["estado-pb", "2025"])
    linha = {"cpfCnpjCredor": "12345678000195", "nomeCredor": f"FULANO DE TAL {CPF}", "valorEmpenhado": 5, "valorPago": 5, "municipio": "PATOS",
             "codigoFuncao": 1, "nomeFuncao": "Saúde", "nomeAcao": "Ação", "nomeOrgao": "Órgão", "codigoGrupo": 3}
    for mes in range(1, 13):
        _gz(tmp_path / "pb" / f"orcamentarias-2025-{mes:02d}.json.gz", [linha])
    estado_pb.main()
    texto = (tmp_path / "saida" / "2025.json").read_text()
    assert "FULANO DE TAL" in texto and CPF not in texto


def _zip_da_cgu(arquivo, nome=f"FULANO DE TAL {CPF}"):
    iguais = f'"Código";"Favorecido";"Objeto"\r\n"1";"CRAS {CRAS} ";"duas\r\nlinhas; e ""aspas"""\r\n'
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(arquivo, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("a.csv", (iguais + f'"***.456.789-**";"{nome}";"diz ""sim""; e só"\r\n').encode("latin-1"))
        z.writestr("b.csv", iguais.encode("latin-1"))
    return iguais


def test_zip_da_cgu_muda_so_a_linha_com_cpf(tmp_path):
    arq = tmp_path / "x.zip"
    iguais = _zip_da_cgu(arq)
    assert limpar_zip(arq) == 1
    with zipfile.ZipFile(arq) as z:
        assert z.testzip() is None and z.namelist() == ["a.csv", "b.csv"]
        assert z.read("a.csv").decode("latin-1") == iguais + '"***.456.789-**";"FULANO DE TAL";"diz ""sim""; e só"\r\n'
        assert z.read("b.csv").decode("latin-1") == iguais
    antes = arq.read_bytes()
    assert limpar_zip(arq) == 0 and arq.read_bytes() == antes and list(tmp_path.iterdir()) == [arq]


@pytest.fixture
def envio(tmp_path, monkeypatch):
    """O espelho no GitHub com um data/raw de mentira; devolve o zip da CGU e os comandos que iriam para o b2."""
    comandos, raw = [], tmp_path / "data" / "raw"
    raw.mkdir(parents=True)
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setattr("sys.argv", ["espelho"])
    monkeypatch.setattr(espelho, "PASTAS", [("brutos", raw)])
    monkeypatch.setattr(espelho, "ZIP_EMENDAS", raw / "cgu" / "x.zip")
    monkeypatch.setattr(espelho, "indices", lambda: None)
    monkeypatch.setattr(espelho, "b2", lambda *a, **k: comandos.append(a))
    monkeypatch.setattr(contratos, "PASTA", raw / "pncp" / "contratos")
    monkeypatch.setattr(contratos, "PASTA_TODOS", raw / "pncp" / "contratos-todos")
    monkeypatch.setattr(estado_pb, "PASTA_BRUTO", raw / "estados" / "pb")
    return espelho.ZIP_EMENDAS, comandos


def test_o_envio_limpa_antes_e_deixa_de_fora_o_que_tem_cpf(envio):
    arq, comandos = envio
    _zip_da_cgu(arq)
    espelho.main()
    with zipfile.ZipFile(arq) as z:
        assert CPF not in z.read("a.csv").decode("latin-1")
    sync = next(a for a in comandos if a[0] == "sync")
    regras = [sync[i + 1] for i, x in enumerate(sync) if x == "--exclude-regex"]
    fora = lambda caminho: any(re.match(r, caminho) for r in regras)   # como o b2 compara
    assert all(map(fora, ["tce-pb/despesas-2025.zip", "tcm-sp/Empenho2025.csv", "pgfn/2026_trimestre_03/x.zip", "datasus/cnes/x.zip", "cgu/x.zip.tmp"]))
    assert not any(map(fora, ["cgu/x.zip", "tce-pe/resumos-2025.json", "datasus/SINASC_2025_csv.zip", "pncp/contratos/20260102.json.gz"]))


def test_se_a_limpeza_falha_os_brutos_nao_vao(envio, capsys):
    arq, comandos = envio
    arq.parent.mkdir(parents=True)
    arq.write_text(f"não é um zip {CPF}")
    with pytest.raises(SystemExit):
        espelho.main()
    assert not any(a[0] == "sync" for a in comandos)
    assert "não enviados" in (saida := capsys.readouterr().out) and CPF not in saida
