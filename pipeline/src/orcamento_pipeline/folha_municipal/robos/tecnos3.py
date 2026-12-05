"""Robô da 3Tecnos (Aracaju): portais de prefeituras e Câmaras de Sergipe, Alagoas e Bahia.

A 3Tecnos faz o site (Drupal, tema "bootstrap_3tecnos") e a página de transparência
(`<site>/portaltransparencia/?servico=cidadao/servidor`). A folha, porém, não é dela: a página embute
`genesis.transparencia.cloud/servicos/<CNPJ>/cidadao/servidor`, que só abre (num <object>) a consulta do
**Município Online** (`www.municipioonline.com.br/<uf>/<prefeitura|camara>/<cidade>/cidadao/servidor`).
Nas 62 páginas genesis guardadas no Internet Archive, todas apontavam para o Município Online, e o nome da cidade
no endereço é o nome do município sem acento nem espaço (`nossasenhoradasdores`). Em 04/12/2026 o servidor da
3Tecnos (sites e genesis, todos no mesmo IP) não respondia, nem do Brasil nem de fora; o Município Online, sim.

Por isso o robô vai direto ao Município Online pelo nome da cidade e só procura o endereço no site da 3Tecnos se o
nome não der certo. Como a página faz, sem captcha nem login:
1. A página da consulta traz o CNPJ do órgão (`body_hfUnidGestoraFolhaPagamento`), o último mês da folha
   (`body_hfMesRH`), os anos publicados e um código fixo que vai no cabeçalho `X-token` das buscas.
2. `?operacao=TiposDeCargos&ano=AAAA` lista os tipos de cargo; o tipo "Eletivo" é só prefeito, vice e vereadores.
3. `POST <página>/dados?cn=<CNPJ>&a=AAAA&m=MM&tf=1&tc=<tipo>&b=&v=&uo=0&aa=0`, com o formulário do DataTables
   (draw, start, length), traz as linhas: nome, cargo, salário-base, proventos (bruto), descontos e líquido.
   `tf=1` é a folha normal; `tf=2` e `tf=3` (13º) ficam de fora.
4. Onde não há o tipo "Eletivo" (ou os eleitos estão como "Comissionado"), `b=<trecho>` busca pelo cargo:
   PREFEIT, VEREAD... (comum.BUSCA_CARGOS), e o robô guarda só os cargos de mandato.

O CPF vem mascarado (`999.***.***-99`) e há um campo interno cifrado; nenhum dos dois é guardado.
Todos os órgãos estão no mesmo servidor do Município Online: as chamadas passam por uma trava, uma por vez, com
pausa, mesmo com `--paralelo`.
"""

from __future__ import annotations

import json
import re
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from ..comum import BUSCA_CARGOS, UA, Http, Linha, SemConsulta, mandato

EMPRESAS = ("3tecnos",)   # valores da coluna `empresa` do orgaos.csv que este robô atende
SITE = "https://www.municipioonline.com.br"
CONSULTA = SITE + "/{uf}/{tipo}/{cidade}/cidadao/servidor"
TIPO_ELEITO = re.compile(r"eletiv|pol[ií]tic", re.I)
POR_PAGINA = 200
ESPERA = 2   # meses vazios aceitos no começo (o mês indicado pela página às vezes ainda não tem folha)

# Uma chamada por vez ao Município Online (todas as cidades estão no mesmo servidor), com pausa entre elas.
_TRAVA = threading.Lock()
_ULTIMA = [0.0]
PAUSA = 1.0


class HttpForm(Http):
    """comum.Http com formulário (application/x-www-form-urlencoded) e uma chamada por vez ao Município Online."""

    def __init__(self, pausa: float = 0.0, tentativas: int = 3, tempo: int = 40):
        super().__init__(pausa=pausa, tentativas=tentativas, tempo=tempo)

    def chamar(self, url: str, corpo=None, cabecalhos: dict | None = None) -> tuple[int, bytes]:
        with _TRAVA:
            espera = PAUSA - (time.monotonic() - _ULTIMA[0])
            if espera > 0:
                time.sleep(espera)
            try:
                if isinstance(corpo, dict):
                    return self._formulario(url, corpo, cabecalhos)
                return super().chamar(url, corpo, cabecalhos)
            finally:
                _ULTIMA[0] = time.monotonic()

    def _formulario(self, url: str, campos: dict, cabecalhos: dict | None) -> tuple[int, bytes]:
        h = {"User-Agent": UA, "Accept": "application/json",
             "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8"} | (cabecalhos or {})
        dados = urllib.parse.urlencode(campos).encode()
        erro = None
        for i in range(self.tentativas):
            try:
                req = urllib.request.Request(url, data=dados, headers=h, method="POST")
                with urllib.request.urlopen(req, timeout=self.tempo) as r:
                    return r.status, r.read()
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == self.tentativas - 1:
                    return e.code, e.read()
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                erro = e
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")


def cidade(nome: str) -> str:
    """'Nossa Senhora das Dores' -> 'nossasenhoradasdores'; "Itaporanga d'Ajuda" -> 'itaporangadajuda'."""
    s = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]", "", s)


