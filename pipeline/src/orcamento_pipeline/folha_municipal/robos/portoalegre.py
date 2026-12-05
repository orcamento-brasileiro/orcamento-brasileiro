"""Robô do portal próprio da Prefeitura de Porto Alegre (RS): a folha da Procempa (portaltransparenciapmpa.procempa.com.br).

A página do PNTP (transparencia.portoalegre.rs.gov.br/pessoal/folha-pagamento/remuneracao-servidores, Drupal) só
embute num iframe a consulta da Procempa, `portalpmpa/fpRemuneracaoPesquisa.do` (Struts, sem captcha nem login):
- o formulário tem empresa (01 = PMPA, administração centralizada; 02 DMAE, 03 DMLU...), órgão de exercício
  ("Gabinete do Prefeito"...), tipo de folha (MENSAL, NATALINA, SUPLEMENTAR), competência ("01/10/2026", uns 15 meses)
  e nome; a tabela mostra nome, cargo, órgão e matrícula;
- o botão de relatório abre `fpRemuneracaoRelatorio.do?perform=run&...&acao=CSV` com os mesmos filtros e devolve um
  CSV (latin-1, `;`, 3 linhas de título) com competência, nome, órgão, órgão de exercício, cargo, referência, tipo de
  folha, matrícula e as verbas: remuneração básica bruta, natalina, férias, outras eventuais, abate teto, IR,
  previdência, seguro, "remuneração após deduções obrigatórias" (o líquido), demais deduções, jetons, diárias...
  Não há CPF no CSV. O relatório responde sem sessão.
O robô pede, mês a mês, o CSV da folha MENSAL da PMPA no "Gabinete do Prefeito" (onde estão PREFEITO e
VICE-PREFEITO, ~300 linhas) e, se faltar um dos dois, o da PMPA inteira. bruto = remuneração básica bruta − abate
teto e líquido = "remuneração após deduções obrigatórias": a conta do portal fecha assim (bruto − IR − previdência −
seguro = líquido). Férias, natalina e outras eventuais vêm em colunas à parte e ficam fora (o terço de férias do
prefeito em 02/2026, R$ 3.102,22, não entra no líquido do portal). A Câmara tem portal próprio (admrh) e não está aqui.
"""

from __future__ import annotations

import csv
import html
import io
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from ..comum import UA, Linha, SemConsulta, mandato

EMPRESAS = ("portoalegre",)
BASE = "https://portaltransparenciapmpa.procempa.com.br/portalpmpa/"
PESQUISA = BASE + "fpRemuneracaoPesquisa.do?viaMenu=true"
RELATORIO = BASE + "fpRemuneracaoRelatorio.do"
PMPA = "01"
GABINETE = "Gabinete do Prefeito"
MANDATOS = ("prefeito", "vice-prefeito")


class Sessao:
    def __init__(self, pausa: float = 0.6, tentativas: int = 3, tempo: int = 180):
        self.pausa, self.tentativas, self.tempo, self._ultima = pausa, tentativas, tempo, 0.0

    def pedir(self, url: str) -> bytes:
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                req = urllib.request.Request(url, headers={"User-Agent": UA, "Referer": PESQUISA})
                with urllib.request.urlopen(req, timeout=self.tempo) as r:
                    return r.read()
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == self.tentativas - 1:
                    raise ConnectionError(f"{url}: {e.code}") from e
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
                erro = e
            time.sleep(3 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")


def _num(s) -> float:
    s = str(s or "").strip().replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return 0.0


def competencias(pagina: str) -> list[str]:
    """As competências do select ("01/10/2026"), da mais nova para a mais velha."""
    m = re.search(r'<select name="competenciaSelecionadaAsString"[^>]*>(.*?)</select>', pagina, re.S)
    if not m:
        return []
    vals = re.findall(r'<option[^>]*value="(\d\d/\d\d/\d{4})"', m.group(1))
    return sorted(set(vals), key=lambda v: (v[6:], v[3:5]), reverse=True)


def url_relatorio(competencia: str, secretaria: str | None) -> str:
    q = {"perform": "run", "criterioFuncao": "null", "empresaSelecionada": PMPA, "criterioNomeServidor": "",
         "criterioCpf": "null", "competenciaSelecionadaAsString": competencia, "tipoFolhaSelecionada": "MENSAL",
         "secretariaSelecionada": secretaria or "null", "criterioCargo": "null", "acao": "CSV"}
    return RELATORIO + "?" + urllib.parse.urlencode(q)


def ler_relatorio(corpo: bytes) -> list[dict]:
    """As linhas do CSV ({coluna: texto}); o título ("FpRemuneracao [1]:") vem antes do cabeçalho."""
    texto = corpo.decode("latin-1")
    linhas = texto.splitlines()
    i = next((k for k, ln in enumerate(linhas) if ln.startswith('"Competência"')), None)
    if i is None:
        return []
    return list(csv.DictReader(io.StringIO("\n".join(linhas[i:])), delimiter=";"))


def linhas_eleitos(regs: list[dict], orgao: dict, comp: str, fonte: str, hoje: str) -> list[Linha]:
    out = []
    for x in regs:
        cargo = (x.get("Cargo") or "").strip()
        m = mandato(cargo)
        if m not in MANDATOS or (x.get("Tipo de folha") or "").strip().upper() != "MENSAL":
            continue
        bruto = _num(x.get("Remuneração básica bruta")) - _num(x.get("Abate teto"))
        out.append(Linha(
            ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"], municipio=orgao["municipio"],
            orgao=orgao["orgao"], empresa="portoalegre", mandato=m, nome=html.unescape((x.get("Nome") or "").strip()),
            cargo=cargo, competencia=comp, bruto=round(bruto, 2),
            liquido=_num(x.get("Remuneração após deduções obrigatórias")),
            situacao=(x.get("Órgão de exercício") or "").strip(), fonte=fonte, coletado_em=hoje))
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list[Linha], dict]:
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("a consulta da Procempa é a folha da Prefeitura; a Câmara tem portal próprio")
    s = s or Sessao()
    comps = competencias(s.pedir(PESQUISA).decode("latin-1"))
    if not comps:
        raise SemConsulta("a consulta de remuneração da Procempa não lista competências")
    hoje = date.today().isoformat()
    out, publicados = [], []
    for c in comps:
        if len(publicados) >= meses:
            break
        comp = f"{c[6:]}-{c[3:5]}"
        achados = linhas_eleitos(ler_relatorio(s.pedir(url_relatorio(c, GABINETE))), orgao, comp, PESQUISA, hoje)
        if {x.mandato for x in achados} != set(MANDATOS):
            todos = linhas_eleitos(ler_relatorio(s.pedir(url_relatorio(c, None))), orgao, comp, PESQUISA, hoje)
            if len(todos) > len(achados):
                achados = todos
        if achados:
            out += achados
            publicados.append(comp)
    if not publicados:
        raise SemConsulta("nenhuma competência com prefeito ou vice-prefeito na folha da Procempa")
    return out, {"consulta": PESQUISA, "ultimo_mes": publicados[0], "meses_publicados": len(publicados),
                 "cargos": "; ".join(sorted({x.cargo for x in out}))}
