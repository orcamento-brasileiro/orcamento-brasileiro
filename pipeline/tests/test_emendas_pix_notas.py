"""Emendas Pix: nenhum CPF gravado, a situação de cada repasse, o número da nota e o título curto."""

import pytest

from orcamento_pipeline import emendas_pix_notas as m

CPF = "52998224725"   # número de teste, com os dígitos verificadores certos
CNPJ = "33000167000101"


def pagamento(**k):
    return {"tx_descricao_relatorio_gestao_dl": "NF 10", "tp_doc_recebedor_relatorio_gestao_dl": "CNPJ",
            "tx_identificacao_recebedor_mascarado_relatorio_gestao_dl": CNPJ, "tx_nome_recebedor_relatorio_gestao_dl": "EMPRESA LTDA"} | k


def test_cpf_nao_passa():
    com_cpf = m.limpar(pagamento(tp_doc_recebedor_relatorio_gestao_dl="CPF", tx_nome_recebedor_relatorio_gestao_dl="FULANO DE TAL",
                                 tx_identificacao_recebedor_mascarado_relatorio_gestao_dl="***982247**"))
    assert com_cpf["tx_nome_recebedor_relatorio_gestao_dl"] == "Pessoa física"
    assert com_cpf["tx_identificacao_recebedor_mascarado_relatorio_gestao_dl"] == ""
    mei = m.limpar(pagamento(tx_nome_recebedor_relatorio_gestao_dl=f"FULANO DE TAL {CPF}"))
    assert mei["tx_nome_recebedor_relatorio_gestao_dl"] == "FULANO DE TAL"
    # Um "CNPJ" que não é CNPJ (000 + CPF) também não passa.
    falso = m.limpar(pagamento(tx_identificacao_recebedor_mascarado_relatorio_gestao_dl="000" + CPF))
    assert falso["tx_identificacao_recebedor_mascarado_relatorio_gestao_dl"] == ""


@pytest.mark.parametrize("texto, fica", [
    (f"Pagamento a Fulano, CPF {CPF}", "Pagamento a Fulano"),
    ("Diária, 529.982.247-25", "Diária"),
    ("CPF 111.222.333-44 (digitado errado)", "(digitado errado)"),
    ("Processo 12345678901", "Processo 12345678901"),   # 11 dígitos que não podem ser CPF
    (None, ""),
])
def test_texto_sem_cpf(texto, fica):
    assert m.texto_sem_cpf(texto) == fica


@pytest.mark.parametrize("pagamentos, novos, antigos, pago, esperado", [
    (3, ["Em elaboração"], [], "2023-05-01", ("mostra", "")),
    (0, ["Disponibilizado"], [], "2023-05-01", ("vazio", "vazio")),
    (0, [], ["DISPONIBILIZADO"], "2021-05-01", ("vazio", "antigo")),
    (0, ["Em elaboração"], [], "2023-05-01", ("sem", "elaborando")),
    (0, [], [], "2025-12-30", ("sem", "sem")),
    (0, [], [], "2026-01-02", ("prazo", "prazo")),
    (0, ["Em elaboração"], [], "2026-01-02", ("prazo", "prazo")),
])
def test_situacao(pagamentos, novos, antigos, pago, esperado):
    assert m.situacao(pagamentos, novos, antigos, pago, "2026-12-22") == esperado


def test_o_prazo_vence_em_30_de_junho():
    assert m.situacao(0, [], [], "2025-03-01", "2026-06-30")[0] == "prazo"
    assert m.situacao(0, [], [], "2025-03-01", "2026-07-01")[0] == "sem"


@pytest.mark.parametrize("pago,prazo", [("2020-06-26", "2025-06-30"), ("2023-12-26", "2025-06-30"), ("2024-07-03", "2025-06-30"),
                                        ("2025-10-01", "2026-06-30"), ("2026-11-12", "2027-06-30")])
def test_primeiro_prazo(pago, prazo):
    assert m.primeiro_prazo(pago) == prazo


