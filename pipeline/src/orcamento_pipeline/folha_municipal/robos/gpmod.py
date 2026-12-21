"""Robô do GPMOD ("Governança Pública Moderna"): portais Oracle APEX (`f?p=109:...`) de cidades paulistas,
hospedados pela Prescon Informática (gpmod<cidade>.presconinformatica.com.br), pela Citynex (….citynex.com.br) e
pela Intertec (gpmod<cidade>.intertecsolucoes.com.br).

Como a página faz, sem captcha nem login:
1. `f?p=109:1:::::ID_ENTIDADE:N` abre uma sessão nova (o número da sessão vem na URL e no campo `p_instance`).
   Um mesmo endereço serve várias entidades (prefeitura, Câmara, previdência), escolhidas pelo item `ID_ENTIDADE`;
   o nome dela vem no campo `NOME_ENTIDADE`. O link do PNTP às vezes traz o número; senão o robô prova 1, 2, 3...
   até achar a entidade com o nome do órgão. Não reaproveita a sessão do link: a do PNTP já expirou.
2. Folha "Por Mês" (`f?p=109:7:<sessão>::NO:RIR:P7_CONSULTA,INT_EXERCICIO:6,<ano>`, o link "Folha de
   Pagamento" de todos os portais): um relatório com os meses publicados do ano; o link de cada mês põe o número
   dele em `MES_CONSULTA` e vai à página 70. O seletor de exercício (`P7_EXERCICIO`) lista os anos. (A folha "Por
   Cargo", consulta 2, não existe em todos: na Câmara de Vinhedo ela vem sem colunas.)
3. "Funcionários por Mês Selecionado" (`f?p=109:70:<sessão>::NO:RIR:INT_EXERCICIO,MES_CONSULTA,COLUNA,FILTRO:...`):
   relatório interativo com os servidores do mês (matrícula, servidor, cargo atual, bruto, desconto, líquido).
   Não há CPF na tela. Os itens de sessão entram pela própria URL (o portal não exige checksum), e a busca do
   relatório também (`IR[ir_70_funcionarios]_ROWFILTER:<termo>`, "contém", em todas as colunas): o robô pede só
   os termos de mandato e confere o cargo com `comum.mandato`.
4. O relatório mostra 25 a 200 linhas por vez; as seguintes vêm do mesmo pedido AJAX que o botão "Próximo" faz
   (`wwv_flow.ajax`, ação PAGE).

Alguns portais (prefeitura de Itapecerica da Serra) põem antes um portão de identificação: nome, CPF e telefone de
quem consulta e um código de 6 dígitos enviado por e-mail. O robô usa a identidade autorizada do requerente (é o CPF
dele; `~/.config/orcamento-br/identidade.env`; os dados só entram no POST) e manda o formulário APEX como o botão
faria (`wwv_flow.accept`, com os checksums da página). O código é lido pela caixa definida em
`~/.config/homerow/workspace.env` por IMAP, porque a API do agente do Homerow guarda só os primeiros 200 caracteres da
mensagem e o código do GPMOD fica no fim do e-mail (a leitura por IMAP traz o corpo inteiro). Sem essa caixa, o robô
tenta o endereço do agente (`REQUERENTE_EMAIL`) pela API do Homerow.
"""

from __future__ import annotations

import email
import html
import http.cookiejar
import imaplib
import json
import os
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

from ..comum import BUSCA_CARGOS, UA, Linha, SemConsulta, anotar_barreira, mandato, sem_acento

EMPRESAS = ("outra:presconinformatica.com.br", "outra:citynex.com.br", "outra:intertecsolucoes.com.br")
APP = "109"            # o aplicativo da transparência (o link de Ubatuba aponta 104, que é outro aplicativo)
REGIAO = "ir_70_funcionarios"
PAGINA = 70
MAX_ENTIDADE = 30      # números de entidade provados quando o link não diz qual é (Vinhedo: Câmara = 21)
# Endereços do PNTP que não abrem, com o que abre o mesmo portal (o orgaos.csv não é mexido). Em 05/12/2026
# transparenciaitupeva… e gpmodtremembe.presconinformatica… redirecionam para http://<IP>/ e não respondem;
# gpmoditupeva… abre "PREFEITURA MUNICIPAL DE ITUPEVA", e o site da prefeitura de Tremembé leva a
# gpmodtremembe.citynex.com.br, que abre "PREFEITURA MUNICIPAL DA ESTANCIA TURISTICA DE TREMEMBE".
HOSTS = {"transparenciaitupeva.presconinformatica.com.br": "gpmoditupeva.presconinformatica.com.br",
         "gpmodtremembe.presconinformatica.com.br": "gpmodtremembe.citynex.com.br"}
