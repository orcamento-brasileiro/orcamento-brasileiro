"""Robô da Barco Digital (sites *.to.gov.br e *.to.leg.br no Tocantins e no Amazonas, feitos em Vue).

A Barco Digital faz o site e o portal da transparência, mas a folha vem de outro sistema, que muda de órgão para órgão.
Como a página faz, sem login nem captcha:
1. O HTML do site traz o endereço da API da Barco em `"VITE_API":"https://api-<órgão>.barcodigital.com.br/api/"`.
2. `GET <api>/publico/transparencia/menu/sub-menu/info/<item>` (o item é o trecho depois de /transparencia/ no link,
   ex.: "servidores") devolve o grupo do menu com os itens. O item da folha diz de onde ela vem:
   `link.sistema_gestao` = {"nome": "Megasoft" | "Fiorilli" | "PRODATA", "base_url": ...}, ou um `link_externo`
   (página de outra empresa aberta dentro do site).
3. Conforme o sistema:
   - Megasoft (a maioria): o mesmo cliente de `robos/megasoft.py`, no portal <sub>.megasofttransparencia.com.br;
   - Fiorilli: o robô de `robos/fiorilli.py`, na base que o menu dá;
   - PRODATA (Araguaína): a própria API da Barco repassa a consulta (`POST <api>/publico/integrador/prodata` com
     {base_url, caminho, filtros, pagina, itens}). `/rest/cargoController/autoComplete` acha o código do cargo e
     `/rest/folhaContratoController/getDadosDoPortal` dá a folha do mês com nome, cargo, proventos e líquido;
   - portalremuneracao.com.br (página externa): `GET /data?referencia=MM/AAAA` dá a folha do mês em JSON;
   - outras páginas externas (7Focus, Centi...) ficam "sem consulta" com o nome do endereço.

Só os cargos de mandato são guardados. O CPF nunca é lido: as linhas são montadas só com nome, cargo e valores.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import replace
from datetime import date
from urllib.parse import urlencode, urlsplit

from ..comum import Http, Linha, SemConsulta, anotar_barreira, mandato, sem_acento
from . import fiorilli as fio
from . import megasoft as ms

EMPRESAS = ("barco-digital",)
EMPRESA = "barco-digital"
INFO = "/publico/transparencia/menu/sub-menu/info/"
PRODATA = "/publico/integrador/prodata"
PRODATA_ITENS = 25    # a ponte da Barco erra com páginas maiores
_API = re.compile(r'"VITE_API"\s*:\s*"([^"]+)"')
_FOLHA = re.compile(r"servidor|folha|remunera[cç][aã]o (de|dos) servidores", re.I)
_NAO_FOLHA = re.compile(r"tabela|estrutura|estagi|terceiriz|cedid|plano|concurso|diaria", re.I)
TERMOS_PRODATA = ("PREFEIT", "VICE", "VEREAD", "PRESIDENTE")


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


def _antes(ano: int, mes: int, n: int) -> list[tuple[int, int]]:
    """Os n meses até (ano, mes), do mais novo ao mais velho."""
    out = []
    for _ in range(n):
        out.append((ano, mes))
        ano, mes = (ano - 1, 12) if mes == 1 else (ano, mes - 1)
    return out


# --- o portal da Barco ---

def site(link: str) -> str:
    u = urlsplit((link or "").strip())
    if not u.netloc:
        raise SemConsulta(f"link sem endereço: {link}")
    return f"{u.scheme or 'https'}://{u.netloc}"


def item_do_link(link: str) -> str:
    """O item do menu no link: .../transparencia/servidores/35?chave=... -> "servidores"."""
    m = re.search(r"/transparencia/([^/?#]+)", urlsplit(link or "").path + "/")
    return m.group(1) if m else ""


# Os sites mais novos (06/12/2026: Ananás, Luzinópolis, Nova Olinda...) não trazem mais o VITE_API no HTML; a API
# aparece nas imagens de pré-visualização: <meta property="og:image" content="https://api-<órgão>.barcodigital.com.br/api/publico/favicon">.
_API_IMAGEM = re.compile(r"(https://api-[\w-]+\.barcodigital\.com\.br/api)/publico/")


def api_do_site(base: str, http: Http) -> str:
    st, corpo = http.chamar(base + "/transparencia", None, {"Accept": "text/html,*/*"})
    pagina = corpo.decode("utf-8", "replace") if st < 400 else ""
    m = _API.search(pagina) or _API_IMAGEM.search(pagina)
    if not m:
        raise SemConsulta(f"o site {base} não mostra a API da Barco Digital ({st})")
    return m.group(1).replace("\\/", "/").rstrip("/")


def menu(api: str, item: str, http: Http) -> list[dict]:
    """Os itens do grupo do menu que tem `item` (vazio se o item não existe)."""
    st, corpo = http.chamar(api + INFO + item)
    try:
        d = json.loads(corpo or b"null")
    except ValueError:
        return []
    return (d or {}).get("submenu") or [] if st < 400 and isinstance(d, dict) else []


def _nota(s: dict) -> int:
    """Quanto o item do menu parece ser a folha (menor é melhor; 9 = não é)."""
    comp = ((s.get("link") or {}).get("componente") or "")
    texto = f"{s.get('slug') or ''} {s.get('nome') or ''}"
    if _NAO_FOLHA.search(texto):
        return 9
    if comp in ("Servidor", "Folha"):
        return 0
    if _FOLHA.search(texto) and (s.get("link_externo") or (s.get("link") or {}).get("sistema_gestao")):
        return 1
    return 9


def item_da_folha(api: str, item: str, http: Http) -> dict:
    vistos = []
    for nome in dict.fromkeys([item, "servidores"]):
        if not nome:
            continue
        itens = menu(api, nome, http)
        vistos += itens
        bons = sorted((_nota(s), i, s) for i, s in enumerate(itens) if _nota(s) < 9)
        if bons:
            return bons[0][2]
    raise SemConsulta("o menu da transparência não tem a folha dos servidores"
                      + ("" if vistos else f" (item '{item or 'servidores'}' não encontrado)"))


# --- Megasoft e Fiorilli: os robôs que já existem ---

def por_megasoft(orgao: dict, meses: int, base_url: str, fonte: str, http: Http) -> tuple[list[Linha], dict]:
    host = urlsplit(base_url).netloc.lower()
    if not host.endswith("." + ms.DOMINIO):
        raise SemConsulta(f"endereço da Megasoft fora do padrão: {base_url}")
    m = ms.Megasoft(host.removesuffix("." + ms.DOMINIO).removeprefix("www."), http)
    cfg = m.config()
    if not cfg:
        raise SemConsulta(f"o portal da Megasoft {host} não responde")
    nota = confere_megasoft(cfg, orgao, m.sub)
    if nota is None:
        raise SemConsulta(f"o portal da Megasoft {host} é de outro órgão "
                          f"({cfg.get('tituloDoTopo') or ''} {cfg.get('cidade') or ''})".strip())
    ultimo, por_mes = ms.ler_folha(m, meses, m.um("megasoft/cargos"))
    return ms.montar(orgao, EMPRESA, f"megasoft:{m.sub}{nota}", ultimo, por_mes, fonte)


def confere_megasoft(cfg: dict, orgao: dict, sub: str) -> str | None:
    """O portal da Megasoft que o menu da Barco aponta é deste órgão? "" se sim, uma nota se sim com ressalva,
    None se não. Além do `megasoft.confere`, aceita (o menu do próprio site já aponta este portal):
    - a cidade com o estado escrito por extenso ou errado ("RIO SONO - TOCONTINS");
    - a configuração ainda "em implantação" (cidade "Implantacao", título "Prefeitura de"), quando o endereço é
      o da Câmara ou da prefeitura da cidade (camaraitaguatins, itaguatins)."""
    if ms.confere(cfg, orgao):
        return ""
    if (cfg.get("uf") or "").upper() != orgao["uf"].upper():
        return None
    cidade = ms._slug(cfg.get("cidade") or "")
    mun = ms._slug(orgao["municipio"])
    titulo = sem_acento(cfg.get("tituloDoTopo") or "")
    e_camara = "CAMARA" in titulo or "LEGISLATIV" in titulo
    if cidade.startswith(mun) and e_camara == (orgao["orgao"] == "camara"):
        return ""
    if cidade == "implantacao":
        esperado = ("camara" + mun, "cm" + mun) if orgao["orgao"] == "camara" else (mun, "prefeitura" + mun)
        if sub in esperado:
            return " (configuração do portal em implantação)"
    return None


class FiorilliBarco(fio.Fiorilli):
    """O cliente da Fiorilli com dois passos a mais que alguns portais pedidos pela Barco precisam (Envira):
    Servidores.aspx dá erro 500 sem a sessão que a página inicial cria, e abre sem mês ("Mês de Referência:
    à Pesquisar...") até alguém pesquisar um."""

    def abrir(self) -> str:
        st, _ = self.http.pedir(self.base + "Default.aspx", tentativas=1, tempo=30)
        if st >= 500:
            raise ConnectionError(f"o portal da Fiorilli {self.base} respondeu com erro {st}")
        p = super().abrir()
        if not fio.mes_da_pagina(p):
            self.trocar_mes(date.today().month)
            p = self.pagina
        return p


def por_fiorilli(orgao: dict, meses: int, base_url: str, fonte: str) -> tuple[list[Linha], dict]:
    linhas, resumo = fio.coletar(orgao, meses, FiorilliBarco(fio.base(base_url)))
    resumo["consulta"] = f"fiorilli:{resumo.get('consulta')}"
    return [replace(x, empresa=EMPRESA, fonte=fonte) for x in linhas], resumo


# --- PRODATA, pela ponte da API da Barco ---

class Prodata:
    def __init__(self, api: str, base_url_adm: str, caminho: str, http: Http, tentativas: int = 4):
        self.api, self.base, self.caminho, self.http, self.tentativas = api, base_url_adm, caminho, http, tentativas

    def pedir(self, caminho: str, filtros: dict, **extra):
        corpo = {"base_url": self.base, "caminho": caminho, "filtros": filtros, **extra}
        for i in range(self.tentativas):
            st, dados = self.http.chamar(self.api + PRODATA, corpo)
            try:
                d = json.loads(dados or b"null")
            except ValueError:
                d = None
            if st < 400 and not (isinstance(d, dict) and d.get("ok") is False):
                return d
            time.sleep(2 * (i + 1))  # a ponte às vezes responde "erro no servidor" e acerta na vez seguinte
        raise ConnectionError(f"Prodata {caminho}: {st} {dados[:120]!r}")

    def cargos(self) -> list[tuple[int, str]]:
        achados = {}
        for termo in TERMOS_PRODATA:
            for c in self.pedir("/rest/cargoController/autoComplete", {
                    "remove_cargo_11": True, "tabela": {"descricao": termo}, "isConsultaText": False,
                    "nomeTelaAtualAutocomplete": None, "propriedadeValor": "id_cargo",
                    "propriedadeDescricao": "descricao", "moduloAtual": "TRANSPARENCIA",
                    "descricaoModuloAtual": "transparencia"}) or []:
                if mandato(c.get("descricao") or ""):
                    achados[c["id_cargo"]] = c["descricao"]
        return sorted(achados.items())

    def folha(self, ano: int, mes: int, cargo: int, situacao: str) -> list[dict]:
        filtros = {"mesProventos": f"{mes:02d}", "situacao": situacao, "anoProventos": ano, "tipo": "A",
                   "gestao": None, "id_afast": None, "matricula": None, "setor": None, "vinculo": None,
                   "cargo": cargo, "funcao": None, "ano": ano, "exercicio": ano, "cedido_recebido": None,
                   "tipo_pesquisa": 3, "formatoArquivoRelatorio": "PDF", "tabela": {}, "isConsultaText": False,
                   "nomeTelaAtualAutocomplete": None, "propriedadeValor": "matricula",
                   "propriedadeDescricao": "nome_pessoa", "moduloAtual": "TRANSPARENCIA",
                   "descricaoModuloAtual": "transparencia", "mes": mes}
        out, pagina = [], 1
        while True:
            r = self.pedir(self.caminho, filtros, pagina=pagina, itens=PRODATA_ITENS) or {}
            out += r.get("registros") or []
            if pagina >= int(r.get("total_paginas") or 0):
                return out
            pagina += 1


def por_prodata(orgao: dict, meses: int, api: str, item: dict, fonte: str, http: Http,
                hoje: date | None = None) -> tuple[list[Linha], dict]:
    link = item.get("link") or {}
    sg = link.get("sistema_gestao") or {}
    p = Prodata(api, sg.get("base_url_adm") or sg.get("base_url") or "", link.get("link") or "", http)
    cargos = p.cargos()
    hoje = hoje or date.today()
    resumo = {"consulta": f"prodata:{p.base}", "ultimo_mes": "", "meses_publicados": 0, "cargos": ""}
    if not cargos:
        return [], resumo
    coletado_em = date.today().isoformat()
    out: list[Linha] = []
    publicados: list[tuple[int, int]] = []
    for ano, mes in _antes(hoje.year, hoje.month, meses + 3):  # o mês corrente quase sempre ainda está vazio
        if len(publicados) >= meses:
            break
        vistos = set()
        for cid, _ in cargos:
            for sit in ("A", "I"):  # ativos e exonerados (quem saiu depois ainda recebeu naquele mês)
                for r in p.folha(ano, mes, cid, sit):
                    cargo = (r.get("cargo") or "").strip()
                    m = mandato(cargo)
                    chave = (r.get("matricula"), r.get("ano"), r.get("mes"))
                    if not m or chave in vistos or (r.get("ano"), r.get("mes")) != (ano, mes):
                        continue
                    vistos.add(chave)
                    extras = sum(_num(r.get(k)) or 0 for k in ("proventos_13", "proventos_ferias", "proventos_rescisao"))
                    out.append(Linha(
                        ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                        municipio=orgao["municipio"], orgao=orgao["orgao"], empresa=EMPRESA, mandato=m,
                        nome=(r.get("nome_servidor") or "").strip(), cargo=cargo, competencia=f"{ano}-{mes:02d}",
                        bruto=_num(r.get("proventos")),
                        # o líquido é do mês inteiro: com 13º, férias ou rescisão ele não é só da folha mensal
                        liquido=_num(r.get("liquido")) if not extras else None,
                        situacao="Exonerado" if r.get("data_deslig") else "Ativo", fonte=fonte,
                        coletado_em=coletado_em))
        if vistos:
            publicados.append((ano, mes))
        elif publicados:
            break  # buraco depois de meses com folha: para aqui
    resumo.update(ultimo_mes="%d-%02d" % publicados[0] if publicados else "", meses_publicados=len(publicados),
                  cargos="; ".join(sorted({x.cargo for x in out})))
    return out, resumo


# --- portalremuneracao.com.br (página externa) ---

def eleito_pr(cargo: str, vinculo: str, orgao: str) -> str | None:
    """comum.mandato; numa Câmara, o vínculo "ELETIVOS" também é vereador ("PREDIDENTE DA CAMARA", com erro)."""
    m = mandato(cargo)
    if m:
        return m
    if orgao == "camara" and re.search(r"ELETIV", sem_acento(vinculo)):
        return "vereador"
    return None


def por_portalremuneracao(orgao: dict, meses: int, externo: str, http: Http) -> tuple[list[Linha], dict]:
    u = urlsplit(externo)
    base = f"{u.scheme}://{u.netloc}"
    st, corpo = http.chamar(base + "/", None, {"Accept": "text/html,*/*"})
    if st >= 400:
        raise ConnectionError(f"{base}: {st}")
    refs = re.findall(r'<option value="(\d{2}/\d{4})"', corpo.decode("utf-8", "replace"))
    refs = sorted(dict.fromkeys(refs), key=lambda r: (r[3:], r[:2]), reverse=True)[:meses]
    coletado_em = date.today().isoformat()
    out: list[Linha] = []
    publicados = []
    for ref in refs:
        st, corpo = http.chamar(base + "/data?" + urlencode({"referencia": ref, "nome": "", "draw": 1, "start": 0,
                                                             "length": 5000}),
                                None, {"X-Requested-With": "XMLHttpRequest"})
        if st >= 400:
            raise ConnectionError(f"{base}/data {ref}: {st}")
        regs = (json.loads(corpo or b"null") or {}).get("data") or []
        if regs:
            publicados.append(ref)
        for r in regs:
            cargo = (r.get("cargo_funcao") or "").strip()
            m = eleito_pr(cargo, r.get("vinculo") or "", orgao["orgao"])
            if not m or not re.search(r"MENSAL", sem_acento(r.get("tipo_folha") or "MENSAL")):
                continue
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa=EMPRESA, mandato=m,
                nome=(r.get("nome") or "").strip(), cargo=cargo, competencia=f"{ref[3:]}-{ref[:2]}",
                bruto=_num(r.get("valor")), liquido=_num(r.get("liquido")),
                situacao=(r.get("tipo_folha") or "").strip(), fonte=base + "/", coletado_em=coletado_em))
    resumo = {"consulta": f"portalremuneracao:{u.netloc}",
              "ultimo_mes": f"{publicados[0][3:]}-{publicados[0][:2]}" if publicados else "",
              "meses_publicados": len(publicados), "cargos": "; ".join(sorted({x.cargo for x in out}))}
    return out, resumo


