"""Robô do portal da SystemPro ("System Software de Gestão"): `<host>:<porta>/sys523/publico/remuneracao.xhtml`.

Achado em 06/12/2026 em Erechim/RS (www.erechim.rs.gov.br:8181), onde prefeitura e Câmara estão no mesmo portal; o
levantamento dos sites próprios conta 42 órgãos com ele (41 no RS e Condeúba/BA). Sem captcha nem login.

A página é JSF/PrimeFaces, com sessão (cookie + `javax.faces.ViewState`):
1. `GET remuneracao.xhtml` traz o formulário `form1`, com os `<select>` de entidade (prefeitura, Câmara, autarquias,
   estagiários, instituto de previdência), mês (1 a 12), ano, "Tipo Processamento" (`tipo_proc`: Folha de Pagamento,
   Férias, 13º...) e "Regime Jurídico" (`vinculo`: P = Agentes Políticos). Os ids (`form1:j_idt109`...) mudam de uma
   instalação para outra, então o robô acha cada `<select>` pelas opções.
2. O botão Pesquisar (`form1:btnPesquisar:btnPesquisar`) é um POST ajax com o formulário; a resposta (XML do
   PrimeFaces) traz a tabela `form1:tbl` com nome, função, lotação, regime, admissão, rescisão e "Total de Proventos",
   10 linhas por página. O robô pede de novo a tabela com 100 linhas por página (`form1:tbl_pagination`).
O robô pede a "Folha de Pagamento" (a mensal) só dos agentes políticos, mês a mês, e fica com prefeito e vice na
prefeitura e vereadores (inclusive suplente em exercício) na Câmara. "Total de Proventos" vira o bruto; a tabela não
mostra o líquido (o detalhe de cada pessoa avisa que só traz parte das verbas), então o líquido fica vazio.
A tabela não mostra CPF.

Vários servidores (Barão de Cotegipe, Canela, Coxilha, Gaurama...) mandam só o próprio certificado, sem o
intermediário: o robô busca o intermediário no endereço "CA Issuers" do certificado (como o navegador faz) e o junta
aos confiáveis. A verificação continua ligada: o intermediário só vale se for assinado por uma raiz confiável.
"""

from __future__ import annotations

import html as html_lib
import re
import socket
import ssl
import threading
import urllib.parse
import urllib.request

from ..comum import UA, SemConsulta, mandato, sem_acento
from ._mensal import DO_ORGAO, Sessao, percorrer

EMPRESAS = ("systempro",)
EMPRESA = "systempro"
POR_PAGINA = 100
_AJAX = {"Faces-Request": "partial/ajax", "X-Requested-With": "XMLHttpRequest"}
_FORA = re.compile(r"ESTAGI|INSTITUT|PREVID|FUNDO|AGENCIA|AUTARQ|CONSORCIO|HOSPITAL|AGUA|SANEAMENTO|INATIV")
_CAMARA = re.compile(r"CAMARA|LEGISLATIV|VEREADOR")
_PREFEITURA = re.compile(r"PREFEITURA|MUNICIPIO|EXECUTIVO")
_MESES = ("JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
          "NOVEMBRO", "DEZEMBRO")


_AIA = re.compile(rb"(https?://[\x21-\x7e]+?\.(?:crt|cer|der))")
_TLS: dict[str, ssl.SSLContext | None] = {}
_TLS_TRAVA = threading.Lock()


def contexto_tls(url: str) -> ssl.SSLContext | None:
    """None se o servidor manda a cadeia inteira; senão, um contexto com o intermediário que faltava."""
    u = urllib.parse.urlsplit(url)
    if u.scheme != "https":
        return None
    host, porta = u.hostname, u.port or 443
    with _TLS_TRAVA:
        if host in _TLS:
            return _TLS[host]
    ctx = None
    try:
        with socket.create_connection((host, porta), timeout=30) as s, \
                ssl.create_default_context().wrap_socket(s, server_hostname=host):
            pass
    except ssl.SSLCertVerificationError as e:
        if "issuer" not in str(e):
            raise
        sem = ssl.create_default_context()
        sem.check_hostname, sem.verify_mode = False, ssl.CERT_NONE
        with socket.create_connection((host, porta), timeout=30) as s, sem.wrap_socket(s, server_hostname=host) as t:
            der = t.getpeercert(binary_form=True)
        ctx, vistos = ssl.create_default_context(), set()
        for _ in range(3):  # o intermediário pode precisar de outro
            url_ca = next((x.decode() for x in _AIA.findall(der or b"") if x.decode() not in vistos), None)
            if not url_ca:
                break
            vistos.add(url_ca)
            with urllib.request.urlopen(urllib.request.Request(url_ca, headers={"User-Agent": UA}), timeout=30) as r:
                der = r.read()
            try:
                ctx.load_verify_locations(cadata=der if der[:1] == b"\x30" else der.decode())
            except (ssl.SSLError, UnicodeDecodeError):
                break   # não é um certificado só (PKCS#7...): fica o que já se juntou
    except OSError:
        pass   # fora do ar: a coleta mostra o erro
    with _TLS_TRAVA:
        _TLS[host] = ctx
    return ctx