MESES = ["JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
         "NOVEMBRO", "DEZEMBRO"]


class Sessao:
    """GET e POST de formulário com cookie, pausa entre chamadas e novas tentativas (o comum.Http não guarda cookie).
    Alguns portais têm certificado de outro nome ou sem a cadeia completa: os dados são públicos e só vão filtros,
    então nesse caso o robô repete sem conferir o certificado (como o aos.py e o fiorilli.py)."""

    def __init__(self, pausa: float = 0.4, tentativas: int = 3, tempo: int = 90):
        self.pausa, self.tentativas, self.tempo = pausa, tentativas, tempo
        self._ultima = 0.0
        cookies = urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
        self._com = urllib.request.build_opener(cookies)
        sem = ssl.create_default_context()
        sem.check_hostname, sem.verify_mode = False, ssl.CERT_NONE
        self._sem = urllib.request.build_opener(cookies, urllib.request.HTTPSHandler(context=sem))
        self.conferir = True

    def pedir(self, url: str, form: dict | None = None) -> tuple[int, str, str]:
        """(status, endereço final, texto)."""
        h = {"User-Agent": UA, "Accept": "text/html,application/xhtml+xml,*/*;q=0.8"}
        dados = None
        if form is not None:
            dados = urllib.parse.urlencode(form).encode()
            h["Content-Type"] = "application/x-www-form-urlencoded; charset=UTF-8"
            h["X-Requested-With"] = "XMLHttpRequest"
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            abridor = self._com if self.conferir else self._sem
            try:
                with abridor.open(urllib.request.Request(url, data=dados, headers=h), timeout=self.tempo) as r:
                    return r.status, r.geturl(), r.read().decode("utf-8", "replace")
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == self.tentativas - 1:
                    return e.code, url, e.read().decode("utf-8", "replace")
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
                if self.conferir and isinstance(getattr(e, "reason", None), ssl.SSLCertVerificationError):
                    self.conferir = False
                    continue
                erro = e
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")


# --- ler o HTML do APEX ---

def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def _num(s: str) -> float | None:
    s = (s or "").replace("R$", "").replace("\xa0", "").replace(" ", "").strip()
    if not re.fullmatch(r"-?[\d.]+(,\d+)?", s):
        return None
    return float(s.replace(".", "").replace(",", "."))


def _campo(pagina: str, nome: str) -> str | None:
    """O valor de um <input> pelo id, com os atributos em qualquer ordem."""
    for m in re.finditer(r"<input\b[^>]*>", pagina):
        tag = m.group(0)
        if re.search(r'\bid="%s"' % re.escape(nome), tag):
            v = re.search(r'\bvalue="([^"]*)"', tag)
            return html.unescape(v.group(1)) if v else ""
    return None


def _checksum(pagina: str, nome: str) -> str | None:
    m = re.search(r'<input type="hidden" data-for="%s" value="([^"]*)"' % re.escape(nome), pagina)
    return m.group(1) if m else None


def ler_link(link: str) -> tuple[str, str | None]:
    """(endereço-base do aplicativo, número da entidade se o link disser), a partir do link do PNTP."""
    u = urllib.parse.urlsplit((link or "").strip())
    if not u.netloc or "f?p=" not in (link or ""):
        raise SemConsulta(f"o link não é de um portal GPMOD (APEX): {link}")
    base = f"{u.scheme or 'https'}://{HOSTS.get(u.netloc.lower(), u.netloc)}{u.path.rsplit('/', 1)[0]}/"
    p = urllib.parse.unquote(u.query.split("p=", 1)[1].split("&", 1)[0]).split(":")
    entidade = None
    if len(p) >= 8:
        itens, valores = p[6].split(","), p[7].split(",")
        for i, v in zip(itens, valores):
            if i.strip().upper() == "ID_ENTIDADE" and v.strip().isdigit():
                entidade = v.strip()
    return base, entidade


def _e_do_orgao(nome: str, orgao: str) -> bool:
    n = sem_acento(nome)
    if orgao == "camara":
        return bool(re.search(r"\bCAMARA\b|\bLEGISLATIV", n))
    return bool(re.search(r"\bPREFEITURA\b|^MUNICIPIO\b", n)) and "CAMARA" not in n


