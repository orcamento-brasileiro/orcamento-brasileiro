"""Robô da Publicsoft (portaldatransparencia.publicsoft.com.br): prefeituras e Câmaras da Paraíba e de Pernambuco.

A Publicsoft faz o portal da transparência (um só endereço para todos os órgãos) e, em muitos casos, o site da
prefeitura ou da Câmara, que leva a ele. Como a página faz, sem captcha nem login:
1. Cada órgão é uma "UG" com um código de 40 letras (`hash`). O link do PNTP traz:
   - um código curto antigo (`/ContabilidadePublica/NoW8/folha-pagamento`), que `GET /api/v1/portal/legado/NoW8/
     folha-pagamento` troca pelo hash;
   - ou o endereço antigo `folha.php?db=<CNPJ em base64>&idinst=<n>`, que já é o que a folha pede;
   - ou só o site do órgão, onde se procuram esses mesmos links; sem nada disso, o catálogo de UGs
     (`/api/v1/catalogo/ugs`, nome e hash de cada uma) é buscado pelo nome da cidade.
   `/api/v1/portal/info/<hash>` diz cidade, UF e razão social: com ele se confere que o hash é do órgão certo.
2. `/api/v1/catalogo/ugs/<hash>/folha-config` dá o `db` (CNPJ em base64) e o número da instituição.
3. `GET portaldoservidor-api.publicsoft.com.br/.../webservice/api?db=<db>&params=<instituição>,<mês>,<ano>` traz a
   folha inteira do mês: nome, cargo, tipo do cargo ("2-Eletivo"), total de vantagens e de descontos. Não há lista
   dos meses: o robô volta mês a mês a partir do mês atual. A folha vem com o CPF mascarado; ele não é guardado.

Bruto = total de vantagens; líquido = vantagens - descontos. O presidente da Câmara vem como "PRESIDENTE" com tipo
"2-Eletivo": na Câmara, todo cargo eletivo é vereador.
"""

from __future__ import annotations

import base64
import json
import re
import threading
import urllib.parse
from datetime import date

from ..comum import Http, Linha, SemConsulta, mandato, sem_acento

SITE = "https://portaldatransparencia.publicsoft.com.br"
API = SITE + "/api/v1"
FOLHA = "https://portaldoservidor-api.publicsoft.com.br/api/sistemas/PortalDoServidor/views/webservice/api"
FONTE = SITE + "/embed/{hash}/servidores"
EMPRESAS = ("publicsoft", "outra:publicsoft.com.br")   # valores da coluna `empresa` do orgaos.csv
VOLTA = 36   # quantos meses para trás procurar o último mês publicado (há folhas paradas em dez/2024)
HASH_VAZIO = {"", "b6589fc6ab0dc82cf12099d1c2d40ab994e8410c"}   # sha1("0"): UG sem portal no catálogo

_RX_FOLHA_PHP = re.compile(r"folha\.php\?db=([A-Za-z0-9+/=_\-]+?)(?:%2C|,)?&(?:amp;)?idinst=(\d+)", re.I)
_RX_LEGADO = re.compile(r"/ContabilidadePublica/(?!views/)([A-Za-z0-9+=%]{2,12})/([a-z][a-z\-]*)", re.I)
_RX_HASH = re.compile(r"/embed/([0-9a-f]{40})/|/portal/[a-z\-]+/([0-9a-f]{40})")
_RX_ACAO = re.compile(r"[?&]acao=([A-Za-z0-9+/=%]+)")
_RX_JWT = re.compile(r"[?&]content=[A-Za-z0-9_\-]+\.([A-Za-z0-9_\-]+)=*\.")   # portaldoservidor.../login?content=

_ugs: list[dict] | None = None
_ugs_trava = threading.Lock()


