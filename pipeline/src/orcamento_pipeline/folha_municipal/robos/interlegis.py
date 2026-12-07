"""Robô das Câmaras com o Portal Modelo do Interlegis (sites Plone `<cidade>.<uf>.leg.br`): 52 órgãos no PNTP 2026.

O Portal Modelo é um site de conteúdo, não um sistema de folha. Cada Câmara publica a folha do seu jeito:
- arquivos por mês numa pasta do site (PDF, CSV, XLSX), cada um no formato do programa de folha da Câmara;
- um link ou uma moldura (iframe) para o portal de outra empresa (cidade360, Agili, Memory, e outras sem robô);
- nada por mês (só a tabela de cargos e salários, leis, a estrutura da Câmara).

O que o robô faz:
1. Anda pelas páginas do site a partir do link do PNTP (no máximo `PAGINAS` páginas, primeiro as que falam de folha,
   remuneração, pessoal e dos anos recentes) e junta os arquivos e os endereços de fora.
2. Lê o mês e o ano no título e no nome de cada arquivo ("FOLHA DE PAG JANEIRO 2026", "folha-de-pagamento-2026-01.csv",
   "Folha de Pagamento - 5 - 2025.pdf", a pasta "2026/maio"...). Ficam de fora 13º, férias, diárias, rescisões,
   estagiários, terceirizados e tabelas de cargos.
3. Lê os arquivos dos últimos meses: CSV e XLSX pelo cabeçalho das colunas; PDF pelo texto de cada linha (o nome, o
   cargo de mandato e os valores na mesma linha, ou os totais nas linhas logo abaixo). PDF que é só imagem não se lê.
4. Sem arquivos por mês, diz para onde o site manda. Quando é uma empresa que já tem robô (cidade360, Agili, Memory),
   o órgão fica sem-consulta com "link aponta para <empresa>": quem corrige é o mapa (orgaos.csv), e o robô daquela
   empresa coleta. Assim dois robôs não gravam o mesmo órgão.

Bruto e líquido: pelo nome da coluna quando há cabeçalho; numa linha de PDF com vários valores, o bruto é o maior e o
líquido é o valor que fecha a conta "bruto − descontos"; com um valor só, o cabeçalho diz se é líquido.

Alguns PDFs publicados trazem o CPF completo das pessoas (e até a conta bancária). O robô nunca lê o CPF: só o nome,
o cargo e os valores.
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
from dataclasses import dataclass, replace
from datetime import date

from ..comum import UA, Http, Linha, SemConsulta, eleitos_2024, mandato, sem_acento, so_letras

EMPRESAS = ("interlegis",)
PAGINAS = 45          # páginas do site visitadas por órgão
ANOS_PARA_TRAS = 2      # folha mais antiga que isso não entra (ex.: em 2026, só de 2024 para cá)
TENTATIVAS_A_MAIS = 12   # meses listados a mais que o robô tenta quando o arquivo de um mês não abre
TAMANHO_MAXIMO = 25_000_000

# --- 1. Andar pelo site -------------------------------------------------------------------------------------------

_ARQUIVO = re.compile(r"(at_download/file|@@download/file|\.(pdf|xlsx|xls|csv|ods|txt)$)", re.I)
_EXTENSAO = re.compile(r"\.(pdf|xlsx|xls|csv|ods|odt|txt|docx?)$", re.I)
_PULAR = re.compile(r"/author/|/@@(?!download)|/login|/sendto|/rss|/RSS|/search|/acl_users|/portal_|/sitemap|"
                    r"/contact|/accessibility|/download-(json|xls|txt|html)$|/download$|/event_listing|"
                    r"/noticias|/processo-legislativo|/enquetes|/boletins|/videos|/fotos|/agenda|/eventos|"
                    r"\.(jpe?g|png|gif|css|js|svg|ico|mp4|mp3|zip|rar)$", re.I)
_ASSUNTO = re.compile(r"FOLHA|REMUNERA|PAGAMENTO|SERVIDOR|PESSOAL|RECURSOS.?HUMANOS|SUBSIDIO|VEREADOR|SALARI|"
                      r"PROVENTO|NOMINAL|GESTAO.?DE.?PESSOAS|RELACAO.?DE.?VALORES|FUNCIONARIO|RH\b", re.I)
_ANO_VELHO = re.compile(r"(?<!\d)(19\d\d|20(0\d|1\d|2[0-3]))(?!\d)")
_ANO_NOVO = re.compile(r"(?<!\d)20(2[4-9])(?!\d)")
# Raízes comuns do Portal Modelo, para quando o link do PNTP é a página inicial.
RAIZES = ("transparencia/recursos-humanos", "transparencia/gestao-de-pessoas", "transparencia/pessoal",
          "transparencia/folha-de-pagamento", "transparencia")

# Empresas que já têm robô, pelo trecho do endereço -> o valor da coluna `empresa` que o mapa deveria ter.
COM_ROBO = {"cidade360.cloud": "outra:cidade360.cloud", "agilicloud.com.br": "agili",
            "agilirn.com.br": "outra:agilirn.com.br", "memory.com.br": "memory"}
# Endereços de fora que não são a folha (redes sociais, vídeo, leis, diário oficial...).
_FORA_IGNORAR = re.compile(r"facebook|twitter|instagram|youtube|youtu\.be|linkedin|flickr|google|wa\.me|whatsapp|"
                           r"interlegis\.leg\.br|atricon|vlibras|gov\.br/acessoainformacao|leismunicipa|cespro|"
                           r"diariomunicipal|diariooficial|tce\.|mpmg|camara\.leg\.br|senado|tiktok|goo\.gl|"
                           r"tvcamara|sapl\.|wikimedia|dados\.gov|json\.org|creativecommons|plone|w3\.org|"
                           r"radardatransparencia|gov\.br$", re.I)


@dataclass
class Arquivo:
    titulo: str
    url: str
    ano: int = 0
    mes: int = 0


class Site:
    """O site da Câmara: páginas e arquivos, com a pausa do comum.Http."""

    def __init__(self, http: Http | None = None):
        self.http = http or Http(pausa=0.6, tentativas=2, tempo=90)

    def baixar(self, url: str) -> tuple[int, str, bytes, str]:
        """(status, tipo do conteúdo, corpo, endereço final)."""
        return _baixar(self.http, url)

    def arquivo(self, url: str) -> tuple[int, str, bytes, str]:
        """Como baixar, mas sem baixar de novo o que o passeio pelo site já trouxe. No Plone 6 o endereço do
        arquivo abre uma página; o arquivo mesmo está em `<endereço>/@@download/file`."""
        r = getattr(self, "_guardado", {}).pop(url, None) or self.baixar(url)
        if r[0] == 200 and "html" in r[1] and "download" not in url:
            r2 = self.baixar(url.rstrip("/") + "/@@download/file")
            if r2[0] == 200 and "html" not in r2[1]:
                return r2
        return r

    def guardar(self, url: str, resposta: tuple[int, str, bytes, str]) -> None:
        if not hasattr(self, "_guardado"):
            self._guardado = {}
        self._guardado[url] = resposta


def _baixar(http: Http, url: str) -> tuple[int, str, bytes, str]:
    """GET com o comum.Http, devolvendo também o tipo do conteúdo e o endereço final (depois de redirecionar)."""
    h = {"User-Agent": UA, "Accept": "text/html,application/pdf,*/*"}
    erro = None
    for i in range(http.tentativas):
        espera = http.pausa - (time.monotonic() - http._ultima)
        if espera > 0:
            time.sleep(espera)
        http._ultima = time.monotonic()
        try:
            with urllib.request.urlopen(urllib.request.Request(_seguro(url), headers=h), timeout=http.tempo) as r:
                return r.status, r.headers.get("Content-Type", ""), r.read(TAMANHO_MAXIMO), r.geturl()
        except urllib.error.HTTPError as e:
            if e.code < 500 or i == http.tentativas - 1:
                return e.code, e.headers.get("Content-Type", "") if e.headers else "", b"", url
            erro = e
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
            erro = e
        time.sleep(2 * (i + 1))
    raise ConnectionError(f"{url}: {erro}")


def _seguro(url: str) -> str:
    """Endereço com espaços e acentos escapados (os arquivos do Plone têm nomes como 'Folha de Pagamento')."""
    p = urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit((p.scheme, p.netloc, urllib.parse.quote(urllib.parse.unquote(p.path), safe="/@+:;,=()~"),
                                    p.query, ""))


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def miolo(pagina: str) -> str:
    """O conteúdo da página, sem menus nem rodapé (no Plone: #content-core, ou #content)."""
    for padrao in (r'id="content-core"(.*?)(?:id="portal-footer|<footer|id="viewlet-below-content)',
                   r'id="content"(.*?)(?:id="portal-footer|<footer)', r"<main(.*?)</main>"):
        m = re.search(padrao, pagina, re.S)
        if m:
            return m.group(1)
    return ""


def links(pagina: str, base: str) -> list[tuple[str, str]]:
    """(texto, endereço absoluto) dos links e molduras do conteúdo."""
    corpo = miolo(pagina)
    out = [(_texto(t), urllib.parse.urljoin(base, html.unescape(h).strip()))
           for h, t in re.findall(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', corpo, re.S)]
    out += [("[moldura]", urllib.parse.urljoin(base, html.unescape(h).strip()))
            for h in re.findall(r'<iframe[^>]+src="([^"]+)"', pagina)]
    return out


def _host(url: str) -> str:
    """O host sem "www." e sem a porta padrão: o link do PNTP "https://www.x.leg.br:443/" e os links da página para
    "https://www.x.leg.br/..." são o mesmo site (antes, o robô achava que o site mandava para fora de si mesmo)."""
    p = urllib.parse.urlsplit(url)
    host = p.netloc.lower().removeprefix("www.")
    if (p.scheme, p.port) in (("https", 443), ("http", 80)):
        host = host.rsplit(":", 1)[0]
    return host


def _sem_view(url: str) -> str:
    url = url.split("#")[0]
    return url[:-5] if url.endswith("/view") else url


def _prioridade(texto: str, url: str) -> int:
    s = sem_acento(texto + " " + urllib.parse.unquote(url))
    p = 0
    if _ASSUNTO.search(s):
        p -= 2
    novos = [int(a) for a in re.findall(r"(?<!\d)(20[2-9]\d)(?!\d)", s) if int(a) >= 2024]
    if novos:
        p -= max(novos) - 2020   # 2026 antes de 2025
    elif _ANO_VELHO.search(sem_acento(texto)):
        p += 5   # pasta de um ano antigo: por último
    return p


def explorar(site: Site, link: str) -> tuple[list[Arquivo], dict[str, str], str]:
    """Anda pelo site a partir do link: (arquivos com título, {host de fora: endereço}, endereço de saída)."""
    inicio = re.sub(r"^(https://[^/:]+):443(?=/|$)|^(http://[^/:]+):80(?=/|$)", r"\1\2", _sem_view(link.strip()))
    host = _host(inicio)
    vistos: set[str] = set()
    fila: list[tuple[int, int, str]] = [(0, 0, inicio)]
    arquivos: dict[str, Arquivo] = {}
    fora: dict[str, str] = {}
    saida = ""
    titulos: dict[str, str] = {}   # o texto do link de cada página (o título de um arquivo aberto pelo "/view")
    paginas = 0
    raiz = urllib.parse.urlsplit(inicio)
    raizes = [f"{raiz.scheme}://{raiz.netloc}/{r}" for r in RAIZES]
    site.pede_login = []   # páginas de pessoal que mostram o formulário de login do Plone (Junqueiro, dez/2026)
    while fila and paginas < PAGINAS:
        fila.sort()
        _, prof, url = fila.pop(0)
        if url in vistos:
            continue
        vistos.add(url)
        try:
            st, tipo, corpo, final = site.baixar(url)
        except ConnectionError:
            if not paginas:
                raise   # o próprio link não abre: erro do órgão
            paginas += 1
            continue    # uma página do meio que não responde: segue com as outras
        paginas += 1
        if _host(final) != host and paginas == 1:
            saida = final   # o link já leva para fora (ex.: "transparencia-proventos" -> sistema da Câmara)
        if st != 200:
            continue
        if "html" not in tipo:
            if _EXTENSAO.search(urllib.parse.unquote(final)) or "pdf" in tipo or "sheet" in tipo or "csv" in tipo:
                arquivos.setdefault(url, Arquivo(titulo=titulos.get(url) or urllib.parse.unquote(url.rsplit("/", 1)[-1]),
                                                 url=url))
                site.guardar(url, (st, tipo, corpo, final))
            continue
        pagina = corpo.decode("utf-8", "replace")
        if 'id="login_form"' in pagina and "login" not in url and "mail_password" not in url:
            if _ASSUNTO.search(sem_acento(url)) or _ASSUNTO.search(sem_acento(titulos.get(url, ""))):
                site.pede_login.append(url)
            continue   # não passa do login (nem segue os links dele)
        titulo = _texto((re.search(r"<title>(.*?)</title>", pagina, re.S) or ["", ""])[1]).split(" — ")[0]
        for texto, h in links(pagina, final):
            h = h.split("#")[0]
            if not h.startswith("http"):
                continue
            hh = _host(h)
            limpo = urllib.parse.unquote(h)
            if hh != host and hh.removeprefix("sapl.") == host and _ARQUIVO.search(limpo):
                # arquivo no SAPL da própria Câmara (sapl.<cidade>.<uf>.leg.br/media/...): é do site
                arquivos.setdefault(h, Arquivo(titulo=texto or titulo, url=h))
                continue
            if hh != host:
                # só o que parece a folha: moldura, link com assunto de pessoal ou empresa que tem robô
                if not _FORA_IGNORAR.search(hh) and (texto == "[moldura]" or any(k in hh for k in COM_ROBO)
                                                     or _ASSUNTO.search(sem_acento(texto + " " + h))):
                    fora.setdefault(hh, h)
                continue
            if _ARQUIVO.search(limpo) and not _PULAR.search(limpo):
                # título: o texto do link, ou o da página quando o link é um ícone
                arquivos.setdefault(h, Arquivo(titulo=texto or titulo, url=h))
                continue
            if _PULAR.search(limpo) or prof >= 3:
                continue
            h = _sem_view(h)
            if h.endswith("/view") or h in vistos:
                continue
            # objetos com extensão de arquivo (".../folha-5-2025.pdf") são arquivos do Plone: baixar direto
            if _EXTENSAO.search(limpo.removesuffix("/view")):
                arquivos.setdefault(h, Arquivo(titulo=texto or titulo, url=h))
                continue
            titulos.setdefault(h, texto)
            fila.append((_prioridade(texto, h) + prof, prof + 1, h))
        if not fila and paginas < PAGINAS:   # o link era a página inicial ou uma página solta: tenta as raízes
            fila += [(9, 1, r) for r in raizes if r not in vistos]
            raizes = []
    return list(arquivos.values()), fora, saida


# --- 2. O mês de cada arquivo -------------------------------------------------------------------------------------

NOMES_MES = {"JANEIRO": 1, "FEVEREIRO": 2, "MARCO": 3, "ABRIL": 4, "MAIO": 5, "JUNHO": 6, "JULHO": 7,
             "AGOSTO": 8, "SETEMBRO": 9, "OUTUBRO": 10, "NOVEMBRO": 11, "DEZEMBRO": 12}
ABREV = {k[:3]: v for k, v in NOMES_MES.items()}
_NOME_MES = re.compile(r"(?<![A-Z])(JAN|FEV|MAR|ABR|MAI|JUN|JUL|AGO|SET|OUT|NOV|DEZ)[A-Z]*(?:[\W_]*(?:DE)?[\W_]*"
                       r"(20\d\d|\d\d)(?!\d))?")
_NUM_MES = [re.compile(r"(?<!\d)(20[12]\d)[\W_]{0,3}(0[1-9]|1[0-2])(?!\d)"),          # 2026-01, F202601
            re.compile(r"(?<!\d)(0?[1-9]|1[0-2])[\W_]{1,3}(20[12]\d)(?!\d)")]          # 01_2026, 5 - 2025, 01.2025
_ANO = re.compile(r"(?<!\d)(20[12]\d)(?!\d)")
# Não é a folha do mês: 13º, férias, diárias, rescisões, tabelas de cargos...
_NAO_FOLHA = re.compile(r"13|DECIMO|FERIAS|DIARIA|RESCIS|ADIANTAMENTO|ESTAGI|TERCEIRIZ|PADRAO|TABELA|QUADRO DE CARGOS|"
                        r"\bLEI\b|RESOLU|PORTARIA|EMPENHO|DEMONSTRATIVO|ORGANOGRAMA|CONCURSO|CONTRATO|EDITAL|"
                        r"INATIVO|APOSENT|PENSION|BALANCETE|LICITA|RGF|RREO|PLANO DE CARGOS")


def _mes_de(texto: str) -> tuple[int, int]:
    """(ano, mês) escrito num texto, ou (0, 0); o mês sem ano devolve (0, mês)."""
    s = sem_acento(urllib.parse.unquote(texto)).replace("Ç", "C")
    for p in _NUM_MES:
        m = p.search(s)
        if m:
            a, b = m.groups()
            ano, mes = (int(a), int(b)) if len(a) == 4 else (int(b), int(a))
            return ano, mes
    for m in _NOME_MES.finditer(s):
        nome = s[m.start():m.end()].split()[0]
        palavra = re.match(r"[A-Z]+", nome).group(0)
        if len(palavra) > 3 and not any(k.startswith(palavra) for k in NOMES_MES):
            continue   # "JANELA", "MARCIO"...: não é mês
        mes = ABREV[m.group(1)]
        ano = m.group(2)
        if ano:
            return (int(ano) if len(ano) == 4 else 2000 + int(ano)), mes
        a = _ANO.search(s)
        return (int(a.group(1)) if a else 0), mes
    a = _ANO.search(s)   # só o ano (a pasta "2026")
    return (int(a.group(1)) if a else 0), 0


def datar(a: Arquivo) -> Arquivo | None:
    """O arquivo com ano e mês, ou None se não é a folha de um mês."""
    caminho = [urllib.parse.unquote(p) for p in urllib.parse.urlsplit(a.url).path.split("/") if p]
    caminho = [p for p in caminho if p not in ("at_download", "file", "@@download", "view")]
    nome = caminho[-1] if caminho else ""
    if _NAO_FOLHA.search(sem_acento(a.titulo + " " + nome).replace("_", " ")):
        return None
    ano = mes = 0
    for texto in [a.titulo, nome] + caminho[-2::-1][:3]:   # do título para as pastas de cima
        y, m = _mes_de(texto)
        if m and not mes:
            mes = m
        if y and not ano:
            ano = y
        if ano and mes:
            break
    if not (ano and mes) or not 2015 <= ano <= date.today().year + 1:
        return None
    return replace(a, ano=ano, mes=mes)


def recente(a: Arquivo, hoje: date | None = None) -> bool:
    """Folha dos últimos anos (a de 2020 é de outra legislatura: não serve como a remuneração de hoje)."""
    hoje = hoje or date.today()
    return a.ano >= hoje.year - ANOS_PARA_TRAS


_PREFERENCIA = {"csv": 0, "xlsx": 1, "pdf": 2, "txt": 3}


def _tipo(a: Arquivo) -> str:
    s = urllib.parse.unquote(a.url + " " + a.titulo).lower()
    for t in ("csv", "xlsx", "pdf", "txt"):
        if f".{t}" in s:
            return t
    return "pdf"


# --- 3. Ler os arquivos -------------------------------------------------------------------------------------------

_DINHEIRO = re.compile(r"(?<![\d.,])-?\d{1,3}(?:\.\d{3})*,\d{2}(?![\d,])")
_CPF = re.compile(r"\d{3}\.?\d{3}\.?\d{3}-?\d{2}")


def numero(v) -> float | None:
    """'1.234,56', 'R$ 1.234,56', 1234.56 ou '9500' -> float."""
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).replace("R$", "").replace("\xa0", " ").strip()
    if not s or s in ("-", "--"):
        return None
    if re.fullmatch(r"-?\d{1,3}(\.\d{3})*,\d{1,2}|-?\d+,\d{1,2}", s):
        return float(s.replace(".", "").replace(",", "."))
    if re.fullmatch(r"-?\d+(\.\d{1,2})?", s):
        return float(s)
    if re.fullmatch(r"-?\d{1,3}(\.\d{3})+\.\d{2}", s):   # "9.901.91": ponto no lugar da vírgula (Olho d'Água)
        inteiro, centavos = s.rsplit(".", 1)
        return float(inteiro.replace(".", "") + "." + centavos)
    return None


def texto_do_pdf(dados: bytes) -> str:
    try:
        import pdfplumber
    except ImportError as e:   # pragma: no cover
        raise RuntimeError("falta o pdfplumber para ler PDF (uv add pdfplumber)") from e
    with pdfplumber.open(io.BytesIO(dados)) as pdf:
        return "\n".join((p.extract_text() or "") for p in pdf.pages)


def tabela(dados: bytes, tipo: str) -> list[list[str]]:
    """As linhas de um CSV ou XLSX como listas de células (texto)."""
    if tipo == "xlsx":
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(dados), read_only=True, data_only=True)
        out = []
        for ws in wb.worksheets:
            for r in ws.iter_rows(values_only=True):
                out.append(["" if c is None else (c if isinstance(c, (int, float)) else str(c)) for c in r])
        return out
    texto = ""
    for cod in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            texto = dados.decode(cod)
            break
        except UnicodeDecodeError:
            continue
    amostra = texto[:5000]
    sep = max(";,\t", key=amostra.count)
    return [r for r in csv.reader(io.StringIO(texto), delimiter=sep)]


@dataclass
class Achado:
    nome: str
    cargo: str
    bruto: float | None
    liquido: float | None
    mandato: str = ""   # quando não sai do nome do cargo (ex.: "ELETIVO" na Câmara)


_COL_NOME = re.compile(r"^(NOME|SERVIDOR|FUNCIONARIO|TRABALHADOR|AGENTE|COLABORADOR|VEREADORES)\b|NOME DO")
_COL_CARGO = re.compile(r"CARGO|FUNCAO")
_COL_BRUTO = [re.compile(p) for p in (r"BRUTO", r"TOTAL\s*(DE\s*)?PROVENTOS|PROVENTOS\s*TOTA", r"RENDIMENTOS",
                                       r"VENCIMENTOS", r"^PROVENTOS$", r"^TOTAL$", r"REMUNERA",
                                       r"SALARIO|SUBSIDIO|VALOR")]
_COL_NAO_BRUTO = re.compile(r"LIQUID|DESCONT|DEDU|TETO|BASE|CONSIDERAD")
_COL_LIQUIDO = re.compile(r"LIQUID")
_COL_SITUACAO = re.compile(r"SITUACAO|VINCULO|INGRESSO|REGIME|NATUREZA")
_ELETIVO = re.compile(r"ELETIV|AGENTE\s+POLITIC|MANDATO")


_COMPETENCIA = re.compile(r"^\W*COMPETENCIA\b")
_DECIMO = re.compile(r"\b13\W{0,2}(O\b|\s*SAL)|DECIMO")

_LEGISLADOR = re.compile(r"^\s*LEGISLADOR(A)?\s+MUNICIPAL\b")


def _mandato(cargo: str) -> str | None:
    """comum.mandato, e mais "LEGISLADOR MUNICIPAL" (o vereador na folha de Cubatão a partir de ago/2025)."""
    return mandato(cargo) or ("vereador" if _LEGISLADOR.search(sem_acento(cargo)) else None)


def _cargo_eleito(cargo: str, outras: list[str], orgao: str) -> str | None:
    """O mandato do cargo; na Câmara, 'PRESIDENTE' com vínculo 'ELETIVO' é vereador (Jucurutu)."""
    m = _mandato(cargo)
    if m:
        return m
    c = sem_acento(cargo)
    if orgao == "camara" and re.match(r"\s*(VICE.?)?PRESIDENTE|\s*\d?.?\s*SECRETARI[OA]\s*$", c) and \
            any(_ELETIVO.search(sem_acento(o)) for o in outras):
        return "vereador"
    return None


def ler_tabela(linhas: list[list], orgao: str = "camara") -> list[Achado]:
    """Eleitos de uma planilha: pelo cabeçalho (nome, cargo, bruto, líquido) ou, sem ele, pelo jeito das células."""
    out: list[Achado] = []
    col = None
    decimo = False   # dentro do bloco do 13º salário (Ponte Nova põe o 13º embaixo da folha de dezembro)
    for r in linhas:
        celulas = [sem_acento(str(c)).strip() for c in r]
        cheias = [c for c in celulas if c]
        junto = " ".join(cheias)
        if len(cheias) == 1 and _COMPETENCIA.search(junto):   # linha "Competência: 13º SALÁRIO/2025" sozinha
            decimo = bool(_DECIMO.search(junto))
            continue
        if decimo:
            continue
        if col is None or (any(_COL_NOME.search(c) for c in celulas)
                           and any(_COL_CARGO.search(c) or _COL_SITUACAO.search(c) for c in celulas)):
            cab = _cabecalho(celulas)
            if cab:
                col = cab
                continue
        if col:
            a = _linha_com_cabecalho(r, col, orgao)
        else:
            a = _linha_sem_cabecalho(r, orgao)
        if a and (a.bruto or a.liquido):   # relação nominal sem valor não serve
            out.append(a)
    return out


def _cabecalho(celulas: list[str]) -> dict | None:
    nome = next((i for i, c in enumerate(celulas) if _COL_NOME.search(c)), None)
    cargo = next((i for i, c in enumerate(celulas) if _COL_CARGO.search(c) and i != nome), None)
    so_situacao = False
    if cargo is None and nome is not None:
        # sem coluna de cargo, só "SITUAÇÃO" (ELETIVO, COMISSIONADO...): Junqueiro em 2026
        cargo = next((i for i, c in enumerate(celulas) if _COL_SITUACAO.search(c) and i != nome), None)
        so_situacao = True
    if nome is None or cargo is None:
        return None
    bruto = None
    for p in _COL_BRUTO:
        bruto = next((i for i, c in enumerate(celulas) if p.search(c) and not _COL_NAO_BRUTO.search(c)
                      and i not in (nome, cargo)), None)
        if bruto is not None:
            break
    liquido = next((i for i, c in enumerate(celulas) if _COL_LIQUIDO.search(c)), None)
    return {"nome": nome, "cargo": cargo, "bruto": bruto, "liquido": liquido, "so_situacao": so_situacao}


def _celula(r: list, i: int | None):
    return r[i] if i is not None and i < len(r) else None


def _linha_com_cabecalho(r: list, col: dict, orgao: str) -> Achado | None:
    cargo = str(_celula(r, col["cargo"]) or "").strip()
    nome = str(_celula(r, col["nome"]) or "").strip()
    outras = [str(c) for c in r]
    if col.get("so_situacao"):
        # na Câmara, quem está como ELETIVO na folha é vereador (o prefeito e o vice são da prefeitura)
        m = "vereador" if orgao == "camara" and _ELETIVO.search(sem_acento(cargo)) else None
    else:
        m = _cargo_eleito(cargo, outras, orgao)
    if not m or not _parece_nome(nome):
        return None
    return Achado(nome=_limpar_nome(nome), cargo=cargo, bruto=numero(_celula(r, col["bruto"])),
                  liquido=numero(_celula(r, col["liquido"])), mandato=m)


def _linha_sem_cabecalho(r: list, orgao: str) -> Achado | None:
    textos = [str(c).strip() for c in r]
    i = next((k for k, c in enumerate(textos) if _cargo_eleito(c, textos, orgao)), None)
    if i is None:
        return None
    nome = next((textos[k] for k in range(i - 1, -1, -1) if _parece_nome(textos[k])), "")
    if not nome:
        return None
    valores = [v for v in (numero(c) for c in textos[i + 1:]) if v is not None]
    bruto, liquido = _bruto_liquido(valores, "")
    return Achado(nome=_limpar_nome(nome), cargo=textos[i], bruto=bruto, liquido=liquido)


_PALAVRA_NOME = re.compile(r"^[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ'´`.]*$")
_NAO_NOME = re.compile(r"^(CARGO|LOTACAO|FUNCAO|GABINETE|SECRETARIA|DEPARTAMENTO|CPF|MATRICULA|ADMISSAO|NOME|SERV|"
                       r"SERVIDOR|CAMARA|MUNICIPAL|TOTAL|PAGINA|UNIDADE|CONTAB|LOCAL|PIS|BANCO|AGENCIA|CONTA|"
                       r"EFETIVO|COMISSIONADO|ELETIVO|AGENTE|POLITICO|VINCULO|ATIVO|DATA|FOLHA|REFERENCIA|"
                       r"PROVENTOS|DESCONTOS|LIQUIDO|BRUTO|SALARIO|SUBSIDIO|VALOR|COMPETENCIA|MES|ANO|R\$)\.?$")
_LIGA = {"DE", "DA", "DO", "DAS", "DOS", "E", "D'"}


def _parece_nome(s: str) -> bool:
    p = str(s).split()
    return (len(p) >= 2 and all(_PALAVRA_NOME.match(x) for x in p) and not _NAO_NOME.match(sem_acento(p[0]))
            and not _mandato(s) and sum(len(x) > 2 for x in p) >= 2)


def _limpar_nome(s: str) -> str:
    return re.sub(r"\s+", " ", str(s)).strip(" -.,;:")


def _bruto_liquido(valores: list[float], cabecalho: str) -> tuple[float | None, float | None]:
    """Bruto é o maior valor; líquido é o que fecha 'bruto − desconto' com um dos outros valores."""
    valores = [v for v in valores if v and v > 0]
    if not valores:
        return None, None
    if len(valores) == 1:
        if re.search(r"LIQUID", cabecalho) and not re.search(r"BRUTO|PROVENTOS|RENDIMENTOS|VENCIMENTOS", cabecalho):
            return None, valores[0]
        return valores[0], None
    bruto = max(valores)
    liquido = None
    for v in reversed(valores):
        if v < bruto and any(abs(bruto - d - v) < 0.02 for d in valores if d is not v):
            liquido = v
            break
    return bruto, liquido


# --- PDF: o texto, linha a linha ---

_ROTULO_NOME = re.compile(r"(?:NOME(?: DO (?:TRABALHADOR|SERVIDOR|FUNCIONARIO))?|SERV(?:IDOR)?\.?|FUNCIONARIO)\s*:"
                          r"\s*[\d/.\- ]*(?:-\s*)?(.*)")
_ROTULO_CARGO = re.compile(r"CARGO\s*:\s*[\d.\-/ ]*(?:-\s*)?(.*?)(?:\s+FUN[CÇ][AÃ]O\s*:|$)")
_BLOCO_INLINE_BRUTO = re.compile(r"(?:TOTAL\s+DE\s+(?:RENDIMENTOS|PROVENTOS|VANTAGENS)|TOTAL\s+BRUTO|PROVENTOS|BRUTO)"
                                 r"[^\d\n]{0,6}(\d{1,3}(?:\.\d{3})*,\d{2})")
_BLOCO_INLINE_LIQ = re.compile(r"(?:TOTAL\s+)?L[IÍ]QUIDO[^\d\n]{0,6}(\d{1,3}(?:\.\d{3})*,\d{2})")
_PREP = {"DE", "DO", "DA", "DOS", "DAS", "AO", "A", "GABINETE", "ASSESSOR", "ASSESSORA", "CHEFE", "ASSISTENTE",
         "AUXILIAR", "SECRETARIO", "SECRETARIA", "MOTORISTA", "ASSESSORIA", "ADJUNTO", "SUB"}


def _cargo_na_linha(tokens: list[str]) -> tuple[int, str] | None:
    """Onde começa o cargo de mandato na linha e o texto do cargo (até o próximo número)."""
    # o traço colado ao cargo sai: "1 /04 -VEREADOR 01/01/2025" (folha da Câmara de Campos Altos)
    up = [sem_acento(t).lstrip("-") for t in tokens]
    for i in range(len(tokens)):
        if not re.match(r"[A-Z]", up[i]):
            continue  # o cargo começa numa palavra; "0002 - VEREADOR(A)" começa em VEREADOR
        resto = " ".join(up[i:])
        if not _mandato(resto):
            continue
        if i and up[i - 1].strip(".:") in _PREP:
            return None   # "ASSESSOR DE VEREADOR", "GABINETE DO PREFEITO"
        fim = i + 1
        while fim < len(tokens) and not re.search(r"\d|R\$", tokens[fim]) and tokens[fim] != "-":
            fim += 1
        return i, " ".join(tokens[i:fim]).lstrip("-")
    return None


def _nome_na_linha(tokens: list[str], ate: int) -> str:
    """A primeira sequência de 2+ palavras de nome antes do cargo (sem números, sem rótulos)."""
    melhor: list[str] = []
    atual: list[str] = []
    for t in tokens[:ate] + ["|"]:
        t2 = re.sub(r"^\d+(?=[A-Za-zÀ-ÿ]{2})", "", t)   # "1ALESSANDRO" (número da linha colado)
        if _PALAVRA_NOME.match(t2) and not _NAO_NOME.match(sem_acento(t2)):
            atual.append(t2)
            continue
        if len(atual) >= 2 and sum(len(x) > 2 for x in atual) >= 2 and not melhor:
            melhor = atual
        atual = []
    while melhor and sem_acento(melhor[-1]) in _LIGA:
        melhor.pop()
    if sum(len(x) <= 2 and "." not in x and sem_acento(x).upper() not in _LIGA for x in melhor) >= 3:
        return ""   # nome de duas linhas com as letras misturadas pelo PDF ("J F o il s h é o Gonçalves")
    return " ".join(melhor) if len(melhor) >= 2 else ""


def ler_texto(texto: str, orgao: str = "camara", eleitos: dict[str, tuple[str, str]] | None = None) -> list[Achado]:
    """Eleitos do texto de um PDF: linha com nome, cargo e valores; ou nome e cargo com os totais logo abaixo.

    Sem nenhum cargo de mandato no texto, duas saídas para a "Relação de Valores" da Fiorilli (só nome e valores):
    na Câmara, as linhas do bloco "Vínculo: 03 - AGENTE POLÍTICO" (Mucajaí); e, com `eleitos` ({nome sem acento:
    (cargo do TSE, mandato)}), a linha cujo nome é igual ao de um eleito de 2024 (Aroeiras do Itaim)."""
    linhas = [_CPF.sub(" ", l) for l in texto.splitlines()]   # o CPF nunca passa daqui
    cab = sem_acento(" ".join(linhas[:15]))
    out: list[Achado] = []
    for i, l in enumerate(linhas):
        s = sem_acento(l)
        tokens = l.split()
        nome, cargo, pos = "", "", None
        mc = _ROTULO_CARGO.search(s)
        if mc and _mandato(mc.group(1)):   # "Cargo :2008 - VEREADOR" (o nome vem numa linha acima)
            cargo = mc.group(1).strip()
            for k in range(i, max(-1, i - 3), -1):
                mn = _ROTULO_NOME.search(sem_acento(linhas[k]))
                if mn:
                    nome = _nome_na_linha(linhas[k][len(linhas[k]) - len(mn.group(1)):].split(), 99)
                    break
            pos = len(tokens)
        else:
            achou = _cargo_na_linha(tokens)
            if not achou:
                continue
            pos, cargo = achou
            nome = _nome_na_linha(tokens, pos)
        if not nome or not _mandato(cargo) or _mandato(nome):
            continue
        valores = [numero(v) for v in _DINHEIRO.findall(" ".join(tokens[pos:]) if pos < len(tokens) else "")]
        if not valores:
            valores = [numero(v) for v in _DINHEIRO.findall(l)]
        bruto = liquido = None
        if valores:
            bruto, liquido = _bruto_liquido([v for v in valores if v is not None], cab)
        else:
            bruto, liquido = _totais_abaixo(linhas, i)
        if bruto is None and liquido is None:
            continue
        out.append(Achado(nome=_limpar_nome(nome), cargo=cargo, bruto=bruto, liquido=liquido))
    if not out and orgao == "camara":
        out = _por_vinculo(linhas)
    if not out and eleitos and _CAB_FOLHA.search(cab):
        out = _pelo_nome(linhas, eleitos)
    return out


_VINCULO = re.compile(r"^\s*V[IÍ]NCULO\s*:\s*(?:\d+\s*-\s*)?(.*)", re.I)
_CAB_FOLHA = re.compile(r"FOLHA|PROVENTOS|LIQUIDO|SALARIO|REMUNERA")


def _valores_da_pessoa(tokens: list[str]) -> tuple[str, float | None, float | None]:
    """(nome, bruto, líquido) de uma linha "matrícula NOME valores...", ou ('', None, None).

    Só serve a linha que começa pela matrícula e cujos valores fecham a conta "bruto − descontos = líquido": assim
    ficam de fora as linhas de resumo ("Horas Extras 50% 3.775,45") e as listas de pagamento com um valor só
    (diárias, fornecedores)."""
    if not tokens or not re.match(r"\d", tokens[0]):
        return "", None, None
    nome = _nome_na_linha(tokens, len(tokens))
    valores = [numero(v) for v in _DINHEIRO.findall(" ".join(tokens))]
    if not nome or not valores:
        return "", None, None
    if len(valores) == 3 and None not in valores and abs(valores[0] - valores[1] - valores[2]) < 0.02:
        return nome, valores[0], valores[2]   # "Proventos Descontos Líquido", também com desconto 0,00
    bruto, liquido = _bruto_liquido([v for v in valores if v is not None], "")
    if bruto is None or liquido is None:
        return "", None, None
    return nome, bruto, liquido


def _por_vinculo(linhas: list[str]) -> list[Achado]:
    """Na Câmara, quem está no bloco "Vínculo: AGENTE POLÍTICO" (ou ELETIVO) da folha é vereador."""
    out, bloco = [], ""
    for l in linhas:
        m = _VINCULO.match(l)
        if m:
            bloco = m.group(1).strip()
            continue
        if not _ELETIVO.search(sem_acento(bloco)) or re.search(r"\bTOTAL\b|\bQTDE\b", sem_acento(l)):
            continue
        nome, bruto, liquido = _valores_da_pessoa(l.split())
        if nome:
            out.append(Achado(nome=_limpar_nome(nome), cargo=bloco, bruto=bruto, liquido=liquido, mandato="vereador"))
    return out


def _pelo_nome(linhas: list[str], eleitos: dict[str, tuple[str, str]]) -> list[Achado]:
    """As linhas cujo nome é igual, sem acento, ao de um eleito de 2024 ("JOSE SILVA" não pega "JOSE SILVA FILHO")."""
    out = []
    for l in linhas:
        nome, bruto, liquido = _valores_da_pessoa(l.split())
        if nome and so_letras(nome) in eleitos:
            cargo, m = eleitos[so_letras(nome)]
            out.append(Achado(nome=_limpar_nome(nome), cargo=f"{cargo} (pelo nome, TSE 2024)", bruto=bruto,
                              liquido=liquido, mandato=m))
    return out


_TOTAL_TRES = re.compile(r"^\s*TOTAL\W*\s+" + r"\s+".join([r"(\d{1,3}(?:\.\d{3})*,\d{2})"] * 3) + r"\s*$")


def _totais_abaixo(linhas: list[str], i: int) -> tuple[float | None, float | None]:
    """Os totais da pessoa nas linhas de baixo: 'Total de Rendimentos 7.952,91 ... Total Líquido 3.775,94' ou o
    rótulo 'Proventos Descontos Líquido' com os números na linha seguinte."""
    for k in range(i + 1, min(len(linhas), i + 9)):
        s = sem_acento(linhas[k])
        if k > i + 1 and (_cargo_na_linha(linhas[k].split()) or _ROTULO_CARGO.search(s) and _mandato(
                (_ROTULO_CARGO.search(s).group(1)))):
            break   # já é a próxima pessoa
        if re.search(r"PROVENTOS\s+DESCONTOS\s+LIQUIDO\s*$", s) and k + 1 < len(linhas):
            nums = [numero(v) for v in _DINHEIRO.findall(linhas[k + 1])]
            if len(nums) >= 3 and len(_DINHEIRO.findall(linhas[k + 1])) == len(linhas[k + 1].split()):
                return nums[-3], nums[-1]
        t = _TOTAL_TRES.match(s)
        if t:   # "TOTAL....: 9.000,00 4.105,80 4.894,20" (proventos, descontos, líquido)
            v = [numero(x) for x in t.groups()]
            if abs(v[0] - v[1] - v[2]) < 0.02:
                return v[0], v[2]
        b = _BLOCO_INLINE_BRUTO.search(s)
        q = _BLOCO_INLINE_LIQ.search(s)
        if b or q:
            return numero(b.group(1)) if b else None, numero(q.group(1)) if q else None
    return None, None


def ler_arquivo(dados: bytes, tipo: str, orgao: str,
                eleitos: dict[str, tuple[str, str]] | None = None) -> tuple[list[Achado], str]:
    """(eleitos, observação) de um arquivo."""
    if dados[:4] == b"%PDF":
        texto = texto_do_pdf(dados)
        if len(texto.strip()) < 50:
            return [], "PDF só com imagem (sem texto)"
        return ler_texto(texto, orgao, eleitos), ""
    if dados[:2] == b"PK":
        return ler_tabela(tabela(dados, "xlsx"), orgao), ""
    if dados[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        return [], "planilha .xls antiga"
    if dados.lstrip()[:1] == b"<":
        return [], "página em vez de arquivo"
    return ler_tabela(tabela(dados, "csv"), orgao), ""


# --- 4. Juntar tudo -----------------------------------------------------------------------------------------------

def empresa_com_robo(fora: dict[str, str], saida: str) -> str:
    """O valor da coluna `empresa` quando o site manda para uma empresa que já tem robô, ou ''."""
    for url in ([saida] if saida else []) + list(fora.values()):
        for trecho, empresa in COM_ROBO.items():
            if trecho in _host(url):
                return empresa
    return ""


def coletar(orgao: dict, meses: int, site: Site | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    site = site or Site()
    arquivos, fora, saida = explorar(site, orgao["link"])
    todos = [d for d in (datar(a) for a in arquivos) if d]
    datados = [d for d in todos if recente(d)]
    if todos and not datados:
        ultimo = max((d.ano, d.mes) for d in todos)
        raise SemConsulta(f"no site só há folha antiga (até {ultimo[0]}-{ultimo[1]:02d})"
                          + (f"; leva também para {', '.join(sorted(fora)[:3])}" if fora else ""))
    por_mes: dict[tuple[int, int], list[Arquivo]] = {}
    for a in datados:
        por_mes.setdefault((a.ano, a.mes), []).append(a)
    if not por_mes:
        if getattr(site, "pede_login", None):
            raise SemConsulta(f"a página da folha pede login ({site.pede_login[0]})")
        outra = empresa_com_robo(fora, saida)
        if outra:
            raise SemConsulta(f"link aponta para {outra}")
        if saida:
            raise SemConsulta(f"o link leva para outro sistema, sem robô: {_host(saida)}")
        if fora:
            raise SemConsulta("sem arquivo da folha por mês no site; leva para outro sistema, sem robô: "
                              + ", ".join(sorted(fora)[:4]))
        raise SemConsulta(f"sem arquivo da folha por mês no site ({len(arquivos)} arquivos achados, "
                          "nenhum com mês e ano)")
    hoje = date.today().isoformat()
    out: list[Linha] = []
    lidos, obs = [], []
    eleitos = _eleitos_do_orgao(orgao)
    meses_ordem: list[tuple[int, int]] = []   # os meses com arquivo que abriu (há sites com links de meses vazios)
    for ano, mes in sorted(por_mes, reverse=True)[:meses + TENTATIVAS_A_MAIS]:
        if len(meses_ordem) >= meses:
            break
        candidatos = sorted(por_mes[(ano, mes)], key=lambda a: _PREFERENCIA.get(_tipo(a), 9))
        for a in candidatos:
            st, tipo, dados, _ = site.arquivo(_sem_view(a.url))
            if st != 200 or not dados or ("html" in tipo and dados.lstrip()[:1] == b"<"):
                obs.append(f"{ano}-{mes:02d}: {st if st != 200 else 'página em vez de arquivo'}")
                continue
            if (ano, mes) not in meses_ordem:
                meses_ordem.append((ano, mes))
            achados, nota = ler_arquivo(dados, _tipo(a), orgao["orgao"], eleitos)
            if nota:
                obs.append(f"{ano}-{mes:02d}: {nota}")
            if not achados:
                continue
            lidos.append((ano, mes))
            for x in achados:
                m = x.mandato or _cargo_eleito(x.cargo, ["ELETIVO"], orgao["orgao"])
                if not m or (orgao["orgao"] == "camara" and m != "vereador"):
                    continue   # na folha da Câmara só há vereador (ex.: sobrenome "PREFEITO" em Pádua)
                out.append(Linha(
                    ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                    municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="interlegis",
                    mandato=m, nome=x.nome,
                    cargo=x.cargo, competencia=f"{ano}-{mes:02d}", bruto=x.bruto, liquido=x.liquido,
                    situacao="", fonte=_sem_view(a.url), coletado_em=hoje))
            break   # um arquivo por mês basta (os outros são o mesmo em outro formato)
    out = _sem_repetir(out)
    if not out and obs and all("imagem" in o for o in obs):
        raise SemConsulta(f"a folha do mês é PDF só com imagem (sem texto), {len(meses_ordem)} meses")
    if not meses_ordem:
        raise SemConsulta(f"os arquivos com mês não abrem ({'; '.join(obs[:3])})")
    if not out:   # arquivos com data, mas nenhum com vereador e valor: estrutura, organograma, folha sem cargo...
        exemplos = "; ".join(dict.fromkeys(a.titulo[:60] for m in meses_ordem for a in por_mes[m]))
        raise SemConsulta(f"nenhum arquivo com mês traz cargo de mandato com valor ({exemplos[:200]})")
    resumo = {"consulta": f"arquivos do site ({len(lidos)} de {len(meses_ordem)} meses lidos"
                          + (f"; {'; '.join(obs[:3])}" if obs else "") + ")",
              "ultimo_mes": f"{meses_ordem[0][0]}-{meses_ordem[0][1]:02d}",
              "meses_publicados": len(meses_ordem),
              "cargos": "; ".join(sorted({x.cargo for x in out}))}
    return out, resumo


def _eleitos_do_orgao(orgao: dict) -> dict[str, tuple[str, str]]:
    """{nome sem acento: (cargo do TSE, mandato)} dos eleitos de 2024 do órgão (vereadores na Câmara)."""
    do_orgao = {"VEREADOR": "vereador"} if orgao["orgao"] == "camara" else \
        {"PREFEITO": "prefeito", "VICE-PREFEITO": "vice-prefeito"}
    return {so_letras(n): (c, do_orgao[c]) for c, n in eleitos_2024(orgao["uf"], orgao["municipio"]) if c in do_orgao}


def _sem_repetir(linhas: list[Linha]) -> list[Linha]:
    """Uma linha por pessoa, mês e valor (o mesmo nome aparece no resumo do fim de alguns PDFs)."""
    vistos, out = set(), []
    for x in linhas:
        k = (sem_acento(x.nome), x.competencia, x.bruto, x.liquido)
        if k not in vistos:
            vistos.add(k)
            out.append(x)
    return out
