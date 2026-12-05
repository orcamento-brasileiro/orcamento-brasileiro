"""Robô do portal "Form/RemuneracaoServidores" (ASP.NET WebForms, sem marca de empresa), em servidores próprios.

Achado em 05/12/2026 em quatro órgãos de MG, todos no mesmo endereço de DNS dinâmico (`<id>.sn.mynetname.net`), uma
porta por órgão: Câmara (:9595) e Prefeitura (:8086) de Patrocínio, Prefeitura de Monte Carmelo (:8072) e Câmara de
Iguatama (:8080). O PNTP às vezes guardou outra tela do mesmo portal (`/Form/Servidores`, `/Form/DespesaComPessoal`):
a da remuneração é sempre `/Form/RemuneracaoServidores`. Como o domínio não diz o sistema, os órgãos entram pela
correção do mapa (correcoes.csv, empresa `form-remuneracao`).

Como a página faz, sem captcha nem login:
1. `GET /Form/RemuneracaoServidores` abre a sessão (cookie) e traz o formulário: ano (`drpAno`), mês (`drpMes`, 1 a
   12), tipo de pagamento (`drpTipoPagamento`: 1 = Mensal, 4 = 13º) e nome (`txtDescricao`). O rodapé diz o órgão
   ("© 2026 - Câmara Municipal de Patrocínio").
2. `POST` do formulário com o botão "Pesquisar" (`imgPesquisar`) monta a tabela do mês na sessão.
3. `POST` com o botão de imagem `btnCSV` (x/y) devolve a tabela inteira em CSV: MATRICULA, NOME, FUNCAO, PROVENTOS,
   DESCONTOS, LIQUIDO (valores com vírgula decimal). Sem o passo 2 o CSV vem vazio.
A tabela não tem CPF. Fica só a folha "Mensal"; o bruto é PROVENTOS.
"""

from __future__ import annotations

import csv
import html
import http.cookiejar
import io
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from ..comum import UA, Linha, SemConsulta, mandato, sem_acento

EMPRESAS = ("form-remuneracao",)
TELA = "/Form/RemuneracaoServidores"
MENSAL = "1"
VOLTA = 24           # meses para trás (a partir do atual) em que se procura folha publicada
MESES_VAZIOS = 6     # meses seguidos sem folha, depois do primeiro publicado, antes de desistir
DO_ORGAO = {"prefeitura": {"prefeito", "vice-prefeito"}, "camara": {"vereador"}}
P = "ctl00$MainContent$"


class Sessao:
    """Cookie de sessão, pausa entre chamadas e novas tentativas em erro de rede ou 5xx."""

    def __init__(self, pausa: float = 0.6, tentativas: int = 3, tempo: int = 60):
        self.pausa, self.tentativas, self.tempo, self._ultima = pausa, tentativas, tempo, 0.0
        self._op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def pedir(self, url: str, form: dict | None = None) -> tuple[int, str, bytes]:
        """(status, content-type, corpo)."""
        h = {"User-Agent": UA, "Accept": "text/html,text/csv,*/*"}
        dados = urllib.parse.urlencode(form).encode() if form is not None else None
        if dados is not None:
            h["Content-Type"] = "application/x-www-form-urlencoded"
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                with self._op.open(urllib.request.Request(url, data=dados, headers=h), timeout=self.tempo) as r:
                    return r.status, r.headers.get("Content-Type", ""), r.read()
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == self.tentativas - 1:
                    return e.code, "", e.read()
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                erro = e
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")


# --- ler o HTML e o CSV ---

def endereco(link: str) -> str:
    u = urllib.parse.urlsplit((link or "").strip())
    if not u.netloc:
        raise SemConsulta(f"link sem endereço: {link}")
    return f"{u.scheme or 'http'}://{u.netloc}{TELA}"


def ocultos(pagina: str) -> dict[str, str]:
    out = {}
    for tag in re.findall(r"<input[^>]+>", pagina, re.I):
        if re.search(r'type="hidden"', tag, re.I) and (n := re.search(r'name="([^"]+)"', tag)):
            v = re.search(r'value="([^"]*)"', tag)
            out[html.unescape(n.group(1))] = html.unescape(v.group(1)) if v else ""
    return out


def anos(pagina: str) -> list[int]:
    m = re.search(r'name="' + re.escape(P) + r'drpAno"[^>]*>(.*?)</select>', pagina, re.S)
    return sorted({int(a) for a in re.findall(r'value="(\d{4})"', m.group(1))}, reverse=True) if m else []


def nome_do_orgao(pagina: str) -> str:
    m = re.search(r"&copy;\s*\d{4}\s*-\s*([^<]+)", pagina)
    return html.unescape(m.group(1)).strip() if m else ""


def confere(nome: str, orgao: dict) -> bool:
    """O rodapé é deste órgão? (Câmara ou Prefeitura e a cidade.) Sem rodapé, não dá para conferir: segue."""
    n = re.sub(r"[^A-Z]", "", sem_acento(nome))
    if not n:
        return True
    camara = "CAMARA" in n or "LEGISLATIV" in n
    return camara == (orgao["orgao"] == "camara") and re.sub(r"[^A-Z]", "", sem_acento(orgao["municipio"])) in n


