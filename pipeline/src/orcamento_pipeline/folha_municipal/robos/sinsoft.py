"""Robô da Sinsoft (sistema.sinsoft.com.br/portal.<cidade>-rs): portais de prefeituras e Câmaras pequenas do RS.

Como a página faz, sem captcha e sem login (ASP.NET WebForms com DevExpress):
1. Cada órgão tem uma pasta: `portal.<cidade>-rs` (prefeitura) ou `portal.camara.<cidade>-rs` (Câmara). A pasta sai do
   link do PNTP, que pode apontar para qualquer página dela (Pessoal_Executivo.ASPX, Inicio_.aspx, um PDF...).
2. `WebPessoal.aspx` abre a sessão (cookie ASP.NET_SessionId). Sem ela, `Pessoal_Executivo.ASPX` e
   `Pessoal_Legislativo.ASPX` dão erro 500.
3. `Pessoal_Executivo.ASPX` é a folha da prefeitura; `Pessoal_Legislativo.ASPX`, a da Câmara (as duas aparecem nas duas
   pastas do mesmo município). A página traz a lista dos meses (combo "Período", `itemsValue` no script do DevExpress)
   e os campos escondidos do formulário (__VIEWSTATE etc.).
4. Um POST do formulário com o mês escolhido e o botão "txt" (ImageButton6) devolve um CSV (separado por ";") com a
   folha mensal inteira do mês: NOME; ADMISSÃO; FUNÇÃO; HORAS; PADRAO; SETOR; CONTRATUAL; Total de Proventos;
   Total de Descontos. Não há CPF. Uma chamada por mês; o robô guarda só os cargos de mandato.

O bruto é o "Total de Proventos"; o líquido, proventos menos descontos. Só a "FOLHA MENSAL" (o 13º fica de fora).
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

EMPRESAS = ("outra:sinsoft.com.br",)
BASE = "https://sistema.sinsoft.com.br/{pasta}/"
ENTRADA = "WebPessoal.aspx"
PAGINA = {"prefeitura": "Pessoal_Executivo.ASPX", "camara": "Pessoal_Legislativo.ASPX"}
COMBO_MES = "ctl00$MainContent$ASPxComboBox1"
BOTAO_TXT = "ctl00$MainContent$ASPxPageControl1$ImageButton6"
# Na Câmara de Três Palmeiras a função vem cortada: "PRESIDENTE CAMA". Só na Câmara conta como vereador.
_PRESIDENTE_CAMARA = re.compile(r"^\s*PRESIDENTE\s+(DA\s+)?CAM")


class Sessao:
    """GET e POST de formulário com cookie, pausa entre chamadas e novas tentativas (o comum.Http só manda JSON e
    não guarda cookie, e o ASP.NET precisa dos dois)."""

    def __init__(self, pausa: float = 0.6, tentativas: int = 2, tempo: int = 60):
        self.pausa, self.tentativas, self.tempo = pausa, tentativas, tempo
        self._ultima = 0.0
        self.abridor = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def pedir(self, url: str, form: dict | None = None) -> tuple[int, str, bytes]:
        """(status, tipo do conteúdo, corpo)."""
        dados = urllib.parse.urlencode(form).encode() if form is not None else None
        h = {"User-Agent": UA, "Accept": "text/html,*/*;q=0.8"}
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                with self.abridor.open(urllib.request.Request(url, data=dados, headers=h), timeout=self.tempo) as r:
                    return r.status, r.headers.get("Content-Type", ""), r.read()
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == self.tentativas - 1:
                    return e.code, e.headers.get("Content-Type", ""), e.read()
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                erro = e
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")


# --- leitura da página e do CSV ---

def pasta(link: str) -> str:
    m = re.search(r"sinsoft\.com\.br/(portal\.[^/?#]+)", link or "", re.I)
    if not m:
        raise SemConsulta(f"link sem a pasta do portal Sinsoft: {link}")
    return m.group(1)


def campos(pagina: str) -> dict[str, str]:
    """Os campos que o navegador mandaria no POST (escondidos, textos e selects), sem os botões."""
    d = {}
    for m in re.finditer(r"<input\b([^>]*)>", pagina, re.I):
        a = m.group(1)
        nome = re.search(r'\bname="([^"]*)"', a)
        if not nome:
            continue
        tipo = re.search(r'\btype="([^"]*)"', a)
        if tipo and tipo.group(1).lower() in ("submit", "image", "button", "checkbox", "radio"):
            continue
        valor = re.search(r'\bvalue="([^"]*)"', a)
        d[html.unescape(nome.group(1))] = html.unescape(valor.group(1)) if valor else ""
    for m in re.finditer(r'<select\b[^>]*\bname="([^"]*)"[^>]*>(.*?)</select>', pagina, re.S | re.I):
        o = re.search(r'<option\b[^>]*selected="selected"[^>]*value="([^"]*)"', m.group(2), re.I)
        d[html.unescape(m.group(1))] = html.unescape(o.group(1)) if o else ""
    return d


def lista_meses(pagina: str) -> list[tuple[int, int]]:
    """Os meses do combo "Período", do mais novo ao mais velho, sem repetir."""
    i = pagina.find("ASPxClientListBox('MainContent_ASPxComboBox1_DDD_L')")
    if i < 0:
        return []
    fim = pagina.find("new ASPxClient", i + 10)
    m = re.search(r"itemsValue\s*=\s*\[([^\]]*)\]", pagina[i:fim if fim > 0 else None])
    if not m:
        return []
    vistos = {(int(a), int(me)) for me, a in re.findall(r"'(\d{1,2})/(\d{4})'", m.group(1))}
    return sorted(vistos, reverse=True)


def _num(v: str | None) -> float | None:
    s = (v or "").replace("R$", "").strip()
    if not s:
        return None
    s = s.replace(".", "").replace(",", ".") if "," in s else s
    try:
        return float(s)
    except ValueError:
        return None


def ler_csv(corpo: bytes) -> list[dict]:
    """As linhas do CSV da exportação (cabeçalho NOME;...;FUNÇÃO;...), cada uma como {coluna: valor}."""
    try:
        texto = corpo.decode("cp1252")
    except UnicodeDecodeError:
        texto = corpo.decode("latin-1")
    linhas = list(csv.reader(io.StringIO(texto, newline=""), delimiter=";"))
    for i, cab in enumerate(linhas):
        chaves = [sem_acento(c).strip() for c in cab]
        if "NOME" in chaves and "FUNCAO" in chaves:
            return [dict(zip(chaves, r)) for r in linhas[i + 1:] if any(x.strip() for x in r)]
    return []


def mandato_sinsoft(cargo: str, orgao: str) -> str | None:
    m = mandato(cargo)
    if not m and orgao == "camara" and _PRESIDENTE_CAMARA.search(sem_acento(cargo)):
        return "vereador"
    return m


# --- coleta ---

class Sinsoft:
    def __init__(self, sessao: Sessao | None = None):
        self.sessao = sessao or Sessao()

    def pedir(self, url: str, form: dict | None = None) -> tuple[int, str, bytes]:
        return self.sessao.pedir(url, form)

    def abrir(self, base: str, pagina: str) -> str:
        """Abre a sessão e devolve o HTML da página de pessoal."""
        self.pedir(base + ENTRADA)
        st, _, corpo = self.pedir(base + pagina)
        if st != 200:
            raise SemConsulta(f"{base}{pagina} respondeu {st} (a consulta de pessoal não abre; "
                              "talvez só PDF)")
        return corpo.decode("utf-8", "replace")

    def exportar(self, base: str, pagina: str, form: dict, ano: int, mes: int) -> list[dict]:
        f = dict(form)
        f[COMBO_MES] = f["MainContent_ASPxComboBox1_VI"] = f"{mes:02d}/{ano}"
        f[BOTAO_TXT + ".x"], f[BOTAO_TXT + ".y"] = "8", "8"
        st, tipo, corpo = self.pedir(base + pagina, f)
        if st != 200 or "csv" not in tipo.lower():
            raise ConnectionError(f"Sinsoft {base}{pagina} {mes:02d}/{ano}: exportação respondeu {st} {tipo}")
        return ler_csv(corpo)


def coletar(orgao: dict, meses: int, s: Sinsoft | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados e um resumo para o estado."""
    s = s or Sinsoft()  # uma sessão por órgão
    base = BASE.format(pasta=pasta(orgao["link"]))
    pagina = PAGINA[orgao["orgao"]]
    html_pag = s.abrir(base, pagina)
    todos = lista_meses(html_pag)
    if not todos:
        raise SemConsulta(f"{base}{pagina}: a consulta não tem meses publicados")
    form = campos(html_pag)
    escolhidos = todos[:meses]
    fonte = base + pagina
    hoje = date.today().isoformat()
    out, cargos = [], set()
    for ano, mes in escolhidos:
        for r in s.exportar(base, pagina, form, ano, mes):
            cargo = re.sub(r"\s+", " ", r.get("FUNCAO") or "").strip()
            m = mandato_sinsoft(cargo, orgao["orgao"])
            if not m:
                continue
            cargos.add(cargo)
            bruto, desc = _num(r.get("TOTAL DE PROVENTOS")), _num(r.get("TOTAL DE DESCONTOS"))
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="sinsoft", mandato=m,
                nome=re.sub(r"\s+", " ", r.get("NOME") or "").strip(), cargo=cargo,
                competencia=f"{ano}-{mes:02d}", bruto=bruto,
                liquido=round(bruto - desc, 2) if bruto is not None and desc is not None else None,
                situacao="", fonte=fonte, coletado_em=hoje))
    resumo = {"consulta": fonte, "meses_publicados": len(escolhidos),
              "ultimo_mes": f"{todos[0][0]}-{todos[0][1]:02d}", "cargos": "; ".join(sorted(cargos))}
    return out, resumo
