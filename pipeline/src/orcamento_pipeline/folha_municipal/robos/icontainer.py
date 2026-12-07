"""Robô do "Portal da Transparência - Módulo Remuneração | PNTP 2025" da Ecos Sistemas (ecosbr.com).

O portal fica num servidor de hospedagem (transparencia.vps7615.panel.icontainer.run) e cada órgão é uma pasta
(`/camara-municipal-de-jandairarn/remuneracao`). Em 05/12/2026 eram seis Câmaras do RN; o orgaos.csv põe três delas
em `outra:icontainer.run` (Jandaíra, Poço Branco, Touros) e as outras três em outras empresas (João Câmara,
Jardim de Angicos e Parazinho).

A página é um React que lê uma API JSON aberta, sem captcha nem login:
- `GET /api/v1/<órgão>` traz o nome e `ultimoPeriodoFolha` (AAAA-MM), o último mês publicado;
- `GET /api/v1/<órgão>/servidores?ano=AAAA&mes=MM&busca=...&limit=N&page=P` lista as pessoas da folha do mês,
  com cargo, função, vínculo e `folhaPeriodo.remuneracao` (salarioBruto, salarioLiquido e as parcelas).
  A busca é por trecho de nome, cargo ou lotação, então dá para pedir só os cargos de mandato.
A lista traz o CPF já mascarado (`***.***.***-NN`); o robô não lê esse campo.
"""

from __future__ import annotations

import json
import re
import urllib.parse
from datetime import date

from ..comum import BUSCA_CARGOS, Http, Linha, SemConsulta, mandato, sem_acento

EMPRESAS = ("outra:icontainer.run",)
POR_PAGINA = 100
MESES_VAZIOS = 6   # meses seguidos sem folha antes de desistir


def ler_link(link: str) -> tuple[str, str]:
    """(endereço do portal, pasta do órgão) a partir do link do PNTP (/<órgão>/remuneracao/...)."""
    u = urllib.parse.urlsplit((link or "").strip())
    pastas = [p for p in u.path.split("/") if p]
    if not u.netloc or not pastas or pastas[0] in ("api", "assets", "gestor"):
        raise SemConsulta(f"link sem a pasta do órgão: {link}")
    return f"{u.scheme or 'https'}://{u.netloc}", pastas[0]


def _num(v) -> float | None:
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def mandato_do(servidor: dict, orgao: str) -> str | None:
    """O mandato pelo cargo ou pela função. Na Câmara, o cargo só "Presidente" é o vereador que preside a Casa
    (a Câmara de Poço Branco chama assim o presidente; os outros têm "Vereador(a)")."""
    for campo in ("cargo", "funcao"):
        m = mandato(servidor.get(campo) or "")
        if m:
            return m
    if orgao == "camara" and sem_acento(servidor.get("cargo") or "").strip() == "PRESIDENTE":
        return "vereador"
    return None


class Api:
    def __init__(self, base: str, slug: str, http: Http | None = None):
        self.raiz = f"{base}/api/v1/{urllib.parse.quote(slug)}"
        self.http = http or Http(pausa=0.3, tempo=40)

    def get(self, caminho: str = "", **params) -> dict:
        url = self.raiz + caminho + ("?" + urllib.parse.urlencode(params) if params else "")
        st, corpo = self.http.chamar(url)
        if st == 404:
            raise SemConsulta(f"o portal não tem esse órgão ({url})")
        if st != 200:
            raise ConnectionError(f"{url}: {st} {corpo[:150]!r}")
        try:
            return json.loads(corpo)
        except ValueError as e:
            raise ConnectionError(f"{url}: resposta não é JSON {corpo[:100]!r}") from e

    def info(self) -> dict:
        return self.get()

    def total(self, ano: int, mes: int) -> int:
        return int(self.get("/servidores", ano=ano, mes=f"{mes:02d}", busca="", limit=1).get("total") or 0)

    def buscar(self, ano: int, mes: int, termo: str) -> list[dict]:
        out, pagina = [], 1
        while True:
            d = self.get("/servidores", ano=ano, mes=f"{mes:02d}", busca=termo, limit=POR_PAGINA, page=pagina)
            lote = d.get("servidores") or []
            out += lote
            if not lote or len(out) >= int(d.get("total") or 0):
                return out
            pagina += 1


def _meses_para_tras(a: int, m: int):
    while True:
        yield a, m
        a, m = (a, m - 1) if m > 1 else (a - 1, 12)


def coletar(orgao: dict, meses: int, api: Api | None = None, hoje: date | None = None
            ) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    base, slug = ler_link(orgao["link"])
    api = api or Api(base, slug)
    hoje = hoje or date.today()
    info = api.info()
    ultimo = str(info.get("ultimoPeriodoFolha") or "")
    a, m = (int(ultimo[:4]), int(ultimo[5:7])) if re.fullmatch(r"\d{4}-\d{2}", ultimo) else (hoje.year, hoje.month)
    publicados, vazios = [], 0
    out: list[Linha] = []
    cargos: set[str] = set()
    for ano, mes in _meses_para_tras(a, m):
        if len(publicados) >= meses or vazios >= MESES_VAZIOS:
            break
        if not api.total(ano, mes):
            vazios += 1
            continue
        vazios = 0
        publicados.append((ano, mes))
        vistos: set = set()
        for termo in BUSCA_CARGOS:
            for s in api.buscar(ano, mes, termo):
                chave = s.get("id") or (s.get("matricula"), s.get("nomeCompleto"))
                mand = mandato_do(s, orgao.get("orgao", ""))
                if not mand or chave in vistos:
                    continue
                vistos.add(chave)
                folha = s.get("folhaPeriodo") or {}
                rem = folha.get("remuneracao") or {}
                cargo = (s.get("cargo") or s.get("funcao") or "").strip()
                cargos.add(cargo)
                comp = str(folha.get("periodoRef") or "")[:7]
                out.append(Linha(
                    ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                    municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="icontainer",
                    mandato=mand, nome=(s.get("nomeCompleto") or "").strip(), cargo=cargo,
                    competencia=comp if re.fullmatch(r"\d{4}-\d{2}", comp) else f"{ano}-{mes:02d}",
                    bruto=_num(rem.get("salarioBruto")), liquido=_num(rem.get("salarioLiquido")),
                    situacao=(folha.get("tipoFolha") or s.get("tipoFolha") or "").strip(),
                    fonte=f"{base}/{slug}/remuneracao?periodo={ano}-{mes:02d}",
                    coletado_em=date.today().isoformat()))
    resumo = {"consulta": f"{base}/{slug}/remuneracao", "meses_publicados": len(publicados),
              "ultimo_mes": f"{publicados[0][0]}-{publicados[0][1]:02d}" if publicados else "",
              "cargos": "; ".join(sorted(cargos))}
    return out, resumo