def endereco_provavel(orgao: dict) -> str:
    m = re.search(r"municipioonline\.com\.br/(\w+)/(\w+)/(\w+)", orgao.get("link") or "")
    if m:  # o link já é do Município Online
        return CONSULTA.format(uf=m.group(1), tipo=m.group(2), cidade=m.group(3))
    return CONSULTA.format(uf=orgao["uf"].lower(), tipo=orgao["orgao"], cidade=cidade(orgao["municipio"]))


class Pagina:
    """O que a página da consulta traz: CNPJ do órgão, código do cabeçalho, anos e último mês da folha."""

    def __init__(self, url: str, html: str):
        self.url = url
        tok = re.search(r"'X-token'\s*:\s*'([^']+)'", html)
        cn = re.search(r'id="body_hfUnidGestoraFolhaPagamento"\s+value="(\d+)"', html)
        if not tok or not cn:
            raise SemConsulta(f"{url}: página sem a consulta da folha")
        self.token, self.cnpj = tok.group(1), cn.group(1)
        mes = re.search(r'id="body_hfMesRH"\s+value="(\d+)"', html)
        self.mes_rh = int(mes.group(1)) if mes else 12
        self.anos = sorted({int(a) for a in re.findall(
            r"#ddlAnoFolhaPagamento'\)\.append\(\"<option value='(\d{4})'", html)}, reverse=True)
        if not self.anos:
            raise SemConsulta(f"{url}: nenhum ano de folha publicado")


