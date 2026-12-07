"""Robô dos portais próprios de Maceió (AL): a Prefeitura e a Câmara Municipal.

Prefeitura — portal.transparencia.maceio.al.gov.br/portal/#/pessoal/remuneracao (Angular, sem captcha nem login).
A página lê a API pública `api.transparencia.maceio.al.gov.br/transparencia-api/api/transparencia` (o app guarda o
endereço cifrado no JavaScript, mas ele aparece em toda chamada do navegador):
- `GET /servidor/?nuAnoMesReferencia=AAAAMM` com filtros opcionais nmServidor, relacaoTrabalho, regimeTrabalho,
  cargoTrabalho e cdOrgao: uma lista JSON (sem paginação) com mês, órgão, matrícula, nome, vínculo, relação de
  trabalho, cargo, valorTotalBruto, valorTotalBeneficios e valorTotalDescontos. A lista traz também o CPF do
  servidor (nuCpf): o robô nunca lê esse campo, só os listados acima.
- Prefeito e vice vêm como relacaoTrabalho "AGENTE POLÍTICO" (cargo "PREFEITO" no GABCIVIL, "VICE-PREFEITO" no GVP):
  um pedido por mês traz os dois. bruto = valorTotalBruto (já soma os benefícios); líquido = bruto − descontos
  (a página mostra "Total Bruto" e "Total Desconto"). Em 04/2026 o prefeito saiu e o vice assumiu: o mês tem as
  duas linhas dele (PREFEITO e VICE-PREFEITO). Quem saiu ainda aparece no mês seguinte com o bruto vazio: essa
  linha fica fora.

Câmara — www.maceio.al.leg.br/transparencia/portal/salarios-subsidiosx (PHP da J.C. Softwares, sem captcha nem
login). A lista mostra nome, cargo e mês, 20 por página, e cada linha abre
`salarios-subsidios-detalhes&matricula=N&mes=MM&ano=AAAA` (remuneração, abono, eventuais, desconto e salário
líquido; o CPF aparece mascarado e o robô não o lê). O robô:
1. baixa o relatório "Excel" do ano (`relatorios/excel_sal_subs.php?servidor=&mes=&ano=AAAA`, uma tabela HTML com
   nome, cargo e mês de todo mundo) e separa os nomes com cargo de vereador;
2. busca cada nome no formulário (`POST salarios-subsidiosx` com servidor, mes vazio e ano): a lista traz a
   matrícula e os meses dele;
3. abre o detalhe de cada mês (o "mês 13" é o 13º salário e fica fora). bruto = remuneração + abono + eventuais; líquido = "Salário Líquido".
"""

from __future__ import annotations

import html
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from ..comum import UA, Linha, SemConsulta, mandato

EMPRESAS = ("maceio",)
API = "https://api.transparencia.maceio.al.gov.br/transparencia-api/api/transparencia"
PAGINA_PREF = "https://portal.transparencia.maceio.al.gov.br/portal/#/pessoal/remuneracao"
CAMARA = "https://www.maceio.al.leg.br/transparencia/portal/"
LISTA_CAMARA = CAMARA + "salarios-subsidiosx"
MESES_VAZIOS = 6     # meses seguidos sem eleito antes de desistir (prefeitura)
ANOS_CAMARA = 2      # exercícios lidos na Câmara (o atual e o anterior)