def _meses_publicados(pagina: str) -> list[int]:
    """Os meses (1-12) com link na folha "Por Mês" do ano escolhido, do mais novo ao mais velho. Há duas versões
    do link: `apex.item('MES_CONSULTA').setValue('11')` (Hortolândia, Vinhedo) e
    `f?p=109:70:...:P70_INTMES,MES_CONSULTA_COMPLETO,MES_CONSULTA:11,NOVEMBRO,11` (Itapecerica da Serra)."""
    pagina = html.unescape(pagina)
    achados = (re.findall(r"apex\.item\('MES_CONSULTA'\)\.setValue\('(\d{1,2})'\)", pagina)
               + re.findall(r"f\?p=\d+:70:[^\"']*?P70_INTMES[\w,]*:(\d{1,2})[,\"']", pagina))
    return sorted({int(m) for m in achados if 1 <= int(m) <= 12}, reverse=True)


def _anos(pagina: str) -> set[int]:
    m = re.search(r'<select[^>]*id="P7_EXERCICIO"[^>]*>(.*?)</select>', pagina, re.S)
    return {int(a) for a in re.findall(r'<option value="(\d{4})"', m.group(1))} if m else set()


# Alguns portais (prefeitura de Itapecerica da Serra) pedem nome, CPF e telefone antes de abrir a folha e mandam um
# código de 6 dígitos para o e-mail informado. A identificação usa a identidade autorizada do requerente (é o CPF
# dele); os dados vêm de `~/.config/orcamento-br/identidade.env` e só entram no POST, nunca em arquivo ou log.
# O portão é reconhecido pelos campos do formulário, não pelo `P0_BLNSOLICITAIDENTIFICACAO`, que continua "1" na
# própria página do relatório já autenticada.
IDENTIFICACAO = re.compile(r'id="P70_INTCPF"|id="P70_STRNOME"|id="P70_INTCODIGOVALIDACAORETORNO"')


def _identificacao(pagina: str) -> bool:
    return bool(IDENTIFICACAO.search(pagina)) and f'id="{REGIAO}' not in pagina


def _env(nome: str) -> str:
    return (os.environ.get(nome) or "").strip()


def _num_tel() -> str:
    d = re.sub(r"\D", "", _env("REQUERENTE_TELEFONE"))
    return d[2:] if d.startswith("55") and len(d) > 11 else d


def _campos(pagina: str) -> dict[str, str]:
    """Os campos nomeados da página APEX (inputs e selects com o valor escolhido)."""
    campos: dict[str, str] = {}
    for m in re.finditer(r"<input\b[^>]*>", pagina, re.I):
        tag = m.group(0)
        n = re.search(r'\bname="([^"]*)"', tag)
        if not n:
            continue
        tipo = (re.search(r'\btype="([^"]*)"', tag) or [None, "text"])[1].lower()
        if tipo in ("button", "submit", "image", "file"):
            continue
        v = re.search(r'\bvalue="([^"]*)"', tag)
        campos[n.group(1)] = html.unescape(v.group(1)) if v else ""
    for m in re.finditer(r'<select\b[^>]*\bname="([^"]*)"[^>]*>(.*?)</select>', pagina, re.S | re.I):
        opcoes = re.findall(r"<option([^>]*)>", m.group(2))
        valores = [re.search(r'value="([^"]*)"', o) for o in opcoes]
        escolhido = [v.group(1) for v, o in zip(valores, opcoes) if "selected" in o and v]
        campos[m.group(1)] = html.unescape(escolhido[0]) if escolhido else ""
    return campos


def _oculto(pagina: str, id_elemento: str) -> str:
    for m in re.finditer(r"<input\b[^>]*>", pagina, re.I):
        tag = m.group(0)
        if re.search(r'\bid="%s"' % re.escape(id_elemento), tag):
            v = re.search(r'\bvalue="([^"]*)"', tag)
            return html.unescape(v.group(1)) if v else ""
    return ""


