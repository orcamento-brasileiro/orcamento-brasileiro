"""Robô da GeoSIAP (portais <cliente>.geosiap.net.br), que atende prefeituras e Câmaras de SP, RJ e MG.

Como a página faz, sem captcha nem login (é o mesmo caminho do navegador):
1. A consulta "Remunerações" é uma página PHP antiga (websis):
   `https://<host>/<alias>/websis/portal_transparencia/financeiro/contas_publicas/index.php?consulta=../lei_acesso/lai_remuneracoes`.
   Ela tem um seletor de entidade (`ds_schema`: prefeitura, Câmara, fundos, autarquias) e um de mês.
   Alguns órgãos têm um portal novo (`/portal-transparencia/`, em Angular) que só lista nome e cargo, sem valor; o menu
   dele (`/portal-transparencia/api/portal/menu_itens`) aponta para a página antiga de remunerações, às vezes com um
   alias diferente do link do PNTP (Silveiras: /silveiras/ e não /pmsilveiras/).
2. Os meses vêm de `../lei_acesso/lai_remuneracoes_ajax_combo_competencia.php?entidade_id=<data-id-entidade>`.
3. Um POST na mesma página com `ds_schema` e `competencia` (MM/AAAA) mostra a folha do mês. Há duas versões:
   - antiga (Aparecida): a tabela vem pronta na página, com matrícula mascarada, nome, cargo, vínculo e remuneração
     (o total de vencimentos, o bruto). Não há filtro por cargo: a página da prefeitura tem a folha toda (1,7 MB);
   - nova (Itamonte, Barra do Piraí): a tabela vem vazia e o navegador a enche com `lai_remuneracoes_ajax_grid.php`
     (uma lista por posição de coluna). As mesmas linhas, com nome de campo, vêm da API que o próprio portal
     documenta (`contas_publicas/lai_remuneracoes_api.php?flag=remuneracao&entidade=&competencia=`, Swagger em
     `?flag=swagger`). A API e o grid trazem o CPF mascarado ("***.123.456-**"): ele não é lido nem guardado.
4. O botão "Detalhes" de cada linha abre o holerite (`lai_folha_hollerith.php?hash=...`), de onde vem o líquido. O robô
   só abre o holerite dos eleitos (na versão nova, o link vem do grid, casado pelo nome). O holerite mostra a
   matrícula mascarada e não mostra CPF; só o líquido é lido.

O mês 13 (13º salário) fica de fora: a competência é AAAA-MM.
"""

from __future__ import annotations

import html
import http.cookiejar
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from ..comum import UA, Http, Linha, SemConsulta, mandato, sem_acento

EMPRESAS = ("outra:geosiap.net.br",)

CONSULTA = "/contas_publicas/index.php?consulta=../lei_acesso/lai_remuneracoes"
COMBO = "/lei_acesso/lai_remuneracoes_ajax_combo_competencia.php"
GRID = "/lei_acesso/lai_remuneracoes_ajax_grid.php"
API = "/contas_publicas/lai_remuneracoes_api.php"
MENU_NOVO = "/portal-transparencia/api/portal/menu_itens?tipo_consulta=nav&tipo_entidade={tipo}"

_CAMARA = re.compile(r"\bCAMARA\b|LEGISLATIV")
_OUTRA_ENTIDADE = re.compile(r"FUNDO|FUNDACAO|INSTITUT|PREVID|AUTARQ|AUTONOMO|SERV\.?\s*AUT|SAAE|EMPRESA|COMPANHIA|"
                             r"CONSORCIO|HOSPITAL|\bAGUAS?\b|ESGOTO")
_PREFEITURA = re.compile(r"PREFEITURA|MUNICIPIO\s+D|EXECUTIVO|CIDADE\s+D")


