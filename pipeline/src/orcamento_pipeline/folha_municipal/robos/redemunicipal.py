"""Robô da Rede Municipal (portal "MG Cidades", mgcidades.redemunicipal.com.br): prefeituras e Câmaras de MG.

Como a página faz, sem captcha nem login:
1. O link traz o domínio e a organização: mgcidades.redemunicipal.com.br/{domínio}/{organização}/dados/...
2. `api2.redemunicipal.com.br/servercad/pub/organizacao/{organização}` dá o nome, a sigla e o CNPJ do órgão
   (e `ocultarContasPublicas`, quando o órgão escondeu os dados).
3. `contaspublicassiapfolha.redemunicipal.com.br/pub/{domínio}/portal-transparencia/folha?cnpj=&ano=&mes=&organizacao=`
   devolve a folha inteira do mês, sem paginar e sem CPF: [{"matriculanome": "006158 - NOME", "vinculo", "funcaocargo",
   "tipo": "Pagamento" | "Férias" | "Décimo Terceiro"..., "proventototal", "chave"}]. Um mês ainda não publicado vem [].
4. `.../folha/detalhe?chave=...&organizacao=...` dá as rubricas de uma linha (vlrprovento, vlrdesconto): o líquido é
   proventos menos descontos, como a página calcula.

A folha não filtra por cargo, então ela chega inteira e só os eleitos ficam (os outros nem são guardados). Só entra o
tipo "Pagamento" (a folha do mês); férias, 13º e diferenças ficam de fora, como nos outros robôs.

Nas Câmaras, a Mesa aparece com o cargo "PRESIDENTE", "VICE-PRESIDENTE" ou "SECRETÁRIO" e o vínculo "Agente Político":
são vereadores. Fora da Câmara, "Agente Político" também inclui secretários municipais, então lá vale só o cargo.

Todos os órgãos estão no mesmo servidor: o robô usa um cliente só, com uma chamada por vez, mesmo com --paralelo.
"""

from __future__ import annotations

import json
import re
import threading
from datetime import date
from urllib.parse import quote

from ..comum import Http, Linha, SemConsulta, mandato, sem_acento

EMPRESAS = ("outra:redemunicipal.com.br",)
CAD = "https://api2.redemunicipal.com.br/servercad/pub/organizacao/{org}"
FOLHA = "https://contaspublicassiapfolha.redemunicipal.com.br/pub/{dom}/portal-transparencia/folha"
PAGINA = ("https://mgcidades.redemunicipal.com.br/{dom}/{org}/dados/acesso-informacao/remuneracao-mensal-servidores"
          "?ano={ano}&mes={mes}")
TIPO_MENSAL = "PAGAMENTO"
MESA = re.compile(r"^\s*(VICE[\s\-]*)?PRESIDENTE\b|^\s*(\d+\s*[OA]?\W*\s*)?SECRETARI[OA]\b|^\s*MEMBRO\s+DA\s+MESA\b")
VOLTA_MAX = 36   # meses para trás, a partir de hoje, à procura de folha publicada


class RedeMunicipal:
    """Um cliente para todos os órgãos: o servidor é um só, então uma chamada por vez."""

    def __init__(self, http: Http | None = None):
        self.http = http or Http(pausa=0.4)
        self._trava = threading.Lock()

    def json(self, url: str):
        with self._trava:
            st, dados = self.http.chamar(url)
        if st >= 400:
            raise ConnectionError(f"Rede Municipal {url}: {st} {dados[:150]!r}")
        return json.loads(dados or b"null")

    def organizacao(self, org: int) -> dict:
        return self.json(CAD.format(org=org)) or {}

    def folha(self, dom: int, org: int, cnpj: str, ano: int, mes: int) -> list[dict]:
        r = self.json(FOLHA.format(dom=dom) + f"?cnpj={quote(cnpj)}&ano={ano}&mes={mes}&organizacao={org}")
        if isinstance(r, dict):   # por via das dúvidas, se um dia vier paginada
            return r.get("content") or []
        return r if isinstance(r, list) else []

    def detalhe(self, dom: int, org: int, chave: str) -> list[dict]:
        r = self.json(FOLHA.format(dom=dom) + f"/detalhe?chave={quote(chave)}&organizacao={org}")
        return r if isinstance(r, list) else []


_CLIENTE = RedeMunicipal()


def ler_link(link: str) -> tuple[int, int]:
    m = re.search(r"redemunicipal\.com\.br/(\d+)/(\d+)", link or "")
    if not m:
        raise SemConsulta(f"link sem domínio e organização da Rede Municipal: {link}")
    return int(m.group(1)), int(m.group(2))


def mandato_rm(cargo: str, vinculo: str, orgao: str) -> str | None:
    """O mandato pelo cargo; na Câmara, a Mesa (Presidente, Vice, Secretário) com vínculo de agente político."""
    m = mandato(cargo)
    if m:
        return m
    if orgao == "camara" and "AGENTE POLITICO" in sem_acento(vinculo) and MESA.search(sem_acento(cargo)):
        return "vereador"
    return None


