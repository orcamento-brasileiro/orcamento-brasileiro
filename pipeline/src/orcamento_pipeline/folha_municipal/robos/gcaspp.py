"""Robô do GCASP (gcaspp.com): portais da transparência em GeneXus (.NET) de prefeituras e Câmaras de SP.

O que achamos em 06/12/2026 (Juquitiba, Câmara de Tatuí; e Areiópolis e Câmara de Cajati, que o PNTP marcou como
JL Soft mas usam o mesmo GCASP):
- A página de entrada (`/home`) traz no campo oculto GXState o cadastro do cliente, com as opções da folha:
  `ClienteFolhaFlag`, `ClienteExibeSalarioFlag`, `ClienteExibeSalarioBrutoFlag`, `ClienteExibeSalarioLiquidoFlag`.
- Recursos Humanos > Servidores (`/filtros-recursoshumanos`, depois `/resultado-recursoshumanos`) lista matrícula,
  nome, organograma, função e vínculo; a função "PREFEITO MUNICIPAL" e "VICE PREFEITO MUNIC." aparecem no filtro.
  Os valores (salário bruto, descontos, líquido) só aparecem quando `ClienteExibeSalarioFlag` é verdadeiro:
  Juquitiba e Tatuí desligaram (a tela e o detalhe de cada pessoa não têm valor nenhum); Areiópolis mostra bruto,
  descontos e líquido.
- A "API - Dados Públicos" (`apitransparencia.<domínio>`) só tem organogramas, contratos e receitas: nada de folha.
- O filtro da folha é um componente GeneXus carregado por AJAX: o "Confirmar" é um evento POST
  (`{"MPage":..., "cmpCtx":"W0012", "parms":[...], "hsh":[...], "objClass":"wcrhconsultafiltro", "events":["ENTER"]}`)
  com os hashes de segurança do GeneXus, que grava o filtro na sessão; a página de resultado lê a sessão e pagina de
  5 em 5. Ler isso sem navegador ainda não foi feito.

Por isso o robô hoje só diz por que o órgão fica de fora (`SemConsulta`): sem salário publicado, ou à espera do
leitor do GeneXus. O robô `jlsoft` passa a este os órgãos dele.
"""

from __future__ import annotations

import html
import json
import re
from urllib.parse import urlsplit

from ..comum import SemConsulta
from ._mensal import Sessao

EMPRESAS = ("outra:gcaspp.com",)
EMPRESA = "gcaspp"
FLAGS = ("ClienteNome", "ClienteFolhaFlag", "ClienteExibeSalarioFlag", "ClienteExibeSalarioBrutoFlag",
         "ClienteExibeSalarioLiquidoFlag")


def base(link: str) -> str:
    p = urlsplit((link or "").strip())
    if not p.netloc:
        raise SemConsulta(f"órgão sem endereço: {link!r}")
    return f"https://{p.netloc}"


def ler_cliente(pagina: str) -> dict:
    """As opções do cliente no GXState da página (`ClienteExibeSalarioFlag`...)."""
    p = html.unescape(pagina or "").replace('\\"', '"')
    if "GCASP" not in p and "GXState" not in p:
        raise SemConsulta("a página não é um portal GCASP")
    out = {}
    for campo in FLAGS:
        m = re.search(r'"%s"\s*:\s*("(?:[^"\\]|\\.)*"|true|false)' % campo, p)
        if m:
            out[campo] = json.loads(m.group(1))
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple:
    s = s or Sessao(tempo=60)
    raiz = base(orgao["link"])
    cliente = ler_cliente(s.texto(raiz + "/home"))
    nome = cliente.get("ClienteNome") or raiz
    if cliente.get("ClienteFolhaFlag") is False:
        raise SemConsulta(f"o portal GCASP ({raiz}, {nome}) não publica a folha")
    if not cliente.get("ClienteExibeSalarioFlag"):
        raise SemConsulta(f"o portal GCASP ({raiz}, {nome}) lista os servidores sem nenhum valor: a opção de "
                          "mostrar o salário está desligada")
    raise SemConsulta(f"o portal GCASP ({raiz}, {nome}) mostra o salário só numa tela GeneXus com eventos AJAX "
                      "assinados (filtro gravado na sessão); ainda não há leitor para ela")
