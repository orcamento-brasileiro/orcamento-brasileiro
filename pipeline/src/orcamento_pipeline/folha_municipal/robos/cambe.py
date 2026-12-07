"""Robô do Portal da Transparência de Cambé/PR (prefeitura e Câmara no mesmo servidor):
`transparencia.cambe.pr.gov.br:8443/portal/[camara/]administrativa/pessoal/relacao_remuneracao_servidores_erh.xhtml`.

Achado em 06/12/2026; sem captcha nem login. É uma página JSF/PrimeFaces com sessão (cookie + `javax.faces.ViewState`):
1. `GET` traz o formulário `servidores` com o `<select>` de ano (`cmbAnoExercicio_input`); o de mês
   (`cmbMesCompetencia_input`) vem vazio até escolher o ano.
2. Trocar o ano é um POST ajax (`javax.faces.source=cmbAnoExercicio`, evento `change`); a resposta traz os meses
   publicados do ano (em 12/2026: janeiro a novembro).
3. O botão `pesquisar` (POST ajax com ano e mês) monta a tabela `resultados` com a folha do mês inteira (~3 mil linhas na
   prefeitura, 25 por página): matrícula, nome, cargo, classe, nível, vencimento, outras vantagens, previdência
   municipal, INSS, IRRF e outros descontos.
4. A tabela tem filtro por coluna; o de cargo (`resultados:<id>:filter`, por trecho do nome) é um POST ajax com
   `resultados_filtering=true`. O robô filtra por "PREFEIT" na prefeitura e por "VEREAD" e "PRESID" na Câmara, e fica
   com os cargos de mandato ("PREFEITO", "VICE PREFEITO", "VEREADOR", "VEREADOR (1º SECRETÁRIO)", "PRESIDENTE DA
   CAMARA").
Bruto = vencimento + outras vantagens; líquido = bruto − (previdência + INSS + IRRF + outros descontos), o que é pago.
A tabela não mostra CPF.
"""

from __future__ import annotations

import html as html_lib
import re
import urllib.parse

from ..comum import SemConsulta, sem_acento
from ._mensal import Sessao, num, percorrer

EMPRESAS = ("cambe",)
EMPRESA = "cambe"
_AJAX = {"Faces-Request": "partial/ajax", "X-Requested-With": "XMLHttpRequest"}
TERMOS = {"prefeitura": ("PREFEIT",), "camara": ("VEREAD", "PRESID")}
_PROVENTOS = ("VENCIMENTO", "OUTRAS VANTAGENS")
_DESCONTOS = ("PREVIDENCIA MUNICIPAL", "INSS", "IRRF", "OUTROS DESCONTOS")


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html_lib.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def opcoes(resposta: str, campo: str) -> list[str]:
    """Os valores (não vazios) das `<option>` do `<select id=campo>`."""
    m = re.search(rf'<select id="{re.escape(campo)}"[^>]*>(.*?)</select>', resposta, re.S)
    return [v for v in re.findall(r'<option value="([^"]*)"', m.group(1)) if v] if m else []


def filtro_cargo(resposta: str) -> str | None:
    """O nome do campo do filtro da coluna Cargo (`resultados:j_idt113:filter`; o número muda entre versões)."""
    m = re.search(r'Filter by Cargo\s*</label>\s*<input id="([^"]+)"', resposta) or \
        re.search(r'Filter by Cargo.{0,300}?<input id="([^"]+:filter)"', resposta, re.S)
    return m.group(1) if m else None


def colunas(resposta: str) -> list[str]:
    return [sem_acento(_texto(t)) for t in re.findall(r'<span class="ui-column-title">(.*?)</span>', resposta, re.S)]


