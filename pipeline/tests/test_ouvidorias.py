"""A extração do contato da ouvidoria, com páginas inventadas."""

from orcamento_pipeline import ouvidorias as o

CIDADES = o.Cidades([(1, "Campo Novo", "SP"), (2, "Rio Bonito", "SP"), (3, "Ouro Alto", "MG"), (4, "União do Norte", "MT")])
URL = "https://www.camponovo.sp.gov.br/ouvidoria"
RODAPE = "<footer><p>Prefeitura Municipal de Campo Novo</p><p>Telefone: (11) 3333-1000</p><p>gabinete@camponovo.sp.gov.br</p></footer>"


def ler(corpo: str, url: str = URL, **resto) -> o.Achado:
    return o.escolher(o.ler_html(f"<html><title>Ouvidoria - Campo Novo</title><body>{corpo}</body></html>"), url, "Campo Novo", "SP", CIDADES, **resto)


def test_a_ouvidoria_e_o_rodape_ficam_separados():
    a = ler(f"<h1>Ouvidoria</h1><p>Canal do cidadão com a Prefeitura.</p><p>Telefone: (11) 3333-2000</p><p>E-mail: ouvidoria@camponovo.sp.gov.br</p>{RODAPE}")
    assert (a.telefone, a.email) == ("(11) 3333-2000", "ouvidoria@camponovo.sp.gov.br")
    assert (a.telefone_geral, a.email_geral) == ("(11) 3333-1000", "gabinete@camponovo.sp.gov.br")


def test_sem_telefone_da_ouvidoria_o_do_rodape_nao_vira_dela():
    a = ler(f"<h1>Ouvidoria</h1><p>Use o formulário.</p>{RODAPE}")
    assert a.telefone == "" and a.telefone_geral == "(11) 3333-1000"


def test_o_telefone_de_outro_setor_nao_serve_para_nada():
    a = ler("<h1>Ouvidoria</h1><p>Use o formulário.</p><h3>Secretaria de Saúde</h3><p>Telefone: (11) 3333-4000</p><h3>SIC</h3><p>(11) 3333-5000</p>")
    assert (a.telefone, a.telefone_geral) == ("", "")


def test_lista_de_setores_na_mesma_linha():
    a = ler("<p>Prefeitura: (11) 3333-1000 | Ouvidoria: (11) 3333-2000 | Procon: (11) 3333-3001</p>", "https://www.camponovo.sp.gov.br/contato")
    assert (a.telefone, a.telefone_geral) == ("(11) 3333-2000", "(11) 3333-1000")


def test_ouvidoria_numa_linha_so_nao_apresenta_a_linha_de_baixo():
    a = ler("<footer><h3>Ouvidoria e Atendimento</h3><p>Ouvidoria: 11 98888-2000</p><p>Fale conosco:</p><p>Telefone: (11) 3333-1000</p></footer>", capa=True)
    assert (a.telefone, a.telefone_geral) == ("(11) 98888-2000", "(11) 3333-1000")


def test_ouvidoria_de_outro_orgao():
    for nome in ("Ouvidoria da Saúde", "Ouvidoria do SUS", "Ouvidoria da Câmara", "Ouvidoria Transporte Público", "Ouvidoria da Secretaria Municipal de Saúde"):
        a = ler(f"<p>{nome}</p><p>Telefone: (11) 3333-6000</p><p>ouvidoriasaude@camponovo.sp.gov.br</p>", "https://www.camponovo.sp.gov.br/contato")
        assert (a.telefone, a.email, a.telefone_geral) == ("", "", ""), nome


def test_o_numero_ao_lado_do_email_da_camara_sai_da_pagina_inteira():
    a = ler("<header><p>Campo Novo (11) 3333-7000 | ouvidoria@camponovo.sp.leg.br</p></header><h1>Ouvidoria</h1><p>Telefone (11) 3333-7000</p><p>Aberto de segunda a sexta.</p>")
    assert (a.telefone, a.email) == ("", "")


def test_menu_com_ouvidoria_nao_apresenta_o_telefone():
    a = ler("<p><a>SIC</a> | <a>Ouvidoria</a> | <a>Mapa do site</a></p><p>Fone: (11) 3333-1000</p>", "https://www.camponovo.sp.gov.br/", capa=True)
    assert (a.telefone, a.telefone_geral) == ("", "(11) 3333-1000")


def test_nome_e_email_de_pessoa_ficam_de_fora():
    a = ler("<h1>Ouvidoria</h1><p>Ouvidora: Fulana de Tal (11) 98888-7000</p><p>fulana.detal@gmail.com</p>")
    assert (a.telefone, a.email) == ("", "")
    assert "Fulana" not in o._sem_nome("Ouvidora: Fulana de Tal") and "Fulana" not in o._sem_nome("OuvidoraFulana de Tal")


def test_whatsapp_da_ouvidoria_vale_mas_o_fixo_vem_antes():
    assert ler("<h1>Ouvidoria</h1><p>WhatsApp: (11) 98888-3000</p>").telefone == "(11) 98888-3000"
    assert ler("<h1>Ouvidoria</h1><p>WhatsApp: (11) 98888-3000</p><p>Telefone: (11) 3333-2000</p>").telefone == "(11) 3333-2000"