class Publicsoft:
    def __init__(self, http: Http | None = None):
        self.http = http or Http()

    def _json(self, url: str, cabecalhos: dict | None = None):
        st, corpo = self.http.chamar(url, cabecalhos=cabecalhos)
        if st >= 400:
            raise ConnectionError(f"Publicsoft {url}: {st} {corpo[:150]!r}")
        return json.loads(corpo or b"null")

    def api(self, caminho: str, ug: str | None = None):
        h = {"X-Stage": "prod"} | ({"X-Hash-Id": ug} if ug else {})
        r = self._json(API + caminho, h) or {}
        return r.get("data") if r.get("status") == "success" else None

    def pagina(self, url: str) -> str:
        """O HTML de uma página do órgão ("" se não abrir): só para achar os links do portal."""
        if not url.startswith("http"):
            url = "https://" + url.lstrip("/")
        try:
            st, corpo = self.http.chamar(url, cabecalhos={"Accept": "text/html,*/*"})
        except ConnectionError:
            return ""
        return corpo.decode("utf-8", "replace") if st < 400 else ""

    def legado(self, codigo: str, slug: str) -> str | None:
        try:   # código que o portal não conhece: 404
            d = self.api(f"/portal/legado/{urllib.parse.quote(codigo, safe='')}/{urllib.parse.quote(slug, safe='')}")
        except ConnectionError:
            return None
        return (d or {}).get("hash_id") or None

    def info(self, ug: str) -> dict:
        return self.api(f"/portal/info/{ug}", ug) or {}

    def config(self, ug: str) -> dict:
        return self.api(f"/catalogo/ugs/{ug}/folha-config", ug) or {}

    def ugs(self) -> list[dict]:
        global _ugs
        with _ugs_trava:   # o catálogo é o mesmo para todos os órgãos: baixa uma vez só
            if _ugs is None:
                _ugs = self.api("/catalogo/ugs") or []
            return _ugs

    def folha(self, db: str, inst: int, ano: int, mes: int) -> list[dict]:
        q = urllib.parse.urlencode({"db": db, "params": f"{inst},{mes},{ano}"})
        try:
            r = self._json(f"{FOLHA}?{q}") or {}
        except ValueError as e:   # página de erro em HTML no lugar do JSON
            raise ConnectionError(f"Publicsoft folha {mes}/{ano}: resposta sem JSON") from e
        if r.get("erro"):
            raise ConnectionError(f"Publicsoft folha {mes}/{ano}: {r.get('erro')} {r.get('message')}")
        linhas = r.get("result") or []
        # Confere que a resposta é do mês pedido (a API devolve o mês e o ano em cada linha).
        return [x for x in linhas if str(x.get("mes")) == str(mes) and str(x.get("exercicio")) == str(ano)]


# --- achar o órgão no portal ---

def _norm(s: str) -> str:
    return re.sub(r"[^A-Z0-9]+", " ", sem_acento(s or "")).strip()


def _tipo(razao: str) -> str | None:
    r = _norm(razao)
    if re.search(r"\bCAMARA\b|\bLEGISLATIV", r):
        return "camara"
    # "Prefetura" sem o I: o nome de Caaporã/PB no catálogo
    if re.search(r"\bPREFEI?TURA\b|^MUNICIPIO D", r):   # não "Fundo ... do Município de X"
        return "prefeitura"
    return None


def _textos(link: str) -> list[str]:
    """O link e, se ele tiver um endereço em base64 (`acao=`), o endereço decodificado."""
    out = [link]
    for m in _RX_ACAO.finditer(link):
        try:
            out.append(base64.b64decode(urllib.parse.unquote(m.group(1)) + "==").decode("utf-8", "ignore"))
        except ValueError:
            pass
    return out


def candidatos_no_texto(texto: str) -> list[tuple[str, str]]:
    """Os jeitos de chegar à folha que aparecem num texto: ("db", "<db>|<inst>"), ("legado", "<código>|<slug>")
    ou ("hash", "<hash>"). A folha de pagamento vem antes dos outros links do portal."""
    texto = urllib.parse.unquote(texto.replace("&amp;", "&"))
    out: list[tuple[str, str]] = []
    for m in _RX_FOLHA_PHP.finditer(texto):
        out.append(("db", f"{m.group(1)}|{m.group(2)}"))
    legados = [(m.group(1), m.group(2)) for m in _RX_LEGADO.finditer(texto)]
    legados.sort(key=lambda c: 0 if "folha" in c[1].lower() else 1)
    out += [("legado", f"{c}|{s}") for c, s in legados]
    for m in _RX_HASH.finditer(texto):
        out.append(("hash", m.group(1) or m.group(2)))
    for m in _RX_JWT.finditer(texto):   # o login do Portal do Servidor leva o CNPJ do órgão: o `db` é ele em base64
        try:
            carga = json.loads(base64.urlsafe_b64decode(m.group(1) + "=="))
            cnpj = re.sub(r"\D", "", str(carga.get("cnpjInstituicao") or ""))
        except (ValueError, AttributeError):
            continue
        if len(cnpj) == 14:
            out.append(("cnpj", base64.b64encode(cnpj.encode()).decode().rstrip("=")))
    vistos, unicos = set(), []
    for c in out:
        if c not in vistos:
            vistos.add(c)
            unicos.append(c)
    return unicos


