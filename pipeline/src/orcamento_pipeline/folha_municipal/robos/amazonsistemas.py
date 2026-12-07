"""Robô do portal da Amazon Sistemas (app.amazonsistemas.com.br/transparenciaMunicipal<Cidade>), visto em 07/12/2026
na Prefeitura de Sapucaia (RJ).

O portal é um sistema Java (JSP) sem captcha e sem login. A tela "Pesquisar servidor pelo nome"
(`FichaFinanceiraController?action=tPublcacaoServidor`) é um formulário que o navegador manda assim:

    POST <cliente>/FichaFinanceiraController
         action=pesquisarPublicarServidor&nomeServidor=&tipo=MENSAL&exercicio=AAAA&mes=M

Com o nome em branco, volta a folha MENSAL inteira do mês numa tabela HTML (~3 MB em Sapucaia, latin-1): uma linha por
pessoa com entidade, mês/ano, nome, cargo, salário base, proventos, descontos e líquido, e logo abaixo uma linha com
lotação, vínculo e nível. O mês sem folha volta a tabela vazia. A matrícula e uma chave da pessoa vêm em comentários
HTML, que o robô apaga antes de ler.

O nome do cliente (`transparenciaMunicipalSapucaia`) vem do link do órgão, para valer em outras cidades da mesma
plataforma. Lê-se só a folha MENSAL (13º, férias, rescisão, adiantamento e complementar ficam de fora): bruto =
proventos, líquido = líquido, situação = vínculo ("Agente Político (M. Eletivo)"). A tabela junta as entidades da
cidade (prefeitura, fundos, instituto de previdência e, se houver, a Câmara): na prefeitura fica de fora a linha de
entidade da Câmara, e na Câmara só vale a entidade da Câmara.
"""

from __future__ import annotations

import re
from datetime import date

from ..comum import SemConsulta, sem_acento
from ._mensal import Sessao, percorrer
from ._tabela import linhas

EMPRESAS = ("outra:amazonsistemas.com.br",)
RAIZ = "https://app.amazonsistemas.com.br/"


def cliente(link: str) -> str:
    """O cliente no link: '.../transparenciaMunicipalSapucaia/servidores.jsp' -> 'transparenciaMunicipalSapucaia'."""
    m = re.search(r"amazonsistemas\.com\.br/(transparencia[A-Za-z0-9_\-]+)", link or "")
    if not m:
        raise SemConsulta(f"o link não diz o cliente da Amazon Sistemas: {link}")
    return m.group(1)


def _eh_camara(entidade: str) -> bool:
    return bool(re.search(r"\bCAMARA\b|LEGISLATIV", sem_acento(entidade)))


def ler_folha(pagina: str, ano: int, mes: int, orgao: str) -> list[dict]:
    """As pessoas da tabela do mês ({nome, cargo, bruto, liquido, situacao}), só as das entidades do órgão."""
    pagina = re.sub(r"<!--.*?-->", "", pagina, flags=re.S)   # matrícula e chave da pessoa
    out: list[dict] = []
    for c in linhas(pagina):
        if len(c) == 8:
            entidade, mes_ano, nome, cargo, _base, proventos, _descontos, liquido = c
            if mes_ano.strip() != f"{mes}/{ano}" and mes_ano.strip() != f"{mes:02d}/{ano}":
                continue
            if _eh_camara(entidade) != (orgao == "camara"):
                continue
            out.append({"nome": nome, "cargo": cargo, "bruto": proventos, "liquido": liquido, "situacao": ""})
        elif len(c) == 2 and sem_acento(c[1]).startswith("LOTA") and out:
            # "Lotação : X  Vínculo = : Agente Político (M. Eletivo)  Nível = : Y" é da pessoa de cima
            v = re.search(r"V\S*nculo\s*=?\s*:\s*(.*?)\s*N\S*vel\s*=", c[1])
            if v and not out[-1]["situacao"]:
                out[-1]["situacao"] = v.group(1).strip()
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    cli = cliente(orgao.get("link") or "")
    s = s or Sessao(pausa=0.6, tempo=120)
    url = f"{RAIZ}{cli}/FichaFinanceiraController"

    def buscar(ano: int, mes: int) -> list[dict]:
        st, _, corpo = s.pedir(url, {"action": "pesquisarPublicarServidor", "nomeServidor": "", "tipo": "MENSAL",
                                     "exercicio": str(ano), "mes": str(mes)})
        if st == 404:
            raise SemConsulta(f"a Amazon Sistemas não tem o cliente {cli} ({url} dá 404)")
        if st >= 400:
            raise ConnectionError(f"{url} ({ano}-{mes:02d}): {st}")
        return ler_folha(corpo.decode("latin-1"), ano, mes, orgao["orgao"])

    fonte = f"{url}?action=tPublcacaoServidor"
    return percorrer(orgao, EMPRESAS[0], fonte, meses, buscar, hoje=hoje)