def _num(s: str) -> float | None:
    s = (s or "").strip()
    if "," in s or re.fullmatch(r"\d{1,3}(\.\d{3})+", s):   # "1.234,56", "4097,5", "1.000"
        s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def ler_csv(corpo: bytes) -> list[dict]:
    """As linhas do CSV (o portal manda UTF-8; latin-1 por garantia). Só nome, função e valores: a matrícula fica."""
    try:
        texto = corpo.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = corpo.decode("latin-1")
    out = []
    for r in csv.DictReader(io.StringIO(texto)):
        r = {sem_acento(k or "").strip(): (v or "").strip() for k, v in r.items()}
        if r.get("NOME"):
            out.append({"nome": r["NOME"], "cargo": r.get("FUNCAO", ""), "bruto": _num(r.get("PROVENTOS", "")),
                        "liquido": _num(r.get("LIQUIDO", ""))})
    return out


# --- o portal ---

class Portal:
    def __init__(self, url: str, s: Sessao | None = None):
        self.url, self.s = url, s or Sessao()
        self.pagina = ""

    def abrir(self) -> str:
        st, _, corpo = self.s.pedir(self.url)
        self.pagina = corpo.decode("utf-8", "replace")
        if st >= 400 or P + "drpMes" not in self.pagina:
            raise SemConsulta(f"sem a consulta de remuneração ({st}) em {self.url}")
        return self.pagina

    def _form(self, ano: int, mes: int, botao: dict) -> dict:
        f = ocultos(self.pagina)
        f.update({"__EVENTTARGET": "", "__EVENTARGUMENT": "", P + "drpAno": str(ano), P + "drpMes": str(mes),
                  P + "drpTipoPagamento": MENSAL, P + "txtDescricao": ""})
        f.update(botao)
        return f

    def mes(self, ano: int, mes: int) -> list[dict]:
        st, _, corpo = self.s.pedir(self.url, self._form(ano, mes, {P + "imgPesquisar": "Pesquisar"}))
        if st >= 400:
            raise ConnectionError(f"{self.url}: a pesquisa de {mes:02d}/{ano} respondeu {st}")
        self.pagina = corpo.decode("utf-8", "replace")
        st, tipo, corpo = self.s.pedir(self.url, self._form(ano, mes, {P + "btnCSV.x": "5", P + "btnCSV.y": "5"}))
        if st >= 400:
            raise ConnectionError(f"{self.url}: o CSV de {mes:02d}/{ano} respondeu {st}")
        if "html" in tipo.lower():  # sem o arquivo: a página voltou (sessão perdida?)
            raise ConnectionError(f"{self.url}: o CSV de {mes:02d}/{ano} voltou como página")
        return ler_csv(corpo)


def _antes(ano: int, mes: int) -> tuple[int, int]:
    return (ano - 1, 12) if mes == 1 else (ano, mes - 1)


def coletar(orgao: dict, meses: int, p: Portal | None = None) -> tuple[list[Linha], dict]:
    p = p or Portal(endereco(orgao["link"]))
    pagina = p.abrir()
    nome = nome_do_orgao(pagina)
    if not confere(nome, orgao):
        raise SemConsulta(f"o portal {p.url} é de outro órgão: {nome}")
    lista_anos = anos(pagina)
    hoje = date.today()
    ano, mes = hoje.year, hoje.month
    quero = DO_ORGAO[orgao["orgao"]]
    out, publicados, cargos, vazios, fora = [], [], set(), 0, 0
    for _ in range(VOLTA):
        if len(publicados) >= meses or (publicados and vazios >= MESES_VAZIOS):
            break
        if lista_anos and ano not in lista_anos:
            if ano < min(lista_anos):
                break
            ano, mes = _antes(ano, mes)
            continue
        regs = p.mes(ano, mes)
        if not regs:
            vazios += 1
            ano, mes = _antes(ano, mes)
            continue
        vazios = 0
        publicados.append((ano, mes))
        for r in regs:
            m = mandato(r["cargo"])
            if not m:
                continue
            if m not in quero:
                fora += 1
                continue
            cargos.add(r["cargo"])
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"], municipio=orgao["municipio"],
                orgao=orgao["orgao"], empresa="form-remuneracao", mandato=m, nome=r["nome"], cargo=r["cargo"],
                competencia=f"{ano}-{mes:02d}", bruto=r["bruto"], liquido=r["liquido"], situacao="Mensal",
                fonte=p.url, coletado_em=hoje.isoformat()))
        ano, mes = _antes(ano, mes)
    if not publicados:
        raise SemConsulta(f"nenhuma folha mensal publicada nos últimos {VOLTA} meses em {p.url}")
    consulta = f"{p.url} ({nome})" if nome else p.url
    if fora:
        consulta += f"; {fora} linhas de mandato do outro órgão ficaram de fora"
    return out, {"consulta": consulta, "ultimo_mes": "%d-%02d" % publicados[0],
                 "meses_publicados": len(publicados), "cargos": "; ".join(sorted(cargos))}
