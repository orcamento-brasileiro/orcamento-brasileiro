"""Robô da folha de Contagem (MG): o portal próprio da Prefeitura (maxnet.contagem.mg.gov.br, da Horus Casa de
Softwares) e a Câmara (cmc.mg.gov.br), que não publica a folha aberta.

Prefeitura — "Remuneração de Pessoal" em `PortalTransparenciaSm/remuFunc.html?chave=<chave>`, sem captcha nem login
(achado em 05/12/2026). A página lê duas URLs com GET:
- `src/generico.jsp?acao=carregaTela&chave=<chave>`: os anos (`comboAno`), os tipos de folha e o último mês
  publicado (`atualizacaoBanco`: ano e codmes);
- `src/remuFunc.jsp?acao=filtrarPesquisa&chave=<chave>&ano=AAAA&mes=M&tipoFolha=1`: `{"tabelaRelFunc": "<JSON>"}`,
  a folha inteira do mês (cerca de 19 mil linhas e 16 MB; não há filtro de cargo). Cada linha é uma lista: atualização,
  empresa, tipo de folha, matrícula, nome, admissão, vínculo, cargo, local, cargas horárias, desligamento, oito colunas
  de proventos, TOTAL PROVENTO (20), cinco de descontos, TOTAL DESCONTO (25) e SALÁRIO LÍQUIDO (26).
O tipo de folha 1 é a "Normal (Mensal)"; o 13º, as férias e a rescisão ficam de fora. O cargo vem com o código antes
("CAG15A - Prefeito", "CAG14F - Vice Prefeito"): o robô tira o código. TOTAL PROVENTO vira o bruto e SALÁRIO LÍQUIDO o
líquido. A matrícula não é guardada.

Câmara — a "Folha de pagamento" do portal da Câmara (`transparencia/control_folha/`) só abre depois de o cidadão
informar nome completo, CPF e e-mail ("Acesso Controlado"); o contracheque (`transparencia/folha/`) pede matrícula,
CPF e data de nascimento do servidor. O órgão fica `sem-consulta`.
"""

from __future__ import annotations

import json
import re
import urllib.parse
from datetime import date

from ..comum import SemConsulta
from ._mensal import Sessao, percorrer

EMPRESAS = ("contagem",)
BASE = "https://maxnet.contagem.mg.gov.br/PortalTransparenciaSm/"
CHAVE = "9897b1e8e133e3e774e3b5afb0b47536"
TIPO_NORMAL = "1"
_CODIGO = re.compile(r"^\S+\s+-\s+")


def chave(link: str) -> str:
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(link or "").query))
    return q.get("chave") or CHAVE


def cargo_sem_codigo(cargo: str) -> str:
    """"CAG15A - Prefeito" → "Prefeito"; "DAM-12 - DAM-12" → "DAM-12"."""
    return _CODIGO.sub("", str(cargo or "").strip(), count=1)


def ler_folha(corpo: bytes) -> list[dict]:
    """A folha de um mês: {nome, cargo, bruto, liquido, situacao} de cada linha da folha normal."""
    d = json.loads(corpo)
    tabela = d.get("tabelaRelFunc") or "[]"
    linhas = json.loads(tabela) if isinstance(tabela, str) else tabela
    out = []
    for r in linhas:
        if len(r) < 27 or not str(r[2]).strip().startswith(TIPO_NORMAL + " "):
            continue
        out.append({"nome": r[4], "cargo": cargo_sem_codigo(r[7]), "bruto": r[20], "liquido": r[26],
                    "situacao": str(r[6] or "").strip()})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") == "camara":
        raise SemConsulta("a folha de pagamento da Câmara de Contagem só abre depois de informar nome completo, CPF e "
                          "e-mail de quem consulta (cmc.mg.gov.br/transparencia/control_folha/)")
    s = s or Sessao(pausa=1.0, tempo=240)
    k = chave(orgao.get("link", ""))
    tela = json.loads(s.texto(f"{BASE}src/generico.jsp?acao=carregaTela&chave={k}"))
    anos = {int(a["chave"]) for a in json.loads(tela.get("comboAno") or "[]")}
    atual = json.loads(tela.get("atualizacaoBanco") or "[{}]")[0]
    ultimo = (int(atual.get("ano") or 0), int(atual.get("codmes") or 0))
    if not anos or not ultimo[0]:
        raise SemConsulta("o portal da Prefeitura de Contagem não lista anos nem o último mês da folha")

    def buscar(ano: int, mes: int) -> list[dict]:
        if ano not in anos or (ano, mes) > ultimo:
            return []
        st, _, corpo = s.pedir(f"{BASE}src/remuFunc.jsp?acao=filtrarPesquisa&chave={k}&ano={ano}&mes={mes}"
                               f"&tipoFolha={TIPO_NORMAL}")
        if st >= 400:
            raise ConnectionError(f"remuFunc.jsp {ano}-{mes:02d}: {st}")
        return ler_folha(corpo)

    return percorrer(orgao, EMPRESAS[0], f"{BASE}remuFunc.html?chave={k}", meses, buscar, hoje=hoje)
