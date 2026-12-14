"""O mapa: para cada prefeitura e Câmara, o link do PNTP para a remuneração nominal e a empresa que faz o portal.

A empresa sai do endereço (transparencia.betha.cloud é Betha, ":8079" é Fiorilli...). Quando o endereço é da própria
prefeitura (.gov.br) ou da Câmara (.leg.br), `--visitar` abre a página uma vez e procura a marca da empresa
("desenvolvido por", scripts e links para o site dela). Estudo que originou isto: docs/estudo-portais-folha/ (04/12/2026).
"""

from __future__ import annotations

import json
import re
import ssl
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from urllib.parse import urljoin, urlparse

from openpyxl import load_workbook

from ..cidades import RAIZ
from .comum import MUNICIPIOS, ORGAOS, PASTA_REF, UA, gravar_csv, ler_csv, sem_acento

CORRECOES = PASTA_REF / "correcoes.csv"  # trocas de link feitas à mão; sobrevivem a um mapa novo

ANO_PNTP = 2026
URL_PNTP = "https://cdn.atricon.org.br/2026/11/dados_pntp_{ano}.zip"
ZIP_PNTP = RAIZ / "data" / "raw" / "pntp" / "dados_pntp_{ano}.zip"
URL_IBGE = "https://servicodados.ibge.gov.br/api/v1/localidades/municipios?view=nivelado"
CRITERIO = "6.2 "  # Divulga a remuneração nominal de cada servidor/autoridade/Membro?
SITE = "1.1 "      # Possui sítio oficial próprio na internet?

