"""Robô da Multi24h (Soluções Globais, RS): `<cidade>.multi24h.com.br/multi24/sistemas/transparencia/...`.

Algumas instalações ficam na raiz de um domínio do órgão (`transparencia.capitao.rs.gov.br/?secao=...`, ou um IP com
porta): a consulta é a mesma, em `<raiz>/index`.

Como a página faz, sem captcha nem login:
- A consulta é `index?entidade=<E>&secao=servidores_salarios`. `entidade` é o portal: quase sempre 1 = prefeitura;
  algumas Câmaras têm portal próprio (2 ou 3). Dentro do portal, o filtro `id_entidade_salario` separa as folhas
  ("Município de X", "Câmara de Vereadores", "Inativos", "Fundo de Previdência"...). Às vezes a Câmara aparece nos dois
  portais (Arroio dos Ratos, Paverama, Segredo); fica a que tem o ano mais recente.
- A lista dos anos está no `<select id="ano">`; os meses vão de 1 a 12 (13 = 13º, fora).
- `POST index?secao=servidores_salarios&action=get_cargos` com {ano, mes, entidade} devolve os cargos do mês em
  `<option>` (vazio quando o mês não foi publicado). É o que a página faz ao trocar o mês.
- `index?secao=servidores_salarios&action=consultar&entidade=&ano=&mes=&id_entidade_salario=&cargo_servidor=` devolve a
  tabela: uma linha de título por folha (`<tr class="entidade">`) e, embaixo, nome, cargo, tipo (Cálculo Mensal,
  Adiantamento 13º, 13º Integral), valor bruto e líquido. O cargo tem de ser o nome exato, na codificação da página
  (quase sempre latin-1).

Só os cargos de mandato são pedidos (um pedido por cargo e mês). A tabela não mostra CPF.
Fica só a folha mensal ("Cálculo Mensal"); as outras são anotadas no resumo.
Prefeitura e Câmara costumam estar no mesmo servidor: uma chamada por vez em cada servidor, com pausa.

Quando a folha com o nome do órgão (em outro portal) não traz nenhum eleito e o link aponta outro portal, o robô tenta
o portal do link com todas as folhas. Achado em Sapucaia do Sul (06/12/2026): o portal 3 tem a folha "Câmara
Municipal", vazia; a da Câmara é o portal 1, com uma folha por mês ("OUTUBRO 2026").
"""

from __future__ import annotations

import html as html_lib
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import date

from ...fontes import CONTEXTO_TLS
from ..comum import UA, Http, Linha, SemConsulta, mandato, sem_acento

EMPRESAS = ("outra:multi24h.com.br",)

# Nome da folha (id_entidade_salario) -> a quem ela pertence. "fora" vem antes: "13º Salário Legislativo" é fora.
_FORA = re.compile(r"INATIV|APOSENT|PENSION|PREVID|FUNDO|FAPS|FUPREV|RPPS|IPRAM|INSTITUT|AUTARQ|ESTAGI|AGUA|13|DECIMO")
_CAMARA = re.compile(r"CAMARA|LEGISLATIV|VEREADOR")
_PREFEITURA = re.compile(r"PREFEIT|MUNIC|EXECUTIV|ATIVOS|SERVIDORES")
_MENSAL = re.compile(r"MENSAL|NORMAL")


def classe(nome: str) -> str | None:
    """'fora', 'camara', 'prefeitura' ou None (nome que não diz: "2026", "Julho", "12")."""
    n = sem_acento(nome)
    if _FORA.search(n):
        return "fora"
    if _CAMARA.search(n):
        return "camara"
    if _PREFEITURA.search(n):
        return "prefeitura"
    return None


# --- HTTP: formulário, uma chamada por vez em cada servidor ---

_TRAVAS: dict[str, list] = defaultdict(lambda: [threading.Lock(), 0.0])
_TRAVAS_TRAVA = threading.Lock()


