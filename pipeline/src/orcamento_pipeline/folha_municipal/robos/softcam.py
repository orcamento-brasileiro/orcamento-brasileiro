"""Robô da Softcam (softcam.com.br): sites de Câmaras em SC, RS, CE e SP.

A Softcam faz só o site da Câmara (notícias, pautas, publicações em PDF). O item "Transparência" do menu é
`<site>/transparencia`, uma página de uma linha que redireciona (`<meta http-equiv="refresh" ... url=...>`) para o
portal de outra empresa, de onde vem a folha. Por isso o robô lê esse redirecionamento e passa a coleta ao robô do
sistema de destino, com o endereço que o site dá:

- Betha (`transparencia.betha.cloud/#/<portal>`): `robos/betha.py`;
- Abase (`transparencia.abase.com.br/home/<código>`): `robos/abase.py`;
- Sinsoft (`sistema.sinsoft.com.br/portal.<órgão>/`): `robos/sinsoft.py`;
- SCPI da Fiorilli hospedado pela MS Gestão Pública (`<cidade>.msgestaopublica.app.br`): `robos/fassil.py`;
- e-cidade da DBSeller (o portal da prefeitura, com a Câmara como "instituição"; achado em Maquiné): lido aqui,
  sem captcha (a página só pede o reCAPTCHA quando traz `data-sitekey`, e não traz):
  * `GET /folha_pagamentos` lista as instituições (prefeitura, Câmara, RPPS);
  * `GET /folha_pagamentos/getAnos/<inst>` e `getMeses/<ano>/<inst>` dão os meses publicados (JSON);
  * `POST /folha_pagamentos/pesquisar` (formulário do jqGrid: instituicao, ano, mes, rows, page...) devolve a folha
    do mês em JSON: id, nome, cargo, lotação, vínculo e `totalBruto`. O filtro de cargo do portal não funciona
    (resposta vazia), então o robô pede o mês inteiro (a Câmara tem ~17 pessoas) e fica com os eleitos;
  * `GET /folha_pagamentos/view/<id>` (um id por pessoa e mês) mostra a folha "Salário" com "Total Bruto" e
    "Total Descontos"; o líquido é a diferença. Só a folha "Salário" entra (13º e outras ficam de fora).
  O presidente da Câmara aparece com o cargo "PRESIDENTE" e lotação "CAMARA MUNICIPAL - VEREADORES" (vínculo
  "AGENTE POLITICO"): conta como vereador.

Ficam `sem-consulta`, com o motivo:
- Atende.Net da IPM (`<órgão>.atende.net`, 6 Câmaras de SC): esse portal é do robô do IPM, que este robô não chama;
- SICONT da JBS Sistemas (Brejo Santo/CE): o portal só tem os totais da folha e a lista de servidores, sem valor
  por pessoa;
- GCASP (Iporanga/SP, o portal da prefeitura com a Câmara como órgão): página GeneXus, e a "API Consultas Públicas"
  dele não tem folha;
- qualquer outro destino.

O CPF (que o e-cidade manda mascarado na lista e na página de cada pessoa) nunca é lido: das linhas só se tiram
id, nome, cargo, lotação, vínculo e valores. As linhas saem com `empresa="softcam"`.
"""

from __future__ import annotations

import dataclasses
import html
import json
import re
from datetime import date
from urllib.parse import urljoin, urlsplit

from ..comum import Linha, SemConsulta, mandato, sem_acento
from . import abase, betha, fassil, sinsoft
from ._mensal import DO_ORGAO, Sessao, num

EMPRESAS = ("outra:softcam.com.br",)
EMPRESA = "softcam"
_REFRESH = re.compile(r"""<meta[^>]+http-equiv=["']?refresh["']?[^>]*content=["'][^"']*?url=([^"'>\s]+)""", re.I)


# --- 1. Para onde o site manda -------------------------------------------------------------------------------------

def site(orgao: dict) -> str:
    """https://<host> do site da Câmara (coluna `site`, ou o link quando ela está vazia)."""
    for u in (orgao.get("site"), orgao.get("link")):
        p = urlsplit((u or "").strip())
        if p.netloc:
            return f"https://{p.netloc}"
    raise SemConsulta(f"órgão sem endereço: {orgao.get('link')!r}")


def destino_da_pagina(pagina: str, base: str) -> str | None:
    m = _REFRESH.search(pagina or "")
    return urljoin(base + "/", html.unescape(m.group(1)).strip()) if m else None


def destino(base: str, s: Sessao) -> str:
    """O endereço do portal da transparência para onde `<site>/transparencia` redireciona."""
    st, _, corpo = s.pedir(base + "/transparencia")
    if st >= 400:
        raise ConnectionError(f"{base}/transparencia: {st}")
    pagina = corpo.decode("utf-8", "replace")
    if "lsrecaptcha" in pagina or "grecaptcha.execute" in pagina:
        raise SemConsulta(f"{base} abre com verificação anti-robô (\"Bot Verification\", reCAPTCHA); precisa de navegador real + CapSolver")
    url = destino_da_pagina(pagina, base)
    if not url:
        raise SemConsulta(f"{base}/transparencia não leva a um portal da transparência")
    return url


