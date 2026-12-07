"""Robô do MunicipalNet (www.municipalnet.com.br/folhadepagamento/): a folha de pagamento das prefeituras do portal.

O portal é um só endereço para todas as cidades; a cidade fica na sessão (cookie PHPSESSID). É Scriptcase, sem
captcha e sem login. Os pedidos, os mesmos que a página faz para qualquer visitante:
1. `GET /index/?uid=<cidade>` e `GET /ajax_municipio/index.php?uid=<cidade>` (o que o JavaScript da página chama):
   escolhem a cidade e devolvem um JSON com o nome dela ("Itaporanga D'Ajuda"), que o robô confere com o orgaos.csv.
   O `uid` vem do link (`?uid=`) ou do nome da cidade ("Itaporanga d'Ajuda" -> `itaporanga-dajuda`).
2. `GET /folhadepagamento/`: o filtro, com `script_case_init`, órgão (`codorgao`, "01##@@Prefeitura  Municipal"),
   competência (mês e ano), setor, cargo ("PREFEITO##@@PREFEITO", "VICE PREFEITO##@@VICE PREFEITO") e situação.
3. Para cada mês e cargo de mandato: `POST /folhadepagamento/` (`nmgp_opcao=busca`, órgão, `dtacompetencia_cond=eq`
   com dia/mês/ano, cargo) e depois `GET /folhadepagamento/index.php?nmgp_opcao=pesq&script_case_init=<n>` com o
   Referer da página do filtro (é o iframe da grade). Órgão e cargo vão sempre: sem cargo o portal dá erro de SQL.

A grade traz mês/ano, "matrícula-nome", setor, cargo, admissão, carga horária, cálculo ("Cálculo Mensal"),
proventos (bruto), descontos e líquido, e embaixo os eventos. O robô lê só competência, nome (sem a matrícula),
cargo, cálculo, proventos e líquido; a admissão e os eventos ficam de fora. Só o "Cálculo Mensal" entra.

Visto em 07/12/2026: Itaporanga d'Ajuda (SE) com a folha parada em 08/2025 (de 09/2025 em diante a busca volta
vazia). O robô anda para trás até achar os meses publicados: os 12 últimos vão de 09/2024 a 08/2025, e os quatro
de 2024 são do mandato anterior (outro prefeito e outro vice). Cada mês custa dois pedidos por cargo e o portal é
lento: a coleta leva uns 6 minutos.
"""

from __future__ import annotations

import html
import json
import re
from urllib.parse import parse_qs, urlsplit

from ..comum import SemConsulta, mandato, sem_acento, so_letras
from ._mensal import DO_ORGAO, Sessao, percorrer

EMPRESAS = ("outra:municipalnet.com.br",)
EMPRESA = "municipalnet"
BASE = "https://www.municipalnet.com.br"
FOLHA = BASE + "/folhadepagamento/"
VOLTA = 36   # a folha de Itaporanga d'Ajuda parou em 08/2025: é preciso voltar mais que os 24 meses de costume
CAMPOS = ("competencia", "nomeservidor", "cargo", "calculo", "proventos", "liquido")
_CELULA = re.compile(r'<span id="id_sc_field_(' + "|".join(CAMPOS) + r')_(\d+)"[^>]*>(.*?)</span>', re.S)


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def _decodificar(corpo: bytes) -> str:
    try:
        return corpo.decode("utf-8")
    except UnicodeDecodeError:
        return corpo.decode("latin-1")


def _valor(v: str) -> bytes:
    """O valor do formulário como o navegador manda numa página latin-1."""
    return v.encode("latin-1", "replace")


def opcoes(pagina: str, campo: str) -> list[tuple[str, str]]:
    m = re.search(r'<select[^>]*\bname="%s"[^>]*>(.*?)</select>' % re.escape(campo), pagina, re.S | re.I)
    if not m:
        return []
    return [(html.unescape(v), _texto(t)) for v, t in
            re.findall(r'<option[^>]*value="([^"]*)"[^>]*>([^<]*)', m.group(1), re.I)]


def ler_grade(h: str) -> list[dict]:
    """As linhas da grade: {competencia, nomeservidor, cargo, calculo, proventos, liquido}."""
    linhas: dict[int, dict] = {}
    for campo, i, valor in _CELULA.findall(h or ""):
        linhas.setdefault(int(i), {})[campo] = _texto(valor)
    return [linhas[i] for i in sorted(linhas)]


def nome(v: str) -> str:
    """'975-IVAN APOSTOLO SOBRAL' -> 'IVAN APOSTOLO SOBRAL'."""
    return re.sub(r"^\s*\d+\s*-\s*", "", v or "").strip()


