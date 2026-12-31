from orcamento_pipeline import fonte_recurso as fr
from orcamento_pipeline import pagamentos as pb
from orcamento_pipeline import pagamentos_nucleogov as ng
from orcamento_pipeline import pagamentos_qlik as pq


def _r(**k):
    base = {"empenho": "1", "unidade": "3 - PREFEITURA", "tipo_credor": "empresa", "credor": "OBRAS  LTDA",
            "cnpj": "11222333000181", "empenhado": "100", "pago": "100", "origem": "Da própria prefeitura",
            "elemento": "449051 - OBRAS E INSTALAÇÕES"}
    return {**base, **k}


def test_natureza_dos_dois_formatos():
    a = ng.linha(_r(elemento="449051 - OBRAS E INSTALAÇÕES"))
    b = ng.linha(_r(elemento="3.1.90.11.00 - VENCIMENTOS E VANTAGENS FIXAS"))
    assert (a.grupo, a.modalidade, a.elemento) == ("4", "90", "51")
    assert (b.grupo, b.modalidade, b.elemento) == ("1", "90", "11")
    assert ng.linha(_r(elemento="")) is None


def test_pessoa_fisica_sem_nome_nem_documento():
    l = ng.linha(_r(tipo_credor="pessoa", credor="", cnpj=""))
    assert l.pessoa_fisica and l.nome == "" and l.doc == ""


def test_resumo_separa_emenda_folha_e_repasse_interno():
    r = pq.Resumo()
    r.somar(ng.linha(_r(origem="Emendas de deputados federais e senadores")))
    r.somar(ng.linha(_r(cnpj="01234567000100", credor="PREFEITURA", elemento="3.1.90.11.00 - VENCIMENTOS", pago="50")))
    r.somar(ng.linha(_r(elemento="3.1.91.13.00 - OBRIGAÇÕES PATRONAIS - INTRA", pago="30")))
    m = r.fechar()
    assert m["pago"] == 150 and m["intra"] == 30
    assert m["tipos"][pb.FOLHA] == 50
    assert m["fontes"][fr.EMENDA_UNIAO] == 100
    assert m["deEmenda"] == [["OBRAS LTDA", "11222333000181", 100]]