class Sessao:
    def __init__(self, pausa: float = 0.5, tentativas: int = 3, tempo: int = 120):
        self.pausa, self.tentativas, self.tempo, self._ultima = pausa, tentativas, tempo, 0.0

    def pedir(self, url: str, form: dict | None = None, referer: str | None = None) -> str:
        h = {"User-Agent": UA, "Accept": "application/json, text/html, */*"}
        if referer:
            h["Referer"] = referer
        dados = None
        if form is not None:
            dados = urllib.parse.urlencode(form).encode()
            h["Content-Type"] = "application/x-www-form-urlencoded"
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                with urllib.request.urlopen(urllib.request.Request(url, data=dados, headers=h), timeout=self.tempo) as r:
                    return r.read().decode("utf-8", "replace")
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == self.tentativas - 1:
                    raise ConnectionError(f"{url}: {e.code}") from e
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
                erro = e
            time.sleep(3 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def _num(s) -> float:
    if isinstance(s, (int, float)):
        return float(s)
    s = str(s or "").replace("R$", "").replace("\xa0", "").strip().replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return 0.0


def _meses(hoje: date):
    a, m = hoje.year, hoje.month
    while True:
        yield a, m
        a, m = (a, m - 1) if m > 1 else (a - 1, 12)


# --- prefeitura ---

def url_servidores(ano: int, mes: int) -> str:
    q = {"nuAnoMesReferencia": f"{ano}{mes:02d}", "relacaoTrabalho": "AGENTE POLÍTICO"}
    return f"{API}/servidor/?" + urllib.parse.urlencode(q)


def linhas_prefeitura(regs: list[dict], orgao: dict, hoje: str) -> list[Linha]:
    out = []
    for x in regs:   # só os campos abaixo: o nuCpf da resposta nunca é lido
        cargo = str(x.get("cargo") or "").strip()
        m = mandato(cargo)
        comp = str(x.get("nuAnoMesReferencia") or "")
        bruto = x.get("valorTotalBruto")
        desc = x.get("valorTotalDescontos")
        if m not in ("prefeito", "vice-prefeito") or not re.fullmatch(r"\d{6}", comp) or bruto is None:
            continue   # sem valor: quem saiu ainda aparece no mês seguinte com bruto vazio
        out.append(Linha(
            ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"], municipio=orgao["municipio"],
            orgao=orgao["orgao"], empresa="maceio", mandato=m, nome=str(x.get("nmServidor") or "").strip(),
            cargo=cargo, competencia=f"{comp[:4]}-{comp[4:]}", bruto=round(_num(bruto), 2),
            liquido=None if desc is None else round(_num(bruto) - _num(desc), 2),
            situacao=" / ".join(str(x.get(k) or "").strip() for k in ("sgOrgao", "relacaoTrabalho") if x.get(k)),
            fonte=PAGINA_PREF, coletado_em=hoje))
    return out


def coletar_prefeitura(orgao: dict, meses: int, s: Sessao, hoje: date) -> tuple[list[Linha], dict]:
    out, publicados, vazios, comecou = [], [], 0, False
    for ano, mes in _meses(hoje):
        if len(publicados) >= meses or vazios >= MESES_VAZIOS + (0 if comecou else 6):
            break
        achados = linhas_prefeitura(json.loads(s.pedir(url_servidores(ano, mes), referer=PAGINA_PREF)), orgao,
                                    hoje.isoformat())
        if achados:
            out += achados
            publicados.append(f"{ano}-{mes:02d}")
            vazios, comecou = 0, True
        else:
            vazios += 1
    if not publicados:
        raise SemConsulta("nenhum mês com prefeito ou vice-prefeito (agente político) na API do portal")
    return out, {"consulta": PAGINA_PREF, "ultimo_mes": publicados[0], "meses_publicados": len(publicados),
                 "cargos": "; ".join(sorted({x.cargo for x in out}))}


# --- Câmara ---

def vereadores_do_ano(relatorio: str) -> tuple[list[str], list[str]]:
    """Os nomes com cargo de vereador no relatório anual (tabela HTML: servidor, cargo, "MM / AAAA") e os meses
    ("AAAA-MM", do mais novo ao mais velho) em que eles aparecem."""
    nomes, meses = [], set()
    for corpo in re.findall(r"<tr>(.*?)</tr>", relatorio, re.S):
        cels = [_texto(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", corpo, re.S)]
        if len(cels) >= 3 and mandato(cels[1]) == "vereador":
            if cels[0] not in nomes:
                nomes.append(cels[0])
            ref = re.fullmatch(r"(\d{1,2})\s*/\s*(\d{4})", cels[2])
            if ref and 1 <= int(ref.group(1)) <= 12:   # o mês 13 é o 13º salário
                meses.add(f"{ref.group(2)}-{int(ref.group(1)):02d}")
    return nomes, sorted(meses, reverse=True)


def meses_da_pessoa(lista: str) -> list[tuple[str, str, int, int]]:
    """[(nome, cargo, matrícula, ano, mês)] das linhas da lista de salários (cada uma abre o detalhe)."""
    out = []
    for link, corpo in re.findall(r"<tr onclick=\"location\.href = '([^']+)';\"[^>]*>(.*?)</tr>", lista, re.S):
        m = re.search(r"matricula=(\d+)&mes=(\d+)&ano=(\d+)", link)
        cels = [_texto(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", corpo, re.S)]
        if m and len(cels) >= 2:
            out.append((cels[0], cels[1], m.group(1), int(m.group(3)), int(m.group(2))))
    return out


def detalhe(pagina: str) -> dict:
    """Os valores do detalhe ({rótulo: texto}); só os rótulos de valor e cargo são lidos (o CPF não)."""
    quer = {"Servidor", "Cargo", "Lotação", "Remuneração", "Abono", "Eventuais", "Desconto", "Salário Líquido"}
    out = {}
    for rot, val in re.findall(r"<tr>\s*<td>([^<]+)</td>\s*<td>(.*?)</td>\s*</tr>", pagina, re.S):
        rot = _texto(rot)
        if rot in quer:
            out[rot] = _texto(val)
    return out


def coletar_camara(orgao: dict, meses: int, s: Sessao, hoje: date) -> tuple[list[Linha], dict]:
    por_mes: dict[str, list[Linha]] = {}
    for ano in range(hoje.year, hoje.year - ANOS_CAMARA, -1):
        rel = s.pedir(CAMARA + "relatorios/excel_sal_subs.php?" +
                      urllib.parse.urlencode({"servidor": "", "mes": "", "ano": ano}), referer=LISTA_CAMARA)
        nomes, meses_ano = vereadores_do_ano(rel)
        faltam = set(meses_ano[:max(0, meses - len(por_mes))])
        for nome in (nomes if faltam else []):
            lista = s.pedir(LISTA_CAMARA, {"servidor": nome, "mes": "", "ano": ano, "submit": ""}, LISTA_CAMARA)
            for nm, cargo, matr, a, m in meses_da_pessoa(lista):
                if nm != nome or mandato(cargo) != "vereador" or a != ano or not 1 <= m <= 12:
                    continue
                comp = f"{a}-{m:02d}"
                if comp not in faltam or any(x.nome == nm for x in por_mes.get(comp, [])):
                    continue
                url = f"{CAMARA}salarios-subsidios-detalhes&matricula={matr}&mes={m:02d}&ano={a}"
                d = detalhe(s.pedir(url, referer=LISTA_CAMARA))
                if "Remuneração" not in d:
                    continue
                bruto = _num(d.get("Remuneração")) + _num(d.get("Abono")) + _num(d.get("Eventuais"))
                por_mes.setdefault(comp, []).append(Linha(
                    ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                    municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="maceio", mandato="vereador",
                    nome=nm, cargo=d.get("Cargo") or cargo, competencia=comp, bruto=round(bruto, 2),
                    liquido=_num(d.get("Salário Líquido")), situacao=d.get("Lotação", ""), fonte=LISTA_CAMARA,
                    coletado_em=hoje.isoformat()))
        if len(por_mes) >= meses:
            break
    publicados = sorted(por_mes, reverse=True)[:meses]
    if not publicados:
        raise SemConsulta("nenhum vereador na lista de salários e subsídios da Câmara")
    out = [x for c in publicados for x in por_mes[c]]
    return out, {"consulta": LISTA_CAMARA, "ultimo_mes": publicados[0], "meses_publicados": len(publicados),
                 "cargos": "; ".join(sorted({x.cargo for x in out}))}


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list[Linha], dict]:
    s, hoje = s or Sessao(), hoje or date.today()
    if orgao.get("orgao") == "camara":
        return coletar_camara(orgao, meses, s, hoje)
    return coletar_prefeitura(orgao, meses, s, hoje)
