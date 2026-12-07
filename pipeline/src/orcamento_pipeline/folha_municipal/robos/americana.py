"""Robô do portal próprio da Prefeitura de Americana (SP): transparencia.americana.sp.gov.br.

Sem captcha nem login (achado em 05/12/2026). A página "Remuneração" (`transparencia_index.php?p=servidor_remuneracao`)
é um formulário PHP antigo, em latin-1:
- a lista de cargos do mês vem de uma chamada CPAINT: `POST ajaxMovDiarioDespesa.php` com
  cpaint_function=selecionaEmpresaCargoAnoMes e os argumentos (empresa, ano, mês) → XML com idCargo e descricaoCargo
  (PREFEITO = O999, VICE-PREFEITO = O998 em 2026);
- `POST transparencia_index.php?p=servidor_remuneracao` com cboEmpresa=1 (Prefeitura), cboMes, cboAno, cboCargo,
  cboSecretaria=0 e txtNome traz a tabela: Matrícula, Nome, Cargo, Lotação, Admissão, Regime, CH, Vencimentos,
  Férias/13º Salário, Licença Prêmio, Vantagens, Previdência, I.R., FGTS e Remuneração Líquida.
O líquido é Vencimentos + Férias/13º + Licença Prêmio − Previdência − I.R. ("Vantagens" fica fora da conta do portal):
o bruto do robô é essa mesma soma (Vencimentos + Férias/13º + Licença Prêmio). A matrícula não é guardada.
A Câmara tem outro portal (SMARapd), que não é este robô.
"""

from __future__ import annotations

import re

from ..comum import SemConsulta, mandato
from ._mensal import Sessao, num, percorrer
from ._tabela import linhas

EMPRESAS = ("americana",)
BASE = "https://transparencia.americana.sp.gov.br/"
PAGINA = BASE + "transparencia_index.php?p=servidor_remuneracao"
EMPRESA_PREFEITURA = "1"


def latin(corpo: bytes) -> str:
    return corpo.decode("latin-1")


def cargos(s, ano: int, mes: int) -> list[str]:
    form = [("cpaint_function", "selecionaEmpresaCargoAnoMes"), ("cpaint_argument[]", EMPRESA_PREFEITURA),
            ("cpaint_argument[]", ano), ("cpaint_argument[]", mes), ("cpaint_response_type", "OBJECT")]
    _, _, corpo = s.pedir(BASE + "ajaxMovDiarioDespesa.php", form)
    xml = corpo.decode("utf-8", "replace")
    return [i for i, d in re.findall(r"<idCargo[^>]*>([^<]*)</idCargo>\s*<descricaoCargo[^>]*>([^<]*)", xml)
            if mandato(d) in ("prefeito", "vice-prefeito")]


def ler(pagina: str) -> list[dict]:
    out = []
    for c in linhas(pagina, so_corpo=False):
        if len(c) < 15 or not re.match(r"^\d", c[0]):
            continue
        partes = [num(c[i]) for i in (7, 8, 9)]
        bruto = round(sum(p for p in partes if p is not None), 2) if any(p is not None for p in partes) else None
        out.append({"nome": c[1], "cargo": c[2], "situacao": c[5], "bruto": bruto, "liquido": c[14]})
    return out


def folha(s, ano: int, mes: int) -> list[dict]:
    out = []
    for cargo in cargos(s, ano, mes):
        _, _, corpo = s.pedir(PAGINA, {"paginaAtual": "", "ultimaPagina": "", "h_anoFolha": "0", "h_mesFolha": "0",
                                       "cboEmpresa": EMPRESA_PREFEITURA, "cboMes": mes, "cboAno": ano, "txtNome": "",
                                       "cboCargo": cargo, "cboSecretaria": "0"})
        out += ler(latin(corpo))
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje=None) -> tuple[list, dict]:
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("o portal da Prefeitura de Americana não tem a folha da Câmara")
    s = s or Sessao()
    return percorrer(orgao, "americana", PAGINA, meses, lambda a, m: folha(s, a, m), hoje=hoje)
