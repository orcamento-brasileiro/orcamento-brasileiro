"""Robô da Fiorilli (SCPI, "Portal da Transparência" em ASP.NET com DevExpress): 542 órgãos no PNTP 2026.

Não há API JSON: a página `Servidores.aspx` é um formulário ASP.NET e a tabela é uma GridView do DevExpress. O robô faz
o mesmo que o navegador, sem captcha nem login:
1. `GET <base>/Servidores.aspx` (a base é o link do PNTP até a pasta do portal: `.../transparencia/`,
   `.../TransparenciaCamara/`...). A página já vem com o mês mais recente e guarda a sessão num cookie.
2. Trocar de mês é enviar o formulário com `cmbMes` = "01".."12" e o botão `btnPesquisar` (um POST comum).
3. Filtrar por cargo é o "callback" da tabela (o mesmo que digitar na linha de filtro da coluna Cargo):
   POST com `__CALLBACKID=gridPessoal` e `__CALLBACKPARAM=c0:GB|<n>;17|APPLYCOLUMNFILTER<k>|<coluna><m>|<texto>;`
   (o filtro é "contém"). A resposta traz a tabela filtrada, o novo estado (`gridPessoal$CallbackState`) e a nova
   `__EVENTVALIDATION`; as outras páginas da tabela vêm com `GOTOPAGE|<i>` a partir desse estado.

O ano: a consulta mostra o exercício guardado na sessão. Para ver outro ano, o robô faz o que a página inicial faz:
envia a janela `TrocarEntidadeExercicio.aspx` com o ano e chama o método `Default.aspx/RecuperarDados` (o clique em
"Servidores"). Assim os 12 meses atravessam a virada do ano (dezembro do ano anterior), e os portais que abrem no
exercício do ano seguinte (sem folha ainda) voltam para o ano corrente. Em janeiro o exercício novo pode já abrir, vazio:
a busca começa no mês de hoje, nunca num mês que ainda não chegou, e segue para dezembro do ano anterior.

Cada pessoa pode ter mais de uma linha no mês ("Folha Mensal", "13º Salário", "Rescisão"...); a referência vai na
coluna `situacao`. O CPF fica escondido na tabela e o robô nunca o lê.

Tabela sem a coluna do cargo (ou com ela escondida), mas com o nome: o robô procura cada eleito de 2024 do órgão
(prefeito e vice na prefeitura, vereadores na Câmara, pela lista do TSE) com o filtro da coluna NOME, e só aceita a
linha cujo nome é igual ao do TSE, sem acento ("MARCOS BUZETTO" não pega "MARCOS BUZETTO JUNIOR"). O cargo gravado
diz de onde veio: "PREFEITO (pelo nome, TSE 2024)". Ficam de fora o suplente que assumiu e quem a folha abrevia.
"""

from __future__ import annotations

import html
import json
import http.cookiejar
import ipaddress
import re
import socket
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from html.parser import HTMLParser

from ..comum import UA, Http, Linha, SemConsulta, eleitos_2024, mandato, so_letras, ver_colunas

EMPRESAS = ("fiorilli",)
# Trechos procurados na coluna Cargo (o filtro do portal é "contém"): PREFEIT pega prefeito e vice-prefeito.
TERMOS = ("PREFEIT", "VEREAD", "PRESIDENTE", "EDIL", "POLITIC")
MESES = {"JANEIRO": 1, "FEVEREIRO": 2, "MARCO": 3, "ABRIL": 4, "MAIO": 5, "JUNHO": 6, "JULHO": 7, "AGOSTO": 8,
         "SETEMBRO": 9, "OUTUBRO": 10, "NOVEMBRO": 11, "DEZEMBRO": 12}
_SSL = ssl.create_default_context()
_SSL.check_hostname = False          # muitos portais rodam em IP:8079 com certificado vencido ou de outro nome;
_SSL.verify_mode = ssl.CERT_NONE     # os dados são públicos e nada é enviado além dos filtros


