import json
from pathlib import Path

import pytest

from orcamento_pipeline.lai import portais, registro

AMOSTRA = (Path(__file__).parent / "amostras" / "lai-tcers-processo.html").read_text(encoding="utf-8")
# O mesmo processo antes da resposta: só o primeiro andamento, sem resposta e sem anexo.
ANTES = (AMOSTRA.split('<tr class="highlight-row">')[0]
         + '<tr class="highlight-row"><td headers="DT_RECEB" class="data">23/11/2026</td><td headers="NOME" class="data">'
           'Gab. DIREÇÃO-GERAL</td><td headers="DS_SITUACAO" class="data">LAI - confirmando identificação</td></tr>'
           '</table></td></tr></table><h2>Resposta</h2><span id="P48_DOC_RESPOSTA" class="display_only"></span>'
           '<h2>Anexos</h2></body></html>')


def test_url_do_processo_so_com_digitos():
    assert portais.url_tcers("028860-0299/26-7").endswith(":P47_NR_PROCESSO:288600299267")


def test_le_andamentos_resposta_e_anexos():
    p = portais.ler_tcers(AMOSTRA)
    assert p.andamentos == [("07/12/2026", "Gab. DIREÇÃO-GERAL", "LAI - solicitação finalizada"),
                            ("30/11/2026", "Gab. DIREÇÃO-GERAL", "LAI - em análise"),
                            ("23/11/2026", "Gab. DIREÇÃO-GERAL", "LAI - confirmando identificação")]
    assert p.resposta.startswith("Prezado(a) Solicitante,\n\nSeu pedido não foi atendido pelas razões")
    assert p.resposta.endswith("Atenciosamente,\n\nDireção-Geral")
    assert p.anexos == [("Decisao_da_LAI.pdf", "07/12/2026")]


def test_pagina_sem_resposta_ainda():
    p = portais.ler_tcers(ANTES)
    assert p.andamentos == [("23/11/2026", "Gab. DIREÇÃO-GERAL", "LAI - confirmando identificação")]
    assert p.resposta == "" and p.anexos == []


def test_pagina_de_outra_forma_avisa():
    with pytest.raises(portais.PaginaMudou):
        portais.ler_tcers("<html><body><h1>Erro</h1></body></html>")


def test_novidades_so_o_que_mudou():
    antes = portais.ler_tcers(ANTES)
    vistos = {"andamentos": antes.andamentos, "resposta": antes.resposta, "anexos": antes.anexos}
    frases = portais.novidades(json.loads(json.dumps(vistos)), portais.ler_tcers(AMOSTRA))   # como volta do JSON
    assert frases[0] == 'andamento de 30/11/2026: "LAI - em análise" (Gab. DIREÇÃO-GERAL)'
    assert frases[1].startswith('andamento de 07/12/2026: "LAI - solicitação finalizada"')
    assert frases[2].startswith('resposta publicada: "Prezado(a) Solicitante, Seu pedido não foi atendido')
    assert frases[3] == "1 anexo(s) novo(s), não baixado(s): Decisao_da_LAI.pdf (07/12/2026)"
    agora = portais.ler_tcers(AMOSTRA)
    assert portais.novidades({"andamentos": agora.andamentos, "resposta": agora.resposta, "anexos": agora.anexos}, agora) == []


def _registro(tmp_path, situacao):
    arq = tmp_path / "registro.csv"
    registro.anotar("TCE-RS", "Folha", "formulário: https://portal.tce.rs.gov.br/aplicprod/f?p=20000:91",
                    "000001-0299/26-1", obs="Pedido público, com vírgula", arquivo=arq)
    registro.anotar("ALMG", "Verba", "formulário", "123", arquivo=arq)
    linhas = registro.ler(arq)
    linhas[0]["situacao"] = situacao
    registro.gravar(linhas, arq)
    return arq


def test_verificar_anota_mantem_crlf_e_lembra(tmp_path):
    arq, vistos = _registro(tmp_path, "aguardando"), tmp_path / "vistos.json"
    pedidas = []
    buscar = lambda url: pedidas.append(url) or AMOSTRA
    relato = portais.verificar(buscar=buscar, arquivo=arq, vistos_em=vistos)
    assert pedidas == [portais.url_tcers("000001-0299/26-1")]   # só o TCE-RS, não a ALMG
    assert relato[0].startswith("TCE-RS: no portal, andamento de 23/11/2026")
    assert "não baixado(s): Decisao_da_LAI.pdf" in relato[0]
    bruto = arq.read_bytes()
    assert bruto.count(b"\r\n") == 3 and b"\n" not in bruto.replace(b"\r\n", b"")
    linha = registro.ler(arq)[0]
    assert linha["situacao"] == "aguardando"
    assert linha["obs"].startswith("Pedido público, com vírgula; 07/12: no portal, andamento de 23/11/2026")
    # Segunda leitura, página igual: nada novo e o registro fica como está.
    assert portais.verificar(buscar=buscar, arquivo=arq, vistos_em=vistos) == ["Nada novo nos portais."]
    assert arq.read_bytes() == bruto


def test_verificar_nao_mexe_em_respondido(tmp_path):
    arq, vistos = _registro(tmp_path, "respondido"), tmp_path / "vistos.json"
    bruto = arq.read_bytes()
    relato = portais.verificar(buscar=lambda url: AMOSTRA, arquivo=arq, vistos_em=vistos)
    assert relato[0].startswith("TCE-RS: no portal")   # ainda avisa
    assert arq.read_bytes() == bruto                    # mas não muda a linha


def test_verificar_sem_anotar_nao_grava(tmp_path):
    arq, vistos = _registro(tmp_path, "aguardando"), tmp_path / "vistos.json"
    bruto = arq.read_bytes()
    portais.verificar(anotar=False, buscar=lambda url: AMOSTRA, arquivo=arq, vistos_em=vistos)
    assert arq.read_bytes() == bruto and not vistos.exists()


def test_portal_fora_do_ar_nao_e_novidade(tmp_path):
    import urllib.error

    def falha(url):
        raise urllib.error.URLError("sem rede")

    arq = _registro(tmp_path, "aguardando")
    assert portais.verificar(buscar=falha, arquivo=arq, vistos_em=tmp_path / "v.json") == ["Nada novo nos portais."]
