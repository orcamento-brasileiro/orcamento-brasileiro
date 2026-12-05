"""Robô da JP Sistemas (jpsistemasal.com.br): portais de Câmaras e prefeituras de Alagoas.

O portal é um site Next.js por órgão. Os links antigos do PNTP (`.../gestao-de-pessoal/folha-de-pagamento/busca?...`,
às vezes num domínio .leg.br antigo) redirecionam para o novo, `<site>/recursos-humanos/folha-de-pagamento`, que
aceita na URL `ano`, `mes` (1 a 12), `cargo` (trecho do nome do cargo) e `page` (10 registros por página). A página
vem pronta do servidor, com os registros em JSON dentro do "flight" do React (`self.__next_f.push([1, "..."])`):
`{"id_folha_pagamento", "ano", "mes", "mes_n", "nome", "cpf", "cargo", "vinculo", "valor_bruto", "valor_liquido"...}`.
Sem captcha nem login.

A busca é por cargo (comum.BUSCA_CARGOS), sem ano nem mês: a lista vem do mês mais novo para o mais velho, e as
páginas são lidas até passar dos `meses` meses a partir do último publicado. `mes_n` 13 é o 13º salário e fica de fora.
Sob carga o portal às vezes devolve uma página vazia, mesmo a primeira (ver `buscar`): a página errada é pedida de
novo e, se continuar errada, vira erro.

O registro traz CPF mascarado, matrícula e data de admissão; nada disso é guardado: de cada registro só se leem
nome, cargo, vínculo, ano, mês, bruto e líquido (`registros`).

Atalaia está no orgaos.csv como "outra:vercel.app"; onze prefeituras de Alagoas que estavam como "site-proprio"
(Cacimbinhas, Coruripe, Viçosa...) passaram a "jp-sistemas" pelo correcoes.csv em 05/12/2026.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from ..comum import BUSCA_CARGOS, UA, Http, Linha, SemConsulta, mandato

EMPRESAS = ("jp-sistemas", "outra:vercel.app")   # valores da coluna `empresa` do orgaos.csv
CAMINHO = "/recursos-humanos/folha-de-pagamento"
MAX_PAGINAS = 60   # por cargo buscado; 12 meses de uma Câmara com 15 vereadores são ~18 páginas

_FLIGHT = re.compile(r'self\.__next_f\.push\(\[1,"((?:[^"\\]|\\.)*)"\]\)')
_NENHUM = "Nenhum resultado encontrado"
_TOTAL = re.compile(r"Mostrando\s+de\s+\d+\s+até\s+\d+\s+de\s+(\d+)\s+registros")
_MESES = ["JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
          "NOVEMBRO", "DEZEMBRO"]


class Jp:
    def __init__(self, http: Http | None = None, tempo: int = 60):
        self.http = http or Http(pausa=0.5)
        self.tempo = tempo

    def endereco(self, link: str) -> str:
        """O endereço final do link, depois dos redirecionamentos (302 do domínio antigo, 308 para o caminho novo)."""
        erro = None
        for _ in range(2):
            try:
                req = urllib.request.Request(link, headers={"User-Agent": UA, "Accept": "text/html,*/*"})
                with urllib.request.urlopen(req, timeout=self.tempo) as r:
                    return r.geturl()
            except urllib.error.HTTPError as e:
                if e.code < 500:
                    raise ConnectionError(f"{link}: {e.code}") from e
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                erro = e
        raise ConnectionError(f"{link}: {erro}")

    def pagina(self, url: str) -> str:
        st, corpo = self.http.chamar(url, cabecalhos={"Accept": "text/html,*/*"})
        if st >= 400:
            raise ConnectionError(f"JP Sistemas {url}: {st}")
        return corpo.decode("utf-8", "replace")


def _num(v) -> float | None:
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        s = str(v).replace("R$", "").strip().replace(".", "").replace(",", ".")
        try:
            return float(s)
        except ValueError:
            return None


def _mes(r: dict) -> int | None:
    try:
        return int(r.get("mes_n"))
    except (TypeError, ValueError):
        nome = re.sub(r"[^A-Z]", "", str(r.get("mes") or "").upper().replace("Ç", "C"))
        return _MESES.index(nome) + 1 if nome in _MESES else None


def registros(html: str) -> list[dict]:
    """Os registros da folha que vêm no flight da página, só com os campos que o robô guarda (sem CPF etc.)."""
    try:
        flight = "".join(json.loads(f'"{m}"') for m in _FLIGHT.findall(html or ""))
    except ValueError:
        return []
    dec, out, vistos = json.JSONDecoder(), [], set()
    for m in re.finditer(r'\{"id_folha_pagamento"\s*:', flight):
        try:
            o, _ = dec.raw_decode(flight, m.start())
        except ValueError:
            continue
        rid = o.get("id_folha_pagamento")
        if rid in vistos:
            continue
        vistos.add(rid)
        try:
            ano = int(str(o.get("ano") or "").strip())
        except ValueError:
            continue
        out.append({"id": rid, "ano": ano, "mes": _mes(o), "nome": str(o.get("nome") or "").strip(),
                    "cargo": str(o.get("cargo") or "").strip(), "vinculo": str(o.get("vinculo") or "").strip(),
                    "bruto": _num(o.get("valor_bruto")), "liquido": _num(o.get("valor_liquido"))})
    return out


def total(html: str) -> int | None:
    """O total da busca, do "Mostrando de 1 até 10 de 42 registros" da página (None se não houver)."""
    m = _TOTAL.search(html or "")
    return int(m.group(1)) if m else None


def _antes(ano: int, mes: int, n: int) -> tuple[int, int]:
    i = ano * 12 + (mes - 1) - n
    return i // 12, i % 12 + 1


def buscar(jp: Jp, url: str, esperado: int | None = None, tentativas: int = 3) -> tuple[list[dict], str]:
    """Os registros de uma página da busca, conferidos.

    Sob carga o portal às vezes devolve a página sem registros e sem o aviso "Nenhum resultado encontrado!" (que só
    aparece quando a busca de fato não achou nada), ou com menos registros do que o total da busca diz. A página é
    pedida de novo e, se continuar errada, vira erro: melhor "erro" no estado do que eleitos ou meses faltando sem aviso.
    """
    for _ in range(tentativas):
        pag = jp.pagina(url)
        regs = registros(pag)
        if (regs or _NENHUM in pag) and (esperado is None or len(regs) == esperado):
            return regs, pag
    raise ConnectionError(f"{url}: a página veio com {len(regs)} registros"
                          + (f", esperados {esperado}" if esperado is not None else " e sem o aviso de busca vazia"))


def base_da_consulta(jp: Jp, link: str) -> str:
    """`https://<site>/recursos-humanos/folha-de-pagamento`, a partir do link do PNTP (seguindo os redirecionamentos)."""
    link = (link or "").strip()
    if link and not link.lower().startswith("http"):
        link = "https://" + link
    final = urllib.parse.urlsplit(jp.endereco(link))
    if "folha-de-pagamento" not in final.path:
        raise SemConsulta(f"o link {link} não leva à folha de pagamento do portal da JP Sistemas ({final.geturl()})")
    return f"{final.scheme}://{final.netloc}{CAMINHO}"


def coletar(orgao: dict, meses: int, jp: Jp | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    jp = jp or Jp()
    base = base_da_consulta(jp, orgao.get("link"))
    resumo = {"consulta": base, "ultimo_mes": "", "meses_publicados": 0, "cargos": ""}

    achados: dict = {}          # id do registro -> (registro, termo da busca)
    ultimo: tuple[int, int] | None = None
    for termo in BUSCA_CARGOS:
        tamanho, n_total = None, None
        for p in range(1, MAX_PAGINAS + 1):
            url = f"{base}?" + urllib.parse.urlencode({"cargo": termo, "page": p})
            esperado = None if n_total is None else max(0, min(tamanho, n_total - (p - 1) * tamanho))
            regs, pag = buscar(jp, url, esperado)
            if not regs:
                break
            if p == 1:
                tamanho, n_total = len(regs), total(pag)
            for r in regs:
                achados.setdefault(r["id"], (r, termo))
                if r["mes"] and 1 <= r["mes"] <= 12 and mandato(r["cargo"]):
                    ultimo = max(ultimo or (0, 0), (r["ano"], r["mes"]))
            if len(regs) < tamanho:
                break
            # a lista vem do mais novo para o mais velho: página toda antes da janela, acabou
            if ultimo and all((r["ano"], r["mes"] or 0) < _antes(*ultimo, meses - 1) for r in regs):
                break
    if not ultimo:
        return [], resumo

    corte = _antes(*ultimo, meses - 1)
    hoje = date.today().isoformat()
    out, cargos, publicados = [], set(), set()
    for r, termo in achados.values():
        mand = mandato(r["cargo"])
        mes = (r["ano"], r["mes"] or 0)
        if not mand or not r["mes"] or r["mes"] > 12 or not (corte <= mes <= ultimo):
            continue
        cargos.add(r["cargo"])
        publicados.add(mes)
        fonte = f"{base}?" + urllib.parse.urlencode({"ano": r["ano"], "mes": r["mes"], "cargo": termo})
        out.append(Linha(
            ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"], municipio=orgao["municipio"],
            orgao=orgao["orgao"], empresa="jp-sistemas", mandato=mand, nome=r["nome"], cargo=r["cargo"],
            competencia=f"{r['ano']}-{r['mes']:02d}", bruto=r["bruto"], liquido=r["liquido"],
            situacao=r["vinculo"], fonte=fonte, coletado_em=hoje))
    out.sort(key=lambda x: (x.competencia, x.nome), reverse=True)
    resumo.update(ultimo_mes=f"{ultimo[0]}-{ultimo[1]:02d}", meses_publicados=len(publicados),
                  cargos="; ".join(sorted(cargos)))
    return out, resumo
