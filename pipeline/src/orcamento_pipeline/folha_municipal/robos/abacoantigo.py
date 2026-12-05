"""Robô do portal antigo da Ábaco, feito em GeneXus Java (`<host>/transparencia/servlet/wmservidores...`).

O portal novo da Ábaco (REST) é lido por `abaco.py`; este é o anterior, que ainda serve a Prefeitura de Diadema (SP)
e a de Canoas (RS). Os dois mostram o logo da Ábaco e o mesmo componente `wcservidorespessoal`, mas em versões
diferentes, e cada uma pede a busca de um jeito. Sem captcha nem login nas duas.

1. Versão com "Tipo" (Diadema, `wmservidorespessoal`, versão 05.x; Nova Lima também): o formulário tem ano, mês e o
   tipo de vínculo (`vFILTROSITFUNCIONAL`, onde "Eletivo" traz prefeito, vice e conselheiros tutelares). O robô faz o
   que o navegador faz sem JavaScript: manda o formulário de volta com o evento `<componente>EENTER.` no `GXState`
   (como em `asp.py`). A grade volta no campo `<componente>Grid1ContainerDataV` (JSON): mês, ano, matrícula, nome,
   admissão, desligamento, cargo, carga horária, tipo, situação, lotação, vencimentos, bruto, previdência, IRRF,
   líquido. O campo `vNREGISTROSPORPAGINA` aceita 100 linhas por página.
2. Versão com "Cargo" (Canoas, `wmservidores`, versão 01.x): a busca só funciona pelo protocolo AJAX do GeneXus (o
   formulário mandado de volta ignora os filtros). O pedido vai para `wmservidores?<"gxfullajaxEvt" cifrado>`; a
   cifra é AES-128 (ECB, completado com zeros) com a chave `GX_AJAX_KEY` que a própria página traz, e os cabeçalhos
   levam `AJAX_SECURITY_TOKEN` e `GX_AUTH_<componente>`, também da página. O evento `REFRESH` recebe os filtros por
   posição (página, linhas por página, tipo, secretaria, nome, cargo, mês, ano...) e devolve, em `gxValues`, a lista
   `SdtCargo` com nome, cargo, bruto, líquido, mês e ano. O filtro de cargo é por trecho ("PREFEIT" traz prefeito,
   vice e subprefeitos; o robô fica só com os de mandato).

Nenhuma das duas mostra CPF. Uma linha por pessoa e mês (folha mensal; o portal não separa 13º nem férias).
"""

from __future__ import annotations

import html
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request

from ..comum import UA, SemConsulta, sem_acento
from ._mensal import num, percorrer
from .asp import Pagina, Sessao as SessaoAsp, abrir, evento

EMPRESAS = ("abacoantigo",)
EMPRESA = "abacoantigo"
POR_PAGINA = 100
BUSCA = {"prefeitura": "PREFEIT", "camara": "VEREAD"}


class Sessao(SessaoAsp):
    """A sessão do `asp.py` (cookie, pausa, novas tentativas) e mais o pedido AJAX em JSON."""

    def ajax(self, url: str, corpo: dict, cabecalhos: dict, referer: str) -> dict:
        h = {"User-Agent": UA, "Accept": "*/*", "Content-Type": "application/json", "GxAjaxRequest": "1",
             "Referer": referer} | cabecalhos
        dados = json.dumps(corpo).encode()
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                with self._op.open(urllib.request.Request(url, data=dados, headers=h), timeout=self.tempo) as r:
                    return json.loads(r.read().decode("utf-8", "replace") or "{}")
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == self.tentativas - 1:
                    raise ConnectionError(f"{url}: {e.code}") from e
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
                erro = e
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")


# --- partes da página GeneXus ---

def prefixo(p: Pagina, campo: str) -> str | None:
    """O prefixo do componente ("W0015") do campo, ou None se a página não tem o campo."""
    m = re.search(r'name="(W\d+)' + re.escape(campo) + '"', p.texto)
    return m.group(1) if m else None


def grade(texto: str) -> list[list]:
    m = re.search(r"name=\"W\d+Grid1ContainerDataV\" value='([^']*)'", texto)
    return json.loads(html.unescape(m.group(1))) if m else []


def cifrar(chave_hex: str, texto: str) -> str:
    """O que `gx.sec.encrypt` faz no navegador: AES-128 ECB, texto completado com zeros, saída em hexadecimal."""
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    b = texto.encode()
    b += b"\0" * (-len(b) % 16)
    c = Cipher(algorithms.AES(bytes.fromhex(chave_hex)), modes.ECB()).encryptor()
    return (c.update(b) + c.finalize()).hex()


def linhas_por_tipo(g: list[list], ano: int, mes: int) -> list[dict]:
    """As linhas da grade da versão com "Tipo" (19 colunas), só as do mês pedido."""
    out = []
    for r in g:
        if len(r) < 18 or str(r[2]).strip() != str(ano) or str(r[1]).strip() != str(mes):
            continue
        out.append({"nome": str(r[5]).strip(), "cargo": str(r[8]).strip(), "situacao": str(r[11]).strip(),
                    "bruto": r[14], "liquido": r[17]})
    return out


