"""Emendas dos deputados estaduais do Tocantins.

O painel da Assembleia (feito em Shiny) tem um botão "Baixar CSV (Indicações + Total Pago)". O endereço do arquivo muda
a cada visita: sai de uma conversa curta entre a página e o servidor, que aqui é feita igual (abrir a página, dizer os
filtros, com os dois anos, e receber o link). O filtro da página começa só em 2026; 2025 também está lá.
Se isso deixar de funcionar: abrir o painel no navegador, puxar o filtro "Ano" para 2025–2026, abrir a aba
"Indicações + Pagamentos", clicar no botão e salvar o arquivo em data/raw/emendas-estaduais/TO/indicacoes.csv.

O pago de cada emenda é um cruzamento que o próprio painel faz pelo texto das ordens bancárias. Em poucas (cerca de 20),
ele passa do valor destinado, sinal de pagamento contado na emenda errada: aí o pago fica igual ao destinado.
O painel do governo do estado (dados.lab63.to.gov.br) responde 403.
"""

from __future__ import annotations

import datetime as dt
import http.cookiejar
import json
import random
import re
import string
import time
import urllib.request

from .. import emendas_estaduais as ee
from ..cidade_no_texto import cidade_no_texto, limpo
from ..fontes import CONTEXTO_TLS

META = {"nome": "Tocantins", "fonte": "Assembleia Legislativa do Tocantins, painel das emendas impositivas",
        "url": "https://aletocantins.shinyapps.io/emendasimpositivas/", "pago": True, "pix": True}
NOTA = ("O Tocantins só publica as emendas a partir de 2025. O pago é o que a Assembleia conseguiu ligar a cada emenda pelo texto "
        "dos pagamentos. Boa parte sai de um fundo que só repassa às prefeituras, e nessas emendas a área não aparece. A "
        "transferência especial quase só é marcada a partir de 2026.")
APELIDOS: dict[str, str] = {}

PRIMEIRO = 2025
AREAS = [("SAUDE", "Saúde"), ("TURISMO", "Turismo"), ("ESPORTE", "Esporte e lazer"), ("EDUCACAO", "Educação"), ("CULTURA", "Cultura"),
         ("AMPARO A PESQUISA", "Ciência e tecnologia"), ("UNIVERSIDADE", "Educação"), ("AGRICULTURA", "Agricultura"), ("PESCA", "Agricultura"),
         ("SANEAMENTO", "Saneamento"), ("MEIO AMBIENTE", "Meio ambiente"), ("POLICIA", "Segurança pública"), ("BOMBEIROS", "Segurança pública"),
         ("SEGURANCA", "Segurança pública"), ("CIDADANIA", "Direitos da cidadania"), ("POVOS ORIGINARIOS", "Direitos da cidadania"),
         ("ASSISTENCIA SOCIAL", "Assistência social"), ("TRANSPORTES", "Transporte"), ("CIDADES", "Urbanismo"), ("COMUNICACAO", "Comunicações"),
         ("INDUSTRIA", "Indústria"), ("ADMINISTRACAO", "Administração")]