class MunicipioOnline:
    def __init__(self, http: Http | None = None, http_site: Http | None = None):
        self.http = http or HttpForm()
        # O site da 3Tecnos pode estar fora do ar: tempo curto e uma tentativa só.
        self.http_site = http_site or Http(pausa=0.5, tentativas=1, tempo=15)

    # --- achar a página ---

    def pagina(self, url: str) -> Pagina | None:
        st, corpo = self.http.chamar(url, cabecalhos={"Accept": "text/html"})
        if st != 200:
            return None
        return Pagina(url, corpo.decode("utf-8", "replace"))

    def pelo_site(self, orgao: dict) -> str | None:
        """O endereço do Município Online lido no site da 3Tecnos (site -> genesis -> <object data=...>)."""
        try:
            st, corpo = self.http_site.chamar(orgao["link"], cabecalhos={"Accept": "text/html"})
            html = corpo.decode("utf-8", "replace") if st == 200 else ""
            m = re.search(r"municipioonline\.com\.br/(\w+)/(\w+)/(\w+)", html)
            if not m:
                g = re.search(r"https?://genesis\.transparencia\.cloud/servicos/\d{14}/cidadao/servidor", html)
                if not g:
                    return None
                st, corpo = self.http_site.chamar(g.group(0), cabecalhos={"Accept": "text/html"})
                m = re.search(r"municipioonline\.com\.br/(\w+)/(\w+)/(\w+)", corpo.decode("utf-8", "replace"))
            return CONSULTA.format(uf=m.group(1), tipo=m.group(2), cidade=m.group(3)) if m else None
        except ConnectionError:
            return None

    def achar(self, orgao: dict) -> Pagina:
        url = endereco_provavel(orgao)
        p = self.pagina(url)
        if p:
            return p
        outro = self.pelo_site(orgao)
        if outro and outro != url:
            p = self.pagina(outro)
            if p:
                return p
        raise SemConsulta(f"consulta do Município Online não achada ({url}; site da 3Tecnos sem o endereço)")

    # --- ler ---

    def json(self, url: str, corpo=None, cabecalhos=None):
        st, dados = self.http.chamar(url, corpo, cabecalhos)
        if st >= 400:
            raise ConnectionError(f"Município Online {url}: {st}")
        return json.loads(dados) if dados.strip() else None

    def tipos_eleitos(self, p: Pagina, ano: int) -> list[int]:
        r = self.json(f"{p.url}?operacao=TiposDeCargos&ano={ano}")
        tipos = r[1] if isinstance(r, list) and len(r) > 1 and r[1] else []
        return sorted({t["tp_cargo"] for t in tipos
                       if TIPO_ELEITO.search(f"{t.get('nm_tipoCargo') or ''} {t.get('ds_tipoCargo') or ''}")})

    def linhas(self, p: Pagina, ano: int, mes: int, tipo: int, busca: str = "") -> list[dict]:
        """A folha normal do mês: só um tipo de cargo (0 = todos) e, se `busca`, só o que tiver o trecho."""
        url = (f"{p.url}/dados?cn={p.cnpj}&a={ano}&m={mes:02d}&tf=1&tc={tipo}"
               f"&b={urllib.parse.quote(busca)}&v=&uo=0&aa=0")
        out, inicio, draw = [], 0, 1
        while True:
            r = self.json(url, {"draw": draw, "start": inicio, "length": POR_PAGINA,
                                "pageNumber": inicio // POR_PAGINA + 1}, {"X-token": p.token})
            dados = (r or {}).get("data") or []
            out += dados
            inicio += len(dados)
            draw += 1
            if not dados or inicio >= int((r or {}).get("recordsFiltered") or 0):
                return out

    def total(self, p: Pagina, ano: int, mes: int) -> int:
        """Quantas pessoas a folha normal do mês tem (todos os cargos); 0 = mês sem folha publicada."""
        r = self.json(f"{p.url}/dados?cn={p.cnpj}&a={ano}&m={mes:02d}&tf=1&tc=0&b=&v=&uo=0&aa=0",
                      {"draw": 1, "start": 0, "length": 1, "pageNumber": 1}, {"X-token": p.token})
        return int((r or {}).get("recordsFiltered") or 0)


def _num(v) -> float | None:
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).replace("R$", "").replace("\xa0", "").strip()
    if not s or s == "-":
        return None
    s = s.replace(".", "").replace(",", ".") if "," in s else s
    try:
        return float(s)
    except ValueError:
        return None


def _meses(p: Pagina, n: int) -> list[tuple[int, int]]:
    """Os `n` meses mais recentes, do último mês da folha para trás, dentro dos anos publicados."""
    ano, mes = p.anos[0], min(max(p.mes_rh, 1), 12)
    out = []
    while len(out) < n and ano >= p.anos[-1]:
        out.append((ano, mes))
        ano, mes = (ano, mes - 1) if mes > 1 else (ano - 1, 12)
    return out


def coletar(orgao: dict, meses: int, mo: MunicipioOnline | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses. Devolve as linhas e um resumo para o estado."""
    mo = mo or MunicipioOnline()
    p = mo.achar(orgao)
    # O mês que a página indica pode ainda estar vazio: até ESPERA meses vazios no começo não contam.
    alvo = _meses(p, meses + ESPERA)

    tipos_por_ano: dict[int, list[int]] = {}

    def tipos(ano):
        if ano not in tipos_por_ano:
            tipos_por_ano[ano] = mo.tipos_eleitos(p, ano)
        return tipos_por_ano[ano]

    def eleitos(linhas: list[dict]) -> list[dict]:
        unicos = {}
        for r in linhas:  # a mesma pessoa pode vir em duas buscas; a chave (cifrada) só serve para juntar
            if mandato(str(r.get("nm_cargo") or "")):
                unicos.setdefault(r.get("Chave") or id(r), r)
        return list(unicos.values())

    def percorrer(buscar) -> dict[tuple[int, int], list[dict]]:
        por_mes, vistos = {}, 0
        for i, (ano, mes) in enumerate(alvo):
            por_mes[(ano, mes)] = eleitos(buscar(ano, mes))
            if por_mes[(ano, mes)] or vistos or i >= ESPERA:
                vistos += 1
            if vistos >= meses:
                break
        return por_mes

    # 1º: o tipo de cargo "Eletivo", que traz só os eleitos.
    por_mes = percorrer(lambda ano, mes: [r for t in tipos(ano) for r in mo.linhas(p, ano, mes, t)])
    if not any(por_mes.values()):
        # 2º: sem esse tipo (ou com os eleitos como "Comissionado"), a busca por trecho do cargo. Primeiro vê quais
        # palavras trazem cargo de mandato nos meses mais recentes; depois só elas em todos os meses.
        uteis = [b for b in BUSCA_CARGOS
                 if any(eleitos(mo.linhas(p, ano, mes, 0, b)) for ano, mes in alvo[:ESPERA + 1])]
        if uteis:
            por_mes = percorrer(lambda ano, mes: [r for b in uteis for r in mo.linhas(p, ano, mes, 0, b)])
        elif not any(mo.total(p, ano, mes) for ano, mes in alvo[:ESPERA + 1]):
            raise SemConsulta(f"{p.url}: a folha está vazia (nenhum servidor nos meses mais recentes)")

    com_dados = sorted((k for k, v in por_mes.items() if v), reverse=True)
    cargos = sorted({str(r.get("nm_cargo") or "").strip() for v in por_mes.values() for r in v})
    resumo = {"consulta": p.url, "meses_publicados": len(com_dados),
              "ultimo_mes": f"{com_dados[0][0]}-{com_dados[0][1]:02d}" if com_dados else "",
              "cargos": "; ".join(cargos)}
    hoje = date.today().isoformat()
    out = []
    for (ano, mes) in com_dados:
        for r in por_mes[(ano, mes)]:
            cargo = str(r.get("nm_cargo") or "").strip()
            saida = str(r.get("dt_exoneracao") or "").strip()
            bruto = _num(r.get("vl_proventos"))
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="3tecnos", mandato=mandato(cargo),
                nome=str(r.get("nm_funcionario") or "").strip(), cargo=cargo, competencia=f"{ano}-{mes:02d}",
                bruto=bruto if bruto is not None else _num(r.get("vl_salario")), liquido=_num(r.get("vl_liquido")),
                situacao=f"exonerado em {saida}" if saida and saida != "-" else "", fonte=p.url, coletado_em=hoje))
    return out, resumo
