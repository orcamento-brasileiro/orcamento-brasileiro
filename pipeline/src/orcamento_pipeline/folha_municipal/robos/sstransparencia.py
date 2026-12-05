"""Robô do portal da S&S Informática (sstransparenciamunicipal.net:90): três órgãos no Ceará.

O portal é uma aplicação IntraWeb (Delphi) num ISAPI do IIS, na porta 90. Cada órgão tem um número (`entcod`): o link
do PNTP o traz (`.../transparenciaisapi.dll/$/?entcod=159`) ou, quando o link é uma sessão velha do portal (Câmara de
Mauriti), o número está nos links do site do órgão para o portal.

Não há API: tudo passa por uma sessão anônima do IntraWeb (um código na URL e um cookie, que qualquer visitante recebe),
sem login nem captcha. O caminho, o mesmo de quem clica no portal:
1. `GET .../$/?entcod=N` → `GET .../<sessão>/$/StartCheck?entcod=N` → `POST` do formulário inicial → página principal;
2. `GET .../<sessão>/$/callback?callback=PRINCIPAL.DoSelectMenu&option=pessoal` e `GET .../<sessão>/PESSOAL`: a lista
   de servidores ("Pessoal > Servidores");
3. a busca: `POST .../$/callback?callback=IWIMAGEBUTTON1.DoOnAsyncClick` com o mês (`IWEDIT1=AAAA-MM`), a coluna
   (`IWCOMBOBOX1`: 3 = Função, 4 = Natureza) e o trecho procurado (`IWEDIT3`), e depois o `POST .../$/` que a resposta
   manda fazer. A lista vem em páginas de 10 (botão `IWBUTTON2` = próxima) com nome, folha e natureza;
4. o clique num nome (`IW_Action=IWDBGRID1`, `IW_ActionParam=0_<matrícula>.<mês>.<data>.<folha>`) abre o contracheque
   em PDF (`.../temp/<n>.pdf`): secretaria, função, natureza, situação, cargo, bruto, desconto e líquido.

Só se procuram as funções e naturezas de mandato (PREFEIT na prefeitura; VEREAD, PRESIDENTE e as naturezas ELETIVO e
AGENTE POLÍTICO na Câmara) e só se guarda quem tem cargo ou função de mandato (comum.mandato). A lista e o PDF mostram
o CPF (mascarado) e a data de admissão: nada disso é lido nem guardado; do PDF saem só função, natureza, cargo e os
valores. Aposentados e pensionistas (natureza) ficam de fora, e só a folha mensal entra (não a complementar).

O portal às vezes corta a conexão ou demora; cada busca é refeita em sessão nova.
"""

from __future__ import annotations

import gzip
import html
import http.cookiejar
import io
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from ..comum import UA, Linha, SemConsulta, mandato, sem_acento

BASE = "http://www.sstransparenciamunicipal.net:90"
APP = "/transparencia/transparenciaisapi.dll"
FONTE = BASE + APP + "/$/?entcod={ent}"
EMPRESAS = ("outra:sstransparenciamunicipal.net",)   # valores da coluna `empresa` do orgaos.csv

# (coluna, trecho): 3 = Função, 4 = Natureza
BUSCAS = {"prefeitura": [("3", "PREFEIT")],
          "camara": [("3", "VEREAD"), ("3", "PRESIDENTE"), ("4", "ELETIV"), ("4", "AGENTE POL")]}
_ENTCOD = re.compile(r"(?:sstransparenciamunicipal\.net|ssinformatica\.net)[^\"'\s<>]*?[?&]entcod=(\d+)", re.I)
_LINHA = re.compile(r"""SubmitClickConfirm\('IWDBGRID1','(\d+)_([^']*)'""")
_PAGINA = re.compile(r'value="(\d+)/(\d+)" name="IWBUTTON3"')


