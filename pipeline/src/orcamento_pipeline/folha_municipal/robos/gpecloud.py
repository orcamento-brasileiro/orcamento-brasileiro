"""Robô da GPE Cloud (gpecloud.com.br): prefeituras e Câmaras de Minas, um subdomínio por órgão
(`<órgão>-transparencia.gpecloud.com.br`, ex.: `cmarinos-transparencia`, `pmparaguacu-transparencia`).

O portal é Laravel com Inertia.js (o rodapé do HTML traz as rotas do Ziggy). Os links do PNTP apontam a tela antiga
(`/Servidores/Remuneracao/Detalhamento/960`), que hoje dá 404; a consulta nova é `/servidores/remuneracao`. Sem captcha
nem login:
1. `GET /servidores/remuneracao` devolve o HTML com `data-page` (JSON da página) e a versão do Inertia. Com os
   cabeçalhos `X-Inertia: true` e `X-Inertia-Version`, a mesma rota devolve só o JSON.
2. Filtros: `ano`, `mes` e `q` (busca por trecho do cargo ou do nome; não busca no tipo de admissão). A lista vem de
   15 em 15 (`page`), com nome, cargo, mês, ano, tipo de cálculo (Vencimento, Férias, Adiantamento 13º, Rescisão...),
   tipo de admissão ("Vereador", "Prefeito Municipal", "Vice-Prefeito"...) e líquido. Há também o CPF mascarado,
   a matrícula e a lotação: o robô não guarda nenhum dos três.
3. `GET /servidores/remuneracao/{id}` traz as verbas do cálculo (`itens`: Provento ou Desconto). O bruto é a soma
   dos proventos; proventos menos descontos dá o líquido da lista.

Na Câmara o presidente aparece como "PRESIDENTE" com tipo de admissão "Vereador": o robô lê a lista inteira do mês
(uma Câmara tem 10 a 50 pessoas) e reconhece o eleito pelo tipo de admissão ou pelo cargo. Na prefeitura (centenas
de pessoas por mês) busca só os cargos com PREFEIT e POLITIC.
"""

from __future__ import annotations

import html
import json
import re
import urllib.parse
from datetime import date

from ..comum import Http, Linha, SemConsulta, mandato

EMPRESAS = ("outra:gpecloud.com.br",)
ROTA = "/servidores/remuneracao"
TERMOS_PREFEITURA = ("PREFEIT", "POLITIC")
MESES_VAZIOS = 24      # meses seguidos sem folha antes de desistir (a Câmara de Goiabeira parou em 06/2026)
_SO_13 = re.compile(r"13")   # "Adiantamento 13º", "Pagamento 13º"
MAX_PAGINAS = 40       # por busca (15 linhas cada); uma Câmara cabe em 4


class Sessao(Http):
    """O `comum.Http` (pausa e novas tentativas) falando Inertia: devolve as `props` da página em JSON."""

    def __init__(self, pausa: float = 0.3, tentativas: int = 3, tempo: int = 40):
        super().__init__(pausa, tentativas, tempo)
        self.versao: str | None = None

    def props(self, url: str) -> dict:
        for _ in range(2):
            h = {"Accept": "text/html, application/xhtml+xml"}
            if self.versao:
                h |= {"X-Inertia": "true", "X-Inertia-Version": self.versao, "X-Requested-With": "XMLHttpRequest"}
            st, corpo = self.chamar(url, cabecalhos=h)
            if st == 409:          # o portal mudou de versão: pega a nova no HTML
                self.versao = None
                continue
            if st == 404:
                raise SemConsulta(f"o portal não tem a consulta de remuneração ({url}: 404)")
            if st != 200:
                raise ConnectionError(f"{url}: {st}")
            pagina = ler_pagina(corpo.decode("utf-8", "replace"))
            self.versao = pagina.get("version") or self.versao
            return pagina.get("props") or {}
        raise ConnectionError(f"{url}: a versão do Inertia não se acertou")


def ler_pagina(texto: str) -> dict:
    """O objeto da página Inertia: o JSON puro ou o `data-page` do HTML."""
    t = texto.lstrip()
    if t.startswith("{"):
        return json.loads(t)
    m = re.search(r'data-page="([^"]*)"', texto)
    if not m:
        raise ConnectionError("a resposta não é uma página do portal (sem data-page)")
    return json.loads(html.unescape(m.group(1)))


def base(link: str) -> str:
    u = urllib.parse.urlsplit((link or "").strip())
    if not u.netloc.endswith("gpecloud.com.br"):
        raise SemConsulta(f"link fora da GPE Cloud: {link}")
    return f"https://{u.netloc}"


def _num(v) -> float | None:
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        s = str(v).replace("R$", "").replace(".", "").replace(",", ".").strip()
        try:
            return float(s)
        except ValueError:
            return None


def eleito(r: dict) -> str | None:
    """O mandato pelo tipo de admissão ("Vereador", "Prefeito Municipal", "Vice-Prefeito") ou, sem ele, pelo cargo."""
    return mandato(r.get("tipo_admissao") or "") or mandato(r.get("cargo") or "")