def baixar_csv() -> bytes:
    """A conversa do Shiny pelo transporte simples (SockJS "xhr"): abrir, mandar os filtros, esperar o link do botão."""
    navegador = urllib.request.build_opener(urllib.request.HTTPSHandler(context=CONTEXTO_TLS),
                                            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    navegador.addheaders = [("User-Agent", ee.UA)]

    def pedir(url: str, dados: bytes | None = None) -> bytes:
        cab = {"Content-Type": "text/plain"} if dados is not None else {}
        with navegador.open(urllib.request.Request(url, data=dados, headers=cab), timeout=60) as r:
            return r.read()

    def sorteio(n: int) -> str:
        return "".join(random.choices(string.ascii_lowercase + string.digits, k=n))

    base = META["url"]
    # O painel dorme quando ninguém usa: a primeira visita pode receber só uma página de espera, sem o número da sessão.
    for tentativa in range(6):
        if m := re.search(rb"_w_([0-9a-f]+)", pedir(base)):
            break
        time.sleep(5 * (tentativa + 1))
    else:
        raise RuntimeError("o painel da Assembleia do Tocantins não abriu")
    trabalhador = m.group(1).decode()
    passe = pedir(f"{base}__token__?_={int(time.time() * 1000)}").decode()
    canal = f"{base}__sockjs__/n={sorteio(18)}/t={passe}/w={trabalhador}/s=0/{random.randint(0, 999):03d}/{sorteio(8)}"
    pedir(canal + "/xhr", b"")
    filtros = {"tabs": "ind_rel", "go_dash:shiny.action": 1, "f_parlamentar": [], "f_orgao": [], "f_situacao": [], "f_categoria": [],
               "f_mes": [], "modo_indpag": "stack", "f_ano": [PRIMEIRO, dt.date.today().year], "top_n_indpag:shiny.number": 24,
               ".clientdata_output_down_ind_rel_hidden": False, ".clientdata_url_protocol": "https:",
               ".clientdata_url_hostname": "aletocantins.shinyapps.io", ".clientdata_url_port": "",
               ".clientdata_url_pathname": "/emendasimpositivas/", ".clientdata_url_search": "", ".clientdata_url_hash_initial": "",
               ".clientdata_url_hash": "", ".clientdata_singletons": "", ".clientdata_pixelratio": 1}
    pedir(canal + "/xhr_send", json.dumps(["0#0|o|", "1#0|m|" + json.dumps({"method": "init", "data": filtros})]).encode())
    fim, recebido = time.time() + 90, ""
    while time.time() < fim:
        recebido += pedir(canal + "/xhr", b"").decode("utf-8", "replace")
        m = re.search(r"session/[0-9a-f]+/download/down_ind_rel[^\"\\]*", recebido)
        if m:
            return pedir(f"{base}_w_{trabalhador}/{m.group(0)}")
        if "\nc[" in "\n" + recebido:
            break
    raise RuntimeError("o painel da Assembleia do Tocantins não devolveu o link do CSV")


def cidade(proponente: str, objeto: str, ibge_de) -> int | None:
    achada = cidade_no_texto(proponente, "TO")
    if not achada:
        # "PREFEITURA MINICIPAL DE X", "FUNDO MUNICIPAL DE SAÚDE X": o que sobra depois das palavras do órgão
        m = re.match(r"(?:PREFEITURA|PREF|FUNDO MUNICIPAL|MUNICIPIO)\b(?: M\w*IPAL)?(?: (?:DE|DA) (?:SAUDE|ASSISTENCIA SOCIAL|EDUCACAO|CULTURA))?"
                     r"(?: D[EOA])? (.+?)(?: TO)?$", limpo(proponente))
        achada = ibge_de(re.sub(r" TOCANTINS$", "", m.group(1)), "TO") if m else None
    return achada or cidade_no_texto(objeto, "TO")


def grupo(proponente: str) -> int:
    n = limpo(proponente)
    if re.match(r"(PREFEITURA|PREF|FUNDO MUNICIPAL|FMS|MUNICIPIO|SECRETARIA MUNICIPAL|CAMARA MUNICIPAL)\b", n):
        return 0
    if re.match(r"(SECRETARIA|AGENCIA|POLICIA|CORPO DE BOMBEIROS|FUNDACAO DE AMPARO|TRIBUNAL|UNIVERSIDADE|INSTITUTO FEDERAL|IFTO|FUNDO ESTADUAL)\b", n):
        return 2
    return ee.grupo_pelo_nome(proponente)


def area(orgao: str, proponente: str) -> str:
    """A do órgão que executa. As do fundo das emendas, que só repassa, pela secretaria da prefeitura, se ela aparece."""
    fundo = limpo(orgao).startswith("FUNDO DE RECURSOS DE EMENDA")
    alvo = limpo(proponente if fundo else orgao)
    return next((a for k, a in AREAS if k in alvo), "Não informado")


def ler(forcar: bool, ibge_de) -> list[ee.Linha]:
    destino = ee.PASTA / "TO" / "indicacoes.csv"
    if forcar or not destino.exists():
        b = baixar_csv()
        if not b.startswith(b"Emenda,") and not b.startswith(b"\xef\xbb\xbfEmenda,"):
            raise RuntimeError("o CSV do Tocantins veio com outro formato")
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(b)
    saida, vistas = [], set()
    for r in ee.ler_csv(destino.read_bytes(), ","):
        m = re.search(r"/(20\d\d)$", r["Emenda"])
        if not m or tuple(r.values()) in vistas:           # uma emenda vem duas vezes, igual
            continue
        vistas.add(tuple(r.values()))
        indicado, prop, obj = float(r["valor_destinado"] or 0), r["proponente"], r["objeto"]
        pix = "TRANSFERENCIA ESPECIAL" in limpo(obj)
        saida.append(ee.Linha("TO", int(m.group(1)), r["parlamentar"], False, cidade(prop, obj, ibge_de), grupo(prop),
                              "Transferência especial" if pix else area(r["orgao"], prop), pix, indicado, min(float(r["total_pago"] or 0), indicado),
                              r["Emenda"], ee.recebedor(prop), ee.finalidade(obj)))
    return saida
