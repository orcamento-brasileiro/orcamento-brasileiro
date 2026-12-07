"""Robô do portal próprio da Prefeitura de Campo Grande (MS): sig-transparencia.campogrande.ms.gov.br/servidores/consulta.

A consulta de servidores é um formulário Laravel, sem captcha nem login: o GET abre a sessão (cookie) e traz o
`_token` (CSRF); o POST na mesma página leva situação, matrícula, CPF, nome, secretaria, cargo (`tipo_nome_cargo`,
busca por trecho), função, competência (01–12; 13 = décimo terceiro) e ano. A resposta é a tabela (situação,
matrícula, vínculo, nome, CPF mascarado, lotação, cargo, tipo de admissão e mês). Com `download=json` o mesmo POST
devolve a lista em JSON: rn, situacao, matricula, vinculo, nomefun, cpf, codigo_cargo, tipo_nome_cargo ("(C) PREFEITO
MUNICIPAL-PREFEITO"), tipo_admissao ("MANDATO"), mes_ano, nome_secretaria, datas, horas e vencimentos_bruto.
O robô pede, mês a mês, o JSON do cargo "PREFEITO" (que traz prefeito e vice) e lê só nome, cargo, tipo de
admissão, secretaria, mês e vencimentos_bruto: o campo cpf nunca é lido.
O líquido fica vazio: ele só aparece no "Detalhar" de cada linha, e o endereço desse detalhe carrega o CPF do
servidor sem máscara — o robô não usa esse link. A Câmara usa o SCPI da Fiorilli (robô fiorilli).
"""

from __future__ import annotations

import http.cookiejar
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from ..comum import UA, Linha, SemConsulta, mandato

EMPRESAS = ("campogrande",)
CONSULTA = "https://sig-transparencia.campogrande.ms.gov.br/servidores/consulta"
MANDATOS = ("prefeito", "vice-prefeito")
MESES_VAZIOS = 6


class Sessao:
    def __init__(self, pausa: float = 0.6, tentativas: int = 3, tempo: int = 120):
        self.pausa, self.tentativas, self.tempo, self._ultima = pausa, tentativas, tempo, 0.0
        self._op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self._token: str | None = None

    def pedir(self, form: dict | None = None) -> str:
        h = {"User-Agent": UA, "Referer": CONSULTA, "Accept": "application/json, text/html, */*"}
        dados = urllib.parse.urlencode(form).encode() if form is not None else None
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                with self._op.open(urllib.request.Request(CONSULTA, data=dados, headers=h), timeout=self.tempo) as r:
                    return r.read().decode("utf-8", "replace")
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == self.tentativas - 1:
                    raise ConnectionError(f"{CONSULTA}: {e.code}") from e
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
                erro = e
            time.sleep(3 * (i + 1))
        raise ConnectionError(f"{CONSULTA}: {erro}")

    def consultar(self, ano: int, mes: int, cargo: str = "PREFEITO") -> list[dict]:
        if self._token is None:
            m = re.search(r'name="_token" value="([^"]+)"', self.pedir())
            if not m:
                raise SemConsulta("a consulta de servidores não trouxe o formulário")
            self._token = m.group(1)
        return json.loads(self.pedir(formulario(self._token, ano, mes, cargo)) or "[]")


def formulario(token: str, ano: int, mes: int, cargo: str) -> dict:
    return {"_token": token, "page": "1", "download": "json", "situacao": "", "matricula": "", "cpf": "", "nome": "",
            "nome_secretaria": "", "tipo_nome_cargo": cargo, "tipo_nome_funcao": "", "competencia": f"{mes:02d}",
            "ano": str(ano)}


def _cargo(s: str) -> str:
    """"(C) PREFEITO MUNICIPAL-PREFEITO" → "PREFEITO MUNICIPAL-PREFEITO" (o "(C)" marca cargo em comissão/mandato)."""
    return re.sub(r"^\s*\([A-Z]\)\s*", "", s or "").strip()


def _num(s) -> float | None:
    try:
        return round(float(str(s).strip()), 2)
    except ValueError:
        return None


def linhas(regs: list[dict], orgao: dict, comp: str, hoje: str) -> list[Linha]:
    out = []
    for x in regs:   # só os campos abaixo: o cpf da resposta nunca é lido
        cargo = _cargo(str(x.get("tipo_nome_cargo") or ""))
        m = mandato(cargo)
        if m not in MANDATOS or not str(x.get("mes_ano") or "").startswith(comp):
            continue
        bruto = _num(x.get("vencimentos_bruto")) if x.get("vencimentos_bruto") is not None else None
        out.append(Linha(
            ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"], municipio=orgao["municipio"],
            orgao=orgao["orgao"], empresa="campogrande", mandato=m, nome=str(x.get("nomefun") or "").strip(),
            cargo=cargo, competencia=comp, bruto=bruto, liquido=None,
            situacao=" / ".join(str(x.get(k) or "").strip() for k in ("tipo_admissao", "nome_secretaria") if x.get(k)),
            fonte=CONSULTA, coletado_em=hoje))
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list[Linha], dict]:
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("a consulta de servidores do SIG é a folha da Prefeitura; a Câmara usa a Fiorilli")
    s, hoje = s or Sessao(), hoje or date.today()
    out, publicados, vazios = [], [], 0
    ano, mes = hoje.year, hoje.month
    while len(publicados) < meses and vazios < MESES_VAZIOS:
        comp = f"{ano}-{mes:02d}"
        achados = linhas(s.consultar(ano, mes), orgao, comp, hoje.isoformat())
        if achados:
            out += achados
            publicados.append(comp)
            vazios = 0
        else:
            vazios += 1
        ano, mes = (ano, mes - 1) if mes > 1 else (ano - 1, 12)
    if not publicados:
        raise SemConsulta("nenhum mês com prefeito ou vice-prefeito na consulta de servidores")
    return out, {"consulta": CONSULTA, "ultimo_mes": publicados[0], "meses_publicados": len(publicados),
                 "cargos": "; ".join(sorted({x.cargo for x in out}))}
