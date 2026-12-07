"""Robô do Radar Público (lc131.radarpublico.com, FENTech Sistemas): o contracheque do portal da LC 131.

O portal é Scriptcase com sessão (cookie SESSLC131), sem captcha e sem login. A entidade vai na sessão pelo
parâmetro `nomeentidade` do link (Lafaiete Coutinho/BA: `pm_lcoutinho`). Os pedidos, os mesmos do navegador:
1. `GET portal.php?nomeentidade=<entidade>&modulo=pagamentoservidor`: põe a entidade na sessão (a página é um
   frameset).
2. `GET contabilidade/blank_modulo/index.php?modulo=pagamentoservidor&grupocontabil=`: um formulário que se envia
   sozinho (`Fredir`) com `script_case_init` para `grid_PORTAL_CONTRACHEQUE.php`.
3. `POST contabilidade/grid_PORTAL_CONTRACHEQUE/grid_PORTAL_CONTRACHEQUE.php` com os campos desse formulário: o
   filtro "Contracheque do Portal", com o órgão (`codigogrpc`, "GRPC01##@@PREFEITURA MUNICIPAL DE ..."), ano (texto),
   mês ("10##@@Outubro"), lotação e cargo ("PREFEITO##@@PREFEITO", "VICE PREFEITO##@@VICE PREFEITO").
4. Para cada mês e cargo de mandato: `POST contabilidade/grid_PORTAL_CONTRACHEQUE/` (`nmgp_opcao=busca`) e depois
   `GET .../index.php?nmgp_opcao=pesq&script_case_init=<n>` com o Referer da página do filtro (é o iframe da grade;
   sem o Referer o Scriptcase devolve o filtro de novo). A grade mostra matrícula, nome, cargo, CPF parcial, total
   de proventos (bruto), total de descontos e líquido, e repete o filtro no topo ("Mês => Outubro").

O robô lê só nome, cargo, proventos e líquido (`id_sc_field_<campo>_<linha>`); o CPF parcial não é lido. A grade não
tem coluna de competência: o mês vem do filtro, conferido com o "Mês =>" que a grade repete. A grade agrupa as linhas
por "Tipo de Folha" ("01 - Mensal", "04 - 13º Salário" em novembro e dezembro): só entra a "Mensal".

Visto em 07/12/2026: Lafaiete Coutinho com folha até 10/2026 (11/2026 ainda vazio).
"""

from __future__ import annotations

import html
import re
from urllib.parse import parse_qs, urlsplit

from ..comum import SemConsulta, mandato, sem_acento
from ._mensal import DO_ORGAO, Sessao, percorrer

EMPRESAS = ("outra:radarpublico.com",)
EMPRESA = "radarpublico"
GRADE = "/contabilidade/grid_PORTAL_CONTRACHEQUE/"
CAMPOS = ("nome", "cargo", "totalproventos", "totalliquido")   # nunca "cpf"
_CELULA = re.compile(r'<span id="id_sc_field_(' + "|".join(CAMPOS) + r')_(\d+)"[^>]*>(.*?)</span>', re.S)
# O título de cada quebra da grade: <td>Tipo de Folha</td><td> => </td><td>01 - Mensal</td>
_QUEBRA = re.compile(r"<td>\s*([^<]+?)\s*</td>\s*<td>\s*(?:=>|=&gt;)\s*</td>\s*<td>\s*([^<]*?)\s*</td>", re.S | re.I)
MESES = ["JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
         "NOVEMBRO", "DEZEMBRO"]


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def opcoes(pagina: str, campo: str) -> list[tuple[str, str]]:
    m = re.search(r'<select[^>]*\bname="%s"[^>]*>(.*?)</select>' % re.escape(campo), pagina, re.S | re.I)
    if not m:
        return []
    return [(html.unescape(v), _texto(t)) for v, t in
            re.findall(r'<option[^>]*value="([^"]*)"[^>]*>([^<]*)', m.group(1), re.I)]


def ler_grade(h: str) -> list[dict]:
    """As linhas da grade: {nome, cargo, totalproventos, totalliquido, tipo}, sem o CPF. `tipo` é o título da quebra
    "Tipo de Folha" em que a linha está ("01 - Mensal", "04 - 13º Salário"), ou "" se a grade não tiver quebra."""
    linhas: dict[int, dict] = {}
    marcas = sorted([(m.start(), "quebra", m.group(1), m.group(2)) for m in _QUEBRA.finditer(h or "")]
                    + [(m.start(), "celula", m.group(1), m.group(2), m.group(3)) for m in _CELULA.finditer(h or "")])
    tipo = ""
    for marca in marcas:
        if marca[1] == "quebra":
            if sem_acento(_texto(marca[2])).startswith("TIPO DE FOLHA"):
                tipo = _texto(marca[3])
            continue
        _, _, campo, i, valor = marca
        linha = linhas.setdefault(int(i), {"tipo": tipo})
        linha[campo] = _texto(valor)
    return [linhas[i] for i in sorted(linhas)]


def mensal(tipo: str) -> bool:
    """A folha do mês: "01 - Mensal" (ou grade sem quebra). 13º, férias e complementares ficam de fora."""
    return not tipo or "MENSAL" in sem_acento(tipo)


