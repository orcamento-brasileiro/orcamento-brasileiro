"""Robô da AOS Software (transparencia.aossoftware.com.br, ecom.aossoftware.com.br): prefeituras e Câmaras do PI e do RN.

O portal é ASP.NET WebForms com componentes DevExpress, sem captcha e sem login. Como a página faz:
1. `Default.aspx` abre a sessão (cookie) e traz o código da entidade (`hfCodigoEntidade`) e o exercício atual
   (`lblExercicio`).
2. `POST Default.aspx/RecuperarDados` (JSON: {"strLnkButtonID": "LnkServidores", "strExercicio": ano,
   "strEmpresa": entidade}) põe o ano escolhido na sessão. É o que o menu "Servidores" faz antes de abrir a página.
3. `Servidores.aspx` é o formulário da folha. Marcar "Folha Mensal" (rádio `rbTipoRefMensal`) é um postback; depois o
   botão "Exportar para .CSV" (`btnExportarCSV`, um botão de imagem) devolve, num arquivo só, a folha mensal de todos
   os meses do ano: Referência ("Folha Mensal - Novembro"), Nome, Cargo, Vínculo, Proventos, Descontos, Líquido etc.

O portal não deixa pedir só alguns cargos na exportação, então o arquivo do ano vem com todos os servidores; o robô
guarda só prefeito, vice e vereadores (comum.mandato) e descarta o resto na hora. A coluna "CPF" vem mascarada
("123.XXX.XXX-45"), e o robô não a lê.
"""

from __future__ import annotations

import csv
import html
import http.cookiejar
import io
import json
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from ..comum import UA, Linha, SemConsulta, mandato, sem_acento
from ...fontes import CONTEXTO_TLS

EMPRESAS = ("outra:aossoftware.com.br",)   # valores da coluna `empresa` do orgaos.csv que este robô atende

MESES = {"JANEIRO": 1, "FEVEREIRO": 2, "MARCO": 3, "ABRIL": 4, "MAIO": 5, "JUNHO": 6, "JULHO": 7, "AGOSTO": 8,
         "SETEMBRO": 9, "OUTUBRO": 10, "NOVEMBRO": 11, "DEZEMBRO": 12}


class AnoIndisponivel(Exception):
    """O portal não oferece este exercício (RecuperarDados responde 500)."""


class Sessao:
    """GET e POST (formulário ou JSON) com cookie, pausa entre chamadas e novas tentativas. O comum.Http não guarda
    cookie nem manda formulário, e o WebForms precisa dos dois."""

    def __init__(self, pausa: float = 0.5, tentativas: int = 3, tempo: int = 120):
        self.pausa, self.tentativas, self.tempo = pausa, tentativas, tempo
        self._ultima = 0.0
        cookies = urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
        self.abridor = urllib.request.build_opener(cookies, urllib.request.HTTPSHandler(context=CONTEXTO_TLS))
        # Alguns portais (porta 8026 etc.) estão com o certificado vencido. Os dados são públicos e só vão filtros:
        # nesse caso o robô repete sem conferir o certificado (como o fiorilli.py).
        sem = ssl.create_default_context()
        sem.check_hostname, sem.verify_mode = False, ssl.CERT_NONE
        self.abridor_sem_conferir = urllib.request.build_opener(cookies, urllib.request.HTTPSHandler(context=sem))
        self.conferir = True

    def pedir(self, url: str, form: dict | None = None, corpo_json=None) -> tuple[int, str, bytes]:
        """(status, tipo do conteúdo, corpo)."""
        h = {"User-Agent": UA, "Accept": "text/html,application/json;q=0.9,*/*;q=0.8"}
        dados = None
        if form is not None:
            dados = urllib.parse.urlencode(form).encode()
            h["Content-Type"] = "application/x-www-form-urlencoded"
        elif corpo_json is not None:
            dados = json.dumps(corpo_json).encode()
            h["Content-Type"] = "application/json; charset=utf-8"
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            abridor = self.abridor if self.conferir else self.abridor_sem_conferir
            try:
                with abridor.open(urllib.request.Request(url, data=dados, headers=h), timeout=self.tempo) as r:
                    return r.status, r.headers.get("Content-Type") or "", r.read()
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == self.tentativas - 1:
                    return e.code, e.headers.get("Content-Type") or "", e.read()
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                if self.conferir and isinstance(getattr(e, "reason", None), ssl.SSLCertVerificationError):
                    self.conferir = False
                    continue
                erro = e
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")


