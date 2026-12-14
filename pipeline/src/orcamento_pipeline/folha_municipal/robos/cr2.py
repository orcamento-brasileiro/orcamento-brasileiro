"""Robô da CR2 (www.portalcr2.com.br): o portal não tem a folha, só aponta para o sistema de folha de outra empresa.

Como funciona, sem captcha nem login:
1. O portal da CR2 é feito no Bubble e a API de dados do Bubble é aberta (`/api/1.1/obj/<tipo>`). O link do PNTP
   termina no "slug" do módulo (ex.: `/relacao-remuneracao/relacao-nominal-remuneracao-cm-santarem`).
2. O módulo tem os links da folha em `relacao_nominal_remuneracao` (um por ano, campo `linkRNR`) e em
   `modulo_link_externo` / `link_externo` (campo `linkExterno`). Esses links levam a outra empresa.
3. O robô tenta os links do mais novo para o mais velho e lê a folha no destino. Destinos com leitor:
   - Layout Sistemas (transparencia.layoutsistemas.com.br): API JSON em apitransparencia.layoutsistemas.com.br;
     `cargos/` lista os cargos de cada mês e `resumoservidores/?cargo=<código>` traz as pessoas do cargo.
   - RPM Soluções (rpmsolucoes.com.br, folha.rpmsolucoes.com.br): API JSON em folha.rpmsolucoes.com.br/api/transparencia;
     `filtros` lista os cargos do mês e `servidores?cargoId=` traz as pessoas.
   - Governo Transparente (folha.governotransparente.com.br): página HTML; `.../funcionariosresumo/AAAAMM?tipo_cargo=<n>`
     traz a tabela só do cargo.
   - Betha (transparencia.betha.cloud): usa o cliente do robô da Betha.
   - Destinos de empresas que já têm robô próprio (Fiorilli, GP, Rede Municipal...): o link vai para o robô dela,
     achado pela empresa que o mapa dá ao link (`mapa.empresa_do_link`).
   Os outros destinos viram `sem-consulta` com o nome do site, para um robô futuro.
4. Sites WordPress da CR2 (`<cidade>.cr2.site`, `<cidade>.cr2site.com`, empresas "outra:cr2.site" e
   "outra:cr2site.com" no mapa): a página "Despesas com Pessoal" ou "Folhas de Pagamento" só tem o link da folha
   (para a página da CR2 acima ou direto para outra empresa). O robô lê os links da página e segue como acima.

Só os cargos de mandato (prefeito, vice, vereador) são pedidos ao destino. A coluna de CPF nunca é lida.
"""

from __future__ import annotations

import html as htmllib
import json
import re
import urllib.parse
from datetime import date

from ..comum import Http, Linha, SemConsulta, sem_acento
from ..comum import mandato as _mandato_comum

# "outra:rpmsolucoes.com.br": órgãos cujo link do PNTP já é a folha da RPM (sem a página da CR2 no meio).
# "outra:cr2.site" e "outra:cr2site.com": os sites WordPress que a CR2 faz para as prefeituras e Câmaras.
SITES_CR2 = ("outra:cr2.site", "outra:cr2site.com",
             # 05/12/2026: os mesmos sites WordPress da CR2 em outros domínios dela
             "outra:cr2.online", "outra:cr2transparencia.com.br", "outra:cr2.net.br", "outra:cr2.dev.br")
EMPRESAS = ("cr2", "outra:rpmsolucoes.com.br") + SITES_CR2
CR2 = "https://www.portalcr2.com.br/api/1.1/obj"
LAYOUT = "https://apitransparencia.layoutsistemas.com.br/api"
LAYOUT_SITE = "https://transparencia.layoutsistemas.com.br/servidores/resumo?codigo_entidade={codigo}"
RPM = "https://folha.rpmsolucoes.com.br/api/transparencia"
RPM_SITE = "https://folha.rpmsolucoes.com.br/transparencia?cnpj={cnpj}"
GT = "https://folha.governotransparente.com.br"
GT_NINGUEM = "ZZQXWNINGUEM"
MESES = {sem_acento(m): i for i, m in enumerate(
    ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
     "novembro", "dezembro"], 1)}