class Cliente(Http):
    """Como comum.Http, mas manda formulário, faz uma chamada por vez em cada servidor e usa a lista de
    certificados da Mozilla (o certificado *.multi24h.com.br vem da raiz GlobalSign R46, que falta no macOS)."""

    def chamar(self, url: str, corpo=None, cabecalhos: dict | None = None, form: dict | None = None
               ) -> tuple[int, bytes]:
        h = {"User-Agent": UA, "Accept": "text/html, */*"} | (cabecalhos or {})
        dados = None
        if form is not None:
            dados = urllib.parse.urlencode(form).encode()
            h["Content-Type"] = "application/x-www-form-urlencoded; charset=UTF-8"
            h["X-Requested-With"] = "XMLHttpRequest"
        with _TRAVAS_TRAVA:
            trava = _TRAVAS[urllib.parse.urlsplit(url).netloc]
        erro = None
        with trava[0]:
            for i in range(self.tentativas):
                espera = self.pausa - (time.monotonic() - trava[1])
                if espera > 0:
                    time.sleep(espera)
                trava[1] = time.monotonic()
                try:
                    with urllib.request.urlopen(urllib.request.Request(url, data=dados, headers=h),
                                                timeout=self.tempo, context=CONTEXTO_TLS) as r:
                        return r.status, r.read()
                except urllib.error.HTTPError as e:
                    if e.code < 500 or i == self.tentativas - 1:
                        return e.code, e.read()
                    erro = e
                except urllib.error.URLError as e:
                    erro = e
                    if "CERTIFICATE" in str(e.reason).upper():
                        break  # o certificado não é deste endereço: tentar de novo não muda nada
                except (TimeoutError, ConnectionError) as e:
                    erro = e
                time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")


def decodificar(corpo: bytes) -> tuple[str, str]:
    """(texto, codificação). As páginas dizem UTF-8, mas quase todas vêm em latin-1."""
    try:
        return corpo.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        return corpo.decode("latin-1"), "latin-1"


class Portal:
    def __init__(self, http: Http | None = None):
        self.http = http or Cliente(pausa=1.0, tentativas=3, tempo=60)

    def pagina(self, url: str, form: dict | None = None) -> tuple[str, str]:
        st, corpo = self.http.chamar(url, form=form)
        if st in (401, 403, 429):
            raise ConnectionError(f"o portal recusou o robô ({st}) em {url}")
        if st >= 400:
            raise ConnectionError(f"{st} em {url}")
        return decodificar(corpo)


# --- ler as páginas ---

def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html_lib.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def opcoes(pagina: str, campo: str) -> list[tuple[str, str]]:
    """[(valor, texto)] do <select id=campo>, sem a opção vazia ("Todas", "Selecione")."""
    m = re.search(rf'<select[^>]*\bid="{campo}"[^>]*>(.*?)</select>', pagina, re.S)
    if not m:
        return []
    return [(html_lib.unescape(v), _texto(t))
            for v, t in re.findall(r'<option[^>]*value="([^"]*)"[^>]*>(.*?)</option>', m.group(1), re.S) if v != ""]


def cargos_do_mes(resposta: str) -> list[str]:
    """Os cargos que o get_cargos devolve; vazio quando o mês não foi publicado."""
    if "<html" in resposta.lower():
        raise ConnectionError("get_cargos devolveu uma página em vez da lista de cargos")
    return [html_lib.unescape(v) for v in re.findall(r'<option[^>]*value="([^"]*)"', resposta) if v.strip()]


def _num(s: str) -> float | None:
    s = (s or "").replace("R$", "").strip()
    if not s:
        return None
    s = s.replace(".", "").replace(",", ".") if "," in s else s
    try:
        return float(s)
    except ValueError:
        return None