# --- leitura do HTML do WebForms ---

def campos_do_form(pagina: str) -> dict[str, str]:
    """Os campos que o navegador mandaria num postback: inputs com nome, menos botões e rádios não marcados."""
    f = {}
    for m in re.finditer(r"<input\b([^>]*)>", pagina, re.I):
        a = {k.lower(): v for k, v in re.findall(r'([\w$:.-]+)="([^"]*)"', m.group(1))}
        nome = a.get("name")
        if not nome:
            continue
        tipo = a.get("type", "text").lower()
        if tipo in ("submit", "image", "button", "file", "reset"):
            continue
        if tipo in ("radio", "checkbox") and not re.search(r"\bchecked\b", m.group(1), re.I):
            continue
        f[nome] = html.unescape(a.get("value", ""))
    return f


def valor_do_campo(pagina: str, id_: str) -> str | None:
    m = re.search(r'<input[^>]*\bid="%s"[^>]*>' % re.escape(id_), pagina, re.I)
    if not m:
        return None
    v = re.search(r'\bvalue="([^"]*)"', m.group(0))
    return html.unescape(v.group(1)) if v else ""


def base_do_link(link: str) -> str:
    """'https://transparencia.aossoftware.com.br/PMACARI/Default.aspx?AcessoIndividual=LnkServidores'
    -> 'https://transparencia.aossoftware.com.br/PMACARI/'."""
    link = (link or "").strip()
    if not re.match(r"https?://[^/]*aossoftware\.com\.br", link, re.I):
        raise SemConsulta(f"link fora da AOS: {link}")
    base = re.split(r"[?#]", link)[0]
    base = re.sub(r"(?i)/[^/]*\.aspx$", "/", base)
    return base if base.endswith("/") else base + "/"


# --- leitura do CSV exportado ---

def ler_csv(dados: bytes) -> list[dict]:
    try:
        texto = dados.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = dados.decode("latin-1")
    linhas = list(csv.reader(io.StringIO(texto), delimiter=";"))
    if not linhas:
        return []
    cab = _valores_sem_titulo([sem_acento(c).strip() for c in linhas[0]], linhas[1:])
    usar = [i for i, c in enumerate(cab) if "CPF" not in c]  # a coluna do CPF (mascarado) nem entra
    return [{cab[i]: r[i] for i in usar if i < len(r)} for r in linhas[1:] if any(x.strip() for x in r)]


def _valores_sem_titulo(cab: list[str], linhas: list[list[str]]) -> list[str]:
    """Em alguns portais (Campo Alegre do Fidalgo) as colunas de valor saem na exportação com o título "S;S;S".
    Se não houver Proventos nem Líquido e houver três colunas seguidas com o mesmo título curto em que a terceira é
    a primeira menos a segunda, elas são Proventos, Descontos e Líquido."""
    if {"PROVENTOS", "LIQUIDO"} & set(cab):
        return cab
    for i in range(len(cab) - 2):
        if len(cab[i]) <= 2 and cab[i] == cab[i + 1] == cab[i + 2] and cab.count(cab[i]) == 3:
            contas = [(_num(r[i]), _num(r[i + 1]), _num(r[i + 2])) for r in linhas if len(r) > i + 2]
            contas = [c for c in contas if None not in c and c[0]]
            if contas and all(abs(p - d - l) < 0.02 for p, d, l in contas):
                return cab[:i] + ["PROVENTOS", "DESCONTOS", "LIQUIDO"] + cab[i + 3:]
    return cab