def sistema(url: str, pagina: str = "") -> str:
    """Qual sistema está no destino: pelo endereço e, se não der, pela página."""
    host = urlsplit(url).netloc.lower()
    if host == "transparencia.betha.cloud":
        return "betha"
    if host.endswith("abase.com.br"):
        return "abase"
    if host.endswith("sinsoft.com.br"):
        return "sinsoft"
    if host.endswith("msgestaopublica.app.br"):
        return "fassil"
    if host.endswith("atende.net"):
        return "ipm"
    if host.endswith("jbssistemasweb.com.br"):
        return "jbs"
    if "dbseller.com.br" in pagina:
        return "dbseller"
    if "GCASP" in pagina:
        return "gcasp"
    return ""


# --- 2. e-cidade da DBSeller ---------------------------------------------------------------------------------------

_CAMARA = re.compile(r"CAMARA|LEGISLATIV|VEREADORES")
_PREFEITURA = re.compile(r"PREFEITURA|MUNICIPIO DE")


class DBSeller:
    def __init__(self, base: str, s: Sessao):
        self.base, self.s = base.rstrip("/"), s

    def pagina(self, caminho: str) -> str:
        st, _, corpo = self.s.pedir(f"{self.base}/{caminho}")
        if st >= 400:
            raise ConnectionError(f"{self.base}/{caminho}: {st}")
        return corpo.decode("utf-8", "replace")

    def json(self, caminho: str, form: dict | None = None):
        st, _, corpo = self.s.pedir(f"{self.base}/{caminho}", form,
                                    cabecalhos={"X-Requested-With": "XMLHttpRequest"})
        if st >= 400:
            raise ConnectionError(f"{self.base}/{caminho}: {st}")
        try:
            return json.loads(corpo or b"null")
        except ValueError:
            return None

    def instituicoes(self) -> list[tuple[str, str]]:
        p = self.pagina("folha_pagamentos")
        m = re.search(r'<select[^>]*id="FiltroInstituicao"[^>]*>(.*?)</select>', p, re.S)
        if not m:
            raise SemConsulta(f"{self.base}/folha_pagamentos não tem a consulta da folha do e-cidade")
        return [(v, html.unescape(t).strip()) for v, t in re.findall(r'<option value="([^"]+)"[^>]*>([^<]*)', m.group(1))]

    def meses(self, inst: str) -> list[tuple[int, int]]:
        out = []
        for ano in (self.json(f"folha_pagamentos/getAnos/{inst}") or {}):
            if str(ano).isdigit() and int(ano) <= date.today().year:
                out += [(int(ano), int(m)) for m in (self.json(f"folha_pagamentos/getMeses/{ano}/{inst}") or {})
                        if str(m).isdigit()]
        return sorted(out, reverse=True)

    def folha(self, inst: str, ano: int, mes: int) -> list[dict]:
        """As linhas do mês, só com id, nome, cargo, lotação, vínculo e bruto (o CPF da resposta não é lido)."""
        out, pagina = [], 1
        while True:
            r = self.json("folha_pagamentos/pesquisar", {
                "instituicao": inst, "ano": ano, "mes": mes, "demitidos": 0, "cargo": "", "lotacao": "",
                "vinculo": "", "matricula": "", "nome": "", "_search": "false", "rows": 100, "page": pagina,
                "sidx": "Servidor.nome", "sord": "asc"}) or {}
            for x in r.get("rows") or []:
                out.append({"id": str(x.get("id") or ""), "nome": x.get("nome") or "", "cargo": x.get("cargo") or "",
                            "lotacao": x.get("lotacao") or "", "vinculo": x.get("vinculo") or "",
                            "bruto": x.get("totalBruto")})
            if pagina >= int(r.get("total") or 0):
                return out
            pagina += 1

    def valores(self, id_: str) -> tuple[float | None, float | None]:
        """(bruto, descontos) da folha "Salário" da pessoa no mês."""
        return valores_da_pagina(self.pagina(f"folha_pagamentos/view/{id_}"))


def valores_da_pagina(p: str) -> tuple[float | None, float | None]:
    m = re.search(r"""<div class=['"]tipo-folha salario['"]>(.*?)(?=<div class=['"]tipo-folha |$)""", p, re.S)
    if not m:
        return None, None
    bloco = m.group(1)

    def total(rotulo: str) -> float | None:
        t = re.search(rotulo + r"\s*</strong>\s*</td>\s*<td[^>]*>\s*</td>\s*<td[^>]*>\s*<strong>\s*([\d.,-]+)", bloco)
        return num(t.group(1)) if t else None

    return total("Total Bruto"), total("Total Descontos")


def mandato_dbseller(r: dict, orgao: str) -> str | None:
    m = mandato(r["cargo"])
    if m:
        return m
    # o presidente da Câmara vem só como "PRESIDENTE", lotado entre os vereadores
    if orgao == "camara" and sem_acento(r["cargo"]).strip() == "PRESIDENTE" and (
            "VEREAD" in sem_acento(r["lotacao"]) or "AGENTE POLITIC" in sem_acento(r["vinculo"])):
        return "vereador"
    return None