# (empresa, trecho do endereço). O primeiro que casar vence.
EMPRESAS = [
    ("betha", r"betha\.cloud|\.betha\.com\.br"),
    ("ipm", r"\.atende\.net"),
    ("fiorilli", r":8079|fiorilli|/transparencia/versaojson|scpi"),
    ("e-publica", r"e-publica\.net|/epublica-portal"),
    ("elotech", r"elotech\.com\.br|eloweb\.net"),
    ("equiplano", r"equiplano"),
    ("portaltp", r"portaltp\.com\.br"),
    ("governo-transparente", r"governotransparente\.com\.br"),
    ("agili", r"agilicloud|agili\.com\.br"),
    ("megasoft", r"megasoft"),
    ("cr2", r"cr2\.co"),
    ("top-solutions-rn", r"topsolutionsrn"),
    ("inga-digital", r"ingadigital"),
    ("smarapd", r"smarapd"),
    ("govbr", r"govbr\.cloud|\.govbr\.com\.br"),
    ("abase", r"abase\.com\.br"),
    ("memory", r"memory\.com\.br"),
    ("siplan", r"siplanweb|siplan\.com\.br"),
    ("fator", r"fatorsistemas"),
    # Consulta "Remuneração dos Servidores" da Prefeitura de Curitiba no Meta4, atrás do SafeLine e do ICI Captcha.
    ("curitiba", r"transparencia\.curitiba\.pr\.gov\.br/meta4/"),
    # SIARH de São Luís (GIAP/Sisvetor, Oracle APEX 1618): captcha de imagem (SVG) na consulta "Cargos e Salários".
    ("saoluis", r"saoluis\.giap\.com\.br"),
    # Portal próprio da Prefeitura de Maricá (Laravel sobre o e-cidade).
    ("marica", r"transparencia\.marica\.rj\.gov\.br/e-cidade/"),
    # Portal da Núcleo Gov: acessoainformacao.<órgão>.<uf>.gov.br|leg.br/cidadao/transparencia/<módulo>. Antes só era
    # achado pela marca na página, e quem não respondeu à visita ficava como site próprio ou fora do ar.
    ("nucleogov", r"^acessoainformacao\.[^/]+/cidadao/transparencia/"),
    # Portal CCA Net / Fintel antigo (`transparencia.<cidade>.ccanet.com.br/transparencia`): ASP.NET + DataTables,
    # sem captcha; a folha nominal sai de `recursoshumanos/remuneracaonominalservidor/*`.
    ("ccanet", r"ccanet\.com\.br"),
    # Folha mensal de todos os municípios da PB nos dados abertos do Sagres/TCE-PB (ZIP por ano).
    ("sagres-pb", r"dados-abertos\.tce\.pb\.gov\.br|download\.tce\.pb\.gov\.br"),
    # Portal próprio da Prefeitura de Embu das Artes (SPA, consulta por nome com Cloudflare Turnstile).
    ("embu", r"portaldatransparencia\.cidadeembudasartes\.sp\.gov\.br"),
    # Portal próprio da Prefeitura de Ilhéus (ASP.NET/Gaia atrás do desafio interativo da Cloudflare).
    ("ilheus", r"transparencia\.ilheus\.ba\.gov\.br"),
]
# Marca na página (endereço final, domínios externos, "desenvolvido por", generator), para sites .gov.br/.leg.br.
ASSINATURAS = [
    ("nucleogov", r"nucleogov"), ("megasoft", r"megasoft"), ("assesi", r"assesi"),
    ("agape", r"agapesistemas|ágape"), ("sts", r"stsinformatica|sts informática"), ("3tecnos", r"3tecnos"),
    ("governo-transparente", r"governotransparente"), ("portal-facil", r"portalfacil"), ("speedgov", r"speedgov"),
    ("municipio-online", r"municipioonline"), ("publicsoft", r"publicsoft"), ("fator", r"fatorsistemas"),
    ("actcon", r"actcon"), ("elmar", r"elmartecnologia"), ("idata", r"idatasolucoes|idata soluções"),
    ("layout", r"layoutsistemas"), ("betha", r"betha\.cloud|betha\.com"), ("aspec", r"aspec\.com"),
    ("barco-digital", r"barcodigital"), ("fiorilli", r"fiorilli|:8079"), ("ipm", r"atende\.net"),
    ("elotech", r"elotech|eloweb"), ("cr2", r"cr2\.co|\bcr2\b"), ("equiplano", r"equiplano"),
    ("e-publica", r"e-publica"), ("interlegis", r"interlegis|plone"),
    # achadas nos sites próprios em 06/12/2026 (empresas com robô, que o mapa só via pelo domínio do portal)
    ("outra:siganet.net.br", r"siganet"), ("outra:solucoespublicas.com", r"solucoespublicas"),
    ("outra:softcam.com.br", r"softcam"), ("outra:tcgestaopublica.com.br", r"tcgestaopublica"),
    ("jp-sistemas", r"jpsistemasal"), ("outra:io.org.br", r"\bio\.org\.br|\bimap\.org\.br"),
]
# Sistemas que rodam no domínio da prefeitura e só se reconhecem pelos arquivos do próprio app (nomes com o hash da
# versão: mudam quando a empresa publica outra versão). O portal Angular da IMAP (API sai2.io.org.br) é o caso.
ASSINATURAS_APP = [
    ("outra:io.org.br", r"main\.f7e0280e19ae155d\.js|polyfills\.30538f9090ffc844\.js"),
]
NUVEM = r"drive\.google|docs\.google|dropbox|onedrive|sharepoint|1drv\.ms|imgur|prnt\.sc|youtube"
COMUNS = (r"google|gstatic|facebook|instagram|twitter|youtube|jquery|bootstrap|cloudflare|jsdelivr|unpkg|fontawesome"
          r"|gov\.br$|leg\.br$|w3\.org|whatsapp|linkedin|vlibras|cdnjs|fonts\.|atricon|amazonaws|datatables|userway")


def empresa_do_link(link: str | None) -> str:
    if not link:
        return "sem-link"
    u = link if re.match(r"https?://", link) else "http://" + link
    p = urlparse(u)
    host, caminho = p.netloc.lower(), p.path.lower()
    if re.search(NUVEM, host):
        return "print"
    for nome, rx in EMPRESAS:
        if re.search(rx, host + caminho):
            return nome
    h = host.split(":")[0]
    if h.endswith(".leg.br"):
        return "site-camara"
    if h.endswith(".gov.br") or re.fullmatch(r"[\d.]+", h):
        return "site-proprio"
    partes = h.split(".")
    n = 3 if len(partes) >= 3 and partes[-1] == "br" and len(partes[-2]) <= 3 else 2
    return "outra:" + ".".join(partes[-n:])


def _norm(s: str) -> str:
    return re.sub(r"[^A-Z0-9]+", " ", sem_acento(s).replace("D'", "D ").replace("'", " ")).strip()


