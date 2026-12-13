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


# --- 3. O próprio site da Softcam (tabelas HTML) e o Pronim TB da cidade360 ---------------------------------------

_MESES = ("JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
          "NOVEMBRO", "DEZEMBRO")
_PUBLICACAO = re.compile(r'href=["\']([^"\']*/imprensa/transparencia/[^"\']*/(\d{4})/(\d+))["\'][^>]*>(.*?)</a>',
                         re.I | re.S)
_MES_ANO = re.compile(r"MES:\s*([A-Z]+)\s*(?:13\S*\s*)?ANO:\s*(\d{4})")


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def _num(v) -> float | None:
    s = str(v or "").replace("R$", "").replace("\xa0", "").strip()
    if not s:
        return None
    s = s.replace(".", "").replace(",", ".") if "," in s else s
    try:
        return float(s)
    except ValueError:
        return None


def _tabelas_html(orgao: dict, meses: int, base: str, s: Sessao) -> tuple[list[Linha], dict] | None:
    """As "TABELA HTML COM A REMUNERAÇÃO NOMINAL..." que o próprio site publica (Ribeirão do Pinhal e outras).

    A publicação traz uma tabela por mês, com NOME, ADMISSÃO, CARGO, ENTIDADE, JORNADA e REMUNERAÇÃO LÍQUIDA (sem
    bruto). Devolve None quando o site não tem esse tipo de publicação (aí o robô tenta outro caminho)."""
    hoje = date.today()
    achadas: list[tuple[str, int, str]] = []
    for ano in (hoje.year, hoje.year - 1):
        st, _, corpo = s.pedir(f"{base}/imprensa/transparencia/PUBLICACOES/1/{ano}/")
        if st >= 400:
            continue
        pagina = corpo.decode("utf-8", "replace")
        for href, ano_pub, pid, titulo in _PUBLICACAO.findall(pagina):
            nome = _texto(titulo)
            if re.search(r"TABELA", nome, re.I) and re.search(r"REMUNERA", nome, re.I):
                achadas.append((href if href.startswith("http") else base + href, int(ano_pub), pid))
    if not achadas:
        return None
    quero = DO_ORGAO[orgao["orgao"]]
    hoje_iso = hoje.isoformat()
    vistos: set[tuple[int, int, str, str]] = set()
    por_mes: dict[tuple[int, int], list[Linha]] = {}
    cargos: set[str] = set()
    for url, _, _ in achadas:
        st, _, corpo = s.pedir(url)
        if st >= 400:
            continue
        pagina = corpo.decode("utf-8", "replace")
        for tabela in re.findall(r"<table.*?</table>", pagina, re.S | re.I):
            m = _MES_ANO.search(sem_acento(_texto(tabela)))
            if not m or m.group(1) not in _MESES:
                continue
            ano, mes = int(m.group(2)), _MESES.index(m.group(1)) + 1
            linhas_tr = re.findall(r"<tr[^>]*>(.*?)</tr>", tabela, re.S | re.I)
            cab = None
            for tr in linhas_tr:
                cel = [_texto(c) for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", tr, re.S | re.I)]
                if any(c.upper() == "NOME" for c in cel) and any(c.upper() == "CARGO" for c in cel):
                    cab = cel
                    break
            if cab is None:
                continue
            i_nome = next((i for i, h in enumerate(cab) if h.upper() == "NOME"), None)
            i_cargo = next((i for i, h in enumerate(cab) if h.upper() == "CARGO"), None)
            i_liq = next((i for i, h in enumerate(cab)
                          if "REMUNERA" in sem_acento(h) and "LIQUID" in sem_acento(h)), None)
            if i_nome is None or i_cargo is None or i_liq is None:
                continue
            for tr in linhas_tr:
                cel = [_texto(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S | re.I)]
                if len(cel) <= max(i_nome, i_cargo, i_liq):
                    continue
                cargo = cel[i_cargo]
                mand = mandato(cargo)
                if mand not in quero or not cel[i_nome]:
                    continue
                chave = (ano, mes, cel[i_nome], cargo)
                if chave in vistos:
                    continue
                vistos.add(chave)
                cargos.add(cargo)
                por_mes.setdefault((ano, mes), []).append(Linha(
                    ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                    municipio=orgao["municipio"], orgao=orgao["orgao"], empresa=EMPRESA, mandato=mand,
                    nome=cel[i_nome], cargo=cargo, competencia=f"{ano}-{mes:02d}", bruto=None,
                    liquido=_num(cel[i_liq]), situacao="remuneração líquida (tabela HTML)", fonte=url,
                    coletado_em=hoje_iso))
    if not por_mes:
        return [], {"consulta": f"{base} (tabelas HTML sem eleitos)", "ultimo_mes": "", "meses_publicados": 0,
                    "cargos": ""}
    meses_ok = sorted(por_mes, reverse=True)[:meses]
    linhas = [x for k in meses_ok for x in por_mes[k]]
    resumo = {"consulta": f"{base} (tabela HTML da remuneração nominal)", "ultimo_mes": "%d-%02d" % meses_ok[0],
              "meses_publicados": len(meses_ok), "cargos": "; ".join(sorted(cargos))}
    return linhas, resumo


def _app_cidade360(base: str, s: Sessao) -> str | None:
    """O endereço do Pronim TB que o site da Câmara aponta (ex.: satanadaboavista.govbr.cloud/pronimtb).

    Quando o site aponta para um host *.govbr.cloud (que só responde com reCAPTCHA e costuma estar fora do ar), o
    mesmo portal da cidade360 atende em webapp1-<slug>.cidade360.cloud (Slug = primeiro rótulo do host)."""
    for caminho in ("/imprensa/transparencia", "/"):
        st, _, corpo = s.pedir(base + caminho)
        if st >= 400:
            continue
        pagina = corpo.decode("utf-8", "replace")
        m = re.search(r'https?://([\w.-]+)(/pronimtb[^"\'<>\s]*)', pagina, re.I)
        if not m:
            continue
        host, pasta = m.group(1).lower(), m.group(2)
        if host.endswith(".govbr.cloud"):
            host = "webapp1-" + host[: -len(".govbr.cloud")] + ".cidade360.cloud"
        return f"https://{host}{pasta}"
    return None


def _coletar_proprio(orgao: dict, meses: int, base: str, s: Sessao, motivo: Exception | None) -> tuple[list, dict]:
    """O site não manda (por meta refresh) para outro sistema: tenta as tabelas HTML do próprio site e o Pronim."""
    proprio = _tabelas_html(orgao, meses, base, s)
    if proprio is not None:
        return proprio
    app = _app_cidade360(base, s)
    if app:
        from dataclasses import replace
        from . import cidade360
        linhas, resumo = cidade360.coletar({**orgao, "link": app}, meses)
        return ([replace(x, empresa=EMPRESA) for x in linhas],
                {**resumo, "consulta": f"cidade360:{resumo.get('consulta', '')}"})
    if motivo is not None:
        raise motivo
    raise SemConsulta(f"o site {base} não tem a folha numa tabela HTML nem aponta para um sistema conhecido")


# --- 4. O robô ----------------------------------------------------------------------------------------------------

ROBOS = {"betha": betha.coletar, "abase": abase.coletar, "sinsoft": sinsoft.coletar, "fassil": fassil.coletar}
NOMES = {"betha": "Betha", "abase": "Abase", "sinsoft": "Sinsoft", "fassil": "SCPI da Fiorilli (MS Gestão Pública)"}


def coletar(orgao: dict, meses: int, s: Sessao | None = None, robos: dict | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados, pelo sistema para onde o site da Softcam manda."""
    s = s or Sessao()
    robos = robos or ROBOS
    base = site(orgao)
    try:
        url = destino(base, s)
    except SemConsulta as erro:
        return _coletar_proprio(orgao, meses, base, s, erro)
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
    if not qual and host == urlsplit(base).netloc:
        return _coletar_proprio(orgao, meses, base, s, None)
    raise SemConsulta(f"o site manda a transparência para outro sistema ({host}), que este robô não lê")