def ler_tabela(pagina: str) -> list[dict]:
    """As linhas da tabela de salários: {folha, nome, cargo, tipo, bruto, liquido}."""
    m = re.search(r'<table[^>]*table-servidores-salarios-list[^>]*>(.*?)</table>', pagina, re.S)
    if not m:
        return []
    folha, col = "", {"tipo": 2, "bruto": 3, "liquido": 4}
    out = []
    for attrs, corpo in re.findall(r"<tr([^>]*)>(.*?)</tr>", m.group(1), re.S):
        celulas = re.findall(r"<td([^>]*)>(.*?)</td>", corpo, re.S)
        if "entidade" in attrs:
            folha = _texto(celulas[0][1]) if celulas else ""
            rotulos = []
            for a, c in celulas:
                n = re.search(r'colspan="?(\d+)', a)
                rotulos += [sem_acento(_texto(c))] * (int(n.group(1)) if n else 1)
            col = {}
            for i, r in enumerate(rotulos):
                if r == "TIPO":
                    col["tipo"] = i
                elif "BRUTO" in r:
                    col["bruto"] = i
                elif "LIQUIDO" in r:
                    col["liquido"] = i
            continue
        txt = [_texto(c) for _, c in celulas]
        if len(txt) < 2:
            continue

        def pega(chave):
            i = col.get(chave)
            return txt[i] if i is not None and i < len(txt) else ""

        out.append({"folha": folha, "nome": txt[0], "cargo": txt[1], "tipo": pega("tipo"),
                    "bruto": _num(pega("bruto")), "liquido": _num(pega("liquido"))})
    return out


def ler_link(link: str) -> tuple[str, str | None, str]:
    """(endereço da consulta '.../sistemas/transparencia/index', entidade do link, seção do link)."""
    u = urllib.parse.urlsplit(link or "")
    m = re.match(r"(.*?/sistemas)/", u.path)
    q = urllib.parse.parse_qs(u.query)
    if u.netloc and m:
        base = f"{u.scheme}://{u.netloc}{m.group(1)}/transparencia/index"
    elif u.netloc and re.fullmatch(r"/?(index)?", u.path) and ("secao" in q or "entidade" in q):
        # o mesmo sistema na raiz de um domínio do órgão (transparencia.capitao.rs.gov.br/?secao=..., 06/12/2026)
        base = f"{u.scheme}://{u.netloc}/index"
    else:
        raise SemConsulta(f"link fora do padrão da multi24h: {link}")
    return base, (q.get("entidade") or [None])[0], (q.get("secao") or [""])[0]


# --- achar a folha do órgão ---

