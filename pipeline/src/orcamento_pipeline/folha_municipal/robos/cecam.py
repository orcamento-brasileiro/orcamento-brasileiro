"""Robô da Cecam (<cidade>-<órgão>.cecam.com.br e domínios próprios): portais de prefeituras e Câmaras de SP.

O portal é ASP.NET WebForms com componentes DevExpress (o estado vai em `__VIEWSTATE`/`__EVENTVALIDATION`). Cada órgão
tem a sua pasta (CECAM_TRANSPARENCIA, PORTAL_TRANSPARENCIA, CECAM_SISTEMAS_PORT, TRANSPARENCIA...), e o link do PNTP
aponta para qualquer página dela (a folha, a lista de arquivos da folha, o painel inicial). A folha tem quatro telas em
`Pages/Geral/`: wfFolhaPagamento, wfFolhaPagamentoServidor, wfFolhaPagamentoCargoFuncao e
wfDespesaFolhaPagamentoExibicao (arquivos).

Todas abrem com a janela "VALIDAÇÃO CAPTCHA" na frente (`cphConteudo_captcha_popupcaptcha`, `showOnPageLoad=true`,
sem botão de fechar): uma imagem JPEG de 4 letras (`controle/ImageHandler.ashx`) que é preciso digitar antes de
pesquisar. A imagem é resolvida pelo CapSolver (`ImageToTextTask`, `CAPSOLVER_API_KEY`); como ele às vezes lê errado,
cada tentativa recomeça numa sessão nova (a imagem muda) até o portal aceitar. Sem a chave, o órgão fica sem-consulta
com o motivo.

Depois do captcha, a pesquisa é um postback assíncrono do ASP.NET (`__ASYNCPOST`, `ctl00$ScriptManagerMaster`) sem
filtro de cargo: o mês escolhido (exercício + período) traz a folha inteira, paginada de 10 em 10. Para não andar por
dezenas de páginas, o robô usa o "Exportar → Texto" da própria tela, que devolve a folha do mês inteira num .txt
(tabulação; nome, data de admissão, departamento, cargo e valor base). Só o valor base vem no arquivo: bruto = valor
base e líquido fica vazio. O CPF não aparece em lugar nenhum da tela nem do arquivo.

Em 05/12/2026 os 10 órgãos em cecam.com.br tinham o captcha nas quatro telas, e também os portais Cecam em domínio
próprio que responderam (Câmara de Barueri e outros, trocados para este robô em correcoes.csv).
"""

from __future__ import annotations

import base64
import html as html_lib
import json
import os
import re
import urllib.parse
import urllib.request

from ..comum import SemConsulta, anotar_barreira
from ._mensal import Sessao, percorrer

EMPRESAS = ("outra:cecam.com.br",)
EMPRESA = "outra:cecam.com.br"
TELA = "Pages/Geral/wfFolhaPagamentoServidor.aspx"
_CAPTCHA = re.compile(r"ASPxClientPopupControl\('cphConteudo_captcha_popupcaptcha'\)(.{0,2000}?)AfterCreate\(\)", re.S)
_IMAGEM = re.compile(r'id="[^"]*imgvalidarTexto"[^>]*src="([^"]+)"')
_REDIRECT = re.compile(r"\|pageRedirect\|\|([^|]+)")
_CAPSOLVER = "https://api.capsolver.com/createTask"
_MESES = ("", "JANEIRO", "FEVEREIRO", "MARÇO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO",
          "OUTUBRO", "NOVEMBRO", "DEZEMBRO")
_AJAX = {"X-MicrosoftAjax": "Delta=true", "X-Requested-With": "XMLHttpRequest", "Cache-Control": "no-cache"}
# Onde fica cada campo de exercício/período no postback (DevExpress: valor numérico, texto e `$DDD$L`).
_EXERCICIO = ("cphConteudo_rpnCadastro_cbxExercicio_VI", "ctl00$cphConteudo$rpnCadastro$cbxExercicio",
              "ctl00$cphConteudo$rpnCadastro$cbxExercicio$DDD$L")
_PERIODO = ("cphConteudo_rpnCadastro_cbxMes_VI", "ctl00$cphConteudo$rpnCadastro$cbxMes",
            "ctl00$cphConteudo$rpnCadastro$cbxMes$DDD$L")


class _CaptchaDivergente(Exception):
    """O CapSolver leu a imagem errado; a sessão tem de recomeçar."""