def nome_sem_matricula(matriculanome: str) -> str:
    return re.sub(r"^\s*\d+\s*-\s*", "", matriculanome or "").strip()


def _num(v) -> float | None:
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        s = str(v).replace("R$", "").strip().replace(".", "").replace(",", ".")
        try:
            return float(s)
        except ValueError:
            return None


def _meses_para_tras(hoje: date):
    a, m = hoje.year, hoje.month
    for _ in range(VOLTA_MAX):
        yield a, m
        a, m = (a, m - 1) if m > 1 else (a - 1, 12)


def coletar(orgao: dict, meses: int, rm: RedeMunicipal | None = None,
            hoje: date | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    rm = rm or _CLIENTE
    hoje = hoje or date.today()
    dom, org = ler_link(orgao["link"])
    cad = rm.organizacao(org)
    if not cad.get("cnpj"):
        raise SemConsulta(f"organização {org} sem cadastro na Rede Municipal")
    if cad.get("ocultarContasPublicas"):
        raise SemConsulta(f"organização {org}: o órgão escondeu os dados no portal")
    cnpj = str(cad["cnpj"])

    publicados: list[tuple[int, int]] = []
    eleitos: list[tuple[int, int, dict, str]] = []   # (ano, mês, linha da folha, mandato)
    cargos: set[str] = set()
    vazios_seguidos = 0
    for ano, mes in _meses_para_tras(hoje):
        folha = rm.folha(dom, org, cnpj, ano, mes)
        mensal = [r for r in folha if sem_acento(r.get("tipo") or "").strip() == TIPO_MENSAL]
        if not mensal:
            vazios_seguidos += 1
            if publicados and vazios_seguidos >= 12:   # parou de publicar há um ano: não adianta voltar mais
                break
            continue
        vazios_seguidos = 0
        publicados.append((ano, mes))
        for r in mensal:
            cargo = str(r.get("funcaocargo") or "").strip()
            m = mandato_rm(cargo, str(r.get("vinculo") or ""), orgao["orgao"])
            if m:
                eleitos.append((ano, mes, r, m))
                cargos.add(cargo)
        if len(publicados) >= meses:
            break
    if not publicados:
        raise SemConsulta(f"organização {org}: folha vazia nos últimos {VOLTA_MAX} meses")

    resumo = {"consulta": f"{dom}/{org}", "meses_publicados": len(publicados),
              "ultimo_mes": f"{publicados[0][0]}-{publicados[0][1]:02d}", "cargos": "; ".join(sorted(cargos))}
    hoje_txt = date.today().isoformat()
    out = []
    for ano, mes, r, m in eleitos:
        liquido = None
        if r.get("chave"):
            try:
                rub = rm.detalhe(dom, org, str(r["chave"]))
                if rub:
                    prov = sum(_num(x.get("vlrprovento")) or 0 for x in rub)
                    desc = sum(_num(x.get("vlrdesconto")) or 0 for x in rub)
                    liquido = round(prov - desc, 2)
            except (ConnectionError, ValueError):
                liquido = None   # sem o detalhe, fica só o bruto
        out.append(Linha(
            ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"], municipio=orgao["municipio"],
            orgao=orgao["orgao"], empresa=orgao.get("empresa") or EMPRESAS[0], mandato=m,
            nome=nome_sem_matricula(str(r.get("matriculanome") or "")), cargo=str(r.get("funcaocargo") or "").strip(),
            competencia=f"{ano}-{mes:02d}", bruto=_num(r.get("proventototal")), liquido=liquido,
            situacao=str(r.get("vinculo") or "").strip(),
            fonte=PAGINA.format(dom=dom, org=org, ano=ano, mes=mes), coletado_em=hoje_txt))
    return _juntar_matriculas(out), resumo


def _juntar_matriculas(linhas: list[Linha]) -> list[Linha]:
    """Uma linha por pessoa e mês: quem tem duas matrículas no mesmo mês (ex.: o prefeito interino que ainda recebe
    um resto do vínculo antigo) fica com a soma, e a `situacao` diz quantas linhas foram somadas."""
    grupos: dict[tuple, list[Linha]] = {}
    for x in linhas:
        grupos.setdefault((sem_acento(x.nome), x.mandato, x.competencia), []).append(x)
    out = []
    for g in grupos.values():
        x = g[0]
        if len(g) > 1:
            g.sort(key=lambda y: -(y.bruto or 0))
            x = g[0]
            x.bruto = round(sum(y.bruto or 0 for y in g), 2)
            liquidos = [y.liquido for y in g]
            x.liquido = round(sum(liquidos), 2) if None not in liquidos else None
            x.situacao = f"{x.situacao}; soma de {len(g)} matrículas".lstrip("; ")
        out.append(x)
    return out