def achar_folha(portal: Portal, base: str, tipo: str, ent_link: str | None, secao: str,
                so_link: bool = False) -> dict:
    """Escolhe o portal (entidade) e as folhas (id_entidade_salario) do órgão. `so_link`: usa o portal do link com
    todas as folhas que não são de outro órgão."""
    if so_link:
        pag, _ = portal.pagina(f"{base}?entidade={ent_link}&secao=servidores_salarios")
        anos = sorted({int(v) for v, _ in opcoes(pag, "ano") if v.isdigit()}, reverse=True)
        outro = "prefeitura" if tipo == "camara" else "camara"
        nomes = [n for _, n in opcoes(pag, "id_entidade_salario") if classe(n) not in ("fora", outro)]
        if not anos:
            raise SemConsulta(f"o portal entidade={ent_link} não tem a consulta de salários com algum ano")
        return {"entidade": ent_link, "anos": anos, "ids": [], "nomes": nomes, "todas": True}
    ordem = list(dict.fromkeys([e for e in (ent_link, "1", "2", "3") if e]))
    vistos, sem_anos = [], []
    for e in ordem:
        pag, _ = portal.pagina(f"{base}?entidade={e}&secao=servidores_salarios")
        anos = sorted({int(v) for v, _ in opcoes(pag, "ano") if v.isdigit()}, reverse=True)
        (vistos if anos else sem_anos).append((e, anos, opcoes(pag, "id_entidade_salario")))
    arquivos = " (o link do PNTP leva a uma página de arquivos)" if secao == "dinamico" else ""
    if not vistos:
        raise SemConsulta("o portal não tem a consulta de salários (secao=servidores_salarios) com algum ano"
                          + arquivos)
    candidatos = []
    for i, (e, anos, folhas) in enumerate(vistos):
        minhas = [(v, n) for v, n in folhas if classe(n) == tipo]
        if minhas:
            dedicado = all(classe(n) in (tipo, "fora") for _, n in folhas)
            candidatos.append(((-anos[0], e != ent_link, not dedicado, i), e, anos, minhas))
    if candidatos:
        _, e, anos, minhas = min(candidatos, key=lambda c: c[0])
        return {"entidade": e, "anos": anos, "ids": [v for v, _ in minhas], "nomes": [n for _, n in minhas],
                "todas": False}
    # A folha do órgão existe, mas sem nenhum ano publicado (Câmara de Terra de Areia): não há o que ler.
    vazias = [n for _, _, folhas in sem_anos for _, n in folhas if classe(n) == tipo]
    if vazias:
        raise SemConsulta(f"a folha \"{vazias[0]}\" está na consulta, mas sem nenhum ano publicado" + arquivos)
    # Nenhuma folha com nome de prefeitura ou Câmara (às vezes as folhas têm nome de ano ou de mês): usa o portal do
    # link (ou o 1) com "Todas" e fica com as folhas que não são de outro órgão nem de inativos.
    outro = "prefeitura" if tipo == "camara" else "camara"
    proprio = next((v for v in vistos if v[0] == (ent_link or "1")), None)
    if proprio is None:
        raise SemConsulta(f"o portal entidade={ent_link or 1} não tem a consulta de salários com algum ano" + arquivos)
    e, anos, folhas = proprio
    nomes = [n for _, n in folhas if classe(n) not in ("fora", outro)]
    return {"entidade": e, "anos": anos, "ids": [], "nomes": nomes, "todas": True}


def _folha_ok(nome_folha: str, escolha: dict, tipo: str) -> bool:
    if not nome_folha:
        return True
    if not escolha["todas"]:
        return sem_acento(nome_folha) in {sem_acento(n) for n in escolha["nomes"]}
    outro = "prefeitura" if tipo == "camara" else "camara"
    return classe(nome_folha) not in ("fora", outro)


# Na folha da Câmara, alguns portais chamam o vereador de "Cargo Eletivo" (Bom Retiro do Sul) ou "Agente Político".
# Na prefeitura o mesmo nome pode ser prefeito ou vice, então lá ele não entra.
_ELETIVO = re.compile(r"^\s*(CARGO\s+ELETIVO|AGENTE\s+POLITICO)\s*$")


def mandato_local(cargo: str, tipo: str) -> str | None:
    m = mandato(cargo)
    if not m and tipo == "camara" and _ELETIVO.match(sem_acento(cargo)):
        return "vereador"
    return m


def _do_orgao(m: str | None, tipo: str) -> bool:
    return bool(m) and (m == "vereador") == (tipo == "camara")


def coletar(orgao: dict, meses: int, portal: Portal | None = None, hoje: date | None = None
            ) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    portal = portal or Portal()
    out, resumo = _coletar(orgao, meses, portal, hoje)
    _, ent_link, _ = ler_link(orgao["link"])
    if not out and ent_link and not resumo["consulta"].startswith(f"entidade={ent_link};"):
        out2, resumo2 = _coletar(orgao, meses, portal, hoje, so_link=True)
        if out2:
            return out2, resumo2
    return out, resumo


