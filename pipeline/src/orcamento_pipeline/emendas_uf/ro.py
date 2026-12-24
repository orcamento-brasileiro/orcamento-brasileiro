"""Rondônia: a exportação da página de emendas do portal da transparência (transparencia.ro.gov.br/emenda).

Um arquivo só, com todos os anos: a página é aberta para pegar o cookie e o código do formulário, como faz o navegador.
Cada linha é uma reserva (pré-empenho). Só contam as que viraram empenho (documento "NE"): com elas, cada deputado fica
perto da mesma cota (R$ 5,8 mi em 2023, R$ 10,6 mi em 2024, R$ 11,9 mi em 2025); somando também as reservas que não
foram adiante, as emendas refeitas contariam duas vezes. O empenhado e o pago só são preenchidos a partir de 2026.
A cidade vem da coluna do portal ou, quando ela só diz "Estado de Rondônia", do texto do empenho.
"""

from __future__ import annotations

import http.cookiejar
import re
import time
import urllib.parse
import urllib.request

from .. import emendas_estaduais as ee
from ..cidade_no_texto import cidade_no_texto
from ..fontes import CONTEXTO_TLS

PAGINA = "https://transparencia.ro.gov.br/emenda"
META = {"nome": "Rondônia", "fonte": "Portal da Transparência de Rondônia: emendas parlamentares do estado", "url": PAGINA,
        "pago": True, "pix": True}
NOTA = ("Rondônia só publica o valor pago a partir de 2026; nos anos anteriores, o valor é o reservado (empenhado) para cada emenda. "
        "Em quase metade delas o portal não diz a cidade: ficam só no total do estado.")
APELIDOS: dict[str, str] = {
    "dra-taissa-sousa": "Dr.. Taíssa Sousa",
}


def exportar(destino) -> bytes:
    for tentativa in range(3):      # o portal às vezes derruba a conexão no meio
        try:
            abrir = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
                                                urllib.request.HTTPSHandler(context=CONTEXTO_TLS))
            abrir.addheaders = [("User-Agent", ee.UA)]
            html = abrir.open(PAGINA, timeout=90).read().decode("utf-8", "replace")
            codigo = re.search(r'name="__RequestVerificationToken"[^>]*value="([^"]+)"', html).group(1)
            dados = urllib.parse.urlencode({"__RequestVerificationToken": codigo, "ContentTypeFile": "1"}).encode()
            b = abrir.open("https://transparencia.ro.gov.br/Emenda/GerarArquivo", dados, timeout=180).read()
            break
        except OSError:
            if tentativa == 2:
                raise
            time.sleep(5 * (tentativa + 1))
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(b)
    return b


def grupo(natureza: str) -> int:
    """Os dígitos 3 e 4 da natureza da despesa: 40 e 41 são repasses a municípios; 50, a entidades."""
    return {"40": 0, "41": 0, "50": 1}.get(natureza[2:4], 2)


def ler(forcar: bool, ibge_de) -> list[ee.Linha]:
    saida = []
    for r in ee.ler_csv(exportar(ee.PASTA / "RO" / "emendas.csv"), ","):
        ano = int(r["Exercicio"] or 0)
        if ano < ee.PRIMEIRO_ANO or r["Cod_documento"][4:6] != "NE":
            continue
        local = re.sub(r"\s*-\s*RO$", "", r["LocalidadeBeneficiada"]).strip()
        ibge = ibge_de(local, "RO") if local and not local.startswith("Estado") else cidade_no_texto(r["Descricao"], "RO")
        pix = r["FormaRepasse"] == "Transferência Especial"
        saida.append(ee.Linha("RO", ano, r["Nome_fonte_detalhada"], False, ibge, 0 if pix else grupo(r["Cod_natureza"]),
                              "Transferência especial" if pix else ee.area(r["Descricao_funcao"]), pix, ee.numero(r["Maior_empenhar"]),
                              ee.numero(r["Pago"]) if ano >= 2026 else None, r["Cod_emenda"] if r["Cod_emenda"][:1].isdigit() else ""))
    return saida