def coletar_dbseller(orgao: dict, meses: int, base: str, s: Sessao) -> tuple[list[Linha], dict]:
    d = DBSeller(base, s)
    quer = _CAMARA if orgao["orgao"] == "camara" else _PREFEITURA
    inst = [(v, n) for v, n in d.instituicoes() if quer.search(sem_acento(n))]
    if not inst:
        raise SemConsulta(f"o e-cidade ({base}) não tem a {orgao['orgao']} entre as instituições da folha")
    inst_id, inst_nome = inst[0]
    quero = DO_ORGAO[orgao["orgao"]]
    fonte = f"{d.base}/folha_pagamentos"
    hoje = date.today().isoformat()
    out, publicados, cargos = [], [], set()
    for ano, mes in d.meses(inst_id):
        if len(publicados) >= meses:
            break
        regs = d.folha(inst_id, ano, mes)
        if not regs:
            continue
        publicados.append((ano, mes))
        for r in regs:
            m = mandato_dbseller(r, orgao["orgao"])
            if m not in quero:
                continue
            bruto, descontos = d.valores(r["id"]) if r["id"] else (None, None)
            if bruto is None:
                bruto, descontos = num(r["bruto"]), None
            liquido = round(bruto - descontos, 2) if bruto is not None and descontos is not None else None
            cargo = re.sub(r"\s+", " ", r["cargo"]).strip()
            cargos.add(cargo)
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"], municipio=orgao["municipio"],
                orgao=orgao["orgao"], empresa=EMPRESA, mandato=m, nome=re.sub(r"\s+", " ", r["nome"]).strip(),
                cargo=cargo, competencia=f"{ano}-{mes:02d}", bruto=bruto, liquido=liquido, situacao="",
                fonte=fonte, coletado_em=hoje))
    if not publicados:
        raise SemConsulta(f"o e-cidade ({base}) não tem folha publicada de {inst_nome}")
    return out, {"consulta": f"e-cidade DBSeller: {fonte} ({inst_nome})",
                 "ultimo_mes": "%d-%02d" % publicados[0], "meses_publicados": len(publicados),
                 "cargos": "; ".join(sorted(cargos))}


# --- 3. O robô ----------------------------------------------------------------------------------------------------

ROBOS = {"betha": betha.coletar, "abase": abase.coletar, "sinsoft": sinsoft.coletar, "fassil": fassil.coletar}
NOMES = {"betha": "Betha", "abase": "Abase", "sinsoft": "Sinsoft", "fassil": "SCPI da Fiorilli (MS Gestão Pública)"}


def coletar(orgao: dict, meses: int, s: Sessao | None = None, robos: dict | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados, pelo sistema para onde o site da Softcam manda."""
    s = s or Sessao()
    robos = robos or ROBOS
    base = site(orgao)
    url = destino(base, s)
    host = urlsplit(url).netloc
    qual = sistema(url)
    if not qual:  # o endereço não diz: olha a página de entrada (seguindo um refresh) e a da folha do e-cidade
        for caminho in ("", "", "folha_pagamentos"):
            try:
                st, _, corpo = s.pedir(urljoin(url, caminho) if caminho else url)
            except ConnectionError:
                continue
            pagina = corpo.decode("utf-8", "replace") if st < 400 else ""
            qual = sistema(url, pagina)
            if qual:
                break
            if not caminho:
                url = destino_da_pagina(pagina, url) or url
    if qual in robos:
        try:
            linhas, resumo = robos[qual]({**orgao, "link": url}, meses)
        except SemConsulta as e:
            raise SemConsulta(f"{NOMES[qual]} ({url}): {e}") from None
        # O portal pode ser o do município inteiro (Betha de Lauro Müller): só ficam os cargos do órgão.
        quero = DO_ORGAO[orgao["orgao"]]
        fora = sum(x.mandato not in quero for x in linhas)
        linhas = [dataclasses.replace(x, empresa=EMPRESA) for x in linhas if x.mandato in quero]
        consulta = f"{NOMES[qual]} ({url}): {resumo.get('consulta', '')}"
        if fora:
            consulta += f"; {fora} linhas de mandato do outro órgão ficaram de fora"
        return linhas, {**resumo, "consulta": consulta, "cargos": "; ".join(sorted({x.cargo for x in linhas}))}
    if qual == "dbseller":
        u = urlsplit(url)
        return coletar_dbseller(orgao, meses, f"{u.scheme}://{u.netloc}", s)
    if qual == "ipm":
        raise SemConsulta(f"a folha fica no Atende.Net da IPM ({host}), que é do robô do IPM; este robô não o lê")
    if qual == "jbs":
        raise SemConsulta(f"a transparência fica no SICONT da JBS Sistemas ({host}), que só mostra os totais da folha "
                          "e a lista de servidores, sem o valor de cada pessoa")
    if qual == "gcasp":
        raise SemConsulta(f"a transparência fica no portal GCASP da prefeitura ({host}), página GeneXus sem robô; "
                          "a API pública dele não tem folha")
    raise SemConsulta(f"o site manda a transparência para outro sistema ({host}), que este robô não lê")
