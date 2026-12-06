"""Robô do portal da transparência da Datta System (Tocantins), visto em 06/12/2026 em prefeituras e Câmaras do TO:
`transparencia.<cidade>.to.gov.br/transparencia/servidor/folhaMensal` ("Folha Pagamento Membros/Servidores").

Sem captcha nem login. A página tem o formulário `frmServidor` (entidade, exercício, competência, lotação, cargo, tipo
de admissão, matrícula, CPF, nome) e o enche por chamadas POST em `index.php/transparencia/servidor/<função>`, todas com
um campo só, `dados`, que é o formulário em JSON:
- `getExercicio` → [{"exercicio": "2026"}, ...];
- `getCompetencia` (com o exercício) → [{"fcp_mes": "10", "competencia": "Outubro"}, ...], só os meses publicados;
- `getCargo` (com exercício e competência) → [{"car_codigo": "C-0104001", "car_nome": "PREFEITO"}, ...];
- `getServidores` (com tudo; "-1" = todas) → uma tabela HTML: Mat, Nome, Lotação, Cargo/Função, Admissão, Tipo de
  Admissão, Desligamento, Horas, Sal. Bruto, Descontos, Sal. Líquido.
O robô pede só os cargos de mandato do órgão, mês a mês. A entidade vem da lista do formulário (a prefeitura ou a
Câmara). O CPF fica no detalhe do servidor, que o robô não abre.
"""

from __future__ import annotations

import html as html_mod
import json
import re
import urllib.parse

from datetime import date

from ..comum import SemConsulta, mandato, sem_acento
from ._mensal import DO_ORGAO, Sessao, percorrer

EMPRESAS = ("datta",)
_LINHA = re.compile(r"<tr[^>]*servidorDetalhe\([^)]*\)[^>]*>(.*?)</tr>", re.S | re.I)
_CELULA = re.compile(r"<td[^>]*>(.*?)</td>", re.S | re.I)


def _limpa(s: str) -> str:
    return re.sub(r"\s+", " ", html_mod.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def entidades(pagina: str) -> list[tuple[str, str]]:
    m = re.search(r'<select[^>]*name="entidade"[^>]*>(.*?)</select>', pagina, re.S | re.I)
    if not m:
        raise SemConsulta("a página não tem o formulário de folha da Datta (frmServidor)")
    return [(v, _limpa(t)) for v, t in re.findall(r'<option[^>]*value="([^"]*)"[^>]*>(.*?)</option>', m.group(1), re.S)]


def escolher_entidade(lista: list[tuple[str, str]], orgao: str) -> str:
    """A entidade do órgão: CÂMARA/LEGISLATIVO para a Câmara; PREFEITURA/MUNICÍPIO para a prefeitura."""
    for cod, nome in lista:
        n = sem_acento(nome).upper()
        e_camara = "CAMARA" in n or "LEGISLATIV" in n
        if e_camara == (orgao == "camara") and (e_camara or "PREFEIT" in n or "MUNICIPIO" in n):
            return cod
    raise SemConsulta("a lista de entidades do portal não tem " + ("a Câmara" if orgao == "camara" else "a prefeitura")
                      + ": " + "; ".join(n for _, n in lista))


def ler_tabela(html: str) -> list[dict]:
    out = []
    for linha in _LINHA.findall(html):
        c = [_limpa(x) for x in _CELULA.findall(linha)]
        if len(c) < 11:
            continue
        out.append({"nome": c[1], "cargo": c[3], "bruto": c[8], "liquido": c[10], "situacao": c[5]})
    return out


def base_do_link(link: str) -> str:
    u = urllib.parse.urlsplit((link or "").strip())
    if not u.netloc:
        raise SemConsulta(f"link sem endereço: {link}")
    return f"{u.scheme or 'https'}://{u.netloc}"


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    base = base_do_link(orgao.get("link", ""))
    fonte = base + "/transparencia/servidor/folhaMensal"
    s = s or Sessao(pausa=0.5, tempo=60)
    ent = escolher_entidade(entidades(s.texto(fonte)), orgao["orgao"])
    quero = DO_ORGAO[orgao["orgao"]]

    def post(funcao: str, dados: dict):
        st, _, corpo = s.pedir(f"{base}/index.php/transparencia/servidor/{funcao}", {"dados": json.dumps(dados)},
                               cabecalhos={"X-Requested-With": "XMLHttpRequest", "Referer": fonte})
        if st >= 400:
            raise ConnectionError(f"{base} {funcao}: {st}")
        return corpo.decode("utf-8", "replace")

    def lista(funcao: str, dados: dict) -> list:
        t = post(funcao, dados).strip()
        try:
            v = json.loads(t or "[]")
        except ValueError:
            return []
        return v if isinstance(v, list) else []

    exercicios = {str(x.get("exercicio")) for x in lista("getExercicio", {"entidade": ent}) if isinstance(x, dict)}
    if not exercicios:
        raise SemConsulta(f"o portal da Datta não lista exercício com folha ({fonte})")
    publicados: dict[str, set[int]] = {}

    def buscar(ano: int, mes: int) -> list[dict]:
        if str(ano) not in exercicios:
            return []
        if str(ano) not in publicados:
            publicados[str(ano)] = {int(x["fcp_mes"]) for x in lista("getCompetencia", {"entidade": ent,
                                    "exercicio": str(ano)}) if isinstance(x, dict) and str(x.get("fcp_mes")).isdigit()}
        if mes not in publicados[str(ano)]:
            return []
        base_f = {"entidade": ent, "exercicio": str(ano), "competencia": str(mes)}
        cargos = [x for x in lista("getCargo", base_f) if isinstance(x, dict) and mandato(x.get("car_nome") or "") in quero]
        out = []
        for c in cargos:
            out += ler_tabela(post("getServidores", base_f | {
                "lot_codigo": "-1", "car_codigo": str(c["car_codigo"]), "fcp_grupoadm": "-1", "fcp_matricula": "",
                "pes_cpfcnpj": "", "pes_nome": ""}))
        return out

    return percorrer(orgao, "datta", fonte, meses, buscar, hoje=hoje)
