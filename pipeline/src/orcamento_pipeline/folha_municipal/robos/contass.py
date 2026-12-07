"""Robô da Contass Consultoria (transparencia.<órgão>.contassconsultoria.com.br): 37 órgãos do norte de Minas.

O portal é um Laravel com Vue (Inertia). Cada órgão tem o seu endereço (ex.: transparencia.pmpirapora...,
transparencia.cmpirapora...; a Câmara de Juramento usa a porta 8443). A página "Folha de Pagamentos" chama, sem
captcha e sem login:

1. `GET /folhadepagamentos/getcompetenciaatual` → {"ano": 2026, "mes": 11}, o mês mais novo (às vezes um mês que
   ainda não tem folha; o ano pode vir como texto).
2. `GET /folhadepagamentos/getautocomplete?query=&filtro=cargo&ano=&mes=` → [{"cargo": "174 - PREFEITO"}, ...], a lista
   inteira dos cargos (a mesma em qualquer mês), com o código na frente.
3. `GET /folhadepagamentos/getsearchfolhadepagamentos?ano=&mes=&selectedCargos=["174 - PREFEITO", ...]&...` → uma linha
   por pessoa e tipo de folha (`origem`: gerfsal = salário, gerfs13 = 13º, gerfcom, gerfres, gerfadi), com nome e
   cargo. O `valor` dessa linha é o de uma verba qualquer (às vezes um desconto ou uma base de cálculo): não serve.
4. `GET /folhadepagamentos/moredetails/{id_coluna}?ano=&mes=&matricula=&origem=` → página com `data-page` (JSON) que
   traz o contracheque: as verbas e os "totalizadores" (totalProventos = o "Total Bruto" da página). O mesmo
   `id_coluna` serve ao salário e ao 13º: o `origem` é que separa.

Só a folha de salário (gerfsal) entra. O bruto é o totalProventos. O líquido da página quase sempre é igual ao bruto,
mesmo com a linha "DESCONTOS OBRIGATÓRIOS" no contracheque (o total de descontos vem zero): nesse caso o líquido
fica vazio, porque o número da página não é o líquido de verdade.

A página de detalhe traz o CPF mascarado ("028.***.***-**"); o robô não lê esse campo.
"""

from __future__ import annotations

import html
import json
import re
import urllib.parse
from datetime import date

from ..comum import Http, Linha, SemConsulta, mandato

EMPRESAS = ("outra:contassconsultoria.com.br",)   # valores da coluna `empresa` do orgaos.csv que este robô atende
EMPRESA = "contass"
FOLHA = "/folhadepagamentos"
SALARIO = "gerfsal"
FOLGA = 6   # meses a mais para olhar para trás quando o mês mais novo ainda não tem folha


def base(link: str) -> str:
    """O endereço do portal do órgão (com a porta, quando houver)."""
    u = urllib.parse.urlsplit(link or "")
    if not (u.hostname or "").endswith(".contassconsultoria.com.br"):
        raise SemConsulta(f"link fora da Contass: {link}")
    return f"{u.scheme or 'https'}://{u.netloc}"


def sem_codigo(cargo: str) -> str:
    """'174 - PREFEITO' → 'PREFEITO'."""
    return re.sub(r"^\s*\d+\s*-\s*", "", cargo or "").strip()


def _num(v) -> float | None:
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return round(float(v), 2)
    s = str(v).replace("R$", "").strip()
    s = s.replace(".", "").replace(",", ".") if "," in s else s
    try:
        return round(float(s), 2)
    except ValueError:
        return None


def meses_para_tras(ano: int, mes: int, n: int) -> list[tuple[int, int]]:
    out = []
    for _ in range(n):
        out.append((ano, mes))
        ano, mes = (ano - 1, 12) if mes == 1 else (ano, mes - 1)
    return out