def mes_da_referencia(ref: str) -> int | None:
    """'Folha Mensal - Novembro' -> 11; outras folhas (13º, férias, rescisão) -> None."""
    r = sem_acento(ref)
    if not r.startswith("FOLHA MENSAL"):
        return None
    m = re.search(r"-\s*([A-Z]+)\s*$", r)
    return MESES.get(m.group(1)) if m else None


def _num(v) -> float | None:
    s = str(v or "").replace("R$", "").strip()
    if not s:
        return None
    s = s.replace(".", "").replace(",", ".") if "," in s else s
    try:
        return float(s)
    except ValueError:
        return None


class Aos:
    def __init__(self, base: str, sessao: Sessao | None = None):
        self.base = base
        self.sessao = sessao or Sessao()

    def pedir(self, caminho: str, form: dict | None = None, corpo_json=None) -> tuple[int, str, bytes]:
        return self.sessao.pedir(self.base + caminho, form, corpo_json)

    def inicio(self) -> tuple[str, int]:
        """(código da entidade, exercício atual) da página inicial."""
        st, _, corpo = self.pedir("Default.aspx")
        pagina = corpo.decode("utf-8", "replace")
        if st >= 400:
            raise ConnectionError(f"AOS {self.base}: página inicial deu {st}")
        if re.search(r"captcha", pagina, re.I):
            raise SemConsulta("o portal pede captcha")
        entidade = valor_do_campo(pagina, "hfCodigoEntidade")
        ano = valor_do_campo(pagina, "lblExercicio")
        if not entidade:
            raise SemConsulta(f"página inicial sem o código da entidade ({self.base})")
        bloq = re.search(r'id="LnkServidores"[^>]*\bBloqueado="([^"]*)"', pagina, re.I)
        if bloq and bloq.group(1).strip().lower() in ("true", "1", "s", "sim"):
            raise SemConsulta("a entidade bloqueou a página de servidores")
        if re.search(r'<li[^>]*id="LnkMenuPessoal"[^>]*display:\s*none', pagina, re.I):
            # A entidade desligou o menu Pessoal: a página de servidores responde 500 (Câmaras de Ilha Grande e
            # Bertolínia, PI, dez/2026). O portal não publica a folha; não é falha a tentar de novo.
            raise SemConsulta("a entidade desligou o menu Pessoal no portal (sem a folha por pessoa)")
        return entidade, int(ano) if (ano or "").isdigit() else date.today().year

    def folha_do_ano(self, entidade: str, ano: int) -> list[dict] | None:
        """As linhas da folha mensal do ano (todos os meses), como vêm na exportação; None se o portal não exportar."""
        st, _, corpo = self.pedir("Default.aspx/RecuperarDados", corpo_json={
            "strLnkButtonID": "LnkServidores", "strExercicio": str(ano), "strEmpresa": entidade})
        if st >= 500:
            raise AnoIndisponivel(f"AOS {self.base}: RecuperarDados deu {st} para {ano}")
        if st >= 400:
            raise ConnectionError(f"AOS {self.base}: RecuperarDados deu {st}")
        st, _, corpo = self.pedir("Servidores.aspx")
        pagina = corpo.decode("utf-8", "replace")
        if st >= 400:
            raise ConnectionError(f"AOS {self.base}: a página de servidores deu {st}")
        if 'name="btnExportarCSV"' not in pagina:
            raise SemConsulta("a página de servidores não tem a exportação")
        if 'id="rbTipoRefMensal"' in pagina:  # só a folha mensal (sem 13º, férias, rescisão)
            form = campos_do_form(pagina) | {"TipoRef": "rbTipoRefMensal", "__EVENTTARGET": "rbTipoRefMensal",
                                             "__EVENTARGUMENT": ""}
            st, _, corpo = self.pedir("Servidores.aspx", form)
            pagina = corpo.decode("utf-8", "replace")
            if st >= 400:
                raise ConnectionError(f"AOS {self.base}: escolher a folha mensal deu {st}")
        form = campos_do_form(pagina) | {"__EVENTTARGET": "", "__EVENTARGUMENT": "",
                                         "btnExportarCSV.x": "8", "btnExportarCSV.y": "8"}
        st, tipo, corpo = self.pedir("Servidores.aspx", form)
        if st >= 400:
            raise ConnectionError(f"AOS {self.base}: exportação deu {st}")
        if "csv" not in tipo.lower() and "octet" not in tipo.lower():
            return None  # o portal devolveu a página de novo, sem arquivo
        return ler_csv(corpo)