def uid(orgao: dict) -> str:
    """O código da cidade no portal: o `uid` do link ou o nome ("Itaporanga d'Ajuda" -> "itaporanga-dajuda")."""
    q = parse_qs(urlsplit(orgao.get("link") or "").query).get("uid")
    if q:
        return q[0]
    s = re.sub(r"['`´]", "", sem_acento(orgao["municipio"]).lower())
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


class Portal:
    def __init__(self, s: Sessao | None = None):
        self.s = s or Sessao(pausa=0.6, tempo=60)
        self.init = ""

    def texto(self, url: str, form: dict | None = None, **kw) -> str:
        st, _, corpo = self.s.pedir(url, form, **kw)
        if st >= 400:
            raise ConnectionError(f"{url}: {st}")
        return _decodificar(corpo)

    def escolher(self, orgao: dict) -> str:
        """Põe a cidade na sessão e devolve a página do filtro."""
        u = uid(orgao)
        self.texto(f"{BASE}/index/?uid={u}")
        r = self.texto(f"{BASE}/ajax_municipio/index.php?uid={u}", cabecalhos={"X-Requested-With": "XMLHttpRequest"})
        try:
            cidade = json.loads(r).get("municipio") or ""
        except ValueError:
            cidade = ""
        if so_letras(cidade) != so_letras(orgao["municipio"]):
            raise SemConsulta(f"o MunicipalNet não tem a cidade uid={u} (respondeu {cidade or 'nada'})")
        pagina = self.texto(FOLHA)
        m = re.search(r'name="script_case_init" value="(\d+)"', pagina)
        if not m or not opcoes(pagina, "cargo")[1:]:
            raise SemConsulta(f"a folha de pagamento do MunicipalNet não abriu para uid={u}")
        self.init = m.group(1)
        return pagina

    def buscar(self, codorgao: str, ano: int, mes: int, cargo: str) -> str:
        form = {"script_case_init": self.init, "nmgp_opcao": "busca",
                "codorgao_cond": "eq", "codorgao": _valor(codorgao),
                "dtacompetencia_cond": "eq", "dtacompetencia_dia": "01", "dtacompetencia_mes": f"{mes:02d}",
                "dtacompetencia_ano": str(ano), "dtacompetencia_input_2_dia": "31",
                "dtacompetencia_input_2_mes": f"{mes:02d}", "dtacompetencia_input_2_ano": str(ano),
                "matricula_cond": "eq", "matricula": "", "matricula_autocomp": "", "setor_cond": "eq", "setor": "",
                "cargo_cond": "eq", "cargo": _valor(cargo), "situacaopublica_cond": "eq",
                "NM_operador": "and", "bprocessa": "pesq", "form_condicao": "3"}
        self.texto(FOLHA, form, cabecalhos={"Referer": FOLHA})
        return self.texto(f"{FOLHA}index.php?nmgp_opcao=pesq&script_case_init={self.init}",
                          cabecalhos={"Referer": FOLHA})


def orgao_do_filtro(orgao: dict, opcoes_orgao: list[tuple[str, str]]) -> str:
    """O valor de `codorgao` da prefeitura (ou da Câmara); "Consolidado" e os fundos ficam de fora."""
    alvo = "CAMARA" if orgao["orgao"] == "camara" else "PREFEITURA"
    bons = [v for v, r in opcoes_orgao if v and alvo in sem_acento(r)]
    if not bons:
        raise SemConsulta("o filtro de órgão do MunicipalNet não tem " + alvo.lower() + ": "
                          + "; ".join(r for v, r in opcoes_orgao if v))
    return bons[0]


def coletar(orgao: dict, meses: int, p: Portal | None = None, hoje=None) -> tuple:
    p = p or Portal()
    pagina = p.escolher(orgao)
    codorgao = orgao_do_filtro(orgao, opcoes(pagina, "codorgao"))
    quero = DO_ORGAO[orgao["orgao"]]
    cargos = [v for v, r in opcoes(pagina, "cargo") if v and mandato(r) in quero]
    if not cargos:
        raise SemConsulta("a lista de cargos do MunicipalNet não tem " + " nem ".join(sorted(quero)))

    def buscar(ano: int, mes: int):
        out = []
        for cargo in cargos:
            for r in ler_grade(p.buscar(codorgao, ano, mes, cargo)):
                if r.get("competencia") != f"{mes:02d}/{ano}":
                    continue
                if r.get("calculo") and "MENSAL" not in sem_acento(r["calculo"]):
                    continue
                out.append({"nome": nome(r.get("nomeservidor")), "cargo": r.get("cargo"),
                            "bruto": r.get("proventos"), "liquido": r.get("liquido")})
        return out

    return percorrer(orgao, EMPRESA, FOLHA + "?uid=" + uid(orgao), meses, buscar, hoje=hoje, volta=VOLTA)
