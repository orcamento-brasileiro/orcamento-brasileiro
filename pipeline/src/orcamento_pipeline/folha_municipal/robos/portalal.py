"""Robô do "Portal AL": sites de prefeituras e Câmaras de Alagoas com a transparência em
`/transparencia/servidores/folhas/servidores/` (mesmo modelo de site; a empresa não se identifica). Sem captcha nem
login. A página da folha tem três variantes:

1. **Tabela própria** (Cajueiro, Canapi, Colônia Leopoldina, Ibateguara, Paulo Jacinto, Pão de Açúcar): dois
   `<select>`, `entidade` (0 = todas) e `processamento` ("2026-09-01.1" = "09/2026 - Mensal"; um por folha gerada),
   e uma tabela DataTables que faz `POST db.datatables.php` com `draw, start, length, search[value]` e
   `filtros[i][name|value]` (o formulário serializado). A resposta traz `iTotalDisplayRecords` e `data`, cada linha com
   matrícula, CPF (o robô não lê), nome, funcao ("004 - VEREADOR"), orgao (a lotação), bruto, desconto e líquido.
   O servidor ignora a busca na prática (vem o mês inteiro), então o robô pagina o mês e confere o cargo em `funcao`.
   Só o processamento "Mensal" entra (13º e outras folhas ficam de fora). A entidade 0 traz todas; um mês pode vir só
   com o fundo de previdência (Cajueiro, depois de mar/2026): conta como publicado, sem eleitos.
2. **Iframe do Município Online** (Coqueiro Seco): o `script.js` da página põe no `#iframe-central` o endereço
   `municipioonline.com.br/al/<órgão>/<cidade>/cidadao/servidor`; o robô passa a coleta ao robô `tecnos3`.
3. **Iframe da Kalana** (`kalana.com.br/transparencia/<CNPJ>/0000/servidores`): em 06/12/2026 o portal da Kalana
   respondia 503 a tudo ("manutenção programada", volta prevista para 07/12/2026), e o robô `kalanacnpj` ainda só confirma o endereço.
   O órgão fica como `erro`, com o endereço, para ser refeito quando houver o robô da Kalana.

Quando a página tem `/prefeitura/` e `/previdencia/` (Belo Monte), a tabela de `/prefeitura/` lista só arquivos PDF
por mês: o órgão fica sem consulta.
"""

from __future__ import annotations

import json
import re
import urllib.parse

from ..comum import SemConsulta
from ._mensal import Sessao, num, percorrer
from ._repasse import repassar

EMPRESAS = ("portalal",)
EMPRESA = "portalal"
CAMINHO = "/transparencia/servidores/folhas/servidores/"
POR_PAGINA = 500
TERMO = {"prefeitura": "PREFEIT", "camara": "VEREAD"}
_KALANA = re.compile(r"https?://(?:www\.)?kalana\.com\.br/transparencia/\d{14}/[^'\"\s#]*")
_MUNICIPIO_ONLINE = re.compile(r"https?://(?:www\.)?municipioonline\.com\.br/[^'\"\s]+")


def pagina_da_folha(link: str) -> str:
    p = urllib.parse.urlsplit(link or "")
    if not p.netloc:
        raise SemConsulta(f"link sem endereço: {link}")
    return f"{p.scheme or 'https'}://{p.netloc}{CAMINHO}"


def opcoes(pagina: str, nome: str) -> list[tuple[str, str]]:
    m = re.search(rf"<select[^>]*id=\"{nome}\"[^>]*>(.*?)</select>", pagina or "", re.S | re.I)
    return [(v, re.sub(r"\s+", " ", t).strip()) for v, t in
            re.findall(r"<option value=\"([^\"]*)\"[^>]*>([^<]*)", m.group(1) if m else "")]


def processamentos(pagina: str) -> dict[tuple[int, int], str]:
    """{(ano, mês): valor} dos processamentos "Mensal" do `<select id="processamento">`."""
    out = {}
    for v, t in opcoes(pagina, "processamento"):
        m = re.match(r"(\d{4})-(\d{2})-\d{2}\.\d+$", v)
        if m and "MENSAL" in t.upper():
            out.setdefault((int(m.group(1)), int(m.group(2))), v)
    return out


def formulario(processamento: str, termo: str, inicio: int) -> dict:
    return {"draw": "1", "start": str(inicio), "length": str(POR_PAGINA), "search[value]": termo,
            "search[regex]": "false", "filtros[0][name]": "entidade", "filtros[0][value]": "0",
            "filtros[1][name]": "processamento", "filtros[1][value]": processamento}


def linhas_do_mes(s: Sessao, pagina: str, processamento: str, termo: str) -> list[dict]:
    out, inicio = [], 0
    while True:
        d = json.loads(s.texto(pagina + "db.datatables.php", formulario(processamento, termo, inicio)) or "{}")
        dados = d.get("data") or []
        for x in dados:
            if not x.get("funcao") and not x.get("bruto"):
                continue   # Pão de Açúcar: uma linha só, com o nome da entidade e nada mais (folha vazia)
            out.append({"nome": x.get("nome"), "cargo": x.get("funcao"), "situacao": x.get("orgao"),
                        "bruto": num(x.get("bruto")), "liquido": num(x.get("liquido"))})
        inicio += POR_PAGINA
        if not dados or inicio >= int(d.get("iTotalDisplayRecords") or 0):
            return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    s = s or Sessao()
    pagina = pagina_da_folha(orgao.get("link"))
    html_ = s.texto(pagina)
    procs = processamentos(html_)
    if procs:
        termo = TERMO[orgao["orgao"]]

        def buscar(ano: int, mes: int):
            if (ano, mes) not in procs:
                return []
            return linhas_do_mes(s, pagina, procs[(ano, mes)], termo)

        return percorrer(orgao, EMPRESA, pagina, meses, buscar)
    st, _, corpo = s.pedir(pagina + "script.js")
    script = corpo.decode("utf-8", "replace") if st < 400 else ""
    m = _MUNICIPIO_ONLINE.search(script)
    if m:
        from . import tecnos3
        return repassar(orgao, meses, m.group(0), tecnos3.coletar, "Município Online", EMPRESA,
                        antes="o site abre a folha do ")
    m = _KALANA.search(script) or _KALANA.search(html_)
    if m:
        st, _, _ = s.pedir(m.group(0))
        if st >= 500:
            raise ConnectionError(f"a folha está no portal da Kalana ({m.group(0)}), que respondeu {st} "
                                  "(manutenção anunciada até 07/12/2026)")
        raise ConnectionError(f"a folha está no portal da Kalana ({m.group(0)}), que ainda não tem robô")
    if re.search(r"href=\"[^\"]*/folhas/servidores/prefeitura\"", html_):
        raise SemConsulta("a página da folha só lista arquivos PDF por mês (/folhas/servidores/prefeitura/)")
    raise SemConsulta(f"a página da folha não tem a tabela nem um portal conhecido: {pagina}")