# Muitos sistemas põem um código antes do cargo: "51-VEREADOR", "PMA-PREFEITO -PREFEITO MUNICIPAL",
# "PMA-VICE-PREF-VICE-PREFEITO". O comum.mandato só olha o começo, então tiramos códigos curtos (até 5 letras ou
# números seguidos de hífen) até achar o mandato. Palavras como AUX, SEC ou SUB não são código ("AUX-VEREADOR" e
# "SUB-PREFEITO", nomeado, não são eleitos).
_CODIGO = re.compile(r"^\s*([A-Z0-9]{1,5})\s*[-–.]\s*")
_NAO_E_CODIGO = {"AUX", "ASS", "ASSES", "ASSIS", "SEC", "CHEFE", "CHEF", "DIR", "MOT", "GAB", "COORD", "ADJ", "AG", "SUB", "EX"}


def mandato(cargo: str) -> str | None:
    c = sem_acento(cargo or "")
    for _ in range(5):
        m = _mandato_comum(c)
        if m:
            return m
        k = _CODIGO.match(c)
        if not k or k.group(1) in _NAO_E_CODIGO:
            return None
        c = c[k.end():]
    return None


def _json(http: Http, url: str):
    st, corpo = http.chamar(url)
    if st != 200:
        raise ConnectionError(f"{url}: {st} {corpo[:120]!r}")
    return json.loads(corpo or b"null")


def _q(**kw) -> str:
    return urllib.parse.urlencode(kw)


def _num(v) -> float | None:
    if v is None or v == "" or v == "-":
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).replace("R$", "").replace("\xa0", "").strip()
    s = s.replace(".", "").replace(",", ".") if "," in s else s
    try:
        return float(s)
    except ValueError:
        return None


# --- 1. a página da CR2 → os links da folha ---

def _obj(http: Http, tipo: str, chave: str, valor: str) -> list[dict]:
    cons = json.dumps([{"key": chave, "constraint_type": "equals", "value": valor}])
    return (_json(http, f"{CR2}/{tipo}?limit=100&constraints={urllib.parse.quote(cons)}") or {}) \
        .get("response", {}).get("results", [])


def _limpar(link: str) -> str:
    link = (link or "").strip()
    if link and not re.match(r"https?://", link):
        link = "https://" + link
    return link


def destinos(http: Http, link: str) -> list[str]:
    """Os links da folha que a página da CR2 mostra, do ano mais novo para o mais velho."""
    m = re.search(r"portalcr2\.com\.br/[^/]+/([^/?#]+)", link or "")
    if not m:
        raise SemConsulta(f"link fora do portal CR2: {link}")
    mods = _obj(http, "modulo", "Slug", m.group(1))
    if not mods:
        raise SemConsulta(f"página da CR2 não existe mais: {link}")
    mod = mods[0]["_id"]
    achados = []  # (ano, data de mudança, link)
    for tipo, campo, apagado in [("relacao_nominal_remuneracao", "linkRNR", "deletado"),
                                 ("modulo_link_externo", "linkExterno", "deletado"),
                                 ("link_externo", "linkExterno", "deletado1")]:
        for r in _obj(http, tipo, "modulo", mod):
            u = _limpar(r.get(campo))
            if u and not r.get(apagado):
                achados.append((str(r.get("ano") or ""), r.get("Modified Date") or "", u))
    achados.sort(reverse=True)
    vistos, out = set(), []
    for _, _, u in achados:
        if u not in vistos:
            vistos.add(u)
            out.append(u)
    return out


def _host(link: str) -> str:
    return (urllib.parse.urlsplit(link).hostname or "").lower().removeprefix("www.")


# --- 2. os leitores de cada destino; cada um devolve (registros, meses publicados, fonte) ---
# registro: {"nome", "cargo", "competencia" (AAAA-MM), "bruto", "liquido", "situacao"}


def _nome_orgao(o: dict) -> str:
    return ("CAMARA MUNICIPAL DE " if o["orgao"] == "camara" else "PREFEITURA MUNICIPAL DE ") + sem_acento(o["municipio"])


