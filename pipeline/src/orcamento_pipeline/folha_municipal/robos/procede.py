"""Robô da Procede (procede.org): sites de prefeituras e Câmaras da Bahia (`<órgão>.ba.gov.br`, em Next.js).

A Procede faz o site do órgão. A página `/transparencia/servidores/` dele ("Quem trabalha na administração municipal,
cargo e remuneração") vem vazia em todos os órgãos vistos em 06/12/2026 ("Nenhum servidor cadastrado."). A folha de
verdade está no portal de outra empresa, e o caminho é o item de folha da página `/transparencia/` do site, com o texto
"Folha de Pagamento", "Servidores (Folha de Pagamento)", "Remuneração dos Funcionários" ou "Servidores". O robô lê
esse link e passa a coleta ao robô do sistema de destino:

- Fator Sistemas (`transparencia.fatorsistemas.com.br/dados/folhapag.php?id=...`): `robos/fator.py`;
- Transparência 131 (`impublicacoes.org/transparencia131/folhapag*.php?id=...`): `robos/impublicacoes.py`;
- Webrun da Solarinfo, KBF e outros (`.../webrun5/form.jsp?...`): `robos/webrun.py`.

Ficam `sem-consulta`, com o motivo:
- Keep Informática (`keepinformatica.com.br/portal/web/site/gasto-pessoal`): a página manda para o login;
- o link de folha que volta à página `/transparencia/servidores/` do próprio site (Câmara de Tanque Novo), vazia;
- qualquer outro destino.
Itens de estagiários, terceirizados, "anos anteriores" e do SAAE não contam. As linhas saem com `empresa="procede"`.
"""

from __future__ import annotations

import re
from urllib.parse import urlsplit

from ..comum import Linha, SemConsulta, sem_acento
from . import fator, impublicacoes, webrun
from ._mensal import Sessao
from ._repasse import host, links, repassar

EMPRESAS = ("outra:procede.org",)
EMPRESA = "procede"
_FOLHA = re.compile(r"FOLHA DE PAGAMENTO|REMUNERACAO DOS (FUNCIONARIOS|SERVIDORES)|^SERVIDORES\b")
_FORA = re.compile(r"ESTAGIARI|TERCEIRIZ|ANTERIOR|ESTATUTO|SAAE|CONCURSO|SELETIVO")
ROBOS = {"fator": (fator.coletar, "Fator Sistemas"),
         "impublicacoes": (impublicacoes.coletar, "Transparência 131 (impublicacoes.org)"),
         "webrun": (webrun.coletar, "Webrun")}


def site(orgao: dict) -> str:
    """https://<host> do site do órgão (o link do PNTP, ou a coluna `site`)."""
    for u in (orgao.get("link"), orgao.get("site")):
        p = urlsplit((u or "").strip())
        if p.netloc:
            return f"https://{p.netloc}"
    raise SemConsulta(f"órgão sem endereço: {orgao.get('link')!r}")


def itens_de_folha(pagina: str, base: str) -> list[tuple[str, str]]:
    """[(texto, url)] dos itens de folha da página de transparência, na ordem da página."""
    out = []
    for txt, url in links(pagina, base):
        t = sem_acento(txt).strip()
        if t and _FOLHA.search(t) and not _FORA.search(t) and (txt, url) not in out:
            out.append((txt, url))
    return out


def sistema(url: str) -> str:
    h = host(url)
    if h.endswith("fatorsistemas.com.br"):
        return "fator"
    if h.endswith("impublicacoes.org"):
        return "impublicacoes"
    if re.search(r"(kbfsistemas\.com\.br|solarinfo\.com\.br|sistemasonline\.net\.br|esocialconsultoria\.com)$", h):
        return "webrun"
    if "keepinformatica" in h:
        return "keep"
    return ""


def coletar(orgao: dict, meses: int, s: Sessao | None = None, robos: dict | None = None
            ) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados, pelo portal para onde o site da Procede manda."""
    s = s or Sessao(tempo=60)
    robos = robos or ROBOS
    base = site(orgao)
    pagina = s.texto(base + "/transparencia/")
    itens = itens_de_folha(pagina, base)
    if not itens:
        raise SemConsulta(f"{base}/transparencia/ não tem item de folha de pagamento")
    motivos = []
    for txt, url in itens:
        qual = sistema(url)
        if qual in robos:
            coletar_destino, nome = robos[qual]
            try:
                return repassar(orgao, meses, url, coletar_destino, nome, EMPRESA)
            except SemConsulta as e:
                motivos.append(str(e))
                continue
        if qual == "keep":
            motivos.append(f"a folha fica no portal da Keep Informática ({url}), que pede login")
        elif host(url) == host(base):
            vazia = "Nenhum servidor cadastrado" in s.texto(url)
            motivos.append(f"o item \"{txt}\" leva à página do próprio site ({url})"
                           + (", que não tem servidor cadastrado" if vazia else ", sem folha mensal que o robô leia"))
        else:
            motivos.append(f"o item \"{txt}\" leva a outro sistema ({host(url)}), que este robô não lê")
    raise SemConsulta("; ".join(motivos))