def do_catalogo(ugs: list[dict], orgao: dict) -> list[str]:
    """Os hashes do catálogo cujo nome é de uma prefeitura ou Câmara com o nome da cidade."""
    cidade = _norm(orgao["municipio"])
    out = []
    for u in ugs:
        nome = _norm(u.get("nome") or "")
        h = (u.get("hash_id") or "").strip()
        if h in HASH_VAZIO or not re.search(rf"\b{re.escape(cidade)}$", nome):
            continue
        if _tipo(nome.replace("CAMARA MUNICIPAL DE PREFEITURA", "PREFEITURA")) == orgao["orgao"] and h not in out:
            out.append(h)
    return out


def sem_cadastro(info: dict) -> bool:
    return not (info.get("razaoSocial") or info.get("cidade"))


def pelo_nome(nome: str, orgao: dict) -> bool:
    """O nome da instituição ("Câmara Municipal de Aguiar") é deste órgão? Só o tipo e a cidade (sem UF)."""
    return _tipo(nome) == orgao["orgao"] and bool(re.search(rf"\b{re.escape(_norm(orgao['municipio']))}$", _norm(nome)))


def confere(info: dict, orgao: dict) -> bool:
    """O hash é deste órgão? Cidade e UF do cadastro e o tipo (prefeitura ou Câmara) pela razão social."""
    if not info or sem_cadastro(info):
        return False
    cidade, razao = _norm(info.get("cidade") or ""), info.get("razaoSocial") or ""
    if info.get("uf") and info["uf"].upper() != orgao["uf"]:
        return False
    # Alguns cadastros põem a razão social no campo da cidade ("Prefeitura Municipal de Caaporã", em Caaporã/PB):
    # vale a cidade no fim do texto.
    if cidade and not re.search(rf"(^|\bDE |\bDO |\bDA )({re.escape(_norm(orgao['municipio']))})$", cidade):
        return False
    if not cidade and _norm(orgao["municipio"]) not in _norm(razao):
        return False
    return _tipo(razao) == orgao["orgao"]


def meses_para_tras(hoje: date, n: int) -> list[tuple[int, int]]:
    ano, mes, out = hoje.year, hoje.month, []
    for _ in range(n):
        out.append((ano, mes))
        ano, mes = (ano - 1, 12) if mes == 1 else (ano, mes - 1)
    return out


def _num(v) -> float | None:
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _mandato(cargo: str, tipo: str, orgao: str) -> str | None:
    m = mandato(cargo)
    if m or "ELETIV" not in sem_acento(tipo):
        return m
    # Cargo eletivo com nome fora do padrão: na Câmara é vereador ("PRESIDENTE", "1º SECRETARIO").
    return "vereador" if orgao == "camara" else None


def do_outro_orgao(linhas: list[dict], orgao: str) -> bool:
    """A folha é da prefeitura e o órgão é a Câmara (ou o contrário)? Um site pode levar à folha do vizinho."""
    mands = {mandato(str(r.get("cargo") or "")) for r in linhas if "ELETIV" in sem_acento(str(r.get("tipoCargo")))}
    if orgao == "camara":
        return bool(mands & {"prefeito", "vice-prefeito"})
    return "vereador" in mands


class Folha:
    """Uma folha achada: o `db`, a instituição e o endereço para conferir no navegador."""

    def __init__(self, db: str, inst: int, fonte: str, consulta: str):
        self.db, self.inst, self.fonte, self.consulta = db, inst, fonte, consulta