def mes_da_grade(h: str) -> int | None:
    """O mês que a grade diz ter filtrado ("Mês => Outubro" -> 10)."""
    m = re.search(r"M[EÊ]S\s*=>\s*([A-Z]+)", sem_acento(_texto(h)))
    return MESES.index(m.group(1)) + 1 if m and m.group(1) in MESES else None


def _decodificar(corpo: bytes) -> str:
    try:
        return corpo.decode("utf-8")
    except UnicodeDecodeError:
        return corpo.decode("latin-1")


class Portal:
    def __init__(self, link: str, s: Sessao | None = None):
        p = urlsplit(link)
        entidade = (parse_qs(p.query).get("nomeentidade") or [""])[0]
        if "radarpublico.com" not in p.netloc or not entidade:
            raise SemConsulta(f"link fora do Radar Público ou sem nomeentidade: {link}")
        self.base = f"{p.scheme or 'https'}://{p.netloc}"
        self.link = f"{self.base}/portal.php?nomeentidade={entidade}&modulo=pagamentoservidor"
        self.grade = self.base + GRADE
        self.filtro = self.grade + "grid_PORTAL_CONTRACHEQUE.php"
        self.s = s or Sessao(pausa=0.6, tempo=60)
        self.init = ""

    def texto(self, url: str, form: dict | None = None, **kw) -> str:
        st, _, corpo = self.s.pedir(url, form, **kw)
        if st >= 400:
            raise ConnectionError(f"{url}: {st}")
        return _decodificar(corpo)

    def abrir(self) -> str:
        self.texto(self.link)
        redir = self.texto(self.base + "/contabilidade/blank_modulo/index.php?modulo=pagamentoservidor&grupocontabil=")
        campos = dict(re.findall(r'<input type="hidden" name="(\w+)" value="([^"]*)"', redir, re.I))
        if "script_case_init" not in campos or "grid_PORTAL_CONTRACHEQUE" not in redir:
            raise SemConsulta("o Radar Público não abriu o contracheque do portal para esta entidade")
        pagina = self.texto(self.filtro, campos)
        m = re.search(r'name="script_case_init" value="(\d+)"', pagina)
        if not m or not opcoes(pagina, "cargo"):
            raise SemConsulta("o contracheque do Radar Público não mostrou o filtro de cargo")
        self.init = m.group(1)
        return pagina

    def buscar(self, grupo: str, ano: int, mes_valor: str, cargo: str) -> str:
        form = {"script_case_init": self.init, "nmgp_opcao": "busca",
                "codigogrpc_cond": "eq", "codigogrpc": grupo, "ano_cond": "eq", "ano": str(ano), "ano_input_2": "",
                "mes_cond": "eq", "mes": mes_valor, "matricula_cond": "eq", "matricula": "",
                "lotacao_cond": "eq", "lotacao": "", "cargo_cond": "eq", "cargo": cargo,
                "NM_operador": "and", "bprocessa": "pesq", "form_condicao": "3"}
        self.texto(self.grade, form, cabecalhos={"Referer": self.filtro})
        return self.texto(f"{self.grade}index.php?nmgp_opcao=pesq&script_case_init={self.init}",
                          cabecalhos={"Referer": self.filtro})


def grupo_do_orgao(orgao: dict, grupos: list[tuple[str, str]]) -> str:
    """O valor de `codigogrpc` do órgão (prefeitura ou Câmara)."""
    camara = orgao["orgao"] == "camara"
    bons = [v for v, r in grupos if v and bool(re.search(r"CAMARA|LEGISLATIV", sem_acento(r))) == camara]
    if not bons:
        raise SemConsulta("o Radar Público não tem este órgão no filtro: "
                          + "; ".join(r for v, r in grupos if v))
    return bons[0]


def coletar(orgao: dict, meses: int, p: Portal | None = None, hoje=None) -> tuple:
    p = p or Portal(orgao["link"])
    pagina = p.abrir()
    grupo = grupo_do_orgao(orgao, opcoes(pagina, "codigogrpc"))
    quero = DO_ORGAO[orgao["orgao"]]
    cargos = [v for v, r in opcoes(pagina, "cargo") if v and mandato(r) in quero]
    if not cargos:
        raise SemConsulta("a lista de cargos do Radar Público não tem " + " nem ".join(sorted(quero)))
    valor_mes = {}
    for v, _ in opcoes(pagina, "mes"):
        m = re.match(r"(\d{1,2})##", v)
        if m:
            valor_mes[int(m.group(1))] = v

    def buscar(ano: int, mes: int):
        if mes not in valor_mes:
            return []
        out = []
        for cargo in cargos:
            h = p.buscar(grupo, ano, valor_mes[mes], cargo)
            if mes_da_grade(h) not in (None, mes):   # a grade não é a do mês pedido
                continue
            out += [{"nome": r.get("nome"), "cargo": r.get("cargo"), "bruto": r.get("totalproventos"),
                     "liquido": r.get("totalliquido")} for r in ler_grade(h) if mensal(r["tipo"])]
        return out

    return percorrer(orgao, EMPRESA, p.link, meses, buscar, hoje=hoje)
