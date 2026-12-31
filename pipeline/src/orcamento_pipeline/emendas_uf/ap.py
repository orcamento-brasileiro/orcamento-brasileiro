"""Amapá: um CSV por ano, nas pastas públicas do SIGDOC que o portal da transparência indica. Só há até 2024.

O servidor não manda o certificado intermediário (Sectigo DV R36): ele é pego no endereço oficial da própria autoridade
(fontes.contexto_tls_com_intermediario), sem desligar a verificação. O link do arquivo muda se o estado o trocar; por isso
ele é procurado na página do portal a cada leitura.
Não há coluna de cidade nem de quem recebeu: a cidade sai do texto da emenda, quando ele cita uma só.
"""

from __future__ import annotations

import csv
import html
import io
import re
import urllib.parse

from .. import emendas_estaduais as ee
from ..cidade_no_texto import cidade_no_texto
from ..fontes import contexto_tls_com_intermediario

PAGINA = "https://www.transparencia.ap.gov.br/consulta_estatica/6/528/outras-informações/emendas-parlamentares-estaduais"
SIGDOC = "https://sigdoc.ap.gov.br"
INTERMEDIARIO = "http://crt.sectigo.com/SectigoPublicServerAuthenticationCADVR36.crt"
META = {"nome": "Amapá", "fonte": "Portal da Transparência do Amapá: emendas parlamentares estaduais", "url": PAGINA, "pago": True, "pix": False}
NOTA = ("O Amapá só publicou as emendas até 2024. O portal não diz a cidade: ela foi tirada do texto de cada emenda, e as que não "
        "citam uma cidade só ficam no total do estado.")
APELIDOS: dict[str, str] = {}


def tabela(t: str) -> list[dict]:
    """O CSV começa com algumas linhas de título; a tabela é a partir da que começa com "Ano"."""
    linhas = t.splitlines()
    inicio = next(i for i, l in enumerate(linhas) if l.startswith("Ano;"))
    return [{(k or "").strip(): (v or "").strip() for k, v in r.items() if isinstance(v, str)}
            for r in csv.DictReader(io.StringIO("\n".join(linhas[inicio:])), delimiter=";") if (r.get("Ano") or "").strip().isdigit()]


def ler(forcar: bool, ibge_de) -> list[ee.Linha]:
    pasta = ee.PASTA / "AP"
    tls = contexto_tls_com_intermediario(INTERMEDIARIO)

    def pagina(url: str, nome: str) -> str:
        return html.unescape(ee.baixar(url, pasta / nome, True, contexto=tls).decode("utf-8", "replace"))

    portal = pagina(PAGINA, "portal.html")
    pastas = {int(a): u for u, a in re.findall(r'href="([^"]+verPasta\.jsf\?token=\w+)"[^>]*title="Periodo - (\d{4})"', portal)}
    saida = []
    for ano, url in sorted(pastas.items()):
        if ano < ee.PRIMEIRO_ANO:
            continue
        destino = pasta / f"{ano}.csv"
        if forcar or not destino.exists():
            lista = pagina(url, "pasta.html")
            # O item da lista leva à página do arquivo, que tem o link de download.
            for caminho in re.findall(r'href="([^"]*verArquivo\.jsf[^"]*)"', lista):
                arquivo = pagina(urllib.parse.urljoin(SIGDOC, caminho), "arquivo.html")
                link = re.search(r"/public/arquivo/[0-9a-f-]{36}/download", arquivo)
                if link and re.search(r"Emendas Estaduais[^<]*\.csv", arquivo):
                    ee.baixar(SIGDOC + link.group(0), destino, True, contexto=tls)
                    break
        for r in tabela(destino.read_bytes().decode("latin-1")):
            saida.append(ee.Linha("AP", int(r["Ano"]), r["Autor Emenda"], False, cidade_no_texto(r["Objeto"], "AP"), None, ee.area(r["Função"]), False,
                                  ee.numero(r["Valor Previsto"]), ee.numero(r["Despesas do Exercício Pagas"]), "", "", ee.finalidade(r["Objeto"])))
    return saida