def _apex(portal: "Portal", pagina: int, texto: str, request: str,
          trocas: dict[str, str]) -> tuple[int, str, str]:
    """Manda a página APEX como o botão `request` faria (o `p_json` com os itens e os checksums) e segue o
    `redirectURL` que o `wwv_flow.accept` devolve."""
    campos = _campos(texto)
    checksums = {m.group(1): m.group(2) for m in
                 re.finditer(r'<input[^>]*data-for="([^"]*)"[^>]*value="([^"]*)"', texto, re.I)}
    campos.update(trocas)
    itens = [{"n": n, "v": v, **({"ck": checksums[n]} if n in checksums else {})}
             for n, v in campos.items() if not n.startswith("p_")]
    pj = {"pageItems": {"itemsToSubmit": itens, "protected": _oculto(texto, "pPageItemsProtected"),
                        "rowVersion": _oculto(texto, "pPageItemsRowVersion"),
                        "formRegionChecksums": json.loads(_oculto(texto, "pPageFormRegionChecksums") or "[]")},
          "salt": _oculto(texto, "pSalt")}
    form = {"p_flow_id": APP, "p_flow_step_id": str(pagina), "p_instance": portal.sessao or "",
            "p_debug": "", "p_request": request, "p_reload_on_submit": "S",
            "p_page_submission_id": _oculto(texto, "pPageSubmissionId"), "p_json": json.dumps(pj)}
    acao = re.search(r'<form\b[^>]*action="([^"]*)"', texto, re.I)
    url = urllib.parse.urljoin(portal.base, html.unescape(acao.group(1))) if acao else portal.base
    st, url_final, resposta = portal.s.pedir(url, form)
    try:
        redir = json.loads(resposta).get("redirectURL")
    except (ValueError, AttributeError):
        redir = None
    if redir:
        st, url_final, resposta = portal.s.pedir(urllib.parse.urljoin(portal.base, redir))
    portal.sessao = _instancia(url_final) or portal.sessao
    return st, url_final, resposta


def _instancia(url: str) -> str | None:
    m = re.search(r"f\?p=%s:%d:(\d+)" % (APP, PAGINA), url)
    return m.group(1) if m else None


# --- código de verificação por e-mail ---

def _workspace() -> dict[str, str]:
    """As credenciais da caixa do Homerow (`~/.config/homerow/workspace.env`), quando existirem."""
    cfg: dict[str, str] = {}
    arq = Path.home() / ".config" / "homerow" / "workspace.env"
    if arq.exists():
        for linha in arq.read_text(encoding="utf-8").splitlines():
            if linha and not linha.startswith("#") and "=" in linha:
                k, v = linha.split("=", 1)
                cfg[k.strip()] = v.strip().strip('"').strip("'")
    for k in ("HOMEROW_EMAIL", "HOMEROW_PASSWORD"):
        cfg[k] = _env(k) or cfg.get(k, "")
    return cfg


def _email_otp() -> str:
    """O e-mail que recebe o código. Quando a caixa do Homerow está configurada, usa o endereço dela (o código
    chega inteiro por IMAP); senão, o REQUERENTE_EMAIL do ambiente (o código é lido pela API do Homerow)."""
    ws = _workspace()
    return ws["HOMEROW_EMAIL"] if ws.get("HOMEROW_EMAIL") and ws.get("HOMEROW_PASSWORD") \
        else _env("REQUERENTE_EMAIL")


def _imap_uids(ws: dict[str, str], remetente: str) -> list[str]:
    M = imaplib.IMAP4_SSL(ws.get("HOMEROW_IMAP_HOST", "mail.inout.email"), 993,
                          ssl_context=ssl.create_default_context(), timeout=60)
    try:
        M.login(ws["HOMEROW_EMAIL"], ws["HOMEROW_PASSWORD"])
        M.select("INBOX", readonly=True)
        _, res = M.uid("SEARCH", "FROM", remetente)
        return [u.decode() for u in (res[0].split() if res and res[0] else [])]
    finally:
        M.logout()


def _imap_codigo(ws: dict[str, str], remetente: str, antes: set[str]) -> str | None:
    M = imaplib.IMAP4_SSL(ws.get("HOMEROW_IMAP_HOST", "mail.inout.email"), 993,
                          ssl_context=ssl.create_default_context(), timeout=60)
    try:
        M.login(ws["HOMEROW_EMAIL"], ws["HOMEROW_PASSWORD"])
        M.select("INBOX", readonly=True)
        _, res = M.uid("SEARCH", "FROM", remetente)
        novos = [u.decode() for u in (res[0].split() if res and res[0] else []) if u.decode() not in antes]
        for uid in reversed(novos):
            _, data = M.uid("FETCH", uid, "(RFC822)")
            msg = email.message_from_bytes(data[0][1])
            for parte in msg.walk():
                if parte.get_content_type() in ("text/html", "text/plain"):
                    corpo = parte.get_payload(decode=True) or b""
                    texto = corpo.decode(parte.get_content_charset() or "utf-8", "replace")
                    nums = re.findall(r"\b(\d{4,8})\b", re.sub(r"<[^>]+>", " ", texto))
                    if nums:
                        return nums[-1]
        return None
    finally:
        M.logout()