def _coletar(orgao: dict, meses: int, portal: Portal, hoje: date | None = None, so_link: bool = False
             ) -> tuple[list[Linha], dict]:
    hoje = hoje or date.today()
    tipo = orgao["orgao"]
    base, ent_link, secao = ler_link(orgao["link"])
    esc = achar_folha(portal, base, tipo, ent_link, secao, so_link=so_link)
    e = esc["entidade"]
    id_folha = esc["ids"][0] if len(esc["ids"]) == 1 else ""

    folhas = ", ".join(esc["nomes"]) or "todas"
    if so_link and len(esc["nomes"]) > 3:
        folhas = f"todas as {len(esc['nomes'])} do portal do link ({esc['nomes'][-1]}...)"
    resumo = {"consulta": f"entidade={e}; folha: {folhas}", "meses_publicados": 0, "ultimo_mes": "", "cargos": ""}
    juntas: dict[tuple, Linha] = {}
    outras_folhas: set[str] = set()
    com_eleitos: list[tuple[int, int]] = []
    vistos = 0  # meses publicados olhados (com ou sem eleitos deste órgão)
    for ano, mes in ((a, m) for a in esc["anos"] for m in range(12, 0, -1)):
        if (ano, mes) > (hoje.year, hoje.month):
            continue
        if len(com_eleitos) >= meses or vistos >= meses + 12:
            break
        # Um mês pode estar publicado só para outra folha (Nova Hartz, 11/2026: só o RPPS): ele não conta, e o robô
        # segue para trás até juntar `meses` meses com eleitos (ou olhar `meses + 12` meses publicados).
        texto, cod = portal.pagina(f"{base}?secao=servidores_salarios&action=get_cargos",
                                   form={"ano": ano, "mes": mes, "entidade": e})
        cargos = cargos_do_mes(texto)
        if not cargos:
            continue
        vistos += 1
        resumo["ultimo_mes"] = resumo["ultimo_mes"] or f"{ano}-{mes:02d}"
        fonte = (f"{base}?secao=servidores_salarios&action=consultar&entidade={e}&ano={ano}&mes={mes}"
                 f"&id_entidade_salario={id_folha}")
        achou = False
        for cargo in sorted(c for c in cargos if _do_orgao(mandato_local(c, tipo), tipo)):
            q = urllib.parse.urlencode({"cargo_servidor": cargo, "nome_servidor": "", "tipo_salario": ""},
                                       encoding=cod, errors="replace")
            pag, _ = portal.pagina(f"{fonte}&{q}")
            for r in ler_tabela(pag):
                m = mandato_local(r["cargo"], tipo)
                if not _do_orgao(m, tipo) or not _folha_ok(r["folha"], esc, tipo):
                    continue
                if r["tipo"] and not _MENSAL.search(sem_acento(r["tipo"])):
                    outras_folhas.add(r["tipo"])
                    continue
                achou = True
                chave = (r["nome"], r["cargo"], ano, mes)
                if chave in juntas:  # a mesma pessoa em duas linhas mensais no mês: soma
                    j = juntas[chave]
                    j.bruto = (None if j.bruto is None and r["bruto"] is None
                               else round((j.bruto or 0) + (r["bruto"] or 0), 2))
                    j.liquido = (None if j.liquido is None and r["liquido"] is None
                                 else round((j.liquido or 0) + (r["liquido"] or 0), 2))
                    continue
                juntas[chave] = Linha(
                    ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                    municipio=orgao["municipio"], orgao=tipo, empresa="multi24h", mandato=m, nome=r["nome"],
                    cargo=r["cargo"], competencia=f"{ano}-{mes:02d}", bruto=r["bruto"], liquido=r["liquido"],
                    situacao="", fonte=fonte, coletado_em=hoje.isoformat())
        if achou:
            com_eleitos.append((ano, mes))
    if com_eleitos:
        resumo["ultimo_mes"] = f"{com_eleitos[0][0]}-{com_eleitos[0][1]:02d}"
    resumo["meses_publicados"] = len(com_eleitos)
    out = list(juntas.values())
    if outras_folhas:
        resumo["consulta"] += f" (fora: {', '.join(sorted(outras_folhas))})"
    if out and all(x.bruto is None and x.liquido is None for x in out):
        resumo["consulta"] += " (a lista do portal não mostra os valores)"
    resumo["cargos"] = "; ".join(sorted({x.cargo for x in out}))
    return out, resumo