def bruto(itens: list[dict]) -> float | None:
    """A soma dos proventos do cálculo (None se o cálculo veio sem verbas)."""
    prov = [_num(i.get("valor")) for i in itens if re.match(r"(?i)provento", str(i.get("tipo") or ""))]
    prov = [v for v in prov if v is not None]
    return round(sum(prov), 2) if prov else None


class Portal:
    def __init__(self, raiz: str, s: Sessao | None = None):
        self.raiz, self.s = raiz, s or Sessao()
        p = self.s.props(raiz + ROTA)
        if "registros" not in p:
            raise SemConsulta("a consulta de remuneração não tem a lista de servidores")
        self.anos = {int(a) for a in p.get("anos") or [] if str(a).isdigit()}

    def _pagina(self, ano: int, mes: int, q: str | None, pg: int) -> dict:
        filtros = {"ano": ano, "mes": mes} | ({"q": q} if q else {}) | ({"page": pg} if pg > 1 else {})
        return self.s.props(f"{self.raiz}{ROTA}?{urllib.parse.urlencode(filtros)}").get("registros") or {}

    def total(self, ano: int, mes: int) -> int:
        """Quantos cálculos há na folha do mês (0 = não publicado), lendo só a 1ª página."""
        return int(self._pagina(ano, mes, None, 1).get("total") or 0)

    def lista(self, ano: int, mes: int, q: str | None = None) -> tuple[int, list[dict]]:
        """(total, linhas) da lista do mês, filtrada por `q`, com todas as páginas."""
        out, pg = [], 1
        while True:
            r = self._pagina(ano, mes, q, pg)
            dados = r.get("data") or []
            # o filtro tem de ter valido: linhas de outro mês querem dizer que o portal ignorou o mês
            out += [x for x in dados if int(x.get("mes") or 0) == mes and int(x.get("ano") or 0) == ano]
            if pg >= int(r.get("last_page") or 1) or not dados:
                return int(r.get("total") or 0), out
            if pg >= MAX_PAGINAS:
                raise ConnectionError(f"a lista de {mes:02d}/{ano} (busca {q!r}) passa de {MAX_PAGINAS} páginas")
            pg += 1

    def detalhe(self, ident) -> dict:
        return self.s.props(f"{self.raiz}{ROTA}/{ident}")


def _meses_para_tras(hoje: date):
    a, m = hoje.year, hoje.month
    while True:
        yield a, m
        a, m = (a, m - 1) if m > 1 else (a - 1, 12)


def coletar(orgao: dict, meses: int, portal: Portal | None = None, hoje: date | None = None
            ) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados, e o resumo para o estado."""
    raiz = base(orgao["link"])
    p = portal or Portal(raiz)
    hoje = hoje or date.today()
    camara = orgao.get("orgao") == "camara"
    publicados, vazios, cargos = [], 0, set()
    out: list[Linha] = []
    for ano, mes in _meses_para_tras(hoje):
        if len(publicados) >= meses or vazios >= MESES_VAZIOS or (p.anos and ano < min(p.anos)):
            break
        if p.anos and ano not in p.anos:
            vazios += 1
            continue
        if camara:
            total, linhas = p.lista(ano, mes)
        else:
            total, linhas = p.total(ano, mes), []
            if total:
                for termo in TERMOS_PREFEITURA:
                    linhas += p.lista(ano, mes, termo)[1]
        if not total:
            vazios += 1
            continue
        vazios = 0
        linhas = [r for r in linhas if eleito(r)]
        # Dezembro costuma abrir só com o 13º (o subsídio do mês vem depois): o mês entra nas linhas, mas não conta
        # como publicado, para não tirar um mês de subsídio da janela.
        if not linhas or any(not _SO_13.search(r.get("tipo_calc") or "") for r in linhas):
            publicados.append((ano, mes))
        vistos = set()
        for r in linhas:
            m = eleito(r)
            if not m or r.get("id") in vistos:
                continue
            vistos.add(r.get("id"))
            d = p.detalhe(r["id"])
            calc = d.get("calculo") or {}
            cargo = (r.get("cargo") or "").strip()
            cargos.add(cargo)
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="gpecloud", mandato=m,
                nome=(r.get("nome") or "").strip(), cargo=cargo, competencia=f"{ano}-{mes:02d}",
                bruto=bruto(d.get("itens") or []),
                liquido=_num(calc.get("valor_liquido", r.get("valor_liquido"))),
                situacao=(r.get("tipo_calc") or "").strip(), fonte=f"{raiz}{ROTA}?ano={ano}&mes={mes}",
                coletado_em=date.today().isoformat()))
    if not publicados and not out:
        raise SemConsulta("a folha está vazia em todos os meses consultados")
    resumo = {"consulta": raiz + ROTA, "meses_publicados": len(publicados),
              "ultimo_mes": "%d-%02d" % publicados[0] if publicados else "", "cargos": "; ".join(sorted(cargos))}
    return out, resumo
