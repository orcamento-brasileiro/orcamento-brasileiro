"""Robô da Betha (Transparência Fly, transparencia.betha.cloud): a maior empresa de portal municipal no PNTP 2026.

Como a página faz, sem captcha:
1. Acesso anônimo: `plataforma-oauth.betha.cloud/auth/oauth2/authorize?...&access_mode=anonymous&callback=x` (JSONP)
   devolve um token que dura ~5 min. É o mesmo pedido que o navegador faz ao abrir o portal.
2. Cada chamada leva o token e o cabeçalho App-Context = base64({"portal": "<código do portal>"}). O código é o trecho
   depois de "#/" no link (ex.: transparencia.betha.cloud/#/wqB5jmaM9gOqTR6Nwhpxgw==/consulta/73207).
3. A consulta de remuneração ("Servidores e Remunerações") vem do link do PNTP ou do menu do portal (`/api/menu`, com
   os submenus); na falta dela, a "Folha de Pagamento" agrupada. Um link de incorporação (`#/<portal>/incorporacao/
   <número em base64>`, o iframe do site do órgão) vira a consulta por `/api/incorporacao/<número>`.
   A lista de todos os portais, com o código ("hash") e o IBGE, sai de `/transparencia/auth/portais?filter=uf = "SC"`.
4. `/api/busca-textual/{consulta}/filtro/{campo}/MAX?limit=5000&allConfigs=true` lista todos os meses e todos os cargos;
   `POST /api/busca-textual/{consulta}?offset=&limit=` com {"competencia": [...], "cargoAtual": [...]} traz as linhas.

Só os cargos de mandato (prefeito, vice, vereador) são pedidos à busca, então os outros servidores nem chegam aqui.
"""

from __future__ import annotations

import base64
import json
import re
import time
from datetime import date

from ..comum import Http, Linha, SemConsulta, mandato, sem_acento, ver_colunas

OAUTH = ("https://plataforma-oauth.betha.cloud/auth/oauth2/authorize?client_id=91a97459-f1d8-4b29-b5fa-2e51d1692623"
         "&response_type=token&redirect_uri=https%3A%2F%2Ftransparencia.betha.cloud%2Fauth-callback.html"
         "&scope=transparencia.public&silent=true&access_mode=anonymous&callback=__jp0")
API = "https://api.transparencia.betha.cloud/transparencia/api"
PORTAL = "https://transparencia.betha.cloud/#/{portal}/consulta/{consulta}"
TITULO_BOM = re.compile(r"remunera|sal[aá]rio|rela[cç][aã]o nominal|servidores|folha", re.I)
TITULO_PARCIAL = re.compile(r"educa|sa[uú]de|assist|cedid|inativ|aposent|pension|estagi|tempor|contrat", re.I)
EMPRESAS = ("betha",)   # valores da coluna `empresa` do orgaos.csv que este robô atende


