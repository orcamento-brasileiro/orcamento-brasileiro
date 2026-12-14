"""Robô da folha da Prefeitura de Vitória/ES (TransparenciaWeb, `Pessoal.Servidor.aspx`).

A página de pessoal (`https://transparencia.vitoria.es.gov.br/Pessoal.Servidor.aspx`) lista a folha nominal do mês:
servidor, lotação, quadro, cargo, remuneração bruta, descontos e remuneração líquida. Ela fica atrás do desafio
anti-robô **F5 TSPD** (`/TSPD/`, `window["bobcmn"]`, cookies `TSPD_101*`): um GET sem JavaScript recebe a tela do
desafio, não o formulário. O robô abre a página num Chromium local (Playwright); o desafio se resolve sozinho no
navegador real e o `aspnetForm` carrega.

Da página o robô lê o campo escondido `hfUrlAPI`, o endereço da API pública do mesmo portal
(`https://wstransparencia.vitoria.es.gov.br/api`), e usa `GET <api>/pessoal/servidor?exercicio=AAAA&mes=M` para
pegar a folha inteira do mês em JSON (ServidorNome, CargoNome, QuadroNome, RemuneracaoBruta, RemuneracaoLiquida...,
sem CPF). Mês sem folha vem `[]`. A API é pública e não passa pelo TSPD, mas a página é aberta primeiro para
descobrir o endereço e confirmar que o desafio não barrou.

O prefeito e o vice são achados pelo nome: para cada eleito de 2024 do TSE (`comum.eleitos_2024`, por `comum.so_letras`)
o robô procura a pessoa na folha. O mandato segue o cargo do mês (`comum.mandato`): a vice que assume a prefeitura
(Cristhine Samorini, desde 05/2026) aparece como "PREFEITO" na folha e recebe como prefeita, então vira mandato
prefeito nesses meses. Só quando o cargo do mês não diz o mandato (a vice como "Secretário Municipal de ...",
04/2026) vale o do TSE. Quando o nome aparece em mais de uma linha no mês (a pessoa em outra função), vale a linha
cujo cargo é de prefeito ou vice, depois a que casa com o mandato do TSE e, depois, a que tem valor. O CPF nunca é lido.
"""

from __future__ import annotations

import json
import re
import urllib.parse
from datetime import date

from ..comum import UA, Linha, SemConsulta, eleitos_2024, mandato, so_letras

EMPRESAS = ("vitoria",)
QUERO = ("PREFEITO", "VICE-PREFEITO")
PERIODOS = ["tpJaneiro", "tpFevereiro", "tpMarco", "tpAbril", "tpMaio", "tpJunho", "tpJulho", "tpAgosto",
            "tpSetembro", "tpOutubro", "tpNovembro", "tpDezembro"]
MESES_VAZIOS = 6
TEMPO = 90_000   # ms


def _limpo(s) -> str:
    return re.sub(r"\s+", " ", str(s or "")).strip()


def _num(v) -> float | None:
    if isinstance(v, (int, float)):
        return round(float(v), 2)
    s = str(v if v is not None else "").replace("R$", "").replace("\xa0", "").strip()
    if not s:
        return None
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    try:
        return round(float(s), 2)
    except ValueError:
        return None


def ler_api(pagina: str) -> str | None:
    """O endereço da API pública guardado no campo escondido `hfUrlAPI`."""
    m = re.search(r'<input[^>]*name="[^"]*hfUrlAPI"[^>]*value="([^"]*)"', pagina) or \
        re.search(r'<input[^>]*value="([^"]*)"[^>]*name="[^"]*hfUrlAPI"', pagina)
    return m.group(1).replace("\\", "/").rstrip("/") if m and m.group(1) else None


def url_do_mes(link: str, ano: int, mes: int) -> str:
    """O link da página com o exercício, a periodicidade e o período do mês trocados."""
    u = urllib.parse.urlsplit(link)
    q = dict(urllib.parse.parse_qsl(u.query))
    q |= {"exercicio": str(ano), "periodicidade": "Mensal", "periodo": PERIODOS[mes - 1]}
    return urllib.parse.urlunsplit(("https", u.netloc, u.path, urllib.parse.urlencode(q), ""))


def _meses_para_tras(hoje: date):
    a, m = hoje.year, hoje.month
    while True:
        yield a, m
        a, m = (a, m - 1) if m > 1 else (a - 1, 12)