def municipios() -> dict[tuple[str, str], tuple[int, str]]:
    if not MUNICIPIOS.exists():
        with urllib.request.urlopen(urllib.request.Request(URL_IBGE, headers={"User-Agent": UA}), timeout=60) as r:
            d = json.load(r)
        MUNICIPIOS.parent.mkdir(parents=True, exist_ok=True)
        MUNICIPIOS.write_text(json.dumps(
            [{"ibge": x["municipio-id"], "nome": x["municipio-nome"], "uf": x["UF-sigla"]} for x in d],
            ensure_ascii=False, indent=0))
    return {(x["uf"], _norm(x["nome"])): (x["ibge"], x["nome"]) for x in json.loads(MUNICIPIOS.read_text())}


# Nomes que o PNTP usa e o IBGE não (grafia antiga, nome popular): (uf, nome normalizado) -> nome do IBGE.
# Sem isto o órgão entra no mapa sem código IBGE, ao lado do mesmo órgão com código.
NOMES_ANTIGOS = {
    ("MG", "BARAO DE MONTE ALTO"): "Barão do Monte Alto",
    ("RN", "ARES"): "Arez",
    ("RN", "BOA SAUDE"): "Januário Cicco",
    ("RR", "SAO LUIZ"): "São Luiz do Anauá",
    ("SE", "GRACHO CARDOSO"): "Graccho Cardoso",
}


def codigo_ibge(ibge: dict, uf: str, cidade: str) -> tuple[int | None, str]:
    """(código, nome do IBGE) de uma cidade escrita como o PNTP escreve; (None, cidade) se não achar."""
    n = _norm(cidade)
    n = _norm(NOMES_ANTIGOS.get((uf, n), cidade))
    return ibge.get((uf, n), (None, cidade))


def _tipo_e_cidade(nome: str) -> tuple[str | None, str | None]:
    m = re.match(r"(?i)\s*(prefeitura|c[aâ]mara)\s+(municipal\s+)?(de|do|da|dos|das)\s+(.+)$", nome)
    if not m:
        return None, None
    return ("prefeitura" if m.group(1).lower().startswith("pref") else "camara"), m.group(4).strip()


def _links(*celulas) -> list[str]:
    """Os links de uma célula do PNTP. A vírgula só separa links quando vem antes de outro link ou de espaço:
    `folha.php?db=X,&idinst=1` (Publicsoft) é um link só. `ttps://` (o "h" perdido na digitação) vira `https://`."""
    out = []
    for c in celulas:
        if c:
            for x in re.split(r"[\s;]+|,(?=\s*(?:h?ttps?://|www\.)|\s)", str(c)):
                x = x.strip().rstrip(",")
                if x:
                    out.append(re.sub(r"^ttp(s?)://", r"http\1://", x))
    return out


def baixar_pntp(ano: int = ANO_PNTP):
    z = ZIP_PNTP.with_name(ZIP_PNTP.name.format(ano=ano))
    if not z.exists():
        z.parent.mkdir(parents=True, exist_ok=True)
        print("baixando", URL_PNTP.format(ano=ano), "(~300 MB)")
        req = urllib.request.Request(URL_PNTP.format(ano=ano), headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=900) as r, z.open("wb") as f:
            while bloco := r.read(1 << 20):
                f.write(bloco)
    return z


def ler_pntp(ano: int = ANO_PNTP, ufs: set[str] | None = None) -> dict[int, dict]:
    """Uma entrada por órgão municipal (entidade do PNTP) com as respostas do 6.2 e o site do 1.1."""
    orgaos: dict[int, dict] = {}
    with zipfile.ZipFile(baixar_pntp(ano)) as z:
        nomes = sorted(n for n in z.namelist() if re.search(r"respostas_[A-Z]{2}_\d{4}\.xlsx$", n))
        for n in nomes:
            uf = re.search(r"respostas_([A-Z]{2})_", n).group(1)
            if ufs and uf not in ufs:
                continue
            wb = load_workbook(BytesIO(z.read(n)), read_only=True)
            linhas = wb.active.iter_rows(values_only=True)
            col = {k: i for i, k in enumerate(next(linhas))}
            for r in linhas:
                crit = str(r[col["criterio_texto"]] or "")
                if r[col["esfera"]] != "Municipal" or not crit.startswith((CRITERIO, SITE)):
                    continue
                eid = int(r[col["entidade_id"]])
                o = orgaos.setdefault(eid, {"entidade_id": eid, "nome": r[col["nome"]], "uf": r[col["uf"]],
                                            "itens": {}, "site": None})
                links = _links(r[col["links_avaliacao"]], r[col["links_final"]], r[col["links_validacao"]],
                               r[col["links_revisao"]])
                if crit.startswith(SITE):
                    o["site"] = o["site"] or (links[0] if links else None)
                else:
                    o["itens"][r[col["item_avaliacao"]]] = (r[col["resposta_final"]], links)
            wb.close()
            print(f"{uf}: {sum(1 for o in orgaos.values() if o['uf'] == uf)} órgãos", flush=True)
    return orgaos