def endereco(link: str) -> str:
    """O endereço da consulta de remuneração, a partir de qualquer página do portal (`.../sys523/publico/...`)."""
    u = urllib.parse.urlsplit((link or "").strip())
    m = re.match(r"(.*?/sys\d+/publico)/", u.path + "/")
    if not u.netloc or not m:
        raise SemConsulta(f"link fora do padrão do portal SystemPro (/sys523/publico/): {link}")
    return f"{u.scheme or 'https'}://{u.netloc}{m.group(1)}/remuneracao.xhtml"


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html_lib.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def selects(pagina: str) -> dict[str, list[tuple[str, str]]]:
    """{nome do campo: [(valor, texto)]} dos `<select>` do formulário `form1`."""
    i = pagina.find('id="form1"')
    corpo = pagina[i:] if i >= 0 else pagina
    out = {}
    for m in re.finditer(r'<select[^>]*\bname="([^"]+)"[^>]*>(.*?)</select>', corpo, re.S):
        out[m.group(1)] = [(html_lib.unescape(v), _texto(t))
                           for v, t in re.findall(r'<option[^>]*value="([^"]*)"[^>]*>(.*?)</option>', m.group(2), re.S)]
    return out


def campos(pagina: str, orgao: str) -> dict:
    """Os nomes e valores do formulário: entidade do órgão, mês, ano, tipo (folha mensal) e regime (agentes políticos)."""
    sel = selects(pagina)
    achou = {}
    for nome, ops in sel.items():
        textos = [sem_acento(t) for _, t in ops]
        if "tipo_proc" in nome:
            achou["tipo"] = (nome, ops)
        elif "vinculo" in nome:
            achou["vinculo"] = (nome, ops)
        elif "JANEIRO" in textos:
            achou["mes"] = (nome, ops)
        elif ops and all(re.fullmatch(r"(19|20)\d\d", v) for v, _ in ops):
            achou["ano"] = (nome, ops)
        elif any(_CAMARA.search(t) or _PREFEITURA.search(t) for t in textos) and "entidade" not in achou:
            achou["entidade"] = (nome, ops)
    falta = {"entidade", "mes", "ano", "tipo"} - set(achou)
    if falta:
        raise SemConsulta(f"a página de remuneração não tem o filtro de {', '.join(sorted(falta))}")
    quer = _CAMARA if orgao == "camara" else _PREFEITURA
    ent = [(v, t) for v, t in achou["entidade"][1]
           if quer.search(sem_acento(t)) and not _FORA.search(sem_acento(t))
           and not (orgao == "prefeitura" and _CAMARA.search(sem_acento(t)))]
    if not ent:
        raise SemConsulta(f"a {orgao} não está entre as entidades do portal: "
                          + "; ".join(t for _, t in achou["entidade"][1]))
    tipo = [v for v, t in achou["tipo"][1] if sem_acento(t).startswith("FOLHA DE PAGAMENTO")]
    if not tipo:
        raise SemConsulta("o portal não tem o tipo de processamento 'Folha de Pagamento'")
    politicos = [v for v, t in (achou.get("vinculo") or ("", []))[1] if "POLITIC" in sem_acento(t)]
    meses = {i + 1: v for v, t in achou["mes"][1] for i, n in enumerate(_MESES) if sem_acento(t) == n}
    return {"entidade": (achou["entidade"][0], ent[0][0], ent[0][1]), "mes": (achou["mes"][0], meses),
            "ano": (achou["ano"][0], {int(v) for v, _ in achou["ano"][1]}), "tipo": (achou["tipo"][0], tipo[0]),
            "vinculo": (achou["vinculo"][0], politicos[0]) if politicos else None}


def cabecalho(resposta: str) -> list[str]:
    """Os títulos das colunas da tabela (a resposta da paginação às vezes vem sem eles)."""
    return [sem_acento(a) for a in re.findall(r'<th[^>]*aria-label="([^"]*)"', resposta)]