def _dominio(base: str) -> str:
    """O domínio do portal, que é também o do remetente do código ("...@presconinformatica.com.br")."""
    host = urllib.parse.urlsplit(base).hostname or ""
    return ".".join(host.split(".")[-2:])


def _homerow_antes() -> set[str]:
    base, chave = _env("HOMEROW_API_BASE").rstrip("/"), _env("HOMEROW_AGENT_KEY")
    if not base or not chave:
        return set()
    req = urllib.request.Request(f"{base}/v1/agents/me/messages?unacked=0&limit=100",
                                 headers={"X-Api-Key": chave, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return {m.get("id") for m in (json.loads(r.read() or b"{}").get("messages") or [])}


def _homerow_codigo(remetente: str, antes: set[str]) -> str | None:
    base, chave = _env("HOMEROW_API_BASE").rstrip("/"), _env("HOMEROW_AGENT_KEY")
    if not base or not chave:
        return None
    req = urllib.request.Request(f"{base}/v1/agents/me/messages?unacked=0&limit=100",
                                 headers={"X-Api-Key": chave, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        msgs = json.loads(r.read() or b"{}").get("messages") or []
    for m in reversed(msgs):
        if m.get("id") in antes or remetente not in (m.get("from") or ""):
            continue
        nums = re.findall(r"\b(\d{4,8})\b", m.get("text") or "")
        if nums:
            return nums[-1]
    return None


def _uids_antes(remetente: str) -> set[str]:
    ws = _workspace()
    if ws.get("HOMEROW_EMAIL") and ws.get("HOMEROW_PASSWORD"):
        return set(_imap_uids(ws, remetente))
    return _homerow_antes()


def _codigo(remetente: str, antes: set[str], tentativas: int = 60) -> str:
    ws = _workspace()
    for _ in range(tentativas):
        if ws.get("HOMEROW_EMAIL") and ws.get("HOMEROW_PASSWORD"):
            codigo = _imap_codigo(ws, remetente, antes)
        else:
            codigo = _homerow_codigo(remetente, antes)
        if codigo:
            return codigo
        time.sleep(3)
    raise SemConsulta("o portal enviou o código, mas ele não chegou à caixa de e-mail configurada")


def _identidade() -> dict[str, str]:
    nome, cpf, email, tel = (_env("REQUERENTE_NOME"), _env("REQUERENTE_CPF"), _email_otp(), _num_tel())
    if not (nome and cpf and email and tel):
        raise SemConsulta("o portal pede nome, CPF e telefone de quem consulta (identidade.env)")
    return {"P70_STRNOME": nome, "P70_INTFONE": tel, "P70_INTCPF": re.sub(r"\D", "", cpf),
            "P70_STREMAIL": email}


# Os títulos de coluna mudam um pouco entre as páginas e as versões do portal.
# Na Câmara de Mauá não há "Remuneração Bruta": há "Fixa" e "Eventual" (fixa + eventual − desconto = líquida), e
# uma coluna "Tipo Folha" ("Pagamento"). Na Prefeitura de Salto o bruto se chama "Proventos" (proventos − desconto =
# líquida). Na Prefeitura de Francisco Morato (Intertec) só há "Salário Base", sem bruto nem líquido: para prefeito
# e vice é o subsídio; o robô grava como bruto e marca "só salário base" na situação (como o alztecnologia e o bsit).
COLUNAS = {"nome": ("SERVIDOR", "NOME"), "cargo": ("CARGO ATUAL", "CARGO"), "matricula": ("MATRICULA",),
           "bruto": ("REMUNERACAO BRUTA", "VALOR BRUTO", "PROVENTOS"), "fixa": ("REMUNERACAO FIXA",),
           "eventual": ("REMUNERACAO EVENTUAL",), "liquido": ("REMUNERACAO LIQUIDA", "VALOR LIQUIDO"),
           "tipo": ("TIPO FOLHA",), "base": ("SALARIO BASE",)}
SO_BASE = "só salário base"


def _tabela(pagina: str) -> list[dict]:
    """As linhas do relatório de servidores, com as chaves de COLUNAS (nome, cargo, matrícula, valores, tipo).
    A matrícula só serve para não contar a mesma pessoa duas vezes; as outras colunas (desconto, link do
    holerite) ficam de fora. A linha de "Soma" do rodapé não entra."""
    m = re.search(r'<table[^>]*class="a-IRR-table"[^>]*>(.*?)</table>', pagina, re.S)
    if not m:
        return []
    linhas = re.findall(r"<tr[^>]*>(.*?)</tr>", m.group(1), re.S)
    if not linhas:
        return []
    # Em coluna ordenada o título leva "Crescente"/"Decrescente" (Câmara de Mauá).
    cab = [re.sub(r"\s+(DE)?CRESCENTE$", "", sem_acento(_texto(c)))
           for c in re.findall(r"<th[^>]*>(.*?)</th>", linhas[0], re.S)]
    pos = {k: next((cab.index(n) for n in nomes if n in cab), None) for k, nomes in COLUNAS.items()}
    if pos["nome"] is None or pos["cargo"] is None or (pos["bruto"] is None and pos["fixa"] is None
                                                       and pos["base"] is None):
        raise ConnectionError(f"o relatório mudou de colunas: {cab}")
    out = []
    for ln in linhas[1:]:
        cel = [_texto(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", ln, re.S)]
        if len(cel) != len(cab) or not cel[pos["nome"]]:
            continue
        out.append({k: (cel[i] if i is not None else "") for k, i in pos.items()})
    return out


def _total(pagina: str) -> tuple[int, int] | None:
    """(última linha mostrada, total) de "1 - 200 de 5.338"."""
    m = re.search(r'a-IRR-pagination-label">\s*\d+\s*-\s*(\d+)\s*de\s*([\d.]+)', pagina)
    return (int(m.group(1)), int(m.group(2).replace(".", ""))) if m else None


class Portal:
    """Uma sessão APEX aberta numa entidade do GPMOD."""

    def __init__(self, base: str, s: Sessao | None = None):
        self.base, self.s = base, s or Sessao()
        self.sessao = self.nome = self.entidade = None
        self.intmes = False   # a página 70 desta versão tem o item P70_INTMES (pôr um item que não existe dá erro)

    def abrir(self, entidade: str) -> str | None:
        """Abre uma sessão nova na entidade e devolve o nome dela (None se o número não existe)."""
        st, _, pag = self.s.pedir(f"{self.base}f?p={APP}:1:::::ID_ENTIDADE:{entidade}")
        if st == 404:
            raise ConnectionError(f"{self.base}: 404 (o portal saiu do ar ou mudou de endereço)")
        if st != 200:
            raise ConnectionError(f"{self.base}: {st}")
        sessao = _campo(pag, "pInstance")
        if not sessao:
            raise ConnectionError(f"{self.base}: a página inicial não abriu uma sessão do APEX")
        self.sessao = sessao
        nome = _campo(pag, "NOME_ENTIDADE")
        if not nome or _campo(pag, "ID_ENTIDADE") != str(entidade):
            return None
        self.nome, self.entidade = nome, str(entidade)
        return nome

    def achar(self, orgao: str, entidade: str | None) -> str:
        """Abre a entidade do órgão (a do link ou a primeira com o nome de prefeitura/Câmara)."""
        if entidade:
            nome = self.abrir(entidade)
            if nome and _e_do_orgao(nome, orgao):
                return nome
        vistos = []
        for e in range(1, MAX_ENTIDADE + 1):
            nome = self.abrir(str(e))
            if nome:
                vistos.append(f"{e}={nome}")
                if _e_do_orgao(nome, orgao):
                    return nome
        if not vistos:
            raise ConnectionError(f"{self.base}: nenhuma entidade de 1 a {MAX_ENTIDADE} abriu")
        raise SemConsulta(f"o portal não tem entidade de {'Câmara' if orgao == 'camara' else 'prefeitura'}: "
                          + "; ".join(vistos)[:200])

    def url(self, pagina: int, itens: dict) -> str:
        nomes = ",".join(itens).replace("[", "%5B").replace("]", "%5D")
        valores = ",".join(urllib.parse.quote(str(v), safe="") for v in itens.values())
        return f"{self.base}f?p={APP}:{pagina}:{self.sessao}::NO:RIR:{nomes}:{valores}"

    def folha_do_ano(self, ano: int) -> tuple[list[int], set[int]]:
        """(meses publicados no ano, anos que o seletor oferece)."""
        st, _, pag = self.s.pedir(self.url(7, {"P7_CONSULTA": 6, "INT_EXERCICIO": ano}))
        if st != 200:
            raise ConnectionError(f"folha por mês {ano}: {st}")
        if 'id="P7_EXERCICIO"' not in pag:
            raise SemConsulta("o portal não tem a folha de pagamento por mês (página 7)")
        self.intmes = self.intmes or "P70_INTMES" in pag
        return _meses_publicados(pag), _anos(pag)

    def identificar(self, pagina: str) -> str:
        """Passa pelo portão de identificação (nome, CPF e telefone + código por e-mail) e devolve a página do
        relatório. Os dados do requerente só vão no POST, nunca são gravados ou logados."""
        anotar_barreira("cpf")
        remetente = _dominio(self.base)
        antes = _uids_antes(remetente)
        st, _, otp = _apex(self, PAGINA, pagina, "BTN_PROSSEGUIR", _identidade())
        if st != 200:
            raise ConnectionError(f"identificação do GPMOD: {st}")
        if re.search(r'id="P70_INTCODIGOVALIDACAORETORNO"', otp):
            codigo = _codigo(remetente, antes)
            st, _, resposta = _apex(self, PAGINA, otp, "BTN_VALIDAR",
                                    {"P70_INTCODIGOVALIDACAORETORNO": codigo})
            if st != 200:
                raise ConnectionError(f"código do GPMOD: {st}")
            if _identificacao(resposta):
                raise SemConsulta("o portal recusou a identificação (dados do requerente ou código)")
            return resposta
        if _identificacao(otp):
            raise SemConsulta("o portal recusou a identificação (dados do requerente)")
        return otp

    def buscar(self, ano: int, mes: int, termo: str) -> list[dict]:
        """As linhas do mês em que alguma coluna contém `termo`."""
        itens = {"INT_EXERCICIO": ano, "MES_CONSULTA": mes} | ({"P70_INTMES": mes} if self.intmes else {})
        itens |= {"COLUNA": "INTMES", "FILTRO": mes, "TIPO_LANCAMENTO": "", f"IR[{REGIAO}]_ROWFILTER": termo}
        st, _, pag = self.s.pedir(self.url(PAGINA, itens))
        if st != 200:
            raise ConnectionError(f"servidores de {ano}-{mes:02d}: {st}")
        if _identificacao(pag):
            pag = self.identificar(pag)
        if f'id="{REGIAO}' not in pag:
            raise SemConsulta(f"o portal não tem a lista de servidores do mês (página {PAGINA})")
        rotulo = re.search(r"Funcion.rios do M.s:\s*([A-Za-zÀ-ÿ]+)", _texto(pag))
        if rotulo and sem_acento(rotulo.group(1)) != MESES[mes - 1]:
            raise ConnectionError(f"o portal mostrou {rotulo.group(1)} em vez do mês {mes:02d}/{ano}")
        out = _tabela(pag)
        tot = _total(pag)
        primeira = pag
        while tot and tot[0] < tot[1]:
            pag = self._proxima(primeira, pag)
            novas = _tabela(pag)
            novo_tot = _total(pag)
            if not novas or not novo_tot or novo_tot[0] <= tot[0]:
                raise ConnectionError(f"a página seguinte do relatório não veio ({tot[0]} de {tot[1]})")
            out += novas
            tot = novo_tot
        return out

    def _proxima(self, primeira: str, pag: str) -> str:
        """A página seguinte do relatório: o mesmo pedido AJAX do botão "Próximo". A configuração do relatório e os
        campos da sessão vêm da página inteira (`primeira`); o botão, da última resposta (o AJAX só traz a tabela)."""
        ini = re.search(r'interactiveReport\((\{"regionId":"%s".*?\})\);' % REGIAO, primeira, re.S)
        prox = re.findall(r'<button[^>]*a-IRR-button--pagination[^>]*data-pagination="([^"]+)"', pag)
        if not ini or not prox:
            raise ConnectionError("o relatório tem mais linhas, mas não achei o botão de próxima página")
        cfg = json.loads(ini.group(1))
        itens = []
        for n in [x.strip().lstrip("#") for x in (cfg.get("pageItems") or "").split(",") if x.strip()]:
            v = _campo(primeira, n)
            if v is None:
                continue
            d = {"n": n, "v": v}
            ck = _checksum(primeira, n)
            if ck:
                d["ck"] = ck
            itens.append(d)
        form = {"p_flow_id": APP, "p_flow_step_id": str(PAGINA), "p_instance": self.sessao, "p_debug": "",
                "p_request": "PLUGIN=" + cfg["ajaxIdentifier"],
                "p_widget_name": "worksheet", "p_widget_mod": "ACTION", "p_widget_action": "PAGE",
                "p_widget_action_mod": html.unescape(prox[-1]),
                "x01": _campo(primeira, f"{REGIAO}_worksheet_id") or "", "x02": _campo(primeira, f"{REGIAO}_report_id") or "",
                "p_json": json.dumps({"pageItems": {"itemsToSubmit": itens,
                                                    "protected": _campo(primeira, "pPageItemsProtected") or "",
                                                    "rowVersion": "", "formRegionChecksums": []},
                                      "salt": _campo(primeira, "pSalt") or ""})}
        st, _, r = self.s.pedir(f"{self.base}wwv_flow.ajax?p_context={APP}:{PAGINA}:{self.sessao}", form)
        if st != 200 or "a-IRR-table" not in r:
            raise ConnectionError(f"próxima página do relatório: {st} {_texto(r)[:150]!r}")
        return r


def _sem_codigo(cargo: str) -> str:
    """O cargo sem o código do portal: "9999-PREFEITO MUNICIPAL", "150-Z - PREFEITO MUNICIPAL", "99999-VICE-PREFEITO"
    (aqui o hífen depois de VICE fica), "99-VEREADOR1"."""
    sem = re.sub(r"^\s*\d+(?:-[A-Z])?\s*-\s*", "", cargo)
    return re.sub(r"(?<=[A-Z])\d+\b", "", sem)   # "99-VEREADOR1" (Câmara de Mauá)


def _bruto(ln: dict) -> float | None:
    if ln["bruto"]:
        return _num(ln["bruto"])
    if not ln["fixa"] and ln["base"]:
        return _num(ln["base"])
    fixa, eventual = _num(ln["fixa"]), _num(ln["eventual"])
    return None if fixa is None else round(fixa + (eventual or 0), 2)


def _situacao(ln: dict) -> str:
    so_base = not ln["bruto"] and not ln["fixa"] and ln["base"]
    return "; ".join(x for x in (ln["tipo"], SO_BASE if so_base else "") if x)


# "VEREADOR APOSENTADO", "VEREADOR(A) APOSENTADO(A)" (Campos do Jordão, Santo André): pensão de quem já foi
# vereador, não mandato.
APOSENTADO = re.compile(r"APOSENTAD|INATIV|PENSIONIST")

ANOS_PARA_TRAS = 5   # sem o seletor de exercício, quantos anos voltar procurando meses publicados


def coletar(orgao: dict, meses: int, portal: Portal | None = None, hoje: date | None = None
            ) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    base, entidade = ler_link(orgao["link"])
    p = portal or Portal(base)
    nome_entidade = p.achar(orgao["orgao"], entidade)
    consulta = f"{base}f?p={APP}:7:::NO::P7_CONSULTA,ID_ENTIDADE:6,{p.entidade}"
    hoje = hoje or date.today()
    publicados: list[tuple[int, int]] = []
    out: list[Linha] = []
    cargos: set[str] = set()
    anos_portal: set[int] | None = None
    ano = hoje.year
    while len(publicados) < meses and ano > hoje.year - ANOS_PARA_TRAS:
        if anos_portal is not None and ano < min(anos_portal, default=ano + 1):
            break
        if anos_portal is None or ano in anos_portal:
            meses_ano, anos = p.folha_do_ano(ano)
            if anos_portal is None:
                anos_portal = anos
            publicados += [(ano, m) for m in meses_ano if (ano, m) <= (hoje.year, hoje.month)]
        ano -= 1
    publicados = publicados[:meses]
    for ano, mes in publicados:
        vistos: set = set()
        for termo in BUSCA_CARGOS:
            for ln in p.buscar(ano, mes, termo):
                cargo = ln["cargo"]
                m = None if APOSENTADO.search(sem_acento(cargo)) else mandato(_sem_codigo(cargo))
                chave = (ln["matricula"], ln["nome"], cargo)
                if not m or chave in vistos:
                    continue
                vistos.add(chave)
                cargos.add(cargo)
                out.append(Linha(
                    ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                    municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="gpmod",
                    mandato=m, nome=ln["nome"], cargo=cargo, competencia=f"{ano}-{mes:02d}",
                    bruto=_bruto(ln), liquido=_num(ln["liquido"]), fonte=consulta,
                    situacao=_situacao(ln),
                    coletado_em=date.today().isoformat()))
    resumo = {"consulta": consulta, "meses_publicados": len(publicados),
              "ultimo_mes": f"{publicados[0][0]}-{publicados[0][1]:02d}" if publicados else "",
              "cargos": "; ".join(sorted(cargos)), "entidade": nome_entidade}
    return out, resumo