def linhas_por_cargo(resposta: dict, ano: int, mes: int) -> list[dict]:
    """As linhas da lista `SdtCargo` da resposta AJAX da versão com "Cargo", só as do mês pedido."""
    out = []
    for valores in resposta.get("gxValues") or []:
        for v in valores.values():
            if not (isinstance(v, list) and v and isinstance(v[0], dict) and "PessoaNome" in v[0]):
                continue
            for x in v:
                if x.get("IsTotalizador") or int(x.get("RemuneracaoAno") or 0) != ano \
                        or int(x.get("RemuneracaoMes") or 0) != mes:
                    continue
                out.append({"nome": str(x.get("PessoaNome") or "").strip(), "cargo": str(x.get("CargoDsc") or ""),
                            "bruto": x.get("RemuneracaoBruta"), "liquido": x.get("RemuneracaoLiquida")})
    return out


# --- as duas versões ---

def buscar_por_tipo(s: Sessao, p: Pagina, w: str):
    opcoes = re.search(r'<select[^>]*name="' + w + r'vFILTROSITFUNCIONAL"[^>]*>(.*?)</select>', p.texto, re.S)
    eletivo = [v for v, t in re.findall(r'<option[^>]*value="([^"]*)"[^>]*>([^<]*)', opcoes.group(1) if opcoes else "")
               if sem_acento(html.unescape(t)).strip().startswith("ELETIVO")]
    if not eletivo:
        raise SemConsulta("o portal da Ábaco não tem o tipo de vínculo 'Eletivo'")

    def buscar(ano: int, mes: int) -> list[dict]:
        q = evento(s, p, "", {w + "vFILTROSITFUNCIONAL": eletivo[0], w + "vFILTROANO": ano, w + "vFILTROMES": mes,
                              w + "vNREGISTROSPORPAGINA": POR_PAGINA}, {"_EventName": f"{w}EENTER."})
        g = grade(q.texto)
        total = num(q.campos().get(w + "vNREGISTROS"))
        if total and total > len(g):
            raise RuntimeError(f"a grade tem {total:.0f} linhas e só vieram {len(g)}: rever a paginação")
        return linhas_por_tipo(g, ano, mes)
    return buscar


def buscar_por_cargo(s: Sessao, p: Pagina, w: str, orgao: str):
    st = p.estado
    programa = str(st.get(f"{w}_CMPPGM") or "")
    auth = st.get(f"GX_AUTH_{w}{programa.upper()}")
    if not (st.get("GX_AJAX_KEY") and st.get("AJAX_SECURITY_TOKEN") and programa and auth):
        raise SemConsulta("a página da Ábaco não tem as chaves do AJAX do GeneXus")
    id_grade = next((int(k.rsplit("_", 1)[1]) for k in st if re.fullmatch(w + r"nRC_GXsfl_\d+", k)), 0)
    url = p.url.split("?")[0]
    cab = {"AJAX_SECURITY_TOKEN": st["AJAX_SECURITY_TOKEN"], "X-GXAUTH-TOKEN": auth}
    cargo = BUSCA.get(orgao, "PREFEIT")

    def buscar(ano: int, mes: int) -> list[dict]:
        corpo = {"MPage": False, "cmpCtx": w,
                 "parms": [None, None, 1, POR_PAGINA, 0, 0, "", cargo, "", mes, ano, {}, "", 0, {}, w],
                 "hsh": [], "objClass": programa, "pkgName": "", "events": ["REFRESH"],
                 "grids": {"Grid1": {"id": id_grade, "lastRow": 10}}}
        alvo = f"{url}?{cifrar(st['GX_AJAX_KEY'], 'gxfullajaxEvt')},gx-no-cache={int(time.time() * 1000)}"
        r = s.ajax(alvo, corpo, cab, p.url)
        out = linhas_por_cargo(r, ano, mes)
        if len(out) >= POR_PAGINA:
            raise RuntimeError(f"a busca por '{cargo}' encheu a página ({POR_PAGINA}): rever a paginação")
        return out
    return buscar


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    link = (orgao.get("link") or "").strip()
    if "/servlet/wmservidores" not in link:
        raise SemConsulta(f"o link não é do portal antigo da Ábaco (servlet/wmservidores): {link}")
    s = s or Sessao()
    p = abrir(s, link)
    w = prefixo(p, "vFILTROSITFUNCIONAL")
    if w:
        buscar, versao = buscar_por_tipo(s, p, w), "busca por tipo 'Eletivo'"
    else:
        w = prefixo(p, "vCARGOTIPO")
        if not w:
            raise SemConsulta("a página da Ábaco não tem o formulário de servidores")
        buscar, versao = buscar_por_cargo(s, p, w, orgao["orgao"]), f"busca AJAX por cargo '{BUSCA.get(orgao['orgao'])}'"
    linhas, resumo = percorrer(orgao, EMPRESA, p.url, meses, buscar)
    return linhas, {**resumo, "consulta": f"Ábaco GeneXus ({versao}): {resumo['consulta']}"}