def test_telefones():
    so = lambda t, uf="SP", ddd=None: [v for _, v, _ in o.telefones_da_linha(t, uf, ddd)]
    assert so("Fone +55 11 3333-2000 e 11 9 8888-2000") == ["(11) 3333-2000", "(11) 98888-2000"]
    assert so("Tel. (21) 3333-2000") == []                          # o DDD é de outro estado
    assert so("Telefone: 3333-2000") == []                          # falta o DDD, e São Paulo tem nove
    assert so("Telefone: 3333-2000", ddd="11") == ["(11) 3333-2000"]
    assert so("Telefone: 3333-2000", "AC") == ["(68) 3333-2000"]
    assert so("CNPJ 46.588.950/0001-80 CEP 01234-567 2024-2025 processo 3333-2000/2025") == []
    assert so("(11) 0000-0000 (11) 3333-3333") == []                # o número de enfeite do modelo
    assert so("0800 123 4567") == ["0800 123 4567"]
    assert o.telefones_da_linha("(11) 3333-2000 ramal 215", "SP")[0][1:] == ("(11) 3333-2000", "215")


def test_numero_curto_so_com_a_ouvidoria():
    assert ler("<h1>Ouvidoria</h1><p>Telefone: 156</p>").telefone == "156"
    assert ler("<h1>Ouvidoria</h1><p>Rua das Flores, 156</p>").telefone == ""


def test_de_quem_e_o_dominio():
    de = lambda d: CIDADES.dominio_e_de(d, "Campo Novo", "SP")
    assert de("www.camponovo.sp.gov.br") and de("ouvidoria.camponovo.sp.gov.br")
    assert de("riobonito.sp.gov.br") is False and de("camponovo.mg.gov.br") is False
    assert de("camponovo.sp.leg.br") is False and de("cgu.gov.br") is False and de("tce.sp.gov.br") is False
    assert de("pmcn.sp.gov.br") is None


def test_pagina_de_outra_cidade_e_endereco_de_outra_ouvidoria():
    p = o.ler_html("<title>Ouvidoria</title><p>Prefeitura de Rio Bonito</p>")
    assert not o.fala_da_cidade(p, "https://portal.exemplo.com.br/1", "Campo Novo", "SP", CIDADES)
    assert o._de_outra("https://x.sp.gov.br/secretaria-saude/ouvidoria-saude/") and o._de_outra("https://x.sp.gov.br/saude/ouvidoria")
    assert not o._de_outra("https://ouvidoria.uniaodonorte.mt.gov.br/") and not o._de_outra("https://bomjesusdalapa.ba.gov.br/ouvidoria/")


def test_borda_com_a_pagina_inteira_dentro_nao_e_borda():
    p = o.ler_html("<div class='header-fixo'><h1>Ouvidoria</h1><p>Um texto comprido da página, que é a página toda.</p><footer><p>Rodapé</p></footer></div>")
    assert [x.borda for x in p.linhas] == [False, False, True]


def test_o_contato_que_se_repete_em_duas_cidades_sai():
    vazio = {"telefone": "", "email": "", "telefone_geral": "", "email_geral": ""}
    linhas = [vazio | {"ibge": 1, "telefone": "(11) 3333-2000", "email_geral": "ajuda@empresa.com.br"},
              vazio | {"ibge": 2, "telefone_geral": "(11) 3333-2000", "email": "suporte@empresa.com.br"},
              vazio | {"ibge": 3, "telefone": "156"}, vazio | {"ibge": 4, "telefone": "156"}]
    o.tirar_repetidos(linhas)
    assert [r["telefone"] for r in linhas] == ["", "", "156", "156"]
    assert not any(r["email"] or r["email_geral"] or r["telefone_geral"] for r in linhas)


def test_limpar_o_endereco():
    assert o.limpar("https://x.gov.br/o?_gl=1*a*b&id=3#:~:text=Ouvidoria") == "https://x.gov.br/o?id=3"
    assert o.limpar("https://x.gov.br/?utm_source=a") == "https://x.gov.br/"


def test_email_cortado_e_do_sic_nao_valem():
    assert o._email_errado("ouvidoria@camponovo.sp") and o._email_errado("sic@camponovo.sp.gov.br") and o._email_errado("e-sic@camponovo.sp.gov.br")
    assert not o._email_errado("ouvidoria@camponovo.sp.gov.br") and not o._email_errado("siciliano@camponovo.sp.gov.br")


def test_o_contato_do_rodape_nao_e_da_ouvidoria_do_menu():
    a = ler("<h1>Ouvidoria</h1><p>Use o formulário para mandar reclamação, denúncia, sugestão ou elogio. A resposta chega em até trinta dias.</p><footer><ul><li>Transparência</li><li>Ouvidoria</li></ul><h3>Contato</h3><p>governo@camponovo.sp.gov.br</p><p>Tel.: 11 3333-1000</p></footer>")
    assert (a.telefone, a.email) == ("", "")
    assert (a.telefone_geral, a.email_geral) == ("(11) 3333-1000", "governo@camponovo.sp.gov.br")


def test_o_cep_sem_traco_nao_vira_telefone():
    assert o.telefones_da_linha("Centro, Campo Pimentel/MG - 35270000", "MG", "33") == []


def test_o_email_com_nome_de_pessoa_e_o_da_lei_de_acesso_ficam_de_fora():
    assert o._email_de_gente("fulanocamponovo", "Campo Novo", livre=True)
    assert not o._email_de_gente("camponovo2017", "Campo Novo", livre=True)
    assert not o._email_de_gente("prefeituracamponovo", "Campo Novo", livre=True)
    assert o._email_de_gente("laicamponovo", "Campo Novo", livre=True) and o._email_de_gente("siccamponovo", "Campo Novo", livre=True)


def test_o_rotulo_colado_no_email_sai():
    assert o._descolar("e-mailcontato@camponovo.sp.gov.br") == "contato@camponovo.sp.gov.br"
    assert o._descolar("3143-0000gabinete@camponovo.sp.gov.br") == "gabinete@camponovo.sp.gov.br"
    assert o._descolar("ouvidoria@camponovo.sp.gov.br") == "ouvidoria@camponovo.sp.gov.br"
