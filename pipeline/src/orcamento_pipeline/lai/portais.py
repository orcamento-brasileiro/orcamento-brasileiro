"""Respostas que só aparecem no site do órgão, sem e-mail. Hoje: o TCE-RS, que publica o andamento e a resposta de cada
pedido na página pública do processo (Oracle APEX, `f?p=20000:47`, que redireciona para a 48), com "Andamentos" (data,
setor, situação), "Resposta" e "Anexos". A negativa de 07/12/2026 só apareceu ali.

Para cada pedido do registro com página conhecida e protocolo, lê a página e conta o que mudou desde a última leitura:
andamento novo, resposta preenchida ou alterada, anexo novo. Anota no pedido como a caixa de e-mail anota (sem mudar a
situação), menos nos pedidos já "respondido", que ficam como estão. Os anexos não são baixados: só se diz que há.

O que já foi visto fica em ~/.config/orcamento-br/lai-portais.json.
"""

from __future__ import annotations

import html
import json
import re
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from http.cookiejar import CookieJar
from html.parser import HTMLParser
from pathlib import Path
from typing import Callable

from ..fontes import CONTEXTO_TLS
from . import registro

VISTOS = Path.home() / ".config" / "orcamento-br" / "lai-portais.json"
AGENTE = "orcamento-br-lai/1.0 (acompanhamento de pedido de acesso a informacao)"


@dataclass
class Processo:
    andamentos: list[tuple[str, str, str]] = field(default_factory=list)   # (data, setor, situação), mais novo primeiro
    resposta: str = ""
    anexos: list[tuple[str, str]] = field(default_factory=list)            # (arquivo, anexado em)


class PaginaMudou(Exception):
    """A página não tem a forma esperada (o site mudou ou devolveu outra coisa)."""


def url_tcers(protocolo: str) -> str:
    """028860-0299/26-7 -> ...P47_NR_PROCESSO:288600299267 (só os dígitos, sem o zero da frente)."""
    numero = re.sub(r"\D", "", protocolo).lstrip("0")
    if not numero:
        raise ValueError(f"protocolo sem número: {protocolo!r}")
    return f"https://portal.tce.rs.gov.br/aplicprod/f?p=20000:47:0:::RP,47:P47_NR_PROCESSO:{numero}"