def montar(ano: int = ANO_PNTP, ufs: set[str] | None = None) -> list[dict]:
    ibge = municipios()
    saida = []
    for o in ler_pntp(ano, ufs).values():
        tipo, cidade = _tipo_e_cidade(str(o["nome"]))
        if not tipo:
            continue  # consórcios, autarquias, estatais
        cod, nome_ibge = codigo_ibge(ibge, o["uf"], cidade)
        disp = o["itens"].get("Disponibilidade", (None, []))
        grav = o["itens"].get("Gravação de Relatórios", (None, []))
        candidatos = disp[1] + [x for _, ls in o["itens"].values() for x in ls]
        link, empresa = None, "sem-link"
        for c in candidatos:
            e = empresa_do_link(c)
            if e not in ("sem-link", "print"):
                link, empresa = c, e
                if not e.startswith(("site-", "outra:")):
                    break  # empresa conhecida vence um site próprio citado antes
        saida.append({"ibge": cod, "uf": o["uf"], "municipio": nome_ibge, "orgao": tipo,
                      "entidade_pntp": o["entidade_id"], "publica": disp[0], "exporta": grav[0],
                      "empresa": empresa, "como": "endereço", "link": link, "site": o["site"]})
    return juntar_repetidos(saida)


def juntar_repetidos(orgaos: list[dict]) -> list[dict]:
    """Um órgão por (código IBGE, órgão): o PNTP às vezes avalia o mesmo órgão duas vezes, com nomes diferentes da
    cidade. Fica o que tem link de empresa conhecida; depois, o que tem algum link; empate, o primeiro."""
    def peso(o):
        e = o["empresa"]
        return 2 if not e.startswith(("site-", "outra:", "sem-link", "print")) else 1 if o["link"] else 0
    saida, pos = [], {}
    for o in orgaos:
        k = (str(o["ibge"]), o["orgao"]) if o["ibge"] else None
        if k is None or k not in pos:
            if k:
                pos[k] = len(saida)
            saida.append(o)
        elif peso(o) > peso(saida[pos[k]]):
            saida[pos[k]] = o
    return saida


_CTX = ssl.create_default_context()
_CTX.check_hostname, _CTX.verify_mode = False, ssl.CERT_NONE


def _marca(html: str, final: str) -> str | None:
    """A empresa pela marca da página: o endereço final, os domínios de fora (scripts, links, iframes), o
    "desenvolvido por" e o meta generator. None se nenhuma assinatura casar."""
    externos = set()
    for x in re.findall(r'(?:src|href|action)\s*=\s*["\'](https?://[^"\'/]+)', html, re.I):
        h = urlparse(x).netloc.lower().split(":")[0]
        if h and not re.search(COMUNS, h):
            externos.add(h)
    texto = re.sub(r"<[^>]+>", " ", html)
    dev = re.findall(r"(?i)(?:desenvolvid[oa]|mantid[oa]|powered)\s+(?:por|pela|pelo|by)\s*:?\s*([^\n<|]{2,50})", texto)
    gen = re.findall(r'<meta[^>]+name=["\']generator["\'][^>]+content=["\']([^"\']+)', html, re.I)
    alvo = " ".join([final, *externos, *dev, *gen]).lower()
    for nome, rx in ASSINATURAS:
        if re.search(rx, alvo):
            return nome
    for nome, rx in ASSINATURAS_APP:
        if re.search(rx, html):
            return nome
    return None