def coletar(orgao: dict, meses: int, a: Aos | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    base = base_do_link(orgao["link"])
    a = a or Aos(base)
    entidade, ano = a.inicio()
    por_mes: dict[tuple[int, int], list[dict]] = {}
    exporta = False  # o portal devolveu o arquivo ao menos uma vez (mesmo sem linhas)
    for ano_ in range(ano, ano - 3, -1):  # o ano atual e os anteriores até ter `meses` meses
        if len(por_mes) >= meses:
            break
        try:
            folha = a.folha_do_ano(entidade, ano_)
        except AnoIndisponivel:
            if ano_ == ano:
                raise ConnectionError(f"AOS {base}: o portal falhou ao abrir o exercício {ano}") from None
            break  # o portal não tem anos anteriores a este
        exporta = exporta or folha is not None
        for r in folha or []:
            mes = mes_da_referencia(r.get("REFERENCIA", ""))
            if mes:
                por_mes.setdefault((ano_, mes), []).append(r)
    if not por_mes:
        raise SemConsulta("a folha mensal está vazia no portal" if exporta else "o portal não exporta a folha")
    # As colunas da exportação são as que a entidade deixou à vista na tela: há portais sem nome ou sem cargo.
    colunas = set().union(*(r.keys() for linhas in por_mes.values() for r in linhas[:1]))
    if "CARGO" not in colunas:
        raise SemConsulta("a folha publicada não mostra o cargo")
    if not colunas & {"PROVENTOS", "LIQUIDO"}:
        raise SemConsulta("a folha publicada não mostra os valores")
    todos_meses = sorted(por_mes, reverse=True)[:meses]
    cargos = sorted({r.get("CARGO", "").strip() for m in todos_meses for r in por_mes[m] if mandato(r.get("CARGO", ""))})
    resumo = {"consulta": "Servidores.aspx (CSV)", "meses_publicados": len(todos_meses),
              "ultimo_mes": f"{todos_meses[0][0]}-{todos_meses[0][1]:02d}", "cargos": "; ".join(cargos)}
    hoje = date.today().isoformat()
    out = []
    for ano_, mes in todos_meses:
        for r in por_mes[(ano_, mes)]:
            cargo = r.get("CARGO", "").strip()
            m = mandato(cargo)
            if not m:
                continue
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa=orgao.get("empresa") or EMPRESAS[0],
                mandato=m, nome=re.sub(r"\s+", " ", r.get("NOME", "")).strip(), cargo=cargo,
                competencia=f"{ano_}-{mes:02d}", bruto=_num(r.get("PROVENTOS")), liquido=_num(r.get("LIQUIDO")),
                situacao=r.get("VINCULO", "").strip(), fonte=base + "Servidores.aspx", coletado_em=hoje))
    if out and not any(x.bruto or x.liquido for x in out):
        # Ex.: Aroeiras do Itaim esconde o nome e publica proventos em branco e líquido zero para todos.
        raise SemConsulta("a folha publicada não traz os valores dos eleitos (tudo em branco ou zero)")
    return out, resumo