class Portal:
    """Uma sessão anônima do IntraWeb para um órgão (entcod), com pausa entre chamadas e tempo-limite."""

    def __init__(self, entcod: str, pausa: float = 0.4, tempo: int = 45):
        self.entcod, self.pausa, self.tempo = str(entcod), pausa, tempo
        self._ultima = 0.0
        self.sid = self.pagina = ""
        self.op = None

    # ---- HTTP
    def chamar(self, url: str, form: dict | None = None) -> tuple[str, bytes]:
        """Um pedido com prazo total: o portal às vezes segura a resposta por muitos minutos, o que o tempo-limite
        do socket não pega (ele vale para cada leitura). Passado o prazo, desiste (a sessão é refeita)."""
        espera = self.pausa - (time.monotonic() - self._ultima)
        if espera > 0:
            time.sleep(espera)
        self._ultima = time.monotonic()
        res: dict = {}

        def pedir():
            try:
                res["ok"] = self._chamar(url, form)
            except BaseException as e:  # noqa: BLE001  (levado para a thread de quem chamou)
                res["erro"] = e

        t = threading.Thread(target=pedir, daemon=True)
        t.start()
        t.join(self.tempo)
        if t.is_alive():
            raise TimeoutError(f"o portal não respondeu em {self.tempo} s")
        if "erro" in res:
            raise res["erro"]
        return res["ok"]

    def _chamar(self, url: str, form: dict | None) -> tuple[str, bytes]:
        dados = urllib.parse.urlencode(form).encode() if form is not None else None
        h = {"User-Agent": UA, "Accept": "text/html,application/xhtml+xml,*/*", "Accept-Encoding": "gzip"}
        if dados is not None:
            h["Content-Type"] = "application/x-www-form-urlencoded"
        req = urllib.request.Request(url if url.startswith("http") else BASE + url, data=dados, headers=h)
        with self.op.open(req, timeout=min(self.tempo, 30)) as r:
            corpo = r.read()
            if r.headers.get("Content-Encoding") == "gzip" or corpo[:2] == b"\x1f\x8b":
                corpo = gzip.decompress(corpo)
            return r.headers.get("Content-Type") or "", corpo

    def texto(self, url: str, form: dict | None = None) -> str:
        return self.chamar(url, form)[1].decode("utf-8", "replace")

    # ---- sessão
    def abrir(self) -> str:
        """Abre a sessão e vai à lista de servidores. Devolve o nome do órgão como o portal o mostra."""
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        t = self.texto(f"{APP}/$/?entcod={self.entcod}")
        m = re.search(r"transparenciaisapi\.dll/([^/\"]+)/\$/StartCheck", t)
        if not m:
            raise ConnectionError(f"entcod {self.entcod}: o portal não abriu a sessão")
        self.sid = m.group(1)
        t = self.texto(f"{APP}/{self.sid}/$/StartCheck?entcod={self.entcod}&IW_AjaxID=1&IW_width=1400&IW_height=900")
        acao = re.search(r'<form[^>]*action="([^"]+)"', t)
        if acao:
            t = self.texto(html.unescape(acao.group(1)), {"IW_width": "1400", "IW_height": "900",
                                                          "IW_SessionID_": self.sid, "IW_TrackID_": "1"})
        if m := re.search(r'location\.replace\("([^"]+)"', t):
            t = self.texto(m.group(1))
        orgao = nome_orgao(t)
        if "doSelectMenu" not in t or not orgao:
            raise SemConsulta(f"entcod {self.entcod}: o portal não mostra um órgão para este número")
        self.texto(f"{APP}/{self.sid}/$/callback?callback=PRINCIPAL.DoSelectMenu&option=pessoal&IW_AjaxID=1")
        self.pagina = self.texto(f"{APP}/{self.sid}/PESSOAL")
        if "IWDBGRID1" not in self.pagina:
            raise SemConsulta(f"entcod {self.entcod}: o portal não tem a lista de servidores (Pessoal)")
        return orgao

    def _form(self, extra: dict) -> dict:
        t = self.pagina
        d = {k: "" for k in ("IWDBGRID1", "IWEDIT1", "IWEDIT2", "IWEDIT3", "IWBUTTON1", "IWBUTTON2", "IWBUTTON3",
                             "IW_width", "IW_height", "IW_Action", "IW_ActionParam")}
        if m := re.search(r'name="IWEDIT1"[^>]*value="([^"]*)"', t):
            d["IWEDIT1"] = m.group(1)
        d |= {"IWCOMBOBOX1": "-1", "IWEDIT4": "IWEdit4", "IW_FormName": _campo(t, "IW_FormName") or "Pessoal",
              "IW_FormClass": "TPessoal", "IW_SessionID_": self.sid, "IW_TrackID_": _track(t)}
        return d | extra

    def _enviar(self, extra: dict) -> str:
        self.pagina = self.texto(f"{APP}/{self.sid}/$/", self._form(extra))
        return self.pagina

    def buscar(self, mes: str, coluna: str, trecho: str) -> str:
        """Faz a busca (mês AAAA-MM) e deixa a 1ª página do resultado em self.pagina."""
        t = self.pagina
        d = {"IWEDIT1": mes, "IWCOMBOBOX1": coluna, "IWEDIT3": trecho, "IWEDIT4": "pessoal",
             "IW_FormName": _campo(t, "IW_FormName") or "Pessoal", "IW_FormClass": "TPessoal",
             "IW_width": "1400", "IW_height": "900", "IW_SessionID_": self.sid, "IW_TrackID_": _track(t)}
        r = self.texto(f"{APP}/{self.sid}/$/callback?callback=IWIMAGEBUTTON1.DoOnAsyncClick"
                       "&x=undefined&y=undefined&which=undefined&modifiers=", d)
        if "SubmitForm.submit" not in r:
            raise ConnectionError(f"entcod {self.entcod}: a busca não foi aceita")
        return self._enviar({"IWEDIT1": "", "IW_TrackID_": str(int(_track(t)) + 1)})

    def proxima(self) -> str | None:
        """Vai à próxima página do resultado; None se já está na última."""
        p = pagina_atual(self.pagina)
        if not p or p[0] >= p[1]:
            return None
        return self._enviar({"IW_Action": "IWBUTTON2"})

    def contracheque(self, param: str, mes: str) -> bytes:
        """O PDF do contracheque da linha `param` (o que vem depois de '0_' no clique)."""
        t = self._enviar({"IWEDIT1": mes, "IW_Action": "IWDBGRID1", "IW_ActionParam": "0_" + param})
        m = re.search(r'"src":\s*"([^"]+\.pdf)"', t)
        if not m:
            raise ConnectionError(f"entcod {self.entcod}: o contracheque {param} não abriu")
        tipo, corpo = self.chamar(m.group(1).replace("\\/", "/"))
        if not corpo.startswith(b"%PDF"):
            raise ConnectionError(f"entcod {self.entcod}: o contracheque {param} não é PDF ({tipo})")
        return corpo