def tabela(resposta: str, cab: list[str] | None = None) -> tuple[list[dict], int]:
    """(linhas da tabela `form1:tbl`, total de linhas do mês) de uma resposta do PrimeFaces. `cab`: os títulos das
    colunas, quando a resposta não os traz."""
    cab = cabecalho(resposta) or cab or []
    total = re.search(r"rowCount:(\d+)", resposta)
    out = []
    for linha in re.findall(r'<tr data-ri="\d+"[^>]*>(.*?)</tr>', resposta, re.S):
        cel = [_texto(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", linha, re.S)]
        # a 1ª coluna (sem título) é o botão de abrir o detalhe; o cabeçalho só tem as colunas com título
        cel = cel[len(cel) - len(cab):] if cab and len(cel) >= len(cab) else cel
        reg = dict(zip(cab, cel))
        out.append({"nome": reg.get("NOME DO SERVIDOR", ""), "cargo": reg.get("FUNCAO", ""),
                    "regime": reg.get("REGIME JURIDICO", ""), "bruto": reg.get("TOTAL DE PROVENTOS"),
                    "liquido": None, "situacao": "rescindido" if reg.get("RESCISAO") else ""})
    return out, int(total.group(1)) if total else len(out)


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    url = endereco(orgao.get("link"))
    s = s or Sessao(tempo=60, tls=contexto_tls(url))
    pagina = s.texto(url)
    vs = re.search(r'name="javax\.faces\.ViewState"[^>]*value="([^"]+)"', pagina)
    if not vs:
        raise SemConsulta(f"{url} não é a página de remuneração do portal (sem o formulário)")
    c = campos(pagina, orgao["orgao"])
    ent_campo, ent_valor, ent_nome = c["entidade"]

    # Algumas prefeituras não põem o prefeito no regime "Agentes Políticos" (Carlos Gomes, Mato Castelhano): enquanto o
    # filtro não trouxe ninguém (no máximo 3 meses), o mês vazio é pedido de novo com todos os regimes; se aparecer
    # alguém de mandato, os outros meses seguem sem o filtro.
    regime = {"politicos": bool(c["vinculo"]), "tentativas": 3}

    def form(ano: int, mes: int, politicos: bool | None = None) -> dict:
        f = {"form1": "form1", ent_campo: ent_valor, c["mes"][0]: c["mes"][1].get(mes, str(mes)),
             c["ano"][0]: str(ano), c["tipo"][0]: c["tipo"][1], "javax.faces.ViewState": vs.group(1)}
        if c["vinculo"]:
            f[c["vinculo"][0]] = c["vinculo"][1] if (regime["politicos"] if politicos is None else politicos) else ""
        return f

    def ajax(dados: dict) -> str:
        st, _, corpo = s.pedir(url, dados, cabecalhos=_AJAX)
        if st >= 400:
            raise ConnectionError(f"{url}: {st}")
        return corpo.decode("utf-8", "replace")

    def buscar(ano: int, mes: int) -> list[dict]:
        if ano not in c["ano"][1]:
            return []
        regs = buscar_regime(ano, mes, regime["politicos"])
        if regs:
            regime["tentativas"] = 0   # o filtro funciona neste portal
        elif regime["politicos"] and regime["tentativas"] > 0:
            regime["tentativas"] -= 1
            todos = buscar_regime(ano, mes, False)
            if any(mandato(x.get("cargo") or "") in DO_ORGAO[orgao["orgao"]] for x in todos):
                regime["politicos"] = False
                return todos
        return regs

    def buscar_regime(ano: int, mes: int, politicos: bool) -> list[dict]:
        f = form(ano, mes, politicos)
        r = ajax(f | {"javax.faces.partial.ajax": "true", "javax.faces.source": "form1:btnPesquisar:btnPesquisar",
                      "javax.faces.partial.execute": "form1:btnPesquisar:btnPesquisar form1:parametros",
                      "javax.faces.partial.render": "form1:parametros form1:tabela1 form1:mensagem",
                      "form1:btnPesquisar:btnPesquisar": "form1:btnPesquisar:btnPesquisar"})
        cab = cabecalho(r)
        regs, total = tabela(r, cab)
        if total > len(regs):
            regs, inicio = [], 0
            while inicio < total:
                r = ajax(f | {"javax.faces.partial.ajax": "true", "javax.faces.source": "form1:tbl",
                              "javax.faces.partial.execute": "form1:tbl", "javax.faces.partial.render": "form1:tbl",
                              "form1:tbl_pagination": "true", "form1:tbl_first": str(inicio),
                              "form1:tbl_rows": str(POR_PAGINA), "form1:tbl_skipChildren": "true",
                              "form1:tbl_encodeFeature": "true"})
                pag, _ = tabela(r, cab)
                if not pag:
                    break
                regs += pag
                inicio += POR_PAGINA
        # um mês publicado sem ninguém de mandato devolve uma linha vazia para contar o mês
        return [x for x in regs if x["nome"]] or ([{"nome": "", "cargo": ""}] if total else [])

    linhas, resumo = percorrer(orgao, EMPRESA, url, meses, buscar)
    filtro = "agentes políticos" if regime["politicos"] else "todos os regimes"
    return linhas, {**resumo, "consulta": f"SystemPro: {resumo['consulta']} ({ent_nome}; {filtro})"}