class Sessao(Http):
    """O `comum.Http` (pausa e novas tentativas) com cookie de sessão e formulário (o ASP.NET precisa dos dois)."""

    def __init__(self, pausa: float = 0.5, tentativas: int = 3, tempo: int = 60):
        super().__init__(pausa, tentativas, tempo)
        self.cookies = http.cookiejar.CookieJar()
        self.url_final = ""
        self._op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.cookies),
                                               urllib.request.HTTPSHandler(context=_SSL))

    def alcancavel(self, url: str, tempo: int = 15) -> bool:
        """A porta do portal aceita conexão? Nome que não existe conta como sim: o pedido diz o erro certo."""
        u = urllib.parse.urlsplit(url)
        try:
            socket.create_connection((u.hostname, u.port or (443 if u.scheme == "https" else 80)), tempo).close()
        except socket.gaierror:
            return True
        except OSError:
            return False
        return True

    def pedir(self, url: str, form: dict | None = None, tentativas: int | None = None,
              tempo: int | None = None, json_: dict | None = None) -> tuple[int, str]:
        h = {"User-Agent": UA, "Accept": "text/html,*/*"}
        dados = urllib.parse.urlencode(form).encode() if form is not None else None
        if dados is not None:
            h["Content-Type"] = "application/x-www-form-urlencoded; charset=UTF-8"
        if json_ is not None:  # os "PageMethods" do ASP.NET
            dados = json.dumps(json_).encode()
            h["Content-Type"] = "application/json; charset=utf-8"
        erro = None
        tentativas, tempo = tentativas or self.tentativas, tempo or self.tempo
        for i in range(tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                with self._op.open(urllib.request.Request(url, data=dados, headers=h), timeout=tempo) as r:
                    self.url_final = r.geturl()
                    return r.status, r.read().decode("utf-8", "replace")
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == tentativas - 1:
                    return e.code, e.read().decode("utf-8", "replace")
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
                erro = e
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")


# --- ler o HTML ---

class _Campos(HTMLParser):
    """Os campos que o navegador mandaria ao enviar o formulário (sem botões; rádio só o marcado)."""

    def __init__(self):
        super().__init__()
        self.campos: dict[str, str] = {}

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag != "input" or not a.get("name"):
            return
        tipo = (a.get("type") or "text").lower()
        if tipo in ("submit", "button", "image", "file") or (tipo in ("radio", "checkbox") and "checked" not in a):
            return
        self.campos[a["name"]] = a.get("value") or ""


def campos(pagina: str) -> dict[str, str]:
    p = _Campos()
    p.feed(pagina)
    return p.campos


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def _sem_acento(s: str) -> str:
    import unicodedata
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().upper()


def _definicao(pagina: str) -> str:
    """O trecho do script que cria as colunas da tabela de servidores (há outras tabelas na página)."""
    m = re.search(r"ASPxClientGridView\(\\?'gridPessoal\\?'\)", pagina)
    if not m:
        return ""
    i = m.end()
    fim = pagina.find("dxo.keys", i)
    return pagina[i:fim if fim > 0 else i + 20000]


def _nomes(pagina: str) -> dict[int, str]:
    return {int(i): c for i, c in re.findall(r"CreateColumn\(\\?'[^']*',(\d+),\\?'(\w+)\\?'", _definicao(pagina))}


def colunas(pagina: str) -> list[str]:
    """Os campos (CARGO, NOME, PROVENTOS...) das colunas visíveis da tabela, na ordem em que aparecem."""
    nomes = _nomes(pagina)
    ordem = []
    for i in re.findall(r'id="gridPessoal_(?:DX-GST-)?col(\d+)"', pagina):
        if int(i) not in ordem:
            ordem.append(int(i))
    return [nomes.get(i, str(i)) for i in ordem]


def campo_cargo(pagina: str) -> tuple[int, str] | None:
    """A coluna do cargo: CARGO, ou CARGOATUAL, ou outra que comece por CARGO (Braúnas/MG só tem CARGOINICIO)."""
    nomes = {c.upper(): i for i, c in _nomes(pagina).items()}
    visiveis = set(colunas(pagina))
    for c in ["CARGO", "CARGOATUAL"] + sorted(n for n in nomes if n.startswith("CARGO")):
        if c in nomes and c in visiveis:
            return nomes[c], c
    return None


def coluna_cargo(pagina: str) -> int | None:
    c = campo_cargo(pagina)
    return c[0] if c else None


BRUTO = ("PROVENTOS", "VALORBRUTO", "BRUTO", "REMUNERACAOBRUTA", "TOTALPROVENTOS")


def bruto(r: dict) -> float | None:
    """Os proventos; sem a coluna (Itaú de Minas/MG só mostra descontos e líquido), líquido + descontos."""
    for c in BRUTO:
        if c in r:
            return _num(r[c])
    liq, desc = _num(r.get("LIQUIDO")), _num(r.get("DESCONTOS"))
    return round(liq + desc, 2) if liq is not None and desc is not None else None


def linhas_da_tabela(trecho: str, cols: list[str]) -> list[dict]:
    out = []
    for tr in re.findall(r'<tr[^>]*id="gridPessoal_DXDataRow\d+".*?</tr>', trecho, re.S):
        tds = [_texto(t) for t in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        if len(tds) > len(cols):  # alguma coluna de botão antes dos dados
            tds = tds[len(tds) - len(cols):]
        out.append(dict(zip(cols, tds)))
    return out


def paginas(trecho: str) -> int:
    m = re.search(r"pageCount=(\d+)", trecho)
    return int(m.group(1)) if m else 1


def mes_da_pagina(pagina: str) -> tuple[int, int] | None:
    """O mês e o ano mostrados ("Mês de Referência: Novembro de 2026")."""
    m = re.search(r"Servidores[^<]*?M[^<]*?s de Refer[^<]*?:\s*([A-Za-zçÇ&#;0-9]+)\s+de\s+(\d{4})", pagina)
    if not m:
        return None
    nome = _sem_acento(html.unescape(m.group(1)))
    return (int(m.group(2)), MESES[nome]) if nome in MESES else None


def entidades(pagina: str) -> list[tuple[str, str]]:
    """(código, nome) das entidades na janela "Trocar Entidade/Exercício"."""
    a = pagina.find('id="cmbEntidadeContabil_DDD_L')
    z = pagina.find("ASPxClientListBox(\\'cmbEntidadeContabil_DDD_L\\')")
    z = z if z >= 0 else pagina.find("ASPxClientListBox('cmbEntidadeContabil_DDD_L')")
    if a < 0 or z < 0:
        return []
    nomes = [html.unescape(x).replace("\xa0", " ").strip()
             for x in re.findall(r'<td[^>]*class="dxeListBoxItem[^"]*"[^>]*>([^<]*)</td>', pagina[a:z])]
    nomes = [x for x in nomes if x]
    vals = re.search(r"itemsValue=\[([^\]]*)\]", pagina[z:])
    vals = re.findall(r"'([^']*)'", vals.group(1)) if vals else []
    return list(zip(vals, nomes)) if len(vals) == len(nomes) else []


def ler_callback(resp: str) -> tuple[str | None, str, str | None]:
    """A resposta do callback: (nova __EVENTVALIDATION, HTML da tabela, erro do servidor)."""
    ev = None
    m = re.match(r"(\d+)\|", resp)
    if m:
        n = int(m.group(1))
        ev = resp[m.end():m.end() + n]
        resp = resp[m.end() + n:]
    erro = re.search(r"'error':\{'message':'((?:[^'\\]|\\.)*)'", resp)
    m = re.search(r"'result':'((?:[^'\\]|\\.)*)'", resp, re.S)
    corpo = m.group(1) if m else resp
    corpo = re.sub(r"\\u([0-9a-fA-F]{4})", lambda x: chr(int(x.group(1), 16)), corpo)
    corpo = re.sub(r"\\(.)", lambda x: {"r": "\r", "n": "\n", "t": "\t"}.get(x.group(1), x.group(1)), corpo)
    return ev, corpo, (erro.group(1) if erro else None)


def parametro(*args: str) -> str:
    """O __CALLBACKPARAM do DevExpress: cada argumento com o tamanho na frente, e o total (sem o ';' final)."""
    s = "".join(f"{len(a)}|{a}" for a in args)
    return f"c0:GB|{len(s)};{s};"


def base(link: str) -> str:
    """A pasta do portal a partir do link do PNTP (`.../transparencia/Default.aspx?AcessoIndividual=...`)."""
    link = (link or "").strip().replace("htpp://", "http://")
    if not re.match(r"https?://", link, re.I):
        link = "http://" + link.lstrip("/")
    u = urllib.parse.urlsplit(link)
    caminho = re.sub(r"/+", "/", u.path or "/")
    caminho = re.sub(r"(?i)/(default|servidores)\.aspx$", "/", caminho)
    if not caminho.endswith("/"):
        caminho = caminho.rsplit("/", 1)[0] + "/" if re.search(r"\.\w+$", caminho) else caminho + "/"
    return f"{u.scheme}://{u.netloc}{caminho}"


# --- o portal ---

class Fiorilli:
    def __init__(self, url_base: str, http: Sessao | None = None):
        self.base = url_base
        self.http = http or Sessao()
        self.url = url_base + "Servidores.aspx"
        self.pagina = ""
        self.estado: dict[str, str] = {}
        self.entidade: str | None = None  # "CAMARA" quando a entidade foi escolhida pelo nome

    def _mudar_base(self, b: str) -> None:
        self.base, self.url = b, b + "Servidores.aspx"

    def _primeira(self) -> tuple[int, str]:
        """A primeira visita, com uma tentativa só: um portal fora do ar faria o urllib esperar o tempo inteiro, três
        vezes. Antes, um teste rápido da porta; fechada, tenta o mesmo endereço sem a porta (portais que saíram da
        8079 para o https comum, como os do msgestaopublica.app.br). Com a porta aberta, espera até 90 s: há
        servidores que levam quase um minuto para montar a primeira página."""
        u = urllib.parse.urlsplit(self.base)
        host = (u.hostname or "").lower()
        try:
            interno = ipaddress.ip_address(host).is_private
        except ValueError:
            interno = host == "localhost" or host.endswith((".intranet", ".local", ".localdomain"))
        if interno:  # nunca visitar: o "localhost" seria esta máquina, e o resto, a rede de quem roda o robô
            raise ConnectionError(f"o link do PNTP aponta para um endereço interno da rede do órgão ({u.netloc})")
        alcancavel = getattr(self.http, "alcancavel", None)
        if alcancavel and u.port and not alcancavel(self.url):
            for b in (f"https://{u.hostname}{u.path}", f"http://{u.hostname}{u.path}"):
                if not alcancavel(b):
                    continue
                try:
                    st, p = self.http.pedir(b + "Servidores.aspx", tentativas=1, tempo=30)
                except ConnectionError:
                    continue
                if st < 400 and "gridPessoal" in p:
                    self._mudar_base(b)
                    return st, p
            raise ConnectionError(f"o portal não responde na porta {u.port} (nem sem a porta)")
        try:
            return self.http.pedir(self.url, tentativas=1, tempo=90)
        except ConnectionError as e:  # link com https numa porta que só fala http (Jaú: :8079)
            if "WRONG_VERSION_NUMBER" not in str(e) or u.scheme != "https":
                raise
            self._mudar_base("http://" + self.base[len("https://"):])
            return self.http.pedir(self.url, tentativas=1, tempo=90)

    def abrir(self) -> str:
        st, p = self._primeira()
        if st >= 500 or (st == 200 and "gridPessoal" not in p):  # alguns pedem a página inicial antes (sessão)
            _, d = self.http.pedir(self.base + "Default.aspx")
            st, p = self.http.pedir(self.url)
            final = self.http.url_final
            if (st >= 500 or "gridPessoal" not in p) and not re.search(r"(?i)/erro\.aspx", final):
                # portais em que a página inicial abre ServidoresTeste.aspx e Servidores.aspx dá erro 500
                st2, p2 = (self.http.pedir(self.base + "ServidoresTeste.aspx") if "ServidoresTeste.aspx" in (d or "")
                           else (404, ""))
                if st2 < 400 and "gridPessoal" in p2 and mes_da_pagina(p2):
                    self.url, st, p = self.base + "ServidoresTeste.aspx", st2, p2
                elif st2 < 400 and "gridPessoal" in p2:
                    raise SemConsulta("Servidores.aspx dá erro e a outra consulta do portal (ServidoresTeste.aspx) "
                                      "só mostra registro e nome, sem cargo nem valores")
                else:  # o link "Servidores" da página inicial diz para onde a consulta vai
                    alvo = re.search(r'id="LnkServidores"[^>]*LinkPagAlvo="([^"]*)"', d or "")
                    alvo = html.unescape(alvo.group(1)).strip() if alvo else None
                    if alvo == "":
                        raise SemConsulta("o link Servidores do portal não leva a página nenhuma")
                    if alvo and not re.fullmatch(r"(?i)servidores(teste)?\.aspx", alvo):
                        raise SemConsulta(f"o portal manda a consulta de servidores para outro site: {alvo}")
            self.http.url_final = final
        if re.search(r"(?i)/erro\.aspx", self.http.url_final):
            raise ConnectionError("o portal só abre a página de erro (Erro.aspx)")
        if st >= 500:
            raise ConnectionError(f"o portal respondeu com erro {st}")
        if st >= 400 or "gridPessoal" not in p:
            raise SemConsulta(f"sem a consulta de servidores do SCPI ({st}) em {self.url}")
        self._guardar(p)
        return p

    def _guardar(self, p: str) -> None:
        self.pagina = p
        self.estado = campos(p)
        hoje = date.today().strftime("%m/%d/%Y")
        for k in self.estado:  # o calendário do filtro de data vazio dá erro no servidor
            if k.endswith("$DDD$C") and not self.estado[k]:
                self.estado[k] = hoje
        self.estado["DXScript"] = ",".join(re.findall(r'<script[^>]*src="[^"]*DXR\.axd\?r=([0-9_,]+)-', p))

    def trocar_exercicio(self, ano: int, tipo: str | None = None) -> None:
        """A janela "Trocar Entidade/Exercício" da página inicial; alguns portais abrem no ano seguinte.

        `tipo` ("CAMARA" ou "PREFEITURA") escolhe a entidade pelo nome: há portais da Câmara que abrem
        mostrando a folha da prefeitura até alguém escolher a entidade, e portais com as duas na lista."""
        st, d = self.http.pedir(self.base + "Default.aspx")
        ent = re.search(r'id="hfCodigoEntidade"[^>]*value="(\d*)"', d)
        nome = re.search(r'id="lblNome">([^<]*)<', d)
        st, t = self.http.pedir(self.base + "TrocarEntidadeExercicio.aspx")
        if st >= 400 or not ent or not nome:
            return
        f = campos(t)
        v, n = ent.group(1), html.unescape(nome.group(1)).strip()
        if tipo:
            v, n = next(((cv, cn) for cv, cn in entidades(t) if tipo in _sem_acento(cn).upper()), (v, n))
        self.entidade = tipo or self.entidade
        f.update({"cmbExercicio_VI": str(ano), "cmbExercicio": str(ano), "cmbExercicio$DDD$L": str(ano),
                  "cmbEntidadeContabil_VI": v, "cmbEntidadeContabil": n, "cmbEntidadeContabil$DDD$L": v,
                  "btnOk": "OK"})
        self.http.pedir(self.base + "TrocarEntidadeExercicio.aspx", f)
        # o que a página faz ao clicar em "Servidores": grava o exercício escolhido na sessão
        self.http.pedir(self.base + "Default.aspx/RecuperarDados", json_={
            "strLnkButtonID": "LnkServidores", "strExercicio": str(ano), "strEmpresa": v})
        st, p = self.http.pedir(self.url)
        if st < 400 and "gridPessoal" in p:
            self._guardar(p)

    def trocar_mes(self, mes: int) -> None:
        f = dict(self.estado)
        v = f"{mes:02d}"
        f.update({"cmbMes_VI": v, "cmbMes": v, "cmbMes$DDD$L": v, "btnPesquisar": "Pesquisar"})
        st, p = self.http.pedir(self.url, f)
        if st >= 400 or "gridPessoal" not in p:
            raise ConnectionError(f"troca de mês falhou ({st})")
        self._guardar(p)

    def callback(self, estado: dict, *args: str) -> tuple[dict, str]:
        f = {k: v for k, v in estado.items() if k != "__EVENTVALIDATION"}
        f["cmbMes$DDD$L"] = f.get("cmbMes_VI", "")
        f["__CALLBACKID"] = "gridPessoal"
        f["__CALLBACKPARAM"] = parametro(*args)
        if "__EVENTVALIDATION" in estado:
            f["__EVENTVALIDATION"] = estado["__EVENTVALIDATION"]
        st, resp = self.http.pedir(self.url, f)
        if st >= 400:
            raise ConnectionError(f"callback {args[0]}: {st}")
        ev, corpo, erro = ler_callback(resp)
        if erro:
            raise ConnectionError(f"callback {args[0]}: {erro[:120]}")
        novo = dict(estado)
        if ev:
            novo["__EVENTVALIDATION"] = ev
        m = re.search(r'name="gridPessoal\$CallbackState"[^>]*value="([^"]*)"', corpo)
        if m:
            novo["gridPessoal$CallbackState"] = html.unescape(m.group(1))
        return novo, corpo

    def buscar(self, termo: str, cargo: int, cols: list[str]) -> list[dict]:
        """As linhas cujo cargo contém `termo`, no mês que está aberto, todas as páginas."""
        estado, corpo = self.callback(self.estado, "APPLYCOLUMNFILTER", str(cargo), termo)
        out = linhas_da_tabela(corpo, cols)
        for i in range(1, min(paginas(corpo), 50)):
            estado, corpo = self.callback(estado, "GOTOPAGE", str(i))
            out += linhas_da_tabela(corpo, cols)
        return out


def _num(v) -> float | None:
    s = str(v or "").replace("R$", "").strip()
    if not s:
        return None
    # o portal escreve no idioma do servidor: "3.990,00" (Brasil) ou "3,990.00" (EUA). O separador
    # decimal é o último sinal, desde que venha com 1 ou 2 casas; com 3 casas é separador de milhar.
    ult = max(s.rfind(","), s.rfind("."))
    if ult >= 0 and len(s) - ult - 1 in (1, 2):
        s = re.sub(r"[.,]", "", s[:ult]) + "." + s[ult + 1:]
    else:
        s = re.sub(r"[.,]", "", s)
    try:
        return float(s)
    except ValueError:
        return None


class _EntidadeErrada(Exception):
    """A Câmara abriu mostrando a folha da prefeitura."""


def coletar(orgao: dict, meses: int, f: Fiorilli | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados, e o resumo para o estado.

    Alguns portais da Câmara abrem na folha da prefeitura até alguém escolher a entidade (Jales,
    Rosana/SP), ou têm as duas entidades na lista (Aramina/SP). Quando o primeiro mês da Câmara traz
    prefeito e nenhum vereador, a coleta recomeça depois de escolher a entidade da Câmara pelo nome.
    Não se troca sempre porque há portal que trava depois da troca (Câmara de Rubiácea/SP)."""
    f = f or Fiorilli(base(orgao["link"]))
    try:
        return _coletar(orgao, meses, f, None)
    except _EntidadeErrada:
        return _coletar(orgao, meses, f, "CAMARA")


def _coletar(orgao: dict, meses: int, f: Fiorilli, entidade: str | None) -> tuple[list[Linha], dict]:
    dia = date.today()
    p = f.abrir()

    def escolher_mes():  # abre "à Pesquisar...": escolher o mês corrente, ou dezembro se o ano é um que já acabou
        if not mes_da_pagina(f.pagina) and "cmbMes_VI" in f.estado:
            f.trocar_mes(dia.month)
            aberto = mes_da_pagina(f.pagina)
            if aberto and aberto[0] < dia.year and aberto[1] < 12:
                f.trocar_mes(12)
        return f.pagina, mes_da_pagina(f.pagina)

    p, atual = escolher_mes()
    vazio = not re.search(r'id="gridPessoal_DXDataRow\d+"', p)
    if atual and (atual[0] > dia.year or entidade or vazio):
        # o ano que vem (portal aberto no exercício seguinte), a entidade escolhida pelo nome, ou a
        # tabela vazia: há portais de Câmara (Bofete/SP, Alcinópolis/MS) que mostram todos os meses
        # do ano vazios até alguém escolher o exercício na página inicial
        f.trocar_exercicio(min(atual[0], dia.year), entidade)
        p, atual = escolher_mes()
    cc = campo_cargo(p)
    cols = colunas(p)
    ver_colunas(cols, completo=True)   # as colunas visíveis da tabela
    if not atual:
        raise SemConsulta("a consulta de servidores não tem a escolha do mês (versão antiga do portal)")
    if atual[0] == dia.year:  # o ano novo, vazio, pode abrir em dezembro: os meses que não chegaram gastariam a busca
        atual = min(atual, (dia.year, dia.month))
    pelo_nome: dict[str, str] = {}  # nome sem acento -> cargo do TSE, quando a tabela não mostra o cargo
    if not cc:
        idx_nome = {n: i for i, n in _nomes(p).items()}.get("NOME")
        if idx_nome is None or "NOME" not in cols:
            raise SemConsulta("a tabela de servidores não mostra o cargo (nem o nome)")
        do_orgao = {"VEREADOR"} if orgao.get("orgao") == "camara" else {"PREFEITO", "VICE-PREFEITO"}
        pelo_nome = {so_letras(n): f"{c} (pelo nome, TSE 2024)"
                     for c, n in eleitos_2024(orgao["uf"], orgao["municipio"]) if c in do_orgao}
        if not pelo_nome:
            raise SemConsulta("a tabela de servidores não mostra o cargo (e não há a lista de eleitos do TSE)")
        cc = (idx_nome, "NOME")
    cargo, campo = cc
    ano, mes = atual
    hoje = dia.isoformat()
    out: list[Linha] = []
    publicados, cargos = [], set()
    termos = sorted(pelo_nome) if pelo_nome else list(TERMOS)
    for _ in range(meses + 4):  # alguns meses do fim podem estar vazios (dezembro ainda sem folha)
        if len(publicados) >= meses:
            break
        if mes == 0:  # janeiro feito: o ano anterior, pela troca de exercício
            ano, mes = ano - 1, 12
            f.trocar_exercicio(ano, f.entidade)
            escolher_mes()
            if (mes_da_pagina(f.pagina) or (0, 0))[0] != ano:
                break  # o portal não deixa ver o ano anterior
        if mes_da_pagina(f.pagina) != (ano, mes):
            f.trocar_mes(mes)
            if mes_da_pagina(f.pagina) != (ano, mes):
                mes -= 1
                continue
        if not re.search(r'id="gridPessoal_DXDataRow\d+"', f.pagina):
            mes -= 1
            continue  # mês sem folha (ex.: dezembro ainda não fechado)
        publicados.append((ano, mes))
        achou, vistos = set(), set()
        for termo in termos:
            for r in f.buscar(termo, cargo, cols):
                c = pelo_nome.get(so_letras(r.get("NOME") or ""), "") if pelo_nome else (r.get(campo) or "").strip()
                m = mandato(c)
                if not m:
                    continue
                achou.add(termo)
                chave = (r.get("NOME"), c, r.get("REFERENCIA_NOME"), bruto(r), r.get("LIQUIDO"))
                if chave in vistos:  # "VEREADOR PRESIDENTE" aparece em VEREAD e em PRESIDENTE
                    continue
                vistos.add(chave)
                cargos.add(c)
                out.append(Linha(
                    ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                    municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="fiorilli", mandato=m,
                    nome=(r.get("NOME") or "").strip(), cargo=c, competencia=f"{ano}-{mes:02d}",
                    bruto=bruto(r), liquido=_num(r.get("LIQUIDO")),
                    situacao=(r.get("REFERENCIA_NOME") or "").strip(), fonte=f.url, coletado_em=hoje))
        if (len(publicados) == 1 and orgao.get("orgao") == "camara" and not entidade
                and out and all(x.mandato != "vereador" for x in out)):
            raise _EntidadeErrada
        if len(publicados) == 1 and not pelo_nome:  # nos outros meses, só os trechos que acharam alguém
            principal = "VEREAD" if orgao.get("orgao") == "camara" else "PREFEIT"
            termos = [t for t in TERMOS if t in achou or t == principal]
        mes -= 1
    if not publicados:
        de = (ano, mes + 1) if mes < 12 else (ano + 1, 1)  # o mês mais antigo que chegou a ser consultado
        raise SemConsulta("a folha está vazia em todos os meses consultados (de %02d/%d a %02d/%d)"
                          % (de[1], de[0], atual[1], atual[0]))
    resumo = {"consulta": f.url, "meses_publicados": len(publicados),
              "ultimo_mes": "%d-%02d" % publicados[0], "cargos": "; ".join(sorted(cargos))}
    return out, resumo