# --- o robô ---

def coletar(orgao: dict, meses: int, http: Http | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    http = http or Http()
    base = site(orgao["link"])
    api = api_do_site(base, http)
    item = item_da_folha(api, item_do_link(orgao["link"]), http)
    fonte = f"{base}/transparencia/{item.get('slug') or 'servidores'}"
    link = item.get("link") or {}
    sg = link.get("sistema_gestao") or {}
    sistema = sem_acento(sg.get("nome") or "")
    externo = (item.get("link_externo") or "").strip()
    if link.get("componente") in ("Servidor", "Folha") and sistema == "MEGASOFT" and sg.get("base_url"):
        return por_megasoft(orgao, meses, sg["base_url"], fonte, http)
    if link.get("componente") == "Servidor" and sistema == "FIORILLI" and sg.get("base_url"):
        return por_fiorilli(orgao, meses, sg["base_url"], fonte)
    if sistema == "PRODATA":
        return por_prodata(orgao, meses, api, item, fonte, http)
    if "portalremuneracao.com.br" in externo:
        return por_portalremuneracao(orgao, meses, externo, http)
    if "centi.com.br" in externo:
        # A Centi exige hCaptcha; o robô da Centi resolve pelo Bright Data Scraping Browser.
        from . import centi
        anotar_barreira("captcha")
        linhas, resumo = centi.coletar({**orgao, "link": externo}, meses)
        return [replace(x, empresa=EMPRESA, fonte=fonte) for x in linhas], {
            **resumo, "consulta": f"centi:{resumo.get('consulta', '')}"}
    if externo:
        raise SemConsulta(f"a folha fica em outra empresa, aberta dentro do site: {urlsplit(externo).netloc}")
    raise SemConsulta(f"a folha usa um sistema que o robô não lê: {sg.get('nome') or link.get('componente')}")