def ler_link(link: str) -> str:
    """A tela da folha por servidor, a partir de qualquer página do portal: <host>/<pasta>/Pages/Geral/...

    Em cecam.com.br qualquer pasta serve. Em domínio próprio do órgão (portal.barueri.sp.leg.br/portaldatransparencia,
    um IP com porta...) o link tem de ter o formato da Cecam, `/<pasta>/Pages/...` ou `/<pasta>/Shared/...`, ou o
    portal na raiz do domínio, `/Pages/Geral/wfFolhaPagamento....aspx` (Câmara de Itu: transparencia.camaraitu.sp.gov.br).
    """
    u = urllib.parse.urlsplit((link or "").strip())
    host = (u.hostname or "").lower()
    partes = [p for p in u.path.split("/") if p]
    if (host and not host.endswith(".cecam.com.br") and len(partes) >= 3 and partes[0].lower() == "pages"
            and partes[1].lower() == "geral" and partes[2].lower().startswith(("wffolhapagamento", "wfdespesafolha"))):
        return urllib.parse.urlunsplit((u.scheme or "https", u.netloc, f"/{TELA}", "", ""))
    if not host or not partes or partes[0].lower() in ("pages", "shared"):
        raise SemConsulta(f"link sem a pasta do portal da Cecam: {link}")
    if not host.endswith(".cecam.com.br") and (len(partes) < 2 or partes[1].lower() not in ("pages", "shared")):
        raise SemConsulta(f"link fora do formato da Cecam (<pasta>/Pages/...): {link}")
    return urllib.parse.urlunsplit((u.scheme or "https", u.netloc, f"/{partes[0]}/{TELA}", "", ""))


def tem_captcha(pagina: str) -> bool:
    """A janela do captcha abre junto com a página?"""
    m = _CAPTCHA.search(pagina)
    return bool(m and "showOnPageLoad=true" in m.group(1))


def examinar(status: int, pagina: str, url: str) -> None:
    """Decide o que fazer com a tela: 404/5xx, tela que não é a da folha ou portal fora do ar."""
    if status == 404:
        raise SemConsulta(f"o portal da Cecam não tem a tela da folha ({url} dá 404)")
    if status >= 500:
        raise ConnectionError(f"{url}: {status} (o portal da Cecam está fora do ar)")
    if status != 200:
        raise ConnectionError(f"{url}: {status}")
    # A versão 1.35 (Câmara de Mogi das Cruzes, 06/12/2026) não traz a grade na página, só o título da tela.
    if "gvwFolhaPagamento" not in pagina and "Folha de Pagamento por Servidor" not in pagina:
        raise SemConsulta("a tela da folha da Cecam não tem a grade da folha de pagamento")
    # A Câmara de Arujá (1.35.0.350) troca a pesquisa por uma janela de "Solicitação de Identificação".
    if "btnPesquisar" not in pagina or ("cbxExercicio" not in pagina and "cbxMes" not in pagina):
        raise SemConsulta("a tela da folha da Cecam pede identificação e não tem o formulário de pesquisa do mês")


def _campos(pagina: str) -> tuple[dict, set]:
    """(valor de cada input, nomes dos botões) da página; o postback assíncrono reenvia os campos menos os botões."""
    campos: dict[str, str] = {}
    botoes: set[str] = set()
    _absorver_inputs(pagina, campos, botoes)
    return campos, botoes


def _absorver_inputs(pagina: str, campos: dict, botoes: set) -> None:
    for m in re.finditer(r"<input\b[^>]*>", pagina, re.I):
        t = m.group(0)
        n = re.search(r'name="([^"]*)"', t)
        if not n:
            continue
        nome = html_lib.unescape(n.group(1))
        v = re.search(r'value="([^"]*)"', t)
        campos[nome] = html_lib.unescape(v.group(1)) if v else ""
        ty = re.search(r'type="([^"]*)"', t, re.I)
        if ty and ty.group(1).lower() in ("submit", "image"):
            botoes.add(nome)


def _absorver_delta(resposta: str, campos: dict, botoes: set) -> None:
    """A resposta assíncrona do ASP.NET traz os campos novos (`__VIEWSTATE`...) e o HTML dos painéis."""
    for m in re.finditer(r"\|(\d+)\|hiddenField\|([^|]+)\|", resposta):
        n = int(m.group(1))
        campos[m.group(2)] = resposta[m.end():m.end() + n]
    _absorver_inputs(resposta, campos, botoes)