def _campo(t: str, nome: str) -> str:
    m = re.search(rf'name="{nome}" value="([^"]*)"', t)
    return m.group(1) if m else ""


def _track(t: str) -> str:
    m = re.search(r"GTrackID=(\d+)", t)
    return m.group(1) if m else "1"


def nome_orgao(t: str) -> str:
    """'Prefeitura Municipal de Banabuiú' / 'Câmara Municipal de Paraipaba', como o portal mostra no topo."""
    for m in re.finditer(r">\s*((?:Prefeitura|C[âa]mara)[^<]{3,120}?)\s*<", t, re.I):
        return html.unescape(re.sub(r"\s+", " ", m.group(1))).strip()
    return ""


def pagina_atual(t: str) -> tuple[int, int] | None:
    m = _PAGINA.search(t)
    return (int(m.group(1)), int(m.group(2))) if m else None


def _limpo(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]*>", " ", s))).strip()


def linhas_da_lista(t: str) -> list[dict]:
    """As linhas da tabela: param do clique, nome, folha ('11/2026 - NOVEMBRO') e natureza. O CPF é pulado."""
    out = []
    for tr in re.findall(r"(?s)<tr id=\"\d+\">(.*?)</tr>", t):
        cel = {}
        for col, param, txt in re.findall(r"""(?s)SubmitClickConfirm\('IWDBGRID1','(\d+)_([^']*)'[^>]*>(.*?)</a>""", tr):
            cel[col] = (param, _limpo(txt))
        if "0" not in cel:
            continue
        out.append({"param": cel["0"][0], "nome": cel["0"][1], "folha": cel.get("2", ("", ""))[1],
                    "natureza": cel.get("3", ("", ""))[1]})
    return out


def folha_mensal(folha: str, mes: str) -> bool:
    """'11/2026 - NOVEMBRO' é a folha do mês; '11/2026 - FOLHA COMPLEMENTAR - NOVEMBRO' e outras, não."""
    a, m = mes.split("-")
    return bool(re.fullmatch(rf"{m}/{a}\s*-\s*[A-Z]+", sem_acento(folha).strip()))


def inativo(natureza: str) -> bool:
    return bool(re.search(r"APOSENT|PENSION|INATIV", sem_acento(natureza)))