class Betha:
    def __init__(self, http: Http | None = None):
        self.http = http or Http()
        self._token, self._quando = None, 0.0

    def token(self) -> str:
        if not self._token or time.monotonic() - self._quando > 240:
            st, corpo = self.http.chamar(OAUTH, cabecalhos={"Accept": "*/*"})
            m = re.search(rb"__jp0\((.*)\)", corpo, re.S)
            if st != 200 or not m:
                raise ConnectionError(f"Betha: acesso anônimo falhou ({st})")
            self._token, self._quando = json.loads(m.group(1))["accessToken"], time.monotonic()
        return self._token

    def api(self, portal: str, caminho: str, corpo=None):
        for tentativa in range(2):
            h = {"Authorization": "Bearer " + self.token(),
                 "App-Context": base64.b64encode(json.dumps({"portal": portal}).encode()).decode()}
            st, dados = self.http.chamar(API + caminho, corpo, h)
            if st == 401 and tentativa == 0:
                self._token = None
                continue
            if st >= 400:
                raise ConnectionError(f"Betha {caminho}: {st} {dados[:150]!r}")
            return json.loads(dados or b"null")

    # --- descobrir a consulta e os campos ---

    def campos(self, portal: str, consulta: int) -> dict | None:
        """Os nomes dos campos de cargo, nome, valores, mês e situação; None se a consulta não for de remuneração."""
        try:  # os filtros dão cargo e mês; as colunas ("tabular") dão os valores
            props = (self.api(portal, f"/consulta/{consulta}/filtros") or []) + \
                    (self.api(portal, f"/consulta/{consulta}/tabular") or [])
        except ConnectionError:
            return None
        chaves = {f["key"]: (f.get("label") or (f.get("propriedade") or {}).get("title") or "") for f in props}

        def acha(rx_chave, rx_rotulo=None):
            for k, r in chaves.items():
                if re.search(rx_chave, k, re.I) or (rx_rotulo and re.search(rx_rotulo, r, re.I)):
                    return k
            return None

        c = {"cargo": acha(r"^cargo", r"^cargo"), "nome": acha(r"^nome(Servidor)?$", r"^nome"),
             "bruto": acha(r"bruta", r"bruta"), "liquido": acha(r"l[ií]quida", r"l[ií]quida"),
             "competencia": acha(r"^competencia$", r"compet[eê]ncia"), "situacao": acha(r"^situacao$")}
        if not c["cargo"]:
            # Sem cargo, o vínculo pode trazer o mandato: "Agentes Políticos Legislativo" e "Agentes Políticos Legis
            # Pres" (Câmara de Ribeirão das Neves, consulta 61541, 14/12/2026). Só vale se o vínculo for de mandato.
            c["cargo"] = acha(r"^vinculo", r"^v[ií]nculo")
            c["cargo_do_vinculo"] = bool(c["cargo"])
        # há consultas só com o líquido (Câmara de Guarulhos, Engenheiro Paulo de Frontin): valem, sem o bruto
        return c if c["cargo"] and (c["bruto"] or c["liquido"]) and c["competencia"] else None

    def achar_consulta(self, portal: str, do_link: int | None) -> tuple[int, dict]:
        # Prioridade: a folha geral ("Servidores e Remunerações") antes de uma parcial ("... - Educação"); o link do
        # PNTP desempata. Uma consulta só vale se ainda existir e tiver meses publicados (links velhos dão 410).
        candidatos: list[tuple[int, int]] = []  # (prioridade, id)
        for c in consultas_do_menu(self.api(portal, "/menu")):
            t = c.get("titulo") or ""
            if c.get("tipo") in ("CONSULTA_PADRAO", "AGRUPADOR") and TITULO_BOM.search(t):
                nota = 0 if re.search(r"remunera|sal[aá]rio", t, re.I) else 2  # "Servidores Públicos" depois
                nota += 4 * bool(TITULO_PARCIAL.search(t)) + (0 if c["id"] == do_link else 1)
                # A "Folha de Pagamento" agrupada (por órgão) só quando nenhuma consulta comum servir: a busca nela
                # é a mesma, com cargo, mês e valores (Câmara de Teixeirópolis, 07/12/2026).
                nota += 8 * (c.get("tipo") == "AGRUPADOR")
                candidatos.append((nota, c["id"]))
        if do_link and do_link not in {cid for _, cid in candidatos}:
            candidatos.append((9, do_link))  # fora do menu: talvez apagada
        vistos, pelo_vinculo = set(), []
        for _, cid in sorted(candidatos):
            if cid in vistos:
                continue
            vistos.add(cid)
            campos = self.campos(portal, cid)
            if campos and campos.get("cargo_do_vinculo"):
                pelo_vinculo.append((cid, campos))  # só se nenhuma consulta com cargo servir
                continue
            try:
                if campos and self.valores(portal, cid, campos["competencia"]):
                    return cid, campos
            except ConnectionError:
                continue
        for cid, campos in pelo_vinculo:
            try:
                if self.valores(portal, cid, campos["competencia"]) and \
                        any(mandato(v) for v in self.valores(portal, cid, campos["cargo"])):
                    return cid, campos
            except ConnectionError:
                continue
        raise SemConsulta(f"portal {portal}: nenhuma consulta de remuneração com cargo e valor")

    def incorporada(self, portal: str, link: str) -> int | None:
        """A consulta de um link de incorporação (`#/<portal>/incorporacao/<número em base64>`), o que o site do órgão
        põe num iframe (Prefeitura de Lucas do Rio Verde, 07/12/2026). None se o link não for desse tipo."""
        m = re.search(r"/incorporacao/([A-Za-z0-9+/_=-]+)", link or "")
        if not m:
            return None
        try:
            num = int(base64.b64decode(m.group(1) + "=" * (-len(m.group(1)) % 4)).decode())
            return int((self.api(portal, f"/incorporacao/{num}") or {})["consulta"]["id"])
        except (ValueError, TypeError, KeyError, ConnectionError):
            return None

    # --- ler ---

    def valores(self, portal: str, consulta: int, campo: str) -> list[str]:
        """Os valores distintos do campo. A API devolve no máximo 1.000, do fim do alfabeto para o começo ("MAX");
        quando há mais ("count"), o robô pede também do começo para o fim ("MIN") e junta. Na Prefeitura de Itaguaí
        (consulta 372146, 14/12/2026) são 1.568 cargos e "1105-PREFEITO" e "1773-VICE PREFEITO" só vêm no MIN."""
        r = self.api(portal, f"/busca-textual/{consulta}/filtro/{campo}/MAX?limit=5000&allConfigs=true") or {}
        out = [b["id"] for b in r.get("buckets", [])]
        if (r.get("count") or 0) > len(out):
            r2 = self.api(portal, f"/busca-textual/{consulta}/filtro/{campo}/MIN?limit=5000&allConfigs=true") or {}
            out += [b["id"] for b in r2.get("buckets", []) if b["id"] not in set(out)]
        return out

    def linhas(self, portal: str, consulta: int, filtro: dict) -> list[dict]:
        out, offset = [], 0
        while True:
            r = self.api(portal, f"/busca-textual/{consulta}?sortBy=&sortDirection=&offset={offset}&limit=100"
                                 "&hiperlink=false", filtro)
            hits = (r or {}).get("hits", [])
            out += [h["sourceAsMap"] for h in hits]
            offset += len(hits)
            if not hits or offset >= (r or {}).get("totalHits", 0):
                return out