def linhas(resposta: str, cab: list[str]) -> list[dict]:
    """Nome, cargo e valores de cada linha da tabela `resultados`."""
    out = []
    for linha in re.findall(r'<tr data-ri="\d+"[^>]*>(.*?)</tr>', resposta, re.S):
        cel = [_texto(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", linha, re.S)]
        reg = dict(zip(cab, cel))
        if not reg.get("NOME"):
            continue
        prov = [num(reg.get(c)) for c in _PROVENTOS]
        desc = [num(reg.get(c)) for c in _DESCONTOS]
        bruto = round(sum(v or 0 for v in prov), 2) if any(v is not None for v in prov) else None
        liquido = round(bruto - sum(v or 0 for v in desc), 2) if bruto is not None and any(
            v is not None for v in desc) else None
        out.append({"nome": reg["NOME"], "cargo": reg.get("CARGO", ""), "bruto": bruto, "liquido": liquido})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    u = urllib.parse.urlsplit((orgao.get("link") or "").strip())
    if not u.netloc or not u.path.endswith("relacao_remuneracao_servidores_erh.xhtml"):
        raise SemConsulta(f"link fora do padrão do portal de Cambé: {orgao.get('link')}")
    url = f"{u.scheme or 'https'}://{u.netloc}{u.path}"
    s = s or Sessao(tempo=60)
    pagina = s.texto(url)
    vs = re.search(r'name="javax\.faces\.ViewState"[^>]*value="([^"]+)"', pagina)
    anos = {int(a) for a in opcoes(pagina, "cmbAnoExercicio_input") if a.isdigit()}
    if not vs or not anos:
        raise SemConsulta(f"{url} não tem o formulário de remuneração (ano e mês)")
    vs = vs.group(1)
    termos = TERMOS[orgao["orgao"]]
    meses_do_ano: dict[int, set[int]] = {}

    def ajax(dados: dict) -> str:
        base = {"javax.faces.partial.ajax": "true", "servidores": "servidores", "javax.faces.ViewState": vs}
        st, _, corpo = s.pedir(url, base | dados, cabecalhos=_AJAX)
        if st >= 400:
            raise ConnectionError(f"{url}: {st}")
        return corpo.decode("utf-8", "replace")

    def buscar(ano: int, mes: int) -> list[dict]:
        if ano not in anos:
            return []
        if ano not in meses_do_ano:
            r = ajax({"javax.faces.source": "cmbAnoExercicio", "javax.faces.partial.execute": "cmbAnoExercicio",
                      "javax.faces.partial.render": "servidores", "javax.faces.behavior.event": "change",
                      "javax.faces.partial.event": "change", "cmbAnoExercicio_input": str(ano)})
            meses_do_ano[ano] = {int(m) for m in opcoes(r, "cmbMesCompetencia_input") if m.isdigit()}
        if mes not in meses_do_ano[ano]:
            return []
        form = {"cmbAnoExercicio_input": str(ano), "cmbMesCompetencia_input": str(mes)}
        r = ajax(form | {"javax.faces.source": "pesquisar", "javax.faces.partial.execute": "@all",
                         "javax.faces.partial.render": "servidores", "pesquisar": "pesquisar"})
        cab, campo = colunas(r), filtro_cargo(r)
        if not campo or "NOME" not in cab:
            raise SemConsulta(f"a tabela de {ano}-{mes:02d} não tem a coluna Cargo com filtro")
        out = []
        for termo in termos:
            f = ajax(form | {"javax.faces.source": "resultados", "javax.faces.partial.execute": "resultados",
                             "javax.faces.partial.render": "resultados", "javax.faces.behavior.event": "filter",
                             "javax.faces.partial.event": "filter", "resultados_filtering": "true",
                             "resultados_encodeFeature": "true", "resultados_rppDD": "100", campo: termo})
            out += linhas(f, cab)
        # o mês tem folha (a pesquisa trouxe a tabela); sem ninguém de mandato, uma linha vazia conta o mês
        return out or [{"nome": "", "cargo": ""}]

    linhas_, resumo = percorrer(orgao, EMPRESA, url, meses, buscar)
    return linhas_, {**resumo, "consulta": f"{resumo['consulta']} (filtro de cargo: {', '.join(termos)})"}