def _async(s: Sessao, url: str, campos: dict, botoes: set, painel: str, controle: dict | None = None) -> str:
    """Postback assíncrono do ScriptManager; devolve a resposta e deixa `campos` atualizado para o próximo."""
    dados = {k: v for k, v in campos.items()
             if k not in botoes and not k.endswith((".x", ".y"))}
    dados["ctl00$ScriptManagerMaster"] = painel
    dados["__ASYNCPOST"] = "true"
    dados.update(controle or {})
    status, _, corpo = s.pedir(url, form=dados, cabecalhos=_AJAX)
    if status >= 400:
        raise ConnectionError(f"{url}: {status}")
    resposta = corpo.decode("utf-8", "replace")
    _absorver_delta(resposta, campos, botoes)
    return resposta


def _capsolver(imagem: bytes) -> str:
    """O texto da imagem segundo o CapSolver (`ImageToTextTask`); sem a chave, o órgão fica sem-consulta."""
    chave = os.environ.get("CAPSOLVER_API_KEY")
    if not chave:
        raise SemConsulta("a folha da Cecam abre com captcha de imagem e não há CAPSOLVER_API_KEY para resolvê-lo")
    corpo = json.dumps({"clientKey": chave, "task": {
        "type": "ImageToTextTask", "body": base64.b64encode(imagem).decode(), "module": "common"}}).encode()
    pedido = urllib.request.Request(_CAPSOLVER, data=corpo, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(pedido, timeout=60) as r:
        resposta = json.loads(r.read())
    solucao = resposta.get("solution") or {}
    texto = str(solucao.get("text") or "").strip()
    if resposta.get("errorId") or not texto:
        raise ConnectionError(f"CapSolver não resolveu o captcha da Cecam: {resposta.get('errorDescription')}")
    return texto


def _entrar(s: Sessao, url: str, pagina: str) -> tuple[dict, set]:
    """Abre a tela, resolve o captcha (se houver) e devolve os campos prontos para pesquisar."""
    campos, botoes = _campos(pagina)
    if not tem_captcha(pagina):
        return campos, botoes
    anotar_barreira("captcha")   # vale para o índice mesmo se o CapSolver falhar
    m = _IMAGEM.search(pagina)
    if not m:
        raise SemConsulta("a tela da Cecam tem a janela do captcha, mas eu não achei a imagem")
    status, _, imagem = s.pedir(urllib.parse.urljoin(url, html_lib.unescape(m.group(1))))
    if status != 200 or not imagem:
        raise ConnectionError(f"{url}: não consegui baixar a imagem do captcha ({status})")
    texto = _capsolver(imagem)
    if len(texto) != 4:
        raise _CaptchaDivergente(imagem)
    resposta = _async(s, url, campos, botoes,
                      "ctl00$uppContent|ctl00$cphConteudo$captcha$popupcaptcha$btnValidarCaptcha",
                      {"ctl00$cphConteudo$captcha$popupcaptcha$txtImage": texto,
                       "ctl00$cphConteudo$captcha$popupcaptcha$btnValidarCaptcha": "submit"})
    # Errou a imagem ("Captcha divergente") ou o servidor devolveu pageRedirect (sessão sem cookie recomeçou):
    # em ambos a validação não vale e a sessão tem de recomeçar.
    if "Captcha divergente" in resposta or _REDIRECT.search(resposta[:400]):
        raise _CaptchaDivergente(imagem)
    return campos, botoes


def _periodo(campos: dict, ano: int, mes: int) -> None:
    for campo, valor in zip(_EXERCICIO, (str(ano), str(ano), str(ano))):
        campos[campo] = valor
    for campo, valor in zip(_PERIODO, (str(mes), _MESES[mes], str(mes))):
        campos[campo] = valor


def _total(resposta: str) -> int | None:
    m = re.search(r"Page \d+ of \d+ \((\d+) items?\)", resposta)
    return int(m.group(1)) if m else None


def _linhas_grade(resposta: str) -> list[dict]:
    """As linhas da página 1 da grade (usado se a exportação falhar)."""
    out = []
    for m in re.finditer(r"<tr[^>]*DXDataRow[^>]*>(.*?)</tr>", resposta, re.S):
        cel = [re.sub(r"\s+", " ", html_lib.unescape(re.sub(r"<[^>]+>", " ", c))).strip()
               for c in re.findall(r"<td[^>]*>(.*?)</td>", m.group(1), re.S)]
        cel = [c for c in cel if c]
        if len(cel) >= 5 and cel[0]:
            out.append({"nome": cel[0], "cargo": cel[3], "bruto": cel[4], "liquido": None, "situacao": ""})
    return out


def _linhas_txt(texto: str) -> list[dict]:
    """As linhas do "Exportar → Texto" (tabulações): nome, data de admissão, departamento, cargo, ..., valor base."""
    linhas = texto.splitlines()
    inicio = next((i for i, l in enumerate(linhas) if l.split("\t")[0].strip() == "Nome"), None)
    if inicio is None:
        return []
    out = []
    for linha in linhas[inicio + 1:]:
        cel = [c.strip() for c in linha.split("\t")]
        if len(cel) < 6 or not cel[0] or not cel[3] or cel[0] in ("Nome", "TOTAL"):
            continue
        out.append({"nome": cel[0], "cargo": cel[3], "bruto": cel[5], "liquido": None, "situacao": ""})
    return out


def _exportar(s: Sessao, url: str, campos: dict, botoes: set) -> str | None:
    """Usa o "Exportar → Texto" da tela depois da pesquisa e devolve a folha do mês inteira, ou None."""
    _async(s, url, campos, botoes,
           "ctl00$cphConteudo$UpdatePanel1|ctl00$cphConteudo$ASPxRoundPanel1$btnExportar",
           {"ctl00$cphConteudo$ASPxRoundPanel1$btnExportar": "submit"})
    resposta = _async(
        s, url, campos, botoes,
        "ctl00$cphConteudo$ucFormatoDownload$uppDownload"
        "|ctl00$cphConteudo$ucFormatoDownload$ppcDownload$rpnucDownload$btnTexto",
        {"ctl00$cphConteudo$ucFormatoDownload$ppcDownload$rpnucDownload$btnTexto.x": "0",
         "ctl00$cphConteudo$ucFormatoDownload$ppcDownload$rpnucDownload$btnTexto.y": "0"})
    m = re.search(r"window\.open\('([^']+)'\)", resposta)
    if not m:
        return None
    status, _, corpo = s.pedir(urllib.parse.urljoin(url, html_lib.unescape(m.group(1))))
    if status != 200 or not corpo:
        return None
    return corpo.decode("latin-1")


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje=None) -> tuple[list, dict]:
    url = ler_link(orgao["link"])
    s = s or Sessao(tempo=120)
    campos = botoes = None
    # A Cecam usa sessão ASP.NET sem cookie em alguns órgãos (Limeira, Itapevi...): o id vai no caminho,
    # `(S(...))`, e o GET a `<pasta>/Pages/...` responde 302 para ele. Gravar e reusar esse endereço final é o que
    # mantém o captcha validado e a pesquisa na mesma sessão; postar no endereço sem o id criava sessão nova a cada
    # vez (pageRedirect) e o robô lia isso como "mês sem folha".
    base = url
    for _ in range(8):
        status, _, corpo = s.pedir(url, cabecalhos={"Accept": "text/html,*/*"})
        pagina = corpo.decode("utf-8", "replace")
        examinar(status, pagina, url)
        base = getattr(s, "url_final", "") or url
        try:
            campos, botoes = _entrar(s, base, pagina)
            break
        except _CaptchaDivergente:
            s = Sessao(tempo=120)
    else:
        raise SemConsulta("não consegui resolver o captcha de imagem da Cecam depois de várias tentativas")

    def buscar(ano: int, mes: int) -> list[dict]:
        _periodo(campos, ano, mes)
        resposta = _async(s, base, campos, botoes,
                          "ctl00$cphConteudo$uppFolhaPagamento|ctl00$cphConteudo$btnPesquisar",
                          {"ctl00$cphConteudo$btnPesquisar": "submit"})
        if "Captcha divergente" in resposta:
            raise SemConsulta(f"o captcha da Cecam caiu no meio da coleta ({ano}-{mes:02d})")
        if _REDIRECT.search(resposta[:400]):
            raise ConnectionError(f"a sessão da Cecam expirou no meio da coleta ({ano}-{mes:02d})")
        total = _total(resposta)
        if total == 0:
            return []
        texto = _exportar(s, base, campos, botoes)
        linhas = _linhas_txt(texto) if texto else []
        if not linhas:
            linhas = _linhas_grade(resposta)
        # o mês tem folha (o paginador diz quantas linhas); sem linhas legíveis, uma linha vazia conta o mês publicado
        if not linhas and total is not None and total > 0:
            return [{"nome": "", "cargo": ""}]
        return linhas

    linhas, resumo = percorrer(orgao, EMPRESA, url, meses, buscar, hoje=hoje)
    return linhas, {**resumo,
                    "consulta": f"{resumo['consulta']} (captcha de imagem via CapSolver; exportação TXT)"}
