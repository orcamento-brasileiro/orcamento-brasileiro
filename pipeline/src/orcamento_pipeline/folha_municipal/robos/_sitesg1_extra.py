"""Leitores do robô sitesg1 para os sites próprios do lote G1 que dão mais trabalho: PDF por mês achado numa lista,
detalhe por pessoa, ASP.NET com __VIEWSTATE. Não é um robô: `sitesg1` junta `LEITORES_EXTRA` aos seus leitores.

Cada leitor recebe (sessão, base do site, ano, mês, órgão) e devolve as linhas {nome, cargo, bruto, liquido,
situacao} daquele mês; `_mensal.percorrer` (no sitesg1) anda do mês atual para trás e guarda só os eleitos.

- `cmsoutosoares.ba.gov.br` (Câmara de Souto Soares): `transparencia/servidores.php` lista, na seção "Anexos", um
  PDF por mês ("Folha Novembro-2026" → `upload/<md5>.pdf`; o título varia: "Folha - Julho 2025", "Folha Março -
  2025"). O PDF é o relatório "Servidores Provento X Desconto X Líquido", com texto.
- `transparenciaoficial.com` (Câmara de Valente, `cidade3.php?q=3&id=77`): a página traz um calendário com os eventos
  "Folha de Pagamento" (`getPublicationRh.php?id=N`, com a data de publicação); cada um responde uma página que manda
  (location.href) para o PDF em `publish/`. O PDF ("Relatório - Sintético E-TCM") diz o mês no cabeçalho
  ("Mês/Ano: Outubro/2026"): o leitor abre as publicações do mês pedido e do seguinte e fica com a do mês certo.
- `cmaracagi.pb.gov.br` (Câmara de Araçagi): um post por mês, `/folha-pagamento/folha-de-pagamento-<mês sem
  acento>-<ano>/`, com um PDF ("Folha Analítica": Código, Matrícula, Nome, Cargo, Vantagens, Descontos, Líquido).
- `boqueiraodopiaui.pi.leg.br` (Câmara de Boqueirão do Piauí): `/exercicio-AAAA/` lista os PDFs
  `AAAA-MM-FOLHADEPAGAMENTO.pdf` (a pasta de `wp-content/uploads` é a do envio, por isso sai da lista). O PDF traz
  o CPF mascarado entre o nome e o cargo: tudo o que tem dígito sai do nome.
- `jacuipe.al.leg.br` (Câmara de Jacuípe, J.C. Softwares): POST `transparencia/portal/salarios-subsidios` (mes=MM,
  ano=AAAA) lista Servidor, Cargo e Referência do mês, cada linha levando a `salarios-subsidios-detalhes&matricula=
  N&mes=MM&ano=AAAA`; o detalhe dá Remuneração, Abono, Eventuais, Desconto e Salário Líquido. Só os detalhes de quem
  tem cargo de mandato são abertos; o bruto é Remuneração + Abono + Eventuais.
- `cml.pe.gov.br` (Câmara de Limoeiro): `transparencia/pessoal.aspx`, ASP.NET: GET para pegar o __VIEWSTATE, POST com
  ano, mês e o botão CONSULTAR → tabela Período, Matrícula, Nome, Cargo, Lotação, Vínculo, Vencimento Bruto,
  Descontos, Vencimento Líquido. O servidor não manda o certificado intermediário (Let's Encrypt YR1): o leitor usa
  uma sessão própria com um contexto TLS que tem a lista da Mozilla (certifi) mais o YR1 guardado aqui
  (SHA-256 13:94:96:34:…:75:8D:3F, o mesmo de http://yr1.i.lencr.org/). A verificação continua ligada.
- `agora.app.br/public/girau-do-ponciano` (Prefeitura de Girau do Ponciano, Agora): `transparencia/remuneracao-
  nominal?ano=AAAA&mes=M` lista arquivos por órgão (EDUCAÇÃO, PREFEITURA, PREVIDÊNCIA...); só o CSV da PREFEITURA é
  lido (MATRICULA, NOME, ..., CPF, REGIME, CARGO, SECRETARIA, BRUTO, DESCONTOS, LIQUIDO, MES, ANO).

CPF (inteiro ou mascarado), matrícula, datas e lotação nunca são guardados: cada leitor pega só nome, cargo, vínculo e
valores; os PDF e CSV são lidos em memória e não são gravados.
"""