def achar(p: Publicsoft, orgao: dict) -> list[Folha]:
    """As folhas possíveis do órgão, da mais certa (o próprio link) para a menos (o catálogo pelo nome)."""
    cands: list[tuple[str, str]] = []
    for t in _textos(orgao.get("link") or ""):
        cands += candidatos_no_texto(t)
    if not cands:   # o link é o site do órgão: procurar o portal nele e na página inicial
        for url in dict.fromkeys(u for u in (orgao.get("link"), orgao.get("site")) if u):
            html = p.pagina(url)
            for t in _textos(html):
                cands += candidatos_no_texto(t)
            if cands:
                break
    dbs_do_link = {v.split("|")[0] for t, v in cands if t in ("db", "cnpj")}
    folhas: list[tuple[int, Folha]] = []   # (0 = certa, 1 = só pelo nome, sem UF), na ordem em que apareceram
    hashes_vistos: set[str] = set()

    def por_hash(h: str, de_onde: str):
        if h in hashes_vistos or h in HASH_VAZIO:
            return
        hashes_vistos.add(h)
        info = p.info(h)
        certa = confere(info, orgao)
        if not certa and not sem_cadastro(info):
            return
        c = p.config(h)
        if not certa:   # cadastro vazio no portal: vale o CNPJ do link ou, por último, o nome da instituição
            nomes = [i.get("nome") or "" for i in c.get("instituicoes") or []]
            if c.get("db") and c["db"] in dbs_do_link:
                certa = True
            elif not any(pelo_nome(n, orgao) for n in nomes):
                return
            de_onde += "" if certa else " (cadastro vazio, conferido pelo nome)"
        # A instituição principal; se ela não tiver a folha no portal, outra da lista com o mesmo tipo de órgão.
        insts = [c] + [i for i in c.get("instituicoes") or [] if _tipo(i.get("nome") or "") == orgao["orgao"]]
        boa = next((i for i in insts if i.get("modo") == "api" and i.get("db")), None)
        if boa:
            f = Folha(boa["db"], int(boa.get("id_instituicao") or 1), FONTE.format(hash=h), f"{de_onde} {h}")
        elif c:
            links = f", links {c['links_externos']}" if c.get("links_externos") else ""
            f = Folha("", 0, FONTE.format(hash=h), f"modo {c.get('modo')}, {h}{links}")
        else:
            return
        folhas.append((0 if certa else 1, f))

    for tipo, valor in cands:
        if tipo == "db":
            db, inst = valor.split("|")
            fonte = f"{SITE}/sistemas/ContabilidadePublica/views/FolhaPagamento/folha.php?db={db},&idinst={inst}"
            folhas.append((0, Folha(db, int(inst), fonte, f"db {db}|{inst}")))
        elif tipo == "legado":
            codigo, slug = valor.split("|")
            h = p.legado(codigo, slug)
            if h:
                por_hash(h, f"legado {codigo}")
        elif tipo == "hash":
            por_hash(valor, "hash")
    if not [f for n, f in folhas if f.db and n == 0]:
        for h in do_catalogo(p.ugs(), orgao):
            por_hash(h, "catalogo")
    return [f for _, f in sorted(folhas, key=lambda x: x[0])]


def coletar(orgao: dict, meses: int, p: Publicsoft | None = None, hoje: date | None = None
            ) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    p = p or Publicsoft()
    hoje = hoje or date.today()
    folhas = achar(p, orgao)
    if not folhas:
        raise SemConsulta("órgão não achado no portal da Publicsoft (pelo link, pelo site ou no catálogo)")
    boas = [f for f in folhas if f.db]
    if not boas:
        raise SemConsulta(f"o órgão está no portal da Publicsoft, mas sem a folha ligada ({folhas[0].consulta})")
    # A primeira folha com algum mês publicado nos últimos VOLTA meses.
    escolhida, publicados, falha = None, [], None
    for f in boas:
        try:
            for ano, mes in meses_para_tras(hoje, VOLTA):
                linhas = p.folha(f.db, f.inst, ano, mes)
                if linhas:
                    if not do_outro_orgao(linhas, orgao["orgao"]):
                        publicados.append((ano, mes, linhas))
                    break
        except ConnectionError as e:   # tenta a próxima folha possível
            falha = e
            continue
        if publicados:
            escolhida = f
            break
    if not escolhida and falha:
        raise falha
    if not escolhida:
        raise SemConsulta(f"folha sem nenhum mês publicado nos últimos {VOLTA} meses ({boas[0].consulta})")
    ano, mes, _ = publicados[0]
    for a, m in meses_para_tras(date(ano, mes, 1), meses)[1:]:
        linhas = p.folha(escolhida.db, escolhida.inst, a, m)
        if linhas:
            publicados.append((a, m, linhas))
    out, cargos = [], set()
    coletado_em = date.today().isoformat()
    for a, m, linhas in publicados:
        for r in linhas:
            cargo = str(r.get("cargo") or "").strip()
            mand = _mandato(cargo, str(r.get("tipoCargo") or ""), orgao["orgao"])
            if not mand:
                continue
            cargos.add(cargo)
            bruto, desc = _num(r.get("totalVantagens")), _num(r.get("totalDescontos"))
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="publicsoft", mandato=mand,
                nome=str(r.get("nome") or "").strip(), cargo=cargo, competencia=f"{a}-{m:02d}", bruto=bruto,
                liquido=round(bruto - desc, 2) if bruto is not None and desc is not None else None,
                situacao=f"desligado em {r['dtDemissao']}" if r.get("dtDemissao") else "",
                fonte=escolhida.fonte, coletado_em=coletado_em))
    resumo = {"consulta": escolhida.consulta, "ultimo_mes": f"{ano}-{mes:02d}",
              "meses_publicados": len(publicados), "cargos": "; ".join(sorted(cargos))}
    return out, resumo