def consultas_do_menu(grupos) -> list[dict]:
    """Todas as consultas do menu, também as dos submenus. Em muitos portais (Câmara de Saltinho, Prefeitura de São
    Pedro do Iguaçu, 07/12/2026) o grupo "Pessoal" não tem consulta própria: elas ficam em "Pessoal > Servidores"."""
    out = []
    for g in grupos or []:
        out += g.get("consultas") or []
        out += consultas_do_menu(g.get("subMenus"))
    return out


def cargo_do_vinculo(vinculo: str, m: str) -> str:
    """O cargo gravado quando ele vem do vínculo: "Agentes Políticos Legislativo" vira "VEREADOR" e "Agentes Políticos
    Legis Pres" vira "PRESIDENTE DA CAMARA" (o site acha o presidente por "PRESID" no cargo)."""
    if m == "vereador":
        return "PRESIDENTE DA CAMARA" if re.search(r"\bPRES", sem_acento(vinculo)) else "VEREADOR"
    return {"prefeito": "PREFEITO", "vice-prefeito": "VICE-PREFEITO"}.get(m, vinculo)


def _mes(competencia: str) -> tuple[int, int] | None:
    m = re.fullmatch(r"(\d{1,2})/(\d{4})", competencia.strip())
    return (int(m.group(2)), int(m.group(1))) if m else None


def _num(v) -> float | None:
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).replace("R$", "").strip()
    s = s.replace(".", "").replace(",", ".") if "," in s else s
    try:
        return float(s)
    except ValueError:
        return None


def ler_link(link: str) -> tuple[str, int | None]:
    m = re.search(r"#/([^/]+)", link or "")
    if not m:
        raise SemConsulta(f"link sem código de portal: {link}")
    c = re.search(r"/consulta/(\d+)", link)
    return m.group(1), int(c.group(1)) if c else None


def coletar(orgao: dict, meses: int, b: Betha | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    b = b or Betha()  # um cliente por órgão: cada um com seu token e sua pausa
    portal, do_link = ler_link(orgao["link"])
    consulta, c = b.achar_consulta(portal, do_link or b.incorporada(portal, orgao["link"]))
    todos_meses = sorted((m for m in (_mes(x) for x in b.valores(portal, consulta, c["competencia"])) if m),
                         reverse=True)
    cargos = [x for x in b.valores(portal, consulta, c["cargo"]) if mandato(x)]
    resumo = {"consulta": consulta, "meses_publicados": 0, "ultimo_mes": "",
              "cargos": "; ".join(sorted(cargos))}
    if not cargos or not todos_meses:
        return [], resumo
    hoje = date.today().isoformat()
    fonte = PORTAL.format(portal=portal, consulta=consulta)
    out, publicados = [], []
    # A competência aparece na lista mesmo quando o mês só tem 13º/rescisão (Fazenda Rio Grande, 12/2026): um mês
    # sem eleito não conta como publicado, e a busca segue para os meses mais antigos.
    for ano, mes in todos_meses[:meses + 6]:
        if len(publicados) >= meses:
            break
        comp = f"{mes:02d}/{ano}"
        regs = [(r, "") for r in b.linhas(portal, consulta, {c["competencia"]: [comp], c["cargo"]: cargos})]
        if any(not r.get(c["cargo"]) for r, _ in regs):
            # A "Folha de Pagamento" agrupada (Câmara de Candiota) filtra pelo cargo, mas não o traz na linha: aí
            # pede um cargo por vez e a linha fica com o cargo do pedido.
            regs = [(r, cg) for cg in cargos for r in b.linhas(portal, consulta, {c["competencia"]: [comp],
                                                                                    c["cargo"]: [cg]})]
        achados = []
        for r, do_pedido in regs:
            ver_colunas(r, completo=True)   # o registro traz os campos que a consulta do portal mostra
            cargo = str(r.get(c["cargo"]) or do_pedido)
            m = mandato(cargo)
            if not m:
                continue
            if c.get("cargo_do_vinculo"):
                cargo = cargo_do_vinculo(cargo, m)
            achados.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="betha", mandato=m,
                nome=str(r.get(c["nome"]) or "").strip() if c["nome"] else "", cargo=cargo.strip(),
                competencia=f"{ano}-{mes:02d}", bruto=_num(r.get(c["bruto"])) if c["bruto"] else None,
                liquido=_num(r.get(c["liquido"])) if c["liquido"] else None,
                situacao=str(r.get(c["situacao"]) or "") if c["situacao"] else "", fonte=fonte, coletado_em=hoje))
        if achados:
            publicados.append((ano, mes))
            out += achados
    resumo["meses_publicados"] = len(publicados)
    resumo["ultimo_mes"] = f"{publicados[0][0]}-{publicados[0][1]:02d}" if publicados else ""
    return out, resumo