def layout(http: Http, link: str, orgao: dict, meses: int):
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(link).query)
    codigo = (q.get("codigo_entidade") or [""])[0].strip()
    if codigo:
        ents = _json(http, f"{LAYOUT}/entidades/?{_q(codigo=codigo)}")["results"]
    else:  # link sem a entidade: procura pelo nome do órgão
        alvo = _nome_orgao(orgao)
        ents = [e for e in _json(http, f"{LAYOUT}/entidades/?page_size=5000")["results"]
                if e.get("uf") == orgao["uf"] and re.sub(r"\s+", " ", sem_acento(e["descricao"])).strip() == alvo]
    if len(ents) != 1:
        raise SemConsulta(f"Layout: entidade não achada ({codigo or _nome_orgao(orgao)})")
    ent = ents[0]
    publicados = []  # (ano, mês, id da transparência)
    for ex in sorted(_json(http, f"{LAYOUT}/exercicios/?{_q(entidade=ent['id'])}")["results"],
                     key=lambda e: -int(e["ano"])):
        for t in _json(http, f"{LAYOUT}/transparencias/?{_q(entidade=ent['id'], exercicio=ex['ano'])}")["results"]:
            m = re.match(r"\s*(\S+)\s*/\s*(\d{4})", t.get("competencia_display") or "")
            if t.get("tipo") == 1 and t.get("ativo", True) and m and sem_acento(m.group(1)) in MESES:
                publicados.append((int(m.group(2)), MESES[sem_acento(m.group(1))], t["id"]))
        if len({(a, b) for a, b, _ in publicados}) >= meses:
            break
    por_mes = {}
    for a, b, tid in sorted(publicados, reverse=True):
        por_mes.setdefault((a, b), tid)  # um "Normal" por mês
    regs = []
    for (ano, mes), tid in sorted(por_mes.items(), reverse=True)[:meses]:
        cargos = _json(http, f"{LAYOUT}/cargos/?{_q(entidade=ent['id'], transparencia=tid, page_size=5000)}")["results"]
        pedidos = [({"cargo": c["codigo"]}, c["descricao"]) for c in cargos if mandato(c.get("descricao") or "")]
        if not pedidos:
            # A lista de cargos pode não ter os de mandato, que estão na folha (Prefeitura de Itaituba/PA, 14/12/2026:
            # "PREFEITO MUNICIPAL" e "VICE PREFEITO", vínculo AGENTE POLITICO, fora dos 178 cargos). Então busca pelo
            # texto (`search` procura em nome, cargo e lotação) e fica só com quem tem cargo de mandato.
            pedidos = [({"search": t}, "") for t in ("PREFEIT", "VEREAD")]
        vistos = set()
        for ped, descricao in pedidos:
            url = f"{LAYOUT}/resumoservidores/?{_q(entidade=ent['id'], transparencia=tid, **ped, page=1, page_size=200)}"
            while url:
                r = _json(http, url)
                for p in r["results"]:
                    if "search" in ped and not mandato(p.get("cargo") or ""):
                        continue
                    if p.get("id") is not None and p["id"] in vistos:
                        continue
                    vistos.add(p.get("id"))
                    regs.append({"nome": p.get("nome"), "cargo": p.get("cargo") or descricao,
                                 "competencia": f"{ano}-{mes:02d}", "bruto": _num(p.get("total_proventos")),
                                 "liquido": _num(p.get("liquido")), "situacao": p.get("situacao_funcional") or ""})
                url = r.get("next")
    return regs, len(por_mes), LAYOUT_SITE.format(codigo=ent["codigo"])