# ---- PDF
def linhas_do_pdf(dados: bytes) -> list[list[tuple[float, str]]]:
    """As palavras do PDF agrupadas por linha: [[(x0, palavra), ...], ...]."""
    import pdfplumber

    linhas = []
    with pdfplumber.open(io.BytesIO(dados)) as pdf:
        for pg in pdf.pages:
            atual, topo = [], None
            for w in sorted(pg.extract_words(), key=lambda w: (w["top"], w["x0"])):
                if topo is not None and abs(w["top"] - topo) > 3:
                    linhas.append(sorted(atual))
                    atual = []
                if not atual:
                    topo = w["top"]
                atual.append((w["x0"], w["text"]))
            if atual:
                linhas.append(sorted(atual))
    return linhas


def _colunas(cab: list[tuple[float, str]], linha: list[tuple[float, str]]) -> dict[str, str]:
    """Põe cada palavra de `linha` na coluna do cabeçalho mais à direita que começa antes dela."""
    xs = [(x, sem_acento(p)) for x, p in cab]
    out = {p: [] for _, p in xs}
    for x, palavra in linha:
        col = xs[0][1]
        for xc, p in xs:
            if x >= xc - 2:
                col = p
        out[col].append(palavra)
    return {k: " ".join(v) for k, v in out.items()}


def ler_contracheque(linhas: list[list[tuple[float, str]]]) -> dict:
    """Função, natureza, situação, cargo, referência e valores do contracheque (não lê CPF nem datas)."""
    r = {}
    for i, ln in enumerate(linhas):
        txt = sem_acento(" ".join(p for _, p in ln))
        prox = linhas[i + 1] if i + 1 < len(linhas) else []
        if m := re.match(r"REFERENCIA:\s*(\d{2})/(\d{4})", txt):
            r["referencia"] = f"{m.group(2)}-{m.group(1)}"
        elif txt == "FUNCAO NATUREZA SITUACAO":
            c = _colunas(ln, prox)
            r |= {"funcao": c["FUNCAO"], "natureza": c["NATUREZA"], "situacao": c["SITUACAO"]}
        elif txt == "CARGO":
            r["cargo"] = " ".join(p for _, p in prox)
        elif txt == "BRUTO DESCONTO LIQUIDO":
            c = _colunas(ln, prox)
            r |= {"bruto": _num(c["BRUTO"]), "liquido": _num(c["LIQUIDO"])}
    return r


def _num(s: str) -> float | None:
    s = (s or "").replace("R$", "").strip().replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


# ---- órgão
def _cidade(s: str) -> str:
    palavras = re.split(r"[^A-Z]+", sem_acento(s))
    return "".join(p for p in palavras if p not in ("", "D", "DE", "DA", "DO", "DAS", "DOS"))


def confere(nome: str, orgao: dict) -> bool:
    """O órgão do portal é este? Câmara para Câmara, prefeitura para prefeitura, e a mesma cidade."""
    n = sem_acento(nome)
    camara = bool(re.search(r"\bCAMARA\b|LEGISLATIV", n))
    if camara != (orgao["orgao"] == "camara"):
        return False
    fim = re.sub(r"^.*\b(MUNICIPAL|PREFEITURA|CAMARA)\b(\s+(DE|DO|DA))?\s+", "", n)
    return _cidade(fim) == _cidade(orgao["municipio"])


def entcods(orgao: dict, ler=None) -> list[str]:
    """O entcod do link do PNTP ou, se não houver, os dos links do site do órgão para o portal."""
    link = orgao.get("link") or ""
    if m := re.search(r"[?&]entcod=(\d+)", link):
        return [m.group(1)]
    ler = ler or _ler_site
    out = []
    for url in dict.fromkeys(u for u in (orgao.get("site"), link) if u and "sstransparencia" not in u):
        for c in _ENTCOD.findall(html.unescape(ler(url))):
            if c not in out:
                out.append(c)
    return out


def _ler_site(url: str) -> str:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.read().decode("utf-8", "replace")
    except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError):
        return ""


def _antes(mes: str, n: int) -> str:
    a, m = map(int, mes.split("-"))
    i = a * 12 + (m - 1) - n
    return f"{i // 12}-{i % 12 + 1:02d}"


