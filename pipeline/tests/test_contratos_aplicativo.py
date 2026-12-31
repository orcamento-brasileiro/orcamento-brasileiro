"""O texto dos contratos no aplicativo (aplicativo/scripts/contratos.py e pessoas.py): ninguém atendido aparece. Os nomes daqui são inventados."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[2] / "aplicativo" / "scripts"))


@pytest.fixture(scope="module")
def quem_e():
    from orcamento_pipeline.pessoas import Pessoas
    comuns = ("paciente remedio medicamento compra aquisicao escola casa aluguel servico empresa ambulancia transporte pacientes secretaria saude hospital show para aula danca artista praca urgencia programa "
              "crianca adolescente centro referencia profissionais medicos gestao unidade alunos estadual municipal construcao tintas idosa instituicoes credenciadas material animais silvestres tratamento").split()
    return Pessoas({"fulana": 9, "beltrano": 9}, {"quixote": 9, "sicrano": 9}, {"rua": 900, "da": 9000, "de": 9000, **{p: 2000 for p in comuns}}, ["Beltrano Quixote do Sul"])


@pytest.mark.parametrize("texto, fica", [
    ("Aquisição de medicamento para a paciente Fulana Quixote, conforme processo", "Remédio ou tratamento para uma pessoa"),
    ("Fornecimento de medicamento ao paciente F. Q. S., em cumprimento de decisão judicial", "Remédio ou tratamento para uma pessoa, por ordem da Justiça"),
    ("Acolhimento institucional do idoso Beltrano Sicrano", "Acolhimento e cuidado de uma pessoa"),
    ("Locação de imóvel para aluguel social da Sra. Fulana Sicrano", "Aluguel de casa para uma família"),
    ("Aquisição de medicamentos para os pacientes do SUS", None),
    ("Transporte de pacientes em ambulância para o hospital", None),
    ("Reforma da Escola Fulana Quixote", None),
    ("Aquisição de merenda para a escola da rua Beltrano Sicrano", None),
    ("Passagem para tratamento de assunto em Brasília para as Vereadoras Sra. Fulana Quixote e Fulana Sicrano", None),
    # duas pistas juntas, sobrenome que começa como "de" ou "e", palavra colada, "Sr.(a)"
    ("Material cirúrgico para cirurgia de urgência Paciente: Zulmirete Quixote Hospital: Santa Casa", "Remédio ou tratamento para uma pessoa"),
    ("Hospedagem para a usuária Zulmirete Dorvanildo, em situação de vulnerabilidade", "Acolhimento e cuidado de uma pessoa"),
    ("Medicamentos por ordem judicial, pacienteFulana Quixote", "Remédio ou tratamento para uma pessoa, por ordem da Justiça"),
    ("Locação de imóvel para abrigar a família da Sr.(a) ZULMIRETE SICRANO, que é carente", "Aluguel de casa para uma família"),
    ("Creas - acolhimento institucional - Fulana Sicrano", "Acolhimento e cuidado de uma pessoa"),
    ("Aquisição de tintas em favor de Fulana Quixote", "Compra ou serviço para uma pessoa"),
    ("Serviço de aula especializada para o aluno Beltrano Sicrano", "Transporte, aula ou material para um estudante"),
    # nome de lugar, de programa e de quem trabalha
    ("Gestão do Hospital Municipal da Mulher e da Criança Fulana Quixote", None),
    ("Profissionais médicos para o Centro de Referência em Saúde da Criança e do Adolescente – ZQXT", None),
    ("Plantões dos profissionais médicos Sr. Beltrano Sicrano e Sra. Fulana Quixote, para atendimento de pacientes no hospital", None),
    ("Tratamento e reabilitação de fauna silvestre por clínica veterinária", None),
    ("Construção da unidade de acolhimento Fulana Quixote Sicrano", None),
    ("Locação de imóvel na Rua Dona Fulana Quixote, para o funcionamento do CRAS", None),
    ("Consultas no Hospital Municipal de Beltrano Quixote do Sul Fulana Sicrano, para pacientes carentes", None),
    ("Serviços médicos em favor de pessoa jurídica Quixote Serviços", None),
    ("Ração para os animais resgatados, aos cuidados da Sra. Fulana Quixote", None),
    ("Exames de saúde no acolhimento, conforme Emenda Impositiva n° 40/2025 de Fulana Quixote Sicrano", None),
])
def test_texto_sobre_alguem_atendido_vira_um_neutro(quem_e, texto, fica):
    assert quem_e.neutro(texto) == fica


def test_dos_outros_textos_sai_so_o_que_e_da_pessoa(quem_e):
    from orcamento_pipeline.textos_contratos import sem_dados, sem_nome
    for texto, fica in [
        ("Oficina de dança, contato (11) 91234-5678", "Oficina de dança"),
        ("Oficina de dança. E-mail fulana@exemplo.com.br", "Oficina de dança."),
        ("Pagamento a Fulana, RG nº 12.345.678-9, por aula", "Pagamento a Fulana, por aula"),
        ("Aluguel da casa de Fulana, RG MG-12.345.678 SSP/MG, no centro", "Aluguel da casa de Fulana, no centro"),
        ("Aula, CPF 123.456.789-09, banco 001 agência 1234 conta 56789-0", "Aula"),
        ("Pregão 12/2026, processo 1234/2026, valor R$ 1.234.567,89", "Pregão 12/2026, processo 1234/2026, valor R$ 1.234.567,89"),
    ]:
        assert sem_dados(texto, True) == fica
    assert sem_nome("Contratação da Sra. Fulana de Quixote para aula de dança", "FULANA DE QUIXOTE", quem_e) == "Contratação de uma pessoa para aula de dança"
    assert sem_nome("Show do artista Beltrano Sicrano na praça", "BELTRANO SICRANO", quem_e) == "Show do artista na praça"


@pytest.mark.parametrize("texto, fica", [
    ("AquisiÃ§Ã£o de Ã³culos â€“ entrega Ã\u00a0 vista", "Aquisição de óculos – entrega à vista"),
    ("CONSÃ“RCIO PÃšBLICO", "CONSÓRCIO PÚBLICO"),
    ("MAÇÃ” e pera para SÃO JOÃO", "MAÇÃ” e pera para SÃO JOÃO"),
    ("Coração &amp; pulm&#227;o", "Coração & pulmão"),
])
def test_acento_quebrado_volta_a_ser_letra(texto, fica):
    from orcamento_pipeline.textos_contratos import limpo
    assert limpo(texto) == fica


def test_os_maiores_contratos_do_site_saem_com_o_texto_da_lista(tmp_path, monkeypatch):
    import json

    import contratos
    # O site corta o texto e pode perder a pista: "para a paciente" só está no texto inteiro.
    longo = "Contratação de serviço especializado de internação domiciliar, com equipe e equipamentos, conforme o termo de referência e os anexos do processo, " * 2
    do_site = tmp_path / "contratos.json"
    do_site.write_text(json.dumps({"mun": {"1": {"maiores": [[longo[:220], 9, "CASA BOA LTDA 123.456.789-09", "1"], ["Reforma da praça", 5, None]],
                                                 "empresas": [["CASA BOA LTDA", 9, 1, "1"]]}}}), "utf-8")
    monkeypatch.setattr(contratos, "DO_SITE", do_site)
    limpos = {("1", contratos.comeco(longo + "para a paciente Fulana Quixote")): ("Remédio ou tratamento para uma pessoa", True)}
    saiu = contratos.do_site(limpos, lambda oque, quem, pessoa: (f"{oque} ({pessoa})", False))
    assert saiu == {"1": {"maiores": [["Remédio ou tratamento para uma pessoa", "Casa Boa Ltda"], ["Reforma da praça (True)", None]], "foraMaiores": [], "empresas": ["Casa Boa Ltda"]}}


@pytest.mark.parametrize("texto, fica", [
    ("FULANO DE TAL 12345678909", "FULANO DE TAL"),
    ("Fulano de Tal cpf 123.456.789 - 00", "Fulano de Tal"),
    ("Fulano de Tal cpf nº 123 456 789,00", "Fulano de Tal"),
    ("Fulano de Tal CPF 123456789", "Fulano de Tal"),
    ("Fulano de Tal 123 - 456 - 789 - 09", "Fulano de Tal"),
    ("CPF dos sócios: 123.456.789-00 e 987.654.321-99", "CPF dos sócios:  e"),   # o segundo só fica perto da palavra depois que o primeiro sai
    ("CPF/CNPJ 12.345.678/0001-95", "CPF/CNPJ 12.345.678/0001-95"),
    ("Certificado digital e-CPF, pregão 123456789/2026", "Certificado digital e-CPF, pregão 123456789/2026"),
    ("no valor de R$ 123.456.789,09", "no valor de R$ 123.456.789,09"),
])
def test_o_texto_sai_sem_cpf_nem_cortado(texto, fica):
    from orcamento_pipeline.cpf import tem_cpf, texto_sem_cpf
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
    from orcamento_pipeline.cpf import nome_sem_cpf
    assert nome_sem_cpf(nome) == fica
