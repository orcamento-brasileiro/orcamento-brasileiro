"""Robô da JL Soft (jlsoft.com.br): Areiópolis (prefeitura) e Câmara de Cajati, em SP.

A JL Soft faz o sistema de folha (o holerite do servidor fica em `portalrh.jlsoft.com.br/<órgão>`, com login), mas a
folha aberta ao público não está num portal dela: os dois órgãos publicam no portal GCASP (GeneXus), o mesmo de
Juquitiba e da Câmara de Tatuí:
- Areiópolis: o próprio link (`transparencia.areiopolis.sp.gov.br`) é o GCASP;
- Cajati: o link é a página "Organograma do Quadro de Servidores" do site da Câmara, que leva a
  "Transparência em tempo real" (`transparencia.camaracajati.sp.gov.br`), o GCASP.

O robô acha o GCASP (o link, ou um endereço `transparencia.*` citado na página do link) e passa o órgão ao robô
`gcasp` (o leitor do CSV da consulta de servidores, feito em outro ramo), com as linhas saindo com
`empresa="jlsoft"`. Enquanto esse robô não estiver no código, passa ao `gcaspp`, que só diz por que o órgão fica de
fora (a tela com o salário ainda sem leitor).
"""

from __future__ import annotations

import dataclasses
import importlib
from urllib.parse import urlsplit

from ..comum import SemConsulta
from . import gcaspp
from ._mensal import DO_ORGAO, Sessao
from ._repasse import links

EMPRESAS = ("outra:jlsoft.com.br",)
EMPRESA = "jlsoft"


def candidatos(link: str, pagina: str) -> list[str]:
    """O link e os endereços `transparencia.*` de outro servidor citados na página dele."""
    host = urlsplit(link).netloc
    out = [link]
    for u in links(pagina, link):
        h = urlsplit(u).netloc
        if h and h != host and h.startswith("transparencia.") and f"https://{h}" not in out:
            out.append(f"https://{h}")
    return out


def leitor_gcasp():
    """O `coletar` do robô `gcasp` (leitor do CSV), se ele existir neste código."""
    try:
        return importlib.import_module(f"{__package__}.gcasp").coletar
    except ImportError:
        return None


def coletar(orgao: dict, meses: int, s: Sessao | None = None, gcasp=None) -> tuple:
    s = s or Sessao(tempo=60)
    gcasp = gcasp if gcasp is not None else leitor_gcasp()
    link = orgao["link"] if "://" in orgao["link"] else "https://" + orgao["link"]
    try:
        pagina = s.texto(link)
    except ConnectionError:
        pagina = ""
    motivo = ""
    for url in candidatos(link, pagina):
        try:
            cliente = gcaspp.ler_cliente(s.texto(gcaspp.base(url) + "/home"))
            if gcasp and cliente.get("ClienteExibeSalarioFlag"):
                linhas, resumo = gcasp({**orgao, "link": url}, meses)
                quero = DO_ORGAO[orgao["orgao"]]
                linhas = [dataclasses.replace(x, empresa=EMPRESA) for x in linhas if x.mandato in quero]
                return linhas, {**resumo, "consulta": f"GCASP ({url}): {resumo.get('consulta', '')}"}
            return gcaspp.coletar({**orgao, "link": url}, meses, s)
        except ConnectionError as e:
            motivo = str(e)
        except SemConsulta as e:
            motivo = str(e)
            if "não é um portal GCASP" not in motivo:
                raise SemConsulta(f"JL Soft: a folha pública está no GCASP; {motivo}") from None
    raise SemConsulta(f"o site não leva a um portal com a folha ({motivo or link})")
