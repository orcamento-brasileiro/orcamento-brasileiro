"""Robô dos portais próprios de Manaus (AM): Prefeitura e Câmara Municipal.

Prefeitura — transparencia.manaus.am.gov.br/transparencia/v2/#/servidores/pessoal é um app AngularJS sobre servlets
GeneXus. A consulta da folha é `POST servlet/transparencia.getlancamentos` (formulário) com servico=SERVIDORES_PESSOAL,
cliente=23, exercicio, mes e criterio (trecho do nome; "%" = todos). Com formato=csv a resposta é o caminho de um CSV
do mês inteiro ("../temp/SERVIDORES_PESSOAL....csv", latin-1, ";", ~12 MB, ~40 mil linhas) com nome, secretaria,
lotação, cargo, vínculo, mês, ano, vencimentos, vantagens, bruto, IR, previdência, outros descontos e líquido — sem
CPF. (A resposta em JSON, sem formato, traz o CPF; o robô não a usa.) O reCAPTCHA da página é só do e-SIC.
O robô baixa o CSV de cada mês e fica com os cargos de mandato (PREFEITO, VICE-PREFEITO, PREFEITO EM EXERCICIO). Em
2026 o vice eleito assumiu a prefeitura e aparece com o cargo PREFEITO. O mês corrente costuma estar incompleto (só
alguns órgãos carregados) e fica de fora enquanto o prefeito não aparece nele.

Câmara — cmm.am.gov.br/transparencia/#remuneracao-nominal-servidores é um tema WordPress: `POST
wp-admin/admin-ajax.php` com action=cmm_remuneracao_nominal_servidores_fetch, ano, mes, page e per_page=all devolve
{"data": {"html": linhas da tabela, "found_posts"}}. Cada linha leva um atributo data-info (JSON) com nome, cargo,
vínculo, lotação, vencimentos, vantagens, descontos e líquido (e o CPF mascarado, que o robô não lê). Bruto =
vencimentos + vantagens. Sem nonce, captcha ou login.
"""

from __future__ import annotations

import csv
import html as H
import io
import json
import re
import time
import urllib.parse
from datetime import date

from ..comum import Linha, SemConsulta, mandato
from .equiplano import Cliente as _Cliente

EMPRESAS = ("manaus",)
SERVLET = "https://transparencia.manaus.am.gov.br/transparencia/servlet/transparencia.getlancamentos"
SITE_PREF = "https://transparencia.manaus.am.gov.br/transparencia/v2/#/servidores/pessoal"
AJAX_CAMARA = "https://www.cmm.am.gov.br/wp-admin/admin-ajax.php"
SITE_CAMARA = "https://www.cmm.am.gov.br/transparencia/#remuneracao-nominal-servidores"
DE_PREFEITURA = ("prefeito", "vice-prefeito")


def _num(s) -> float | None:
    s = str(s if s is not None else "").replace("R$", "").strip().replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


class Cliente(_Cliente):
    """O cliente do equiplano (formulário, uma chamada por vez em cada servidor) com dois atalhos."""

    def form(self, url: str, campos: dict, referer: str) -> bytes:
        st, r = self.chamar(url, form=campos, cabecalhos={"Referer": referer, "X-Requested-With": "XMLHttpRequest"})
        if st >= 400:
            raise ConnectionError(f"{url}: {st}")
        return r

    def baixar(self, url: str) -> bytes | None:
        """O arquivo, ou None se ele não existe (o mês ainda sem folha: o servlet devolve o caminho assim mesmo)."""
        st, r = self.chamar(url, cabecalhos={"Accept": "text/csv,*/*"})
        if st == 404:
            return None
        if st >= 400:
            raise ConnectionError(f"{url}: {st}")
        return r


def _meses_para_tras(hoje: date, n: int):
    ano, mes = hoje.year, hoje.month
    for _ in range(n):
        yield ano, mes
        ano, mes = (ano - 1, 12) if mes == 1 else (ano, mes - 1)


def _linha(orgao, m, nome, cargo, comp, bruto, liq, sit, fonte) -> Linha:
    return Linha(ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"], municipio=orgao["municipio"],
                 orgao=orgao["orgao"], empresa="manaus", mandato=m, nome=nome, cargo=cargo, competencia=comp,
                 bruto=bruto, liquido=liq, situacao=sit, fonte=fonte, coletado_em=date.today().isoformat())


# --- Prefeitura: CSV do mês ---

def ler_csv_prefeitura(conteudo: bytes, ano: int, mes: int) -> list[tuple[str, str, str, float | None, float | None]]:
    """[(nome, cargo, vínculo, bruto, líquido)] dos cargos de prefeito e vice no CSV do mês."""
    try:
        texto = conteudo.decode("utf-8")
    except UnicodeDecodeError:
        texto = conteudo.decode("latin-1")
    leitor = csv.reader(io.StringIO(texto), delimiter=";")
    cab = [c.strip().upper() for c in next(leitor, [])]

    def col(*nomes):
        for n in nomes:
            if n in cab:
                return cab.index(n)
        raise SemConsulta(f"o CSV da folha mudou de colunas: {cab}")
    i_nome, i_cargo = col("NOME COMPLETO", "NOME"), col("CARGO")
    i_vinc, i_bruto, i_liq = col("VÍNCULO", "VINCULO"), col("REMUNERAÇÃO BRUTA", "REMUNERACAO BRUTA"), \
        col("REMUNERAÇÃO LÍQUIDA", "REMUNERACAO LIQUIDA")
    i_mes, i_ano = col("MÊS", "MES"), col("ANO")
    out = []
    for r in leitor:
        if len(r) <= max(i_nome, i_cargo, i_bruto, i_liq):
            continue
        cargo = r[i_cargo].strip()
        if mandato(cargo) not in DE_PREFEITURA:
            continue
        if r[i_mes].strip() and r[i_ano].strip() and (int(r[i_ano]), int(r[i_mes])) != (ano, mes):
            continue
        out.append((r[i_nome].strip(), cargo, r[i_vinc].strip(), _num(r[i_bruto]), _num(r[i_liq])))
    return out