def rpm(http: Http, link: str, orgao: dict, meses: int):
    q = {k.lower(): v for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(link).query).items()}
    cnpj = re.sub(r"\D", "", (q.get("idcnpj") or q.get("cnpj") or [""])[0])
    if len(cnpj) != 14:
        raise SemConsulta(f"RPM: link sem CNPJ ({link})")
    comps = _json(http, f"{RPM}/competencias?{_q(cnpj=cnpj)}") or []
    todos = set()
    for c in comps:
        m = re.fullmatch(r"(\d{1,2})/(\d{4})", c.get("competencia") or "")
        if c.get("tipo") == "Folha normal" and m:
            todos.add((int(m.group(2)), int(m.group(1))))
    regs = []
    for ano, mes in sorted(todos, reverse=True)[:meses]:
        comp = f"{mes:02d}/{ano}"
        filtros = _json(http, f"{RPM}/filtros?{_q(cnpj=cnpj, competencia=comp)}") or {}
        for c in filtros.get("cargos") or []:
            if not mandato(c.get("descricao") or ""):
                continue
            pagina = 0
            while True:
                r = _json(http, f"{RPM}/servidores?" + _q(cnpj=cnpj, competencia=comp, page=pagina, size=100,
                                                         tipoFolha="Folha normal", cargoId=c["id"]))
                for p in r.get("content") or []:
                    regs.append({"nome": p.get("nome"), "cargo": p.get("cargo") or c["descricao"],
                                 "competencia": f"{ano}-{mes:02d}", "bruto": _num(p.get("totalVantagens")),
                                 "liquido": _num(p.get("valorLiquido")),
                                 "situacao": "desligado" if p.get("demissao") else ""})
                pagina += 1
                if pagina >= (r.get("totalPages") or 0):
                    break
    return regs, len(todos), RPM_SITE.format(cnpj=cnpj)


def _texto(h: str) -> str:
    return re.sub(r"\s+", " ", htmllib.unescape(re.sub(r"<[^>]+>", " ", h))).strip()


def _gt_pagina(http: Http, url: str) -> str:
    st, corpo = http.chamar(url, cabecalhos={"Accept": "text/html"})
    if st != 200:
        raise ConnectionError(f"{url}: {st}")
    return re.sub(r"<!--.*?-->", "", corpo.decode("utf-8", "replace"), flags=re.S)