class Contass:
    def __init__(self, url_base: str, http: Http | None = None):
        self.base = url_base
        self.http = http or Http()

    def _get(self, caminho: str, params: dict | None = None, aceita: str = "application/json") -> bytes:
        url = self.base + caminho + ("?" + urllib.parse.urlencode(params) if params else "")
        st, corpo = self.http.chamar(url, cabecalhos={"Accept": aceita})
        if st != 200:
            raise ConnectionError(f"Contass {caminho}: {st} {corpo[:120]!r}")
        return corpo

    def json(self, caminho: str, params: dict | None = None):
        corpo = self._get(caminho, params)
        try:
            return json.loads(corpo or b"null")
        except ValueError:
            raise ConnectionError(f"Contass {caminho}: resposta não é JSON ({corpo[:80]!r})") from None

    def mes_atual(self) -> tuple[int, int]:
        r = self.json(FOLHA + "/getcompetenciaatual") or {}
        try:
            return int(r["ano"]), int(r["mes"])
        except (KeyError, TypeError, ValueError):
            raise SemConsulta(f"o portal não diz o mês da folha ({str(r)[:80]})") from None

    def cargos(self, ano: int, mes: int) -> list[str]:
        r = self.json(FOLHA + "/getautocomplete", {"query": "", "filtro": "cargo", "ano": ano, "mes": mes}) or []
        return list(dict.fromkeys(str(x.get("cargo") or "") for x in r if isinstance(x, dict) and x.get("cargo")))

    def busca(self, ano: int, mes: int, cargos: list[str]) -> list[dict]:
        filtro = {"ano": ano, "mes": mes, "cargo": "", "tipoCargo": "", "lota": "", "vinculo": "", "matricula": "",
                  "nome": "", "exibirDemitidos": "1", "selectedCargos": json.dumps(cargos, ensure_ascii=False),
                  "selectedLotas": "[]", "selectedVinculos": "[]", "tipoPagamento": "", "selectedMatriculas": "[]",
                  "selectedNomes": "[]"}
        r = self.json(FOLHA + "/getsearchfolhadepagamentos", filtro)
        return r if isinstance(r, list) else []

    def detalhe(self, linha: dict) -> dict:
        corpo = self._get(f"{FOLHA}/moredetails/{linha['id_coluna']}",
                          {"ano": linha["ano"], "mes": linha["mes"], "matricula": linha["matricula"],
                           "origem": linha["origem"]}, aceita="text/html").decode("utf-8", "replace")
        m = re.search(r'data-page="([^"]*)"', corpo)
        if not m:
            raise ConnectionError(f"Contass detalhe {linha['id_coluna']}: página sem data-page")
        return (json.loads(html.unescape(m.group(1))).get("props") or {})


def valores(props: dict) -> tuple[float | None, float | None]:
    """(bruto, líquido) do contracheque. O líquido fica vazio quando a página lista descontos mas não os desconta."""
    t = props.get("totalizadores") or {}
    bruto, liquido = _num(t.get("totalProventos")), _num(t.get("totalLiquido"))
    descontos = [d for d in props.get("detalhes") or [] if str(d.get("dmtipoevento") or "").lower() == "desconto"
                 and (_num(d.get("nuvalor")) or 0) > 0]
    descontado = (_num(t.get("totalDesconto")) or 0) + (_num(t.get("totalDescontoObrigatorios")) or 0)
    if descontos and descontado == 0:
        liquido = None
    return bruto, liquido


def coletar(orgao: dict, meses: int, c: Contass | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses com folha. Devolve as linhas e um resumo para o estado."""
    c = c or Contass(base(orgao["link"]))
    ano, mes = c.mes_atual()
    cargos = [x for x in c.cargos(ano, mes) if mandato(sem_codigo(x))]
    resumo = {"consulta": c.base + FOLHA, "meses_publicados": 0, "ultimo_mes": "",
              "cargos": "; ".join(sorted({sem_codigo(x) for x in cargos}))}
    if not cargos:
        # sem cargo de mandato: a folha existe? (se vier vazia, o portal não publica a folha)
        if not any(c.busca(a, m, []) for a, m in meses_para_tras(ano, mes, 3)):
            raise SemConsulta("a folha de pagamentos do portal está vazia")
        return [], resumo
    hoje = date.today().isoformat()
    ibge = int(orgao["ibge"]) if orgao.get("ibge") else None
    out, com_folha = [], []
    for a, m in meses_para_tras(ano, mes, meses + FOLGA):
        if len(com_folha) >= meses:
            break
        achados = [r for r in c.busca(a, m, cargos) if r.get("origem") == SALARIO and mandato(str(r.get("cargo") or ""))]
        if not achados:
            continue
        com_folha.append((a, m))
        vistos = set()
        for r in achados:
            if r.get("matricula") in vistos:
                continue
            vistos.add(r.get("matricula"))
            bruto, liquido = valores(c.detalhe(r))
            cargo = str(r.get("cargo") or "").strip()
            out.append(Linha(
                ibge=ibge, uf=orgao["uf"], municipio=orgao["municipio"], orgao=orgao["orgao"], empresa=EMPRESA,
                mandato=mandato(cargo), nome=str(r.get("nome") or "").strip(), cargo=cargo,
                competencia=f"{a}-{m:02d}", bruto=bruto, liquido=liquido,
                situacao=str(r.get("recisao") or "").strip(), fonte=c.base + FOLHA, coletado_em=hoje))
    resumo["meses_publicados"] = len(com_folha)
    resumo["ultimo_mes"] = f"{com_folha[0][0]}-{com_folha[0][1]:02d}" if com_folha else ""
    return out, resumo