class Coleta:
    """Uma sessão que se refaz quando o portal falha no meio."""

    def __init__(self, entcod: str, novo=Portal, tentativas: int = 4):
        self.entcod, self.novo, self.tentativas = entcod, novo, tentativas
        self.portal = None
        self.nome = ""

    def sessao(self):
        if self.portal is None:
            p = self.novo(self.entcod)
            self.nome = p.abrir()
            self.portal = p
        return self.portal

    def tentar(self, f):
        erro = None
        for i in range(self.tentativas):
            try:
                return f(self.sessao())
            except SemConsulta:
                raise
            except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
                erro, self.portal = e, None   # sessão nova na próxima tentativa
                time.sleep(3 * (i + 1))
        raise ConnectionError(f"entcod {self.entcod}: {type(erro).__name__}: {erro}")


def busca_completa(p: Portal, mes: str, coluna: str, trecho: str, ler=linhas_do_pdf,
                   lidos: dict | None = None) -> list[dict]:
    """Todas as páginas de uma busca, com o contracheque de cada linha da folha mensal (sem inativos).

    `lidos` guarda os contracheques já lidos (por param): se a busca for refeita depois de uma falha, ou outra busca
    trouxer a mesma pessoa, o PDF não é pedido de novo."""
    lidos = {} if lidos is None else lidos
    out = []
    p.buscar(mes, coluna, trecho)
    while True:
        for ln in linhas_da_lista(p.pagina):
            if not folha_mensal(ln["folha"], mes) or inativo(ln["natureza"]):
                continue
            if ln["param"] not in lidos:
                lidos[ln["param"]] = ler_contracheque(ler(p.contracheque(ln["param"], mes)))
            out.append(ln | {"ficha": lidos[ln["param"]]})
        if p.proxima() is None:
            break
    return out


def coletar(orgao: dict, meses: int, novo=Portal, ler=linhas_do_pdf, ler_site=None,
            hoje: date | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    cods = entcods(orgao, ler_site)
    if not cods:
        raise SemConsulta(f"nenhum entcod do portal da S&S no link nem no site ({orgao.get('link')})")
    col, nomes = None, []
    for c in cods:
        cand = Coleta(c, novo)
        cand.tentar(lambda p: None)
        nomes.append(f"{c}={cand.nome}")
        if confere(cand.nome, orgao):
            col = cand
            break
    if col is None:
        raise SemConsulta(f"nenhum entcod do portal é deste órgão ({'; '.join(nomes)})")
    buscas = BUSCAS[orgao["orgao"]]
    resumo = {"consulta": f"entcod={col.entcod}", "ultimo_mes": "", "meses_publicados": 0, "cargos": ""}

    # o último mês com folha: a 1ª busca, do mês corrente para trás
    hoje = hoje or date.today()
    atual, ultimo = f"{hoje.year}-{hoje.month:02d}", None
    for n in range(15):
        mes = _antes(atual, n)
        col.tentar(lambda p: p.buscar(mes, *buscas[0]))
        if any(folha_mensal(x["folha"], mes) for x in linhas_da_lista(col.portal.pagina)):
            ultimo = mes
            break
    if not ultimo:
        return [], resumo
    resumo["ultimo_mes"] = ultimo

    coletado_em, fonte = hoje.isoformat(), FONTE.format(ent=col.entcod)
    out, cargos, publicados = [], set(), 0
    for n in range(meses):
        mes = _antes(ultimo, n)
        vistos, achou, lidos = set(), False, {}
        for coluna, trecho in buscas:
            for r in col.tentar(lambda p: busca_completa(p, mes, coluna, trecho, ler, lidos)):
                achou = True
                chave = r["param"].split(".")[0]
                if chave in vistos:
                    continue
                vistos.add(chave)
                f = r["ficha"]
                if f.get("referencia") and f["referencia"] != mes:
                    continue
                cargo, funcao = f.get("cargo") or "", f.get("funcao") or ""
                mand = mandato(cargo) or mandato(funcao)
                if not mand:
                    continue
                cargo_portal = cargo if mandato(cargo) else funcao
                cargos.add(cargo_portal)
                out.append(Linha(
                    ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                    municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="sstransparencia", mandato=mand,
                    nome=r["nome"], cargo=cargo_portal, competencia=mes, bruto=f.get("bruto"),
                    liquido=f.get("liquido"), situacao=f.get("natureza") or r["natureza"], fonte=fonte,
                    coletado_em=coletado_em))
        publicados += achou
    resumo["meses_publicados"] = publicados
    resumo["cargos"] = "; ".join(sorted(cargos))
    return out, resumo