class Sessao(Http):
    """O Http do comum com cookies e POST de formulário (a página guarda a sessão PHP)."""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._abrir = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())).open

    def chamar(self, url: str, corpo=None, cabecalhos: dict | None = None) -> tuple[int, bytes]:
        """`corpo` é um dict de formulário (application/x-www-form-urlencoded)."""
        h = {"User-Agent": UA, "Accept": "text/html,application/json;q=0.9,*/*;q=0.8"} | (cabecalhos or {})
        dados = None
        if corpo is not None:
            dados = urllib.parse.urlencode(corpo).encode()
            h["Content-Type"] = "application/x-www-form-urlencoded"
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                with self._abrir(urllib.request.Request(url, data=dados, headers=h), timeout=self.tempo) as r:
                    return r.status, r.read()
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == self.tentativas - 1:
                    return e.code, e.read()
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
                erro = e
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")


def texto(corpo: bytes) -> str:
    """As páginas antigas são ISO-8859-1; algumas novas, UTF-8."""
    try:
        return corpo.decode("utf-8")
    except UnicodeDecodeError:
        return corpo.decode("latin-1")


def _limpo(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def _num(s: str | None) -> float | None:
    if not s:
        return None
    s = re.sub(r"[\s\xa0R$]", "", s)
    if re.fullmatch(r"-?\d+\.\d{1,2}", s):  # ponto decimal ("6152.23", tabela da Câmara de Pindamonhangaba)
        return float(s)
    if not re.fullmatch(r"-?[\d.]*\d(,\d+)?", s):
        return None
    return float(s.replace(".", "").replace(",", "."))


# --- achar a página ---

def base_do_link(link: str) -> str | None:
    """`https://host/alias/websis/portal_transparencia/financeiro` a partir do link do PNTP (ou None)."""
    u = urllib.parse.urlsplit((link or "").strip())
    caminho = re.sub(r"/{2,}", "/", u.path)
    m = re.search(r"^(/[^/]+/websis/portal_transparencia/financeiro)/", caminho)
    if not u.netloc or not m:
        return None
    return f"{u.scheme or 'https'}://{u.netloc}{m.group(1)}"


def raiz(link: str) -> str | None:
    u = urllib.parse.urlsplit((link or "").strip())
    return f"{u.scheme or 'https'}://{u.netloc}" if u.netloc else None


def entidades(pagina: str) -> list[dict]:
    """As opções do seletor de entidade: [{"schema": "0|entidade001", "id": "1", "nome": "MUNICIPIO DE ..."}]."""
    sel = re.search(r'<select[^>]*name="ds_schema".*?</select>', pagina, re.S)
    if not sel:
        return []
    out = []
    for m in re.finditer(r"<option\s+value=['\"]?([^'\" >]+)['\"]?([^>]*)>([^<]*)", sel.group(0)):
        if not m.group(1):
            continue
        i = re.search(r"data-id-entidade=['\"]?(\d+)", m.group(2))
        out.append({"schema": m.group(1), "id": i.group(1) if i else "", "nome": _limpo(m.group(3))})
    return out


def nome_do_portal(pagina: str) -> str:
    m = re.search(r"<h2[^>]*>\s*<b>(.*?)</b>", pagina, re.S)
    return _limpo(m.group(1)) if m else ""


def e_do_orgao(nome: str, orgao: str) -> bool:
    n = sem_acento(nome)
    if orgao == "camara":
        return bool(_CAMARA.search(n))
    return not _CAMARA.search(n) and not _OUTRA_ENTIDADE.search(n) and bool(_PREFEITURA.search(n))


def escolher_entidade(ents: list[dict], orgao: str) -> dict:
    boas = [e for e in ents if e_do_orgao(e["nome"], orgao)]
    if not boas:
        nomes = "; ".join(e["nome"] for e in ents)
        raise SemConsulta(f"o portal não tem a {'Câmara' if orgao == 'camara' else 'prefeitura'} entre as entidades "
                          f"({nomes})")
    return boas[0]


def meses_do_combo(corpo: str) -> list[tuple[int, int]]:
    """[(ano, mês)] do mais novo ao mais velho, sem o 13º."""
    vistos = []
    for mes, ano in re.findall(r"value=['\"](\d{2})/(\d{4})['\"]", corpo):
        if 1 <= int(mes) <= 12 and (int(ano), int(mes)) not in vistos:
            vistos.append((int(ano), int(mes)))
    return sorted(vistos, reverse=True)


def linhas_da_tabela(pagina: str) -> list[dict]:
    """As linhas da tabela `grid`: nome, cargo, vínculo, bruto e o link do holerite. Alguns clientes tiram colunas da
    tabela (Guararema: sem remuneração; Guaratinguetá: só nome e holerite); aí a linha vem com "completa" falso.
    Outros a personalizam (Câmara de São José dos Campos, 12/2026): sem vínculo nem holerite, com "Salário Bruto",
    "Salário Líquido" e "Suplementar" ("Folha Normal" ou a suplementar); o tipo da folha vai em "tipo"."""
    tab = re.search(r'<table[^>]*id="grid".*?</table>', pagina, re.S)
    if not tab:
        return []
    cab = re.search(r"<thead>(.*?)</thead>", tab.group(0), re.S)
    nomes = [sem_acento(_limpo(c)) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", cab.group(1), re.S)] if cab else []

    def col(rx, padrao):
        for i, n in enumerate(nomes):
            if re.search(rx, n):
                return i
        return None if nomes else padrao  # sem cabeçalho: a ordem da versão antiga

    i_nome, i_cargo, i_vinc = col(r"^NOME", 1), col(r"^CARGO", 2), col(r"^VINCULO", 3)
    i_valor = col(r"REMUNERA|SALARIO\s+BRUTO", 4)
    i_liq, i_tipo = col(r"SALARIO\s+LIQUIDO", None), col(r"SUPLEMENTAR", None)
    if i_nome is None:
        return []
    corpo = re.search(r"<tbody>(.*)</tbody>", tab.group(0), re.S)
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", corpo.group(1) if corpo else "", re.S):
        tds = [_limpo(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]

        def cel(i):
            return tds[i] if i is not None and i < len(tds) else ""

        if len(tds) <= i_nome:
            continue
        h = re.search(r"(lai_folha_hollerith\.php\?hash=[^'\"]+)", tr)
        out.append({"nome": cel(i_nome), "cargo": cel(i_cargo), "funcao": "", "vinculo": cel(i_vinc),
                    "bruto": _num(cel(i_valor)), "liquido": _num(cel(i_liq)), "tipo": cel(i_tipo),
                    "holerite": h.group(1) if h else "",
                    "completa": i_cargo is not None and i_valor is not None})
    return out


def params_do_grid(pagina: str) -> dict | None:
    """Os parâmetros que a página manda ao lai_remuneracoes_ajax_grid.php (o numero_conta muda de cliente para
    cliente). Cada valor é um texto entre aspas ou uma variável da página (let x = '...'; ou um input escondido)."""
    m = re.search(r"lai_remuneracoes_ajax_grid\.php[\"']\s*,.*?data\s*:\s*\{(.*?)\}", pagina, re.S)
    if not m:
        return None
    out = {}
    for chave, valor in re.findall(r"(\w+)\s*:\s*('[^']*'|\"[^\"]*\"|[\w$.]+)", m.group(1)):
        if valor[0] in "'\"":
            out[chave] = valor[1:-1]
            continue
        d = re.search(rf"(?:let|var|const)\s+{re.escape(valor)}\s*=\s*(.+?);", pagina)
        v = d.group(1).strip() if d else ""
        oculto = re.search(r"name=([\w]+)\]", v)
        if oculto:
            i = re.search(rf'name="{oculto.group(1)}"\s+value="([^"]*)"', pagina)
            v = i.group(1) if i else ""
        out[chave] = v.strip("'\"")
    return out


def holerites_do_grid(dados: dict) -> dict[str, str]:
    out = {}
    for linha in (dados or {}).get("data") or []:
        celulas = [str(c) for c in (linha.values() if isinstance(linha, dict) else linha)]
        h = next((re.search(r"(lai_folha_hollerith\.php\?hash=[^'\"\\]+)", c) for c in celulas
                  if "hollerith" in c), None)
        if not h:
            continue
        for c in celulas:
            if "<" not in c and c.strip():
                out.setdefault(c.strip(), h.group(1))
    return out


def linhas_da_api(dados: list[dict]) -> list[dict]:
    out = []
    for r in dados:
        valor = r.get("remuneracao")
        out.append({"nome": str(r.get("nome") or "").strip(),
                    "cargo": str(r.get("cargo") or r.get("cargo_agrupado") or "").strip(),
                    "funcao": str(r.get("funcao") or "").strip(), "vinculo": "",
                    "bruto": float(valor) if isinstance(valor, (int, float)) else _num(str(valor or "")),
                    "holerite": ""})
    return out


def valores_do_holerite(pagina: str) -> tuple[float | None, float | None]:
    """(bruto, líquido) do holerite. O bruto é a linha "Total de Vencimentos" ou "Total de Proventos"; o líquido, a
    linha cujo rótulo fala em líquido ("Líquido", "Total Líquido", "Valor do Salário Líquido"). Último valor da linha.
    Há pelo menos três modelos de holerite entre os clientes."""
    bruto = liquido = None
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", pagina, re.S):
        tds = [_limpo(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        rotulo = next((sem_acento(c) for c in tds if re.search(r"[A-Za-z]", c)), "")
        valores = [_num(c) for c in tds if re.fullmatch(r"-?[\d\s.\xa0]*\d,\d{2}", c)]
        if not valores or re.search(r"BASE", rotulo):
            continue
        if re.search(r"LIQUIDO", rotulo):
            liquido = valores[-1]
        elif re.search(r"^TOTAL\s+(DE\s+|DOS\s+)?(VENCIMENTOS|PROVENTOS)", rotulo.strip()):
            bruto = valores[-1]
    return bruto, liquido


def liquido_do_holerite(pagina: str) -> float | None:
    return valores_do_holerite(pagina)[1]


_AGENTE_POLITICO = re.compile(r"AGENTE\s+POLITICO")


def mandato_geosiap(cargo: str, vinculo: str, orgao: str, funcao: str = "") -> str | None:
    """O mandato pelo cargo (ou pela função); na Câmara, quem tem vínculo "Agente Político" é vereador (a Mesa)."""
    m = mandato(cargo) or mandato(funcao)
    if m:
        return m
    if orgao == "camara" and _AGENTE_POLITICO.search(sem_acento(vinculo)):
        return "vereador"
    return None


class GeoSiap:
    def __init__(self, http: Http | None = None):
        # A folha da prefeitura vem inteira numa página só, e o servidor pode levar mais de um minuto para montá-la.
        self.http = http or Sessao(pausa=0.6, tempo=300)

    def get(self, url: str) -> tuple[int, str]:
        st, corpo = self.http.chamar(url, cabecalhos={"Accept": "text/html,*/*"})
        return st, texto(corpo)

    def abrir(self, base: str) -> str | None:
        """A página de remunerações, se ela existir neste endereço (ConnectionError se o servidor não responder)."""
        st, pag = self.get(base + CONSULTA)
        return pag if st == 200 and "formRemuneracoes" in pag else None

    def achar(self, link: str) -> tuple[str, str]:
        """(base, página) da consulta de remunerações: pelo link do PNTP ou pelo menu do portal novo."""
        tentadas, falhas, respostas = [], [], 0

        def tenta(b):
            nonlocal respostas
            tentadas.append(b)
            try:
                pag = self.abrir(b)
            except ConnectionError as e:
                falhas.append(str(e))
                return None
            respostas += 1
            return pag

        b = base_do_link(link)
        if b and (pag := tenta(b)):
            return b, pag
        r = raiz(link)
        if r:
            for tipo in (2, 1):
                try:
                    st, menu = self.get(r + MENU_NOVO.format(tipo=tipo))
                except ConnectionError as e:
                    falhas.append(str(e))
                    break
                respostas += 1
                if st != 200:
                    break
                for u in re.findall(r"https?:[^\"'\s]*lai_remuneracoes", menu.replace("\\/", "/")):
                    b2 = base_do_link(u)
                    if not b2:
                        continue
                    # Primeiro o caminho do menu no mesmo endereço do link (em Canas o endereço do menu,
                    # pmcanas.geosiap.net.br, abre a página mas o POST volta sem a tabela), depois o do menu.
                    mesmo = r + urllib.parse.urlsplit(b2).path
                    for b3 in (mesmo, b2):
                        if b3 not in tentadas and (pag := tenta(b3)):
                            return b3, pag
        if not respostas and falhas:  # o servidor não respondeu: é erro (pode voltar), não falta de consulta
            raise ConnectionError(falhas[0])
        if not tentadas:
            raise SemConsulta(f"o portal não tem a página de remunerações (link: {link})")
        raise SemConsulta(f"a página de remunerações não abriu ({', '.join(tentadas)})")

    def meses(self, base: str, entidade: dict | None) -> list[tuple[int, int]]:
        url = base + COMBO + (f"?entidade_id={entidade['id']}" if entidade and entidade["id"] else "")
        st, corpo = self.get(url)
        if st != 200:
            raise ConnectionError(f"GeoSIAP meses: {st}")
        return meses_do_combo(corpo)

    def folha(self, base: str, entidade: dict | None, ano: int, mes: int) -> list[dict]:
        """A folha do mês, pelo mesmo caminho do navegador: o POST da página e, na versão nova, a API e o grid."""
        form = {"competencia": f"{mes:02d}/{ano}"}
        if entidade:
            form = {"ds_schema": entidade["schema"]} | form
        st, corpo = self.http.chamar(base + CONSULTA, form, {"Accept": "text/html,*/*"})
        pag = texto(corpo)
        if st != 200:
            raise ConnectionError(f"GeoSIAP folha {mes:02d}/{ano}: {st}")
        if 'id="grid"' not in pag:  # a página voltou sem a tabela: só a API (sem o link do holerite)
            return self.api(base, entidade, ano, mes)
        linhas = linhas_da_tabela(pag)
        params = params_do_grid(pag)
        if linhas and linhas[0]["completa"]:  # versão antiga: a tabela vem pronta na página
            return linhas
        if not linhas and not params:  # tabela vazia: mês sem folha para esta entidade
            return []
        # Versão nova (a tabela vem do lai_remuneracoes_ajax_grid.php, uma lista por posição de coluna) ou tabela sem a
        # coluna de cargo ou de valor: as linhas vêm da API que o portal documenta (lai_remuneracoes_api.php), com
        # nome de campo; o link do holerite vem da tabela da página ou do grid, casado pelo nome.
        holerites = {r["nome"]: r["holerite"] for r in linhas if r["holerite"]}
        linhas = self.api(base, entidade, ano, mes)
        if not holerites and params and any(mandato(r["cargo"]) or mandato(r["funcao"]) for r in linhas):
            holerites = self.grid(base, params | {"cp_ano": str(ano), "cp_mes": f"{mes:02d}"})
        for r in linhas:
            r["holerite"] = holerites.get(r["nome"], "")
        return linhas

    def api(self, base: str, entidade: dict | None, ano: int, mes: int) -> list[dict]:
        q = {"flag": "remuneracao", "competencia": f"{mes:02d}/{ano}"}
        if entidade:
            q["entidade"] = entidade["id"] or entidade["schema"].split("|")[-1]
        url = base + API + "?" + urllib.parse.urlencode(q)
        st, corpo = self.http.chamar(url, cabecalhos={"Accept": "application/json"})
        if st == 404:  # "Não existem informações para o exercício selecionado"
            return []
        try:
            dados = json.loads(corpo)
        except ValueError:
            dados = None
        if st != 200 or not isinstance(dados, dict) or not dados.get("success"):
            raise ConnectionError(f"GeoSIAP API {mes:02d}/{ano}: {st} {corpo[:150]!r}")
        return linhas_da_api(dados.get("data") or [])

    def grid(self, base: str, params: dict) -> dict[str, str]:
        """{nome: link do holerite} do grid da versão nova; vazio se falhar (o líquido fica em branco)."""
        try:
            st, corpo = self.http.chamar(base + GRID, params, {"Accept": "application/json"})
            return holerites_do_grid(json.loads(corpo)) if st == 200 else {}
        except (ConnectionError, ValueError):
            return {}

    def holerite(self, base: str, holerite: str) -> tuple[float | None, float | None]:
        """(bruto, líquido) do holerite; (None, None) se não houver link ou se falhar."""
        if not holerite:
            return None, None
        try:
            st, pag = self.get(base + "/lei_acesso/" + holerite)
        except ConnectionError:
            return None, None
        return valores_do_holerite(pag) if st == 200 else (None, None)


def coletar(orgao: dict, meses: int, g: GeoSiap | None = None) -> tuple[list[Linha], dict]:
    g = g or GeoSiap()  # um cliente por órgão: cada um com seus cookies e sua pausa
    base, pagina = g.achar(orgao["link"])
    ents = entidades(pagina)
    if ents:
        ent = escolher_entidade(ents, orgao["orgao"])
    else:  # portal de uma entidade só: o nome no topo da página tem de ser do órgão
        nome = nome_do_portal(pagina)
        if nome and orgao["orgao"] == "camara" and not e_do_orgao(nome, "camara"):
            raise SemConsulta(f"o portal deste endereço é de outra entidade ({nome})")
        ent = None
    todos = g.meses(base, ent)
    if not todos:  # Câmara de Taubaté (12/2026): a entidade está no seletor, mas sem nenhum mês
        raise SemConsulta(f"a entidade {ent['nome'] if ent else nome_do_portal(pagina)} não tem nenhum mês de "
                          f"remuneração publicado em {base + CONSULTA}")
    escolhidos = todos[:meses]
    fonte = base + CONSULTA
    resumo = {"consulta": f"{fonte} | {ent['nome'] if ent else nome_do_portal(pagina)}",
              "meses_publicados": len(todos),
              "ultimo_mes": f"{escolhidos[0][0]}-{escolhidos[0][1]:02d}" if escolhidos else "", "cargos": ""}
    hoje = date.today().isoformat()
    out, cargos, lidas = [], set(), 0
    for ano, mes in escolhidos:
        for r in g.folha(base, ent, ano, mes):
            lidas += 1
            m = mandato_geosiap(r["cargo"], r["vinculo"], orgao["orgao"], r.get("funcao", ""))
            if not m:
                continue
            cargos.add(r["cargo"])
            # O valor da lista é a conta que cada cliente escolhe (numero_conta): em Aparecida é o total de
            # vencimentos na Câmara e o líquido na prefeitura. Com holerite, o bruto vem dele.
            bruto, liquido = g.holerite(base, r["holerite"])
            if liquido is None:  # tabela que já traz o líquido (Câmara de São José dos Campos)
                liquido = r.get("liquido")
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa=orgao.get("empresa") or EMPRESAS[0],
                mandato=m, nome=r["nome"], cargo=r["cargo"], competencia=f"{ano}-{mes:02d}",
                bruto=bruto if bruto is not None else r["bruto"], liquido=liquido, situacao=r["vinculo"] or r.get("tipo", ""), fonte=fonte, coletado_em=hoje))
    if lidas and not out:
        # Câmara de Jacareí (12/2026): a folha publicada é só a dos servidores; nem o cargo
        # nem os nomes dos vereadores eleitos aparecem nela, em nenhum mês
        quem = "vereador" if orgao["orgao"] == "camara" else "prefeito nem vice-prefeito"
        raise SemConsulta(f"a folha publicada ({lidas} linhas em {len(escolhidos)} meses, até "
                          f"{resumo['ultimo_mes']}) não traz nenhum {quem}: só os servidores estão nesta consulta")
    resumo["cargos"] = "; ".join(sorted(cargos))
    return out, resumo