class Portal:
    """Abre a página num Chromium local (para passar o TSPD), descobre a API e lê a folha do mês por ela."""

    def __init__(self, link: str):
        self.link = link.strip()
        self.pagina_url = self.link
        self.api: str | None = None
        self._pw = self._browser = self._ctx = None

    def abrir(self) -> "Portal":
        from playwright.sync_api import sync_playwright

        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch(headless=True,
                                                 args=["--disable-blink-features=AutomationControlled",
                                                       "--no-sandbox"])
        self._ctx = self._browser.new_context(locale="pt-BR", user_agent=UA)
        pagina = self._ctx.new_page()
        pagina.goto(self.link, wait_until="domcontentloaded", timeout=TEMPO)
        try:
            # O TSPD pode recarregar/redirecionar a página: espera o formulário da folha aparecer de verdade.
            pagina.wait_for_selector("#aspnetForm", state="attached", timeout=TEMPO)
        except Exception as erro:  # noqa: BLE001
            html = pagina.content()
            desafio = bool(re.search(r"TSPD|bobcmn|/TSbd/", html))
            cookies = ", ".join(sorted({c["name"] for c in self._ctx.cookies()}))
            raise SemConsulta(
                f"o portal não entregou o formulário da folha (desafio F5 TSPD detectado: {desafio}); "
                f"url={pagina.url}; cookies={cookies}") from erro
        self.pagina_url = pagina.url
        self.api = ler_api(pagina.content())
        if not self.api:
            raise SemConsulta(f"a página abriu, mas sem o campo hfUrlAPI (endereço da API): {pagina.url}")
        return self

    def da_mes(self, ano: int, mes: int) -> list[dict] | None:
        """A folha inteira do mês pela API ([] = mês sem folha; None se a API falhar)."""
        url = f"{self.api}/pessoal/servidor?exercicio={ano}&mes={mes}"
        for tentativa in range(3):
            try:
                r = self._ctx.request.get(url, headers={"Accept": "application/json"}, timeout=TEMPO)
            except Exception:  # noqa: BLE001  (erro de rede passageiro)
                if tentativa == 2:
                    return None
                continue
            if r.status != 200:
                if r.status < 500 or tentativa == 2:
                    return None
                continue
            texto = r.text()
            if not texto.lstrip().startswith("["):
                return None
            try:
                dados = json.loads(texto)
            except ValueError:
                return None
            return dados if isinstance(dados, list) else None
        return None

    def fechar(self) -> None:
        for x in (self._ctx, self._browser):
            try:
                if x:
                    x.close()
            except Exception:  # noqa: BLE001
                pass
        if self._pw:
            self._pw.stop()


def _do_cargo(cargo: str) -> str | None:
    """O mandato que o cargo do mês diz (prefeito ou vice); None se o cargo é outra função."""
    m = mandato(cargo)
    return m if m in ("prefeito", "vice-prefeito") else None


def _melhores(regs: list[dict], cargos_tse: dict[str, str]) -> list[tuple]:
    """Uma linha por eleito no mês: a que melhor representa o mandato (cargo do portal casa com o do TSE, e tem valor)."""
    melhor: dict[str, tuple] = {}
    for r in regs:
        nome = _limpo(r.get("ServidorNome"))
        chave = so_letras(nome)
        cargo_tse = cargos_tse.get(chave)
        if not cargo_tse:
            continue
        cargo = _limpo(r.get("CargoNome"))
        bruto, liquido = _num(r.get("RemuneracaoBruta")), _num(r.get("RemuneracaoLiquida"))
        peso = (_do_cargo(cargo) is not None, mandato(cargo) == mandato(cargo_tse), bool(bruto), bool(liquido))
        if chave not in melhor or peso > melhor[chave][0]:
            melhor[chave] = (peso, nome, cargo_tse, cargo, bruto, liquido, _limpo(r.get("QuadroNome")))
    return [x[1:] for x in melhor.values()]


def coletar(orgao: dict, meses: int, portal: Portal | None = None, hoje: date | None = None
            ) -> tuple[list[Linha], dict]:
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("o `Pessoal.Servidor.aspx` de Vitória é a folha da Prefeitura; a Câmara é outro portal")
    cargos_tse = {so_letras(n): c for c, n in eleitos_2024(orgao["uf"], orgao["municipio"]) if c in QUERO}
    if not cargos_tse:
        raise SemConsulta("sem a lista de eleitos do TSE para achar prefeito e vice pelo nome")

    p = portal or Portal(orgao["link"])
    proprio = portal is None
    if proprio:
        p.abrir()
    try:
        hoje = hoje or date.today()
        publicados, vazios, out = [], 0, []
        for ano, mes in _meses_para_tras(hoje):
            if len(publicados) >= meses or vazios >= (MESES_VAZIOS if publicados else 2 * MESES_VAZIOS):
                break
            regs = p.da_mes(ano, mes)
            if not regs:
                vazios += 1
                continue
            vazios = 0
            comp = f"{ano}-{mes:02d}"
            publicados.append(comp)
            for nome, cargo_tse, cargo, bruto, liquido, quadro in _melhores(regs, cargos_tse):
                out.append(Linha(
                    ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                    municipio=orgao["municipio"], orgao="prefeitura", empresa="vitoria",
                    mandato=_do_cargo(cargo) or mandato(cargo_tse), nome=nome, cargo=cargo, competencia=comp, bruto=bruto,
                    liquido=liquido, situacao=quadro, fonte=url_do_mes(p.pagina_url, ano, mes),
                    coletado_em=date.today().isoformat()))
        if not publicados:
            raise SemConsulta(f"o portal não publicou a folha nos últimos {2 * MESES_VAZIOS} meses")
        return out, {"consulta": p.api, "ultimo_mes": publicados[0], "meses_publicados": len(publicados),
                     "cargos": "; ".join(sorted({x.cargo for x in out if x.cargo}))}
    finally:
        if proprio:
            p.fechar()