# Texto ou endereço de um link que leva à folha. "servidores" sozinho também vale: muitos menus só dizem isso.
_FOLHA = re.compile(r"folha|remunera|holerite|contracheque|subs[ií]dio|servidores|pessoal|recursos.?humanos", re.I)
_NAO_FOLHA = re.compile(r"\.(pdf|jpe?g|png|docx?|xlsx?|zip|rar)(\?|$)|^(mailto|tel|javascript):|facebook|instagram|"
                        r"youtube|whatsapp|portaldatransparencia\.gov\.br|\.jus\.br|tce\.|tcm\.", re.I)


def _links_da_folha(html: str, base: str) -> list[str]:
    """Os links da página que levam à folha: os iframes primeiro (a folha de outra empresa costuma vir numa moldura),
    depois os links com "folha", "remuneração", "servidores"... no texto ou no endereço, os que mudam de domínio antes."""
    host = urlparse(base).netloc.lower()
    vistos, molduras, links = {base}, [], []
    for s in re.findall(r'<i?frame[^>]+src\s*=\s*["\']([^"\']+)', html, re.I):
        u = urljoin(base, s.strip())
        if u.startswith("http") and u not in vistos and not _NAO_FOLHA.search(u):
            vistos.add(u)
            molduras.append(u)
    for m in re.finditer(r"<a\b([^>]*)>(.*?)</a>", html, re.I | re.S):
        h = re.search(r'href\s*=\s*["\']([^"\']+)["\']', m.group(1), re.I)
        if not h or h.group(1).startswith("#") and not h.group(1).startswith(("#/", "#!")):
            continue
        u = urljoin(base, h.group(1).strip().replace("&amp;", "&"))
        texto = re.sub(r"<[^>]+>", " ", m.group(2)) + " " + m.group(1)
        if u in vistos or not u.startswith("http") or _NAO_FOLHA.search(u) or not _FOLHA.search(texto + " " + u):
            continue
        vistos.add(u)
        fora = urlparse(u).netloc.lower() != host
        forte = bool(re.search(r"folha|remunera|holerite|contracheque|subs[ií]dio", texto + " " + u, re.I))
        links.append((-(2 * fora + forte), len(links), u))
    return molduras + [u for _, _, u in sorted(links)]


def _onde(html: str, final: str, empresa: str) -> str:
    """O endereço do portal da empresa citado na página (moldura ou link), senão a própria página."""
    for x in re.findall(r'(?:src|href)\s*=\s*["\'](https?://[^"\']+)', html, re.I):
        x = x.replace("&amp;", "&")
        if empresa_do_link(x) == empresa and not _NAO_FOLHA.search(x):
            return x
    return final


def _abrir(u: str, timeout: int = 20) -> tuple[str, str]:
    req = urllib.request.Request(u, headers={"User-Agent": UA, "Accept-Language": "pt-BR"})
    with urllib.request.urlopen(req, timeout=timeout, context=_CTX) as r:
        return r.read(800_000).decode("utf-8", "replace"), r.url


def assinatura_da_folha(link: str, pedidos: int = 3) -> tuple[str | None, str | None]:
    """Abre a página (sem rodar JS) e, se ela não tiver marca de empresa, segue os links da folha (até `pedidos`
    páginas ao todo). Devolve (empresa, endereço onde a achou) — a empresa pela marca ou pelo endereço do portal para
    onde o link da folha leva (uma empresa conhecida ou "outra:<domínio>") —, ("fora-do-ar", None) ou (None, None)."""
    u = link if re.match(r"https?://", link) else "http://" + link
    try:
        html, final = _abrir(u)
    except Exception:  # noqa: BLE001  (qualquer falha de rede = fora do ar para esta visita)
        return "fora-do-ar", None
    if m := _marca(html, final):
        return m, _onde(html, final, m)
    for prox in _links_da_folha(html, final)[:max(0, pedidos - 1)]:
        e = empresa_do_link(prox)
        if e not in ("site-proprio", "site-camara", "print", "sem-link"):
            return e, prox  # a folha está no portal de uma empresa (conhecida ou "outra:<domínio>")
        try:
            h2, f2 = _abrir(prox)
        except Exception:  # noqa: BLE001
            continue
        if m := _marca(h2, f2):
            return m, _onde(h2, f2, m)
    return None, None