from __future__ import annotations

import csv
import io
import re
import ssl
import unicodedata
from urllib.parse import quote, urljoin

from ..comum import SemConsulta, mandato
from ._mensal import Sessao, num
from ._tabela import linhas as tabela_html, texto

MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
         "novembro", "dezembro"]
DINHEIRO = re.compile(r"\d{1,3}(?:\.\d{3})*,\d{2}")
CARGO_PDF = re.compile(r"((?:VICE[\s-]*)?PREFEIT[OA](?:\s*\(A\))?(?:\s+MUNICIPAL)?|VEREADOR(?:A|\s*\(A\))?"
                       r"(?:\s*-?\s*PRESIDENTE)?)(?![A-ZÀ-Ú])", re.I)
NAO_E_O_ELEITO = re.compile(r"ASSESS|CHEFE|SECRET|GABINETE|DIRETOR|COORDEN|MOTORISTA|CERIMONIAL", re.I)


def sem_acento(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def mes_do_titulo(titulo: str) -> tuple[int, int] | None:
    """(ano, mês) de um título como "Folha Novembro-2026" ou "Folha - Julho 2025"."""
    t = sem_acento(titulo).lower()
    ano = re.search(r"(20\d\d)", t)
    mes = next((i + 1 for i, m in enumerate(MESES) if sem_acento(m) in t), None)
    return (int(ano.group(1)), mes) if ano and mes else None


def linhas_texto(texto_pdf: str) -> list[dict]:
    """As linhas de mandato do texto de um PDF de folha: nome antes do cargo, e os três últimos valores da linha são
    bruto, descontos e líquido. Palavras com dígito (matrícula, código do cargo, CPF mascarado) saem do nome."""
    out = []
    for ln in texto_pdf.splitlines():
        m = CARGO_PDF.search(ln)
        valores = DINHEIRO.findall(ln[m.end():]) if m else []
        if not m or len(valores) < 3:
            continue
        antes = ln[:m.start()]
        if NAO_E_O_ELEITO.search(antes):
            continue
        nome = " ".join(w for w in antes.split() if not re.search(r"[\d*]", w) and w != "-")
        if nome:
            out.append({"nome": nome, "cargo": re.sub(r"\s+", " ", m.group(1)).strip(),
                        "bruto": valores[-3], "liquido": valores[-1]})
    return out


def texto_pdf(corpo: bytes) -> str:
    import pdfplumber

    with pdfplumber.open(io.BytesIO(corpo)) as pdf:
        return "\n".join(pg.extract_text() or "" for pg in pdf.pages)


def linhas_pdf(corpo: bytes) -> list[dict]:
    return linhas_texto(texto_pdf(corpo))


def _pedir_pdf(s: Sessao, url: str) -> bytes | None:
    st, tipo, corpo = s.pedir(url)
    if st == 404:
        return None
    if st >= 400:
        raise ConnectionError(f"{url}: {st}")
    return corpo if corpo[:5] == b"%PDF-" else None


# --- Câmara de Souto Soares ---

def soutosoares(s: Sessao, base: str, ano: int, mes: int, orgao: dict) -> list[dict]:
    if "_anexos" not in orgao:
        pagina = s.texto(f"{base}/transparencia/servidores.php")
        orgao["_anexos"] = {}
        for titulo, arq in re.findall(r'<td>([^<]*)</td>\s*<td[^>]*>\s*<a[^>]*href="(upload/[^"]+\.pdf)"', pagina):
            quando = mes_do_titulo(titulo)
            if quando:
                orgao["_anexos"][quando] = arq
    arq = orgao["_anexos"].get((ano, mes))
    corpo = _pedir_pdf(s, f"{base}/transparencia/{arq}") if arq else None
    return linhas_pdf(corpo) if corpo else []


# --- Câmara de Valente (transparenciaoficial.com) ---

def valente(s: Sessao, base: str, ano: int, mes: int, orgao: dict) -> list[dict]:
    if "_eventos" not in orgao:
        pagina = s.texto(orgao["link"])
        orgao["_eventos"] = [(url, int(a), int(m)) for t, url, a, m in re.findall(
            r"title\s*:\s*'([^']*)'[^{}]*?url\s*:\s*'(getPublicationRh\.php\?id=\d+)'[^{}]*?start\s*:\s*'(\d{4})-(\d\d)",
            pagina) if "folha" in t.lower()]
        orgao["_pdfs"] = {}
    seguinte = (ano + mes // 12, mes % 12 + 1)
    for url, a, m in orgao["_eventos"]:
        if (a, m) not in ((ano, mes), seguinte):
            continue
        if url not in orgao["_pdfs"]:
            pagina = s.texto(f"{base}/{url}")
            destino = re.search(r"location\.href\s*=\s*['\"]([^'\"]+\.pdf)", pagina, re.I)
            corpo = _pedir_pdf(s, quote(urljoin(f"{base}/", destino.group(1)), safe=":/?=&%")) if destino else None
            quando, linhas = None, []
            if corpo:
                tudo = texto_pdf(corpo)
                q = re.search(r"M[êe]s/Ano:\s*([A-Za-zçÇ]+)/(\d{4})", tudo)
                quando = mes_do_titulo(f"{q.group(1)} {q.group(2)}") if q else None
                linhas = linhas_texto(tudo) if quando else []
            orgao["_pdfs"][url] = (quando, linhas)
        quando, linhas = orgao["_pdfs"][url]
        if quando == (ano, mes):
            return linhas
    return []


# --- Câmara de Araçagi ---

def aracagi(s: Sessao, base: str, ano: int, mes: int, orgao: dict) -> list[dict]:
    st, _, corpo = s.pedir(f"{base}/folha-pagamento/folha-de-pagamento-{sem_acento(MESES[mes - 1])}-{ano}/")
    if st == 404:
        return []
    if st >= 400:
        raise ConnectionError(f"{base}: {st}")
    pdf = re.search(r'(?:href|src|data)="([^"]+/wp-content/uploads/[^"]+\.pdf)"', corpo.decode("utf-8", "replace"))
    arq = _pedir_pdf(s, quote(pdf.group(1), safe=":/?=&%")) if pdf else None
    return linhas_pdf(arq) if arq else []


# --- Câmara de Boqueirão do Piauí ---

def boqueirao(s: Sessao, base: str, ano: int, mes: int, orgao: dict) -> list[dict]:
    lista = orgao.setdefault("_exercicio", {})
    if ano not in lista:
        st, _, corpo = s.pedir(f"{base}/exercicio-{ano}/")
        if st >= 400 and st != 404:
            raise ConnectionError(f"{base}/exercicio-{ano}/: {st}")
        lista[ano] = sorted(set(re.findall(r'(?:href|src)="([^"]+\.pdf)"', corpo.decode("utf-8", "replace")))) \
            if st == 200 else []
    nome = f"{ano}-{mes:02d}-FOLHADEPAGAMENTO"
    url = next((u for u in lista[ano] if nome in u.upper().replace("%20", "")), None)
    arq = _pedir_pdf(s, url) if url else None
    return linhas_pdf(arq) if arq else []


# --- Câmara de Jacuípe (J.C. Softwares) ---

def _rotulos(pagina: str, nomes: tuple[str, ...]) -> dict:
    """{rótulo: valor} de uma página de detalhe em que cada valor vem logo depois do seu rótulo."""
    partes = [texto(x) for x in re.split(r"<[^>]+>", pagina)]
    partes = [p for p in partes if p]
    return {p: partes[i + 1] for i, p in enumerate(partes[:-1]) if p in nomes}


def jacuipe(s: Sessao, base: str, ano: int, mes: int, orgao: dict) -> list[dict]:
    lista = f"{base}/transparencia/portal/salarios-subsidios"
    st, _, corpo = s.pedir(lista, form={"mes": f"{mes:02d}", "ano": str(ano), "servidor": ""})
    if st >= 400:
        raise ConnectionError(f"{lista}: {st}")
    out = []
    for tr in re.findall(r"<tr([^>]*)>(.*?)</tr>", corpo.decode("utf-8", "replace"), re.S | re.I):
        detalhe = re.search(r"location\.href\s*=\s*'([^']*salarios-subsidios-detalhes[^']*)'", tr[0])
        c = [texto(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", tr[1], re.S | re.I)]
        if not detalhe or len(c) < 3 or not mandato(c[1]) or f"{mes:02d} / {ano}" not in c[2]:
            continue
        pagina = s.texto(detalhe.group(1))
        r = _rotulos(pagina, ("Servidor", "Cargo", "Vínculo", "Remuneração", "Abono", "Eventuais", "Salário Líquido"))
        partes = [num(r.get(k)) for k in ("Remuneração", "Abono", "Eventuais")]
        bruto = round(sum(p or 0 for p in partes), 2) if partes[0] is not None else None
        out.append({"nome": r.get("Servidor") or c[0], "cargo": r.get("Cargo") or c[1], "bruto": bruto,
                    "liquido": r.get("Salário Líquido"), "situacao": r.get("Vínculo") or ""})
    return out


# --- Câmara de Limoeiro (ASP.NET, sem o certificado intermediário) ---

LETS_ENCRYPT_YR1 = """
-----BEGIN CERTIFICATE-----
MIIE2zCCAsOgAwIBAgIRAKICU/FfJpHAXcHOE7m8yk4wDQYJKoZIhvcNAQELBQAw
LjELMAkGA1UEBhMCVVMxDTALBgNVBAoTBElTUkcxEDAOBgNVBAMTB1Jvb3QgWVIw
HhcNMjUwOTAzMDAwMDAwWhcNMjgwOTAyMjM1OTU5WjAzMQswCQYDVQQGEwJVUzEW
MBQGA1UEChMNTGV0J3MgRW5jcnlwdDEMMAoGA1UEAxMDWVIxMIIBIjANBgkqhkiG
9w0BAQEFAAOCAQ8AMIIBCgKCAQEAoVi8X2xCYgMXvJxNPKp/oF13UMgmPABB07VC
LNDtoXmt9luEZNJSBV10VyT1Pz6LD8Zq1d2gc43WNl1AdRrj4sEnazbOiz0nPpmG
Bp2hui49oZtDIY6wdKeZAi5BbNU20CH6RSBBMLSQ9cXrH8dxdv4PAJ45ssGML68U
SE3BsjC2a6cAN9L5CgXVIQi5tfNiTPoFZZ3S0OlXqLmmtdV95udWAb5b6e/F49Di
CsH0Y00Ag72BVIb1hzynmKe+X0mERBTtsb3BwmpV9ipeBjMLoR/D9cHxHQCWoi5l
TmXwY015J5rGelz1nZjJuxc2kioaX29XJBnhMkP531rSdG5uMwIDAQABo4HuMIHr
MA4GA1UdDwEB/wQEAwIBhjATBgNVHSUEDDAKBggrBgEFBQcDATASBgNVHRMBAf8E
CDAGAQH/AgEAMB0GA1UdDgQWBBQfLzW+RhSCzUCxrnksVXj699Ro+zAfBgNVHSME
GDAWgBTe51tg0CJtQCh9Pw0B/qS1UrRRlDAyBggrBgEFBQcBAQQmMCQwIgYIKwYB
BQUHMAKGFmh0dHA6Ly95ci5pLmxlbmNyLm9yZy8wEwYDVR0gBAwwCjAIBgZngQwB
AgEwJwYDVR0fBCAwHjAcoBqgGIYWaHR0cDovL3lyLmMubGVuY3Iub3JnLzANBgkq
hkiG9w0BAQsFAAOCAgEA0+zvMq3kHig1ddTmmm+RibTr9/RpX7k4buanMMRqbV/y
IvP82zAHN3mvaw+cASuVsdpd0ikjhr4hnhJQLQOzOp2ccKrsdGOAgo0vddeISFAq
EWEV4lmUM3vFF796up+bSgmJ1u6RupDCMxDgF8M3eLvGuj6L0lu3zkQ0KuQLnKxL
tB0oQqn1Idg5CuuGpMvQzk29Pa3D/qHurc0EIM9SxukQuJqq63lxsYyRQFU8yMBO
hq1w5LbfaWNRrz1uklOfI/pYkAb2E2MTZrAMQkBIE2S8Jt1F8gRc96o/xOsrgvSk
a84AisX6xq1lz1Z7jGvrnXc4TMcjxZTjiTaihcYI1JIXZiLtEMSCa5l3cu8YWd6z
dLRQlqRdclVjuQfNHawRJ6GWlkK0QJosivTKwdBw3KxEtzGo8yMHERbsy57gP1UX
HOMcmZYQC0gtyR3SxfenIM/MxC3Ia2Ypab/kQ/CTnlIn2KQ5JUC6NYrGCbhFN9bp
5lKJStEwCUnLpntcrXk5XVDCNv/5RyWpRThkGOV7GetKkQ0qAY8hCzWK6oqnAhDZ
cjlYVdWfqOw3DIOX6EDNBgAqHarRVxyF9QZdOaXSyPJ0ueD2BYJEBgaCGQ8rAaU/
Qc123V5LTXDZW4CcsPBDyhy4v+c8hClAyw/IkJlfBqxB9D+/wvIMHgECZ4ptP6o=
-----END CERTIFICATE-----
"""


def contexto_limoeiro() -> ssl.SSLContext:
    import certifi

    ctx = ssl.create_default_context(cafile=certifi.where())
    ctx.load_verify_locations(cadata=LETS_ENCRYPT_YR1.strip())
    return ctx


def limoeiro(s: Sessao, base: str, ano: int, mes: int, orgao: dict) -> list[dict]:
    if "_sessao_tls" not in orgao:   # sessão própria, com o contexto TLS que tem o intermediário
        orgao["_sessao_tls"] = Sessao(pausa=0.6, tempo=60, tls=contexto_limoeiro())
    s = orgao["_sessao_tls"]
    url = f"{base}/transparencia/pessoal.aspx"
    pagina = s.texto(url)
    form = dict(re.findall(r'<input[^>]*type="hidden"[^>]*name="([^"]+)"[^>]*value="([^"]*)"', pagina))
    anos = re.search(r'name="ctl00\$mp1\$listAno"[^>]*>(.*?)</select>', pagina, re.S)
    if anos and f'value="{ano}"' not in anos.group(1):
        return []
    form.update({"ctl00$mp1$listAno": str(ano), "ctl00$mp1$listMes": f"{mes:02d}", "ctl00$mp1$listItem": "NOME",
                 "ctl00$mp1$Button1": "CONSULTAR"})
    resposta = s.texto(url, form)
    out = []
    for c in tabela_html(resposta, so_corpo=False):
        if len(c) >= 9 and re.fullmatch(rf"0?{mes}/{ano}", c[0]):   # o período vem "9/2026" ou "10/2026"
            out.append({"nome": c[2], "cargo": c[3], "bruto": c[6], "liquido": c[8], "situacao": c[5]})
    return out


# --- Prefeitura de Girau do Ponciano (Agora) ---

def girau(s: Sessao, base: str, ano: int, mes: int, orgao: dict) -> list[dict]:
    raiz = re.match(r"(https?://[^/]+/public/[^/]+)", orgao["link"])
    if not raiz:
        raise SemConsulta(f"link do Agora sem o nome da cidade: {orgao['link']}")
    lista = f"{raiz.group(1)}/transparencia/remuneracao-nominal"
    pagina = s.texto(f"{lista}?ano={ano}&mes={mes}")
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", pagina, re.S | re.I):
        c = [texto(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S | re.I)]
        baixar = re.search(r'href="([^"]*/remuneracao-nominal/\d+/download)"', tr)
        if not baixar or len(c) < 2 or not c[0].upper().startswith("PREFEITURA") or mes_do_titulo(c[1]) != (ano, mes):
            continue
        st, _, corpo = s.pedir(baixar.group(1))
        if st >= 400:
            raise ConnectionError(f"{baixar.group(1)}: {st}")
        tab = corpo.decode("utf-8-sig", "replace")
        sep = ";" if tab.split("\n", 1)[0].count(";") > tab.split("\n", 1)[0].count(",") else ","
        for r in csv.DictReader(io.StringIO(tab), delimiter=sep):
            out.append({"nome": r.get("NOME"), "cargo": r.get("CARGO"), "bruto": r.get("BRUTO"),
                        "liquido": r.get("LIQUIDO"), "situacao": r.get("REGIME") or ""})
    return out


LEITORES_EXTRA = {
    "cmsoutosoares.ba.gov.br": soutosoares,
    "transparenciaoficial.com": valente,
    "cmaracagi.pb.gov.br": aracagi,
    "boqueiraodopiaui.pi.leg.br": boqueirao,
    "jacuipe.al.leg.br": jacuipe,
    "cml.pe.gov.br": limoeiro,
    "agora.app.br": girau,
}