class _Leitor(HTMLParser):
    """Junta as células das tabelas que o APEX marca com `headers=` e o texto do campo P48_DOC_RESPOSTA."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.titulos: list[str] = []
        self.secao = ""
        self._h2 = False
        self.linhas: dict[str, list[dict[str, str]]] = {}
        self._linha: dict[str, str] | None = None
        self._celula: str | None = None
        self._texto: list[str] = []
        self._resposta = False
        self._prof_resposta = 0
        self.resposta: list[str] = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "h2":
            self._h2, self._texto = True, []
        elif tag == "tr":
            self._linha = {}
        elif tag == "td" and self._linha is not None and a.get("headers"):
            self._celula, self._texto = a["headers"], []
        elif tag == "span" and a.get("id") == "P48_DOC_RESPOSTA":
            self._resposta, self._prof_resposta = True, 1
        elif self._resposta:
            if tag == "br":
                self.resposta.append("\n")
            elif tag == "span":
                self._prof_resposta += 1

    def handle_startendtag(self, tag, attrs):
        if tag == "br" and self._resposta:
            self.resposta.append("\n")
        elif tag != "br":
            self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if tag == "h2" and self._h2:
            self._h2 = False
            self.secao = " ".join("".join(self._texto).split())
            self.titulos.append(self.secao)
        elif tag == "td" and self._celula is not None and self._linha is not None:
            self._linha[self._celula] = " ".join("".join(self._texto).split())
            self._celula = None
        elif tag == "tr" and self._linha:
            self.linhas.setdefault(self.secao, []).append(self._linha)
            self._linha = None
        elif tag == "span" and self._resposta:
            self._prof_resposta -= 1
            if self._prof_resposta == 0:
                self._resposta = False

    def handle_data(self, data):
        if self._resposta:
            self.resposta.append(data)
        if self._h2 or self._celula is not None:
            self._texto.append(data)


def ler_tcers(pagina: str) -> Processo:
    leitor = _Leitor()
    leitor.feed(pagina)
    leitor.close()
    if "Andamentos" not in leitor.titulos:
        raise PaginaMudou("a página do processo não tem a seção \"Andamentos\"")
    andamentos = [(l.get("DT_RECEB", ""), l.get("NOME", ""), l.get("DS_SITUACAO", ""))
                  for l in leitor.linhas.get("Andamentos", []) if l.get("DT_RECEB")]
    anexos = [(l.get("FILENAME", ""), l.get("LAST_UPDATE", ""))
              for l in leitor.linhas.get("Anexos", []) if l.get("FILENAME")]
    linhas = [" ".join(html.unescape(l).split()) for l in "".join(leitor.resposta).split("\n")]
    resposta = re.sub(r"\n{3,}", "\n\n", "\n".join(linhas)).strip()
    return Processo(andamentos, resposta, anexos)


@dataclass(frozen=True)
class Portal:
    url: Callable[[str], str]
    ler: Callable[[str], Processo]


PORTAIS = {"TCE-RS": Portal(url_tcers, ler_tcers)}


def baixar(url: str) -> str:
    # O APEX põe a sessão num cookie no redirecionamento da página 47 para a 48.
    abrir = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()),
                                        urllib.request.HTTPSHandler(context=CONTEXTO_TLS))
    req = urllib.request.Request(url, headers={"User-Agent": AGENTE})
    with abrir.open(req, timeout=60) as r:
        return r.read().decode(r.headers.get_content_charset() or "utf-8", errors="replace")


def novidades(antes: dict | None, agora: Processo) -> list[str]:
    """O que apareceu desde a última leitura, em frases curtas. `antes` None: nunca lido, tudo é novo."""
    antes = antes or {}
    vistos = {tuple(a) for a in antes.get("andamentos", [])}
    frases = [f"andamento de {d}: \"{sit}\" ({setor})" for d, setor, sit in reversed(agora.andamentos)
              if (d, setor, sit) not in vistos]
    if agora.resposta and agora.resposta != antes.get("resposta", ""):
        inicio = " ".join(agora.resposta.split())
        frases.append(("resposta mudou" if antes.get("resposta") else "resposta publicada")
                      + f": \"{inicio[:160]}{'…' if len(inicio) > 160 else ''}\"")
    anexos_vistos = {tuple(a) for a in antes.get("anexos", [])}
    novos = [a for a in agora.anexos if a not in anexos_vistos]
    if novos:
        nomes = ", ".join(f"{nome} ({data})" if data else nome for nome, data in novos)
        frases.append(f"{len(novos)} anexo(s) novo(s), não baixado(s): {nomes}")
    return frases


def verificar(anotar: bool = True, buscar: Callable[[str], str] = baixar,
              arquivo: Path = registro.ARQUIVO, vistos_em: Path = VISTOS) -> list[str]:
    linhas = registro.ler(arquivo)
    vistos = json.loads(vistos_em.read_text()) if vistos_em.exists() else {}
    relato, mudou = [], False
    for r in linhas:
        portal = PORTAIS.get(r["orgao"])
        if not portal or not r["protocolo"].strip():
            continue
        url = portal.url(r["protocolo"])
        try:
            agora = portal.ler(buscar(url))
        except PaginaMudou as e:
            relato.append(f"{r['orgao']}: não consegui ler a página do processo {r['protocolo']} ({e}); conferir à mão: {url}")
            continue
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            print(f"{r['orgao']}: o portal não respondeu ({e}); fica para a próxima.", file=sys.stderr)
            continue
        chave = f"{r['orgao']} {r['protocolo']}"
        frases = novidades(vistos.get(chave), agora)
        if frases:
            relato.append(f"{r['orgao']}: no portal, {'; '.join(frases)} (ver: {url}).")
            if r["situacao"] != "respondido":
                datas = [d for d, _, _ in agora.andamentos] or [""]
                nota = f"{datas[0][:5]}: no portal, " + "; ".join(frases)
                r["obs"] = (r["obs"] + "; " if r["obs"] else "") + nota
                mudou = True
        vistos[chave] = {"andamentos": agora.andamentos, "resposta": agora.resposta, "anexos": agora.anexos}
    if anotar:
        if mudou:
            registro.gravar(linhas, arquivo)
        vistos_em.parent.mkdir(parents=True, exist_ok=True)
        vistos_em.write_text(json.dumps(vistos, ensure_ascii=False, indent=1))
    return relato or ["Nada novo nos portais."]