def csv_do_mes(c: Cliente, ano: int, mes: int) -> bytes | None:
    """Pede ao servlet o CSV do mês e o baixa; None se o mês não tem arquivo."""
    campos = {"servico": "SERVIDORES_PESSOAL", "cliente": 23, "numero": 0, "exercicio": ano, "formato": "csv",
              "mes": mes, "objeto": "", "criterio": "%", "registros": 12, "pagina": 1}
    caminho = c.form(SERVLET, campos, SITE_PREF).decode("utf-8", "replace").strip().strip('"')
    if not caminho.lower().endswith(".csv"):
        return None
    return c.baixar(urllib.parse.urljoin(SERVLET, caminho))


def coletar_prefeitura(orgao: dict, meses: int, c: Cliente, hoje: date | None = None,
                       espera: float = 20.0) -> tuple[list[Linha], dict]:
    out, publicados = [], []
    for ano, mes in _meses_para_tras(hoje or date.today(), meses + 4):
        if len(publicados) >= meses:
            break
        # O arquivo é gerado numa pasta temporária do servidor com nome fixo por mês: na coleta de 05/12/2026 quatro
        # meses vieram sem arquivo ou incompletos e deram certo na segunda vez. Um mês sem prefeito é pedido de novo.
        achados = []
        for tentativa in range(2):
            if tentativa:
                time.sleep(espera)
            conteudo = csv_do_mes(c, ano, mes)
            achados = ler_csv_prefeitura(conteudo, ano, mes) if conteudo else []
            if achados:
                break
        comp = f"{ano}-{mes:02d}"
        for nome, cargo, vinc, bruto, liq in achados:
            out.append(_linha(orgao, mandato(cargo), nome, cargo, comp, bruto, liq, vinc, SITE_PREF))
        if achados:
            publicados.append(comp)
    if not publicados:
        raise SemConsulta("a folha da Prefeitura não tem prefeito nem vice-prefeito nos últimos meses")
    return out, {"consulta": SERVLET, "ultimo_mes": publicados[0], "meses_publicados": len(publicados),
                 "cargos": "; ".join(sorted({x.cargo for x in out}))}


# --- Câmara: admin-ajax do WordPress ---

def ler_html_camara(texto_html: str) -> list[dict]:
    """Os data-info (JSON) das linhas da tabela, sem o CPF."""
    out = []
    for m in re.findall(r'data-info="([^"]+)"', texto_html):
        try:
            d = json.loads(H.unescape(m))
        except ValueError:
            continue
        d.pop("cpf", None)
        out.append(d)
    return out


def bruto_camara(d: dict) -> float | None:
    partes = [_num(d.get(k)) for k in ("subtotal_vencimentos", "subtotal_vantagens")]
    partes = [p for p in partes if p is not None]
    return round(sum(partes), 2) if partes else None


def coletar_camara(orgao: dict, meses: int, c: Cliente, hoje: date | None = None) -> tuple[list[Linha], dict]:
    out, publicados = [], []
    for ano, mes in _meses_para_tras(hoje or date.today(), meses + 4):
        if len(publicados) >= meses:
            break
        r = json.loads(c.form(AJAX_CAMARA, {"action": "cmm_remuneracao_nominal_servidores_fetch", "page": 1,
                                             "per_page": "all", "ano": ano, "mes": f"{mes:02d}"}, SITE_CAMARA))
        dados = r.get("data") or {}
        comp = f"{ano}-{mes:02d}"
        achou = False
        for d in ler_html_camara(dados.get("html") or ""):
            cargo = str(d.get("cargo") or "").strip()
            if mandato(cargo) != "vereador":
                continue
            achou = True
            out.append(_linha(orgao, "vereador", str(d.get("nome") or "").strip(), cargo, comp, bruto_camara(d),
                              _num(d.get("valor_liquido")), str(d.get("vinculo") or "").strip(), SITE_CAMARA))
        if achou:
            publicados.append(comp)
    if not publicados:
        raise SemConsulta("a remuneração nominal da Câmara não tem vereadores nos últimos meses")
    return out, {"consulta": AJAX_CAMARA, "ultimo_mes": publicados[0], "meses_publicados": len(publicados),
                 "cargos": "; ".join(sorted({x.cargo for x in out}))}


def coletar(orgao: dict, meses: int, c: Cliente | None = None) -> tuple[list[Linha], dict]:
    c = c or Cliente(pausa=0.5, tempo=240)
    if orgao.get("orgao") == "prefeitura":
        return coletar_prefeitura(orgao, meses, c)
    return coletar_camara(orgao, meses, c)