@pytest.mark.parametrize("descricao, numero", [
    ("Nota Fiscal nº 3024", "3024"), ("NF 000.005.297-abastecimento", "5297"), ("NFS-e 60 (Contrato nº 79/2022)", "60"),
    ("NF121", "121"), ("NOTA FISCAL N° 83 DA 2ª MEDIÇÃO", "83"), ("NF 155, 3ª medição", "155"), ("nota 94", "94"),
    ("Notas fiscais 34 e 718", ""), ("NF 2250,2251,2252", ""), ("NOTA FISCAL", ""), ("NFS-e 20260000041", ""),
    ("NOTA DE EMPENHO 5719/001", None), ("Aquisição de combustível", None), ("Conferência de 2024", None), (None, None),
])
def test_numero_da_nota(descricao, numero):
    assert m.nota(descricao) == numero


def test_rotulo_dos_documentos():
    assert m.rotulo_docs(["371"]) == "nota 371"
    assert m.rotulo_docs(["1", "2", "2"]) == "2 notas"
    assert m.rotulo_docs(["1", None]) == "2 pagamentos"
    assert m.rotulo_docs([""]) == "1 nota"
    assert m.rotulo_docs([None]) == "1 pagamento"


@pytest.mark.parametrize("objeto, curto", [
    ("RECAPEAMENTO ASFÁLTICO EM CBUQ NAS RUAS DO BAIRRO BELA VISTA, VISANDO MELHORAR O TRÂNSITO", "Recapeamento asfáltico em CBUQ nas ruas do bairro Bela Vista"),
    ("Contratação de empresa especializada para execução de reforma do ginásio de esportes.", "Reforma do ginásio de esportes"),
    ("O presente plano de trabalho tem como objetivo a realização de feira de mel e derivados no município de Vilhena/RO", "Feira de mel e derivados"),
    ("Execução de obras de engenharia para construção de quadra", "Engenharia para construção de quadra"),
    ("6-Segurança Pública / 181-Policiamento13-Cultura / 391-Patrimônio", "Segurança Pública: policiamento"),
    ("REFORMA DA FEIRA LIVRE NO BAIRRO CENTRO - VILHENA/RO", "Reforma da feira livre no bairro centro"),
    ("CICLOVIA NA AV. PRESIDENTE NASSER", "Ciclovia na av. Presidente Nasser"),
    ("15.451.0291.1180.0000 - ILUMINAÇÃO PÚBLICA", "Iluminação pública"),
    (f"{CPF} Construção de quadra de areia", "Construção de quadra de areia"),
    ("Repasse da emenda 202339450005-Fulano de Tal", "Repasse da emenda 202339450005-Fulano de Tal"),
    ("PASSAGEM MOLHADA EM SUBSTITUIÇÃO À PONTE DE MADEIRA ANTIGA NA LINHA 135 DA ZONA RURAL, SENDO duas pontes no total com calçada e guarda-corpo dos dois lados da pista",
     "Passagem molhada em substituição à ponte de madeira antiga na linha 135 da zona rural…"),
    ("Parceria com a associação Dragão CNPJ 30.432.206/0001-88", "Parceria com a associação Dragão"),
    ("xxxxxxxxx", ""), (None, ""), ("Obras", "Obras"),
])
def test_titulo(objeto, curto):
    assert m.titulo(objeto, "Vilhena") == curto


def test_titulo_comprido_termina_em_palavra_inteira():
    t = m.titulo("Pavimentação e drenagem superficial em vias do bairro Bodanese e do bairro Cristo Rei com calçadas e sinalização", "Vilhena")
    assert t.endswith("…") and len(t) <= 89 and not t.endswith((" e…", " do…", " com…"))


def test_uma_linha_por_empresa_e_uma_para_as_pessoas():
    linhas = [{"nome": "A", "cnpj": CNPJ, "valor": 10, "nota": "1"}, {"nome": "A", "cnpj": CNPJ, "valor": 5, "nota": "2"},
              {"nome": m.PESSOA, "cnpj": "", "valor": 3, "nota": None}, {"nome": m.PESSOA, "cnpj": "", "valor": 4, "nota": None}]
    assert m.quem_recebeu(linhas) == [["A", CNPJ, 15, "2 notas"], [m.PESSOA, "", 7, "2 pagamentos"]]
    filial = [{"nome": "A", "cnpj": CNPJ[:8] + "000283", "valor": 1, "nota": "3"}]
    assert m.quem_recebeu(linhas[:2] + filial) == [["A", CNPJ, 16, "3 notas"]]
