"""Robô da Betha (Transparência Fly, transparencia.betha.cloud): a maior empresa de portal municipal no PNTP 2026.

Como a página faz, sem captcha:
1. Acesso anônimo: `plataforma-oauth.betha.cloud/auth/oauth2/authorize?...&access_mode=anonymous&callback=x` (JSONP)
   devolve um token que dura ~5 min. É o mesmo pedido que o navegador faz ao abrir o portal.
2. Cada chamada leva o token e o cabeçalho App-Context = base64({"portal": "<código do portal>"}). O código é o trecho
   depois de "#/" no link (ex.: transparencia.betha.cloud/#/wqB5jmaM9gOqTR6Nwhpxgw==/consulta/73207).
3. A consulta de remuneração ("Servidores e Remunerações") vem do link do PNTP ou do menu do portal (`/api/menu`).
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

from ..comum import Http, Linha, SemConsulta, mandato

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
        # há consultas só com o líquido (Câmara de Guarulhos, Engenheiro Paulo de Frontin): valem, sem o bruto
        return c if c["cargo"] and (c["bruto"] or c["liquido"]) and c["competencia"] else None

    def achar_consulta(self, portal: str, do_link: int | None) -> tuple[int, dict]:
        # Prioridade: a folha geral ("Servidores e Remunerações") antes de uma parcial ("... - Educação"); o link do
        # PNTP desempata. Uma consulta só vale se ainda existir e tiver meses publicados (links velhos dão 410).
        candidatos: list[tuple[int, int]] = []  # (prioridade, id)
        for grupo in self.api(portal, "/menu") or []:
            for c in grupo.get("consultas") or []:
                t = c.get("titulo") or ""
                if c.get("tipo") == "CONSULTA_PADRAO" and TITULO_BOM.search(t):
                    nota = 0 if re.search(r"remunera|sal[aá]rio", t, re.I) else 2  # "Servidores Públicos" depois
                    nota += 4 * bool(TITULO_PARCIAL.search(t)) + (0 if c["id"] == do_link else 1)
                    candidatos.append((nota, c["id"]))
        if do_link and do_link not in {cid for _, cid in candidatos}:
            candidatos.append((9, do_link))  # fora do menu: talvez apagada
        vistos = set()
        for _, cid in sorted(candidatos):
            if cid in vistos:
                continue
            vistos.add(cid)
            campos = self.campos(portal, cid)
            try:
                if campos and self.valores(portal, cid, campos["competencia"]):
                    return cid, campos
            except ConnectionError:
                continue
        raise SemConsulta(f"portal {portal}: nenhuma consulta de remuneração com cargo e valor")

    # --- ler ---

    def valores(self, portal: str, consulta: int, campo: str) -> list[str]:
        r = self.api(portal, f"/busca-textual/{consulta}/filtro/{campo}/MAX?limit=5000&allConfigs=true")
        return [b["id"] for b in (r or {}).get("buckets", [])]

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
    consulta, c = b.achar_consulta(portal, do_link)
    todos_meses = sorted((m for m in (_mes(x) for x in b.valores(portal, consulta, c["competencia"])) if m),
                         reverse=True)[:meses]
    cargos = [x for x in b.valores(portal, consulta, c["cargo"]) if mandato(x)]
    resumo = {"consulta": consulta, "meses_publicados": len(todos_meses),
              "ultimo_mes": f"{todos_meses[0][0]}-{todos_meses[0][1]:02d}" if todos_meses else "",
              "cargos": "; ".join(sorted(cargos))}
    if not cargos or not todos_meses:
        return [], resumo
    hoje = date.today().isoformat()
    fonte = PORTAL.format(portal=portal, consulta=consulta)
    out = []
    for ano, mes in todos_meses:
        filtro = {c["competencia"]: [f"{mes:02d}/{ano}"], c["cargo"]: cargos}
        for r in b.linhas(portal, consulta, filtro):
            cargo = str(r.get(c["cargo"]) or "")
            m = mandato(cargo)
            if not m:
                continue
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="betha", mandato=m,
                nome=str(r.get(c["nome"]) or "").strip() if c["nome"] else "", cargo=cargo.strip(),
                competencia=f"{ano}-{mes:02d}", bruto=_num(r.get(c["bruto"])) if c["bruto"] else None,
                liquido=_num(r.get(c["liquido"])) if c["liquido"] else None,
                situacao=str(r.get(c["situacao"]) or "") if c["situacao"] else "", fonte=fonte, coletado_em=hoje))
    return out, resumo