def _assinatura(link: str) -> str | None:
    """Abre a página uma vez (sem rodar JS) e devolve a empresa pela marca dela, "fora-do-ar" ou None."""
    u = link if re.match(r"https?://", link) else "http://" + link
    try:
        html, final = _abrir(u, timeout=25)
    except Exception:  # noqa: BLE001  (qualquer falha de rede = fora do ar para esta visita)
        return "fora-do-ar"
    return _marca(html, final)


def visitar(orgaos: list[dict], paralelo: int = 12) -> None:
    alvo = [o for o in orgaos if o["empresa"] in ("site-proprio", "site-camara") and o["link"]]
    print("visitando", len(alvo), "páginas de site próprio")
    # Um site que não respondeu agora mas foi identificado num mapa anterior fica com a empresa de antes: muitos
    # portais (Goiás, sobretudo) recusam visitas seguidas ou de fora do Brasil e a resposta varia de um dia para outro.
    antes = {(o["uf"], o["ibge"], o["orgao"]): o for o in ler_csv(ORGAOS) if o.get("como") == "assinatura"}
    with ThreadPoolExecutor(paralelo) as ex:
        for o, (e, onde) in zip(alvo, ex.map(lambda o: assinatura_da_folha(o["link"]), alvo)):
            if e == "fora-do-ar" and (a := antes.get((o["uf"], str(o["ibge"]), o["orgao"]))):
                o["empresa"], o["como"] = a["empresa"], "assinatura"
            elif e:
                o["empresa"], o["como"] = e, "assinatura" if e != "fora-do-ar" else "visita"
                # a marca achada no portal de outra empresa (o link da folha saiu do site): o robô precisa desse endereço
                if onde and urlparse(onde).netloc.lower() != urlparse(o["link"]).netloc.lower():
                    o["link"] = onde


CAMPOS = ["ibge", "uf", "municipio", "orgao", "entidade_pntp", "publica", "exporta", "empresa", "como", "link", "site"]


def aplicar_correcoes(orgaos: list[dict], caminho=CORRECOES, ufs: set[str] | None = None) -> int:
    """Troca empresa e link dos órgãos listados em correcoes.csv (ibge + orgao). Devolve quantos trocou ou acrescentou.

    Um órgão da lista que não está no mapa (o PNTP não o avaliou, e o portal foi achado à mão) entra no mapa, desde
    que a UF dele esteja sendo montada agora (`ufs`; None = todas)."""
    if not caminho.exists():
        return 0
    # sem código IBGE a chave ("", órgão) casaria com todo órgão sem código do país; correção assim não vale
    trocas = {(str(c["ibge"]), c["orgao"]): c for c in ler_csv(caminho) if str(c["ibge"]).strip()}
    n = 0
    vistos = set()
    for o in orgaos:
        k = (str(o["ibge"]), o["orgao"])
        vistos.add(k)
        c = trocas.get(k)
        if c:
            o["empresa"], o["link"], o["como"] = c["empresa"], c["link"], "correção"
            n += 1
    for k, c in trocas.items():
        if k not in vistos and (not ufs or c["uf"] in ufs):
            orgaos.append({"ibge": c["ibge"], "uf": c["uf"], "municipio": c["municipio"], "orgao": c["orgao"],
                           "entidade_pntp": "", "publica": "", "exporta": "", "empresa": c["empresa"],
                           "como": "correção", "link": c["link"], "site": ""})
            n += 1
    return n


def main(ano: int = ANO_PNTP, ufs: set[str] | None = None, visitar_sites: bool = False) -> None:
    orgaos = montar(ano, ufs)
    if visitar_sites:
        visitar(orgaos)
    aplicar_correcoes(orgaos, ufs=ufs)
    if ufs:  # mantém os outros estados de um mapa anterior
        orgaos += [o for o in ler_csv(ORGAOS) if o["uf"] not in ufs]
    orgaos.sort(key=lambda o: (o["uf"], o["municipio"] or "", o["orgao"]))
    gravar_csv(ORGAOS, orgaos, CAMPOS)
    from collections import Counter
    print(f"{len(orgaos)} órgãos em {ORGAOS.relative_to(RAIZ)}")
    for e, n in Counter(o["empresa"] for o in orgaos).most_common(15):
        print(f"  {e:28s} {n}")