def _gt_linhas(h: str) -> list[dict]:
    """As linhas da tabela: {coluna: texto}. As colunas vêm do cabeçalho; a de CPF é descartada."""
    cab = re.search(r"<thead.*?</thead>", h, re.S)
    nomes = [_texto(x) for x in re.findall(r"<th[^>]*>(.*?)</th>", cab.group(0), re.S)] if cab else []
    if nomes and not nomes[0]:
        nomes = nomes[1:]  # a coluna do "+" (detalhes)
    out = []
    for pedaco in h.split('<td class="details-control">')[1:]:
        resto = pedaco.split("</td>", 1)[1] if "</td>" in pedaco else ""
        resto = resto.split("</tr>", 1)[0]
        cel = [_texto(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", resto, re.S)]
        out.append({n: v for n, v in zip(nomes, cel) if "CPF" not in sem_acento(n)})
    return out


def _col(linha: dict, *rx: str) -> str:
    for r in rx:
        for k, v in linha.items():
            if re.search(r, sem_acento(k)):
                return v
    return ""


def governo_transparente(http: Http, link: str, orgao: dict, meses: int):
    m = re.search(r"governotransparente\.com\.br/(\d+)(?:/(\w+))?", link)
    if not m:
        raise SemConsulta(f"Governo Transparente: link sem o código do órgão ({link})")
    base = f"{GT}/{m.group(1)}/{m.group(2) or 'foff'}/listar-por/funcionariosresumo"
    # Sem filtro a página traz todos os servidores (21 MB em Macapá); um nome que não existe deixa só o formulário,
    # com a lista de cargos e os links dos meses.
    vazio = "?" + _q(nome=GT_NINGUEM)
    h = _gt_pagina(http, base + vazio)  # sem mês: abre no mês mais novo
    sel = re.search(r'<select[^>]*name="tipo_cargo".*?</select>', h, re.S)
    cargos = {v: _texto(t) for v, t in re.findall(r'<option\s+value="(\d+)">(.*?)</option>', sel.group(0), re.S)} \
        if sel else {}
    if not sel or not re.search(r"<thead", h):
        raise SemConsulta(f"Governo Transparente: página sem a tabela de funcionários ({base})")

    def meses_da(pag: str) -> set[tuple[int, int]]:
        return {(int(a), int(b)) for a, b in re.findall(r"funcionariosresumo/(\d{4})(\d{2})\b", pag) if 1 <= int(b) <= 12}

    # A página lista os meses do ano aberto e um link (AAAA01) para cada ano; os meses de outro ano só aparecem
    # abrindo a página dele.
    achados = meses_da(h)
    anos = sorted({a for a, _ in achados}, reverse=True)
    todos = {x for x in achados if anos and x[0] == anos[0]}
    for ano in anos[1:]:
        if len(todos) >= meses:
            break
        todos |= {x for x in meses_da(_gt_pagina(http, f"{base}/{ano}01{vazio}")) if x[0] == ano}
    regs = []
    eleitos = {v: t for v, t in cargos.items() if mandato(t)}
    for ano, mes in sorted(todos, reverse=True)[:meses]:
        for v in eleitos:
            url = f"{base}/{ano}{mes:02d}"
            for li in _gt_linhas(_gt_pagina(http, f"{url}?{_q(tipo_cargo=v)}")):
                cargo = re.sub(r"^\d+\s*-\s*", "", _col(li, r"^CARGO"))
                regs.append({"nome": _col(li, r"^NOME"), "cargo": cargo, "competencia": f"{ano}-{mes:02d}",
                             "bruto": _num(_col(li, r"BRUTA", r"PROVENTOS")),
                             "liquido": _num(_col(li, r"^LIQUID")), "situacao": _col(li, r"^SITUA"), "fonte": url})
    return regs, len(todos), base


def betha_(http: Http, link: str, orgao: dict, meses: int):
    """Usa o cliente do robô da Betha, mas com o `mandato` daqui (a Betha também tem "51-VEREADOR")."""
    from . import betha
    b = betha.Betha()
    portal, do_link = betha.ler_link(link)
    consulta, c = b.achar_consulta(portal, do_link)
    todos = sorted((m for m in (betha._mes(x) for x in b.valores(portal, consulta, c["competencia"])) if m),
                   reverse=True)[:meses]
    cargos = [x for x in b.valores(portal, consulta, c["cargo"]) if mandato(x)]
    regs = []
    for ano, mes in todos if cargos else []:
        for r in b.linhas(portal, consulta, {c["competencia"]: [f"{mes:02d}/{ano}"], c["cargo"]: cargos}):
            regs.append({"nome": r.get(c["nome"]) if c["nome"] else "", "cargo": str(r.get(c["cargo"]) or ""),
                         "competencia": f"{ano}-{mes:02d}", "bruto": betha._num(r.get(c["bruto"])),
                         "liquido": betha._num(r.get(c["liquido"])) if c["liquido"] else None,
                         "situacao": r.get(c["situacao"]) if c["situacao"] else ""})
    return regs, len(todos), betha.PORTAL.format(portal=portal, consulta=consulta)


LEITORES = [  # (trecho do endereço, leitor)
    ("layoutsistemas.com.br", layout),
    ("rpmsolucoes.com.br", rpm),
    ("governotransparente.com.br", governo_transparente),
]


_ROBOS: dict | None = None


def _outro_robo(link: str):
    """O módulo do robô da empresa do link, se houver (nunca o próprio cr2)."""
    global _ROBOS
    from ..mapa import empresa_do_link
    from . import carregar
    if _ROBOS is None:
        _ROBOS = {e: m for nome, m in carregar().items() if nome != "cr2" for e in getattr(m, "EMPRESAS", ())}
    e = empresa_do_link(link)
    if "ACESSOINDIVIDUAL=LNKSERVIDORES" in link.upper():  # a consulta de servidores do portal da Fiorilli (SCPI)
        e = "fiorilli"
    return _ROBOS.get(e)


def _leitor(link: str):
    h = _host(link)
    for trecho, f in LEITORES:
        if h.endswith(trecho):
            return f
    if h == "transparencia.betha.cloud":
        return betha_
    if "portalcr2.com.br" in h:
        return None
    return _outro_robo(link)


_FORA = re.compile(r"cr2\.site|cr2site\.com|cr2\.co\b|cr2transparencia|facebook|instagram|youtube|google|whatsapp|twitter|"
                   r"wp-json|xmlrpc|/feed/|\.(css|js|png|jpe?g|svg|ico|woff2?)(\?|$)", re.I)


def links_do_site(http: Http, link: str) -> list[str]:
    """Os links para fora de um site WordPress da CR2 (a folha está num deles), na ordem da página."""
    st, corpo = http.chamar(link, cabecalhos={"Accept": "text/html"})
    if st != 200:
        raise ConnectionError(f"{link}: {st}")
    h = corpo.decode("utf-8", "replace")
    out = []
    for href in re.findall(r'<a[^>]+href="([^"#]+)"', h):
        u = htmllib.unescape(href).strip()
        if not u.startswith("http") or _FORA.search(u):
            continue
        if "portalcr2.com.br" in u and "relacao-remuneracao" not in u:
            continue  # leis, estagiários...
        out.append(u)
    return list(dict.fromkeys(out))


def coletar(orgao: dict, meses: int, http: Http | None = None) -> tuple[list[Linha], dict]:
    http = http or Http()
    if orgao.get("empresa") in SITES_CR2:  # site WordPress da CR2: a folha é um dos links da página
        links = []
        for u in links_do_site(http, orgao["link"]):
            links += destinos(http, u) if "portalcr2.com.br" in u else [u]
        if not links:
            raise SemConsulta("o site da CR2 não tem link para a folha")
    # Link do PNTP que já é a folha de um destino conhecido (ex.: folha.rpmsolucoes.com.br): lê direto.
    elif _leitor(orgao["link"]):
        links = [orgao["link"]]
    else:
        links = destinos(http, orgao["link"])
        if not links:
            raise SemConsulta("a página da CR2 não tem link para a folha")
    usaveis = [(u, _leitor(u)) for u in links if _leitor(u)]
    if not usaveis:
        hosts = ", ".join(list(dict.fromkeys(_host(u) or u[:60] for u in links))[:5])
        raise SemConsulta(f"folha em outro site, sem robô: {hosts}")
    falhas = []
    for link, leitor in usaveis:
        if not callable(leitor):  # o robô de outra empresa: ele lê a folha inteira e devolve as linhas prontas
            try:
                linhas, resumo = leitor.coletar({**orgao, "link": link}, meses)
            except (SemConsulta, ConnectionError, KeyError, ValueError) as e:
                falhas.append(e)
                continue
            for li in linhas:
                li.empresa = orgao.get("empresa") or "cr2"
            resumo = {**resumo, "consulta": link}
            # Sem eleitos (ou nem mês publicado: Camaragibe/PE tem antes o link do "funcamara", vazio): tenta o próximo.
            if not any(li.bruto for li in linhas):
                falhas.append(SemConsulta(f"{_host(link)}: folha sem eleitos"))
                ultimo = (linhas, resumo)
                continue
            return linhas, resumo
        try:
            regs, publicados, fonte = leitor(http, link, orgao, meses)
        except (SemConsulta, ConnectionError, KeyError, ValueError) as e:
            falhas.append(e)
            continue
        hoje = date.today().isoformat()
        out = []
        for r in regs:
            m = mandato(r["cargo"] or "")
            if not m:
                continue
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa=orgao.get("empresa") or "cr2", mandato=m,
                nome=str(r["nome"] or "").strip(), cargo=str(r["cargo"]).strip(), competencia=r["competencia"],
                bruto=r["bruto"], liquido=r["liquido"], situacao=str(r["situacao"] or "").strip(),
                fonte=r.get("fonte") or fonte,
                coletado_em=hoje))
        comps = sorted({r["competencia"] for r in regs}, reverse=True)
        resumo = {"consulta": link, "meses_publicados": min(publicados, meses), "ultimo_mes": comps[0] if comps else "",
                  "cargos": "; ".join(sorted({li.cargo for li in out}))}
        if not out and publicados:
            # o destino tem folha, mas sem eleitos (ex.: link da folha de outro órgão); tenta o próximo link
            falhas.append(SemConsulta(f"{_host(link)}: folha sem eleitos"))
            ultimo = (out, resumo)
            continue
        return out, resumo
    if any(isinstance(f, SemConsulta) and "sem eleitos" in str(f) for f in falhas):
        return ultimo
    if all(isinstance(f, SemConsulta) for f in falhas):
        raise SemConsulta("; ".join(str(f) for f in falhas)[:250])
    raise next(f for f in falhas if not isinstance(f, SemConsulta))
