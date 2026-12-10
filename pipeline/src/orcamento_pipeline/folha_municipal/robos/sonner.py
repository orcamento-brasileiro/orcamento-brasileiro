"""Robô do Portal Cidadão da Sonner (<órgão>.sonner.com.br/portalcidadao e domínios próprios): prefeituras e Câmaras
de MG e SP.

O link do PNTP aponta para o portal antigo (GWT, `/portalcidadao/#<hash>`). A página antiga pergunta a
`/GRP/webservices/public/portal-direcionamento/portal-novo-ativo` e, se a resposta for `true` (os 4 órgãos em
05/12/2026), vai para o portal novo em `/portal/` (Angular).

O portal novo lista o que oferece em `GET /GRP/pic/api/funcionalidade` (as pastas da raiz; `?node=<id>` abre uma
pasta). Cada item tem um `componentKey`; as consultas de pessoal são componentes `grh-*` próprios do portal:
"Visualização de salários de funcionários públicos" (`grh-visualiza-salario-funcionario`, busca por nome, depois
ano e mês), "Listagem de funcionários" (`grh-lista-funcionario`, relatório em PDF), "Folha de pagamento sintético"
(`grh-folha-pagto-sintetico`) e "Dados do funcionário" (`grh-dados-funcionario`).

Os quatro formulários pedem o reCAPTCHA ("Não sou um robô") no passo 1, antes de consultar: no código da página,
`usaCaptcha` ligado e `captchaRequiredStep` 1; conferido no Chrome em Prata. O robô lê a lista de funcionalidades
(que a página pública carrega antes de qualquer captcha), confere que as consultas de folha são esses componentes e
devolve `SemConsulta`; para chamar as consultas seria preciso resolver o reCAPTCHA com navegador real + CapSolver.

Muitos portais têm, fora dessas telas, outros itens de pessoal: arquivos (PDF, CSV), links e páginas soltas, como
"Comparativo Quantidade de Servidores", "Cadastro Funcionários do Acordo do Terceiro Setor", "Listagem de Servidores em
CSV" ou "Vereadores - Legislatura 2025/2028". O robô não lê esses itens: cada um é um documento de formato livre, e os
vistos em 05/12/2026 não traziam a folha mensal por nome (Câmara de Suzano: CSV de admissões e exonerações, sem
valor; Câmara de Uberaba: PDF com nome, matrícula e data de posse dos vereadores, sem valor). Eles entram na mensagem
do `SemConsulta`, com o tipo, para quem quiser olhar à mão.

Se o portal antigo (GWT) voltar, o robô levanta erro para alguém olhar de novo.
"""

from __future__ import annotations

import json
import urllib.parse

from ..comum import Http, Linha, SemConsulta, sem_acento

EMPRESAS = ("outra:sonner.com.br",)

NOVO_ATIVO = "/GRP/webservices/public/portal-direcionamento/portal-novo-ativo"
FUNCIONALIDADE = "/GRP/pic/api/funcionalidade"
# Os componentes do portal novo que mostram a folha por servidor; todos pedem reCAPTCHA no formulário.
CONSULTAS_FOLHA = {
    "grh-visualiza-salario-funcionario": "Visualização de salários",
    "grh-lista-funcionario": "Listagem de funcionários",
    "grh-folha-pagto-sintetico": "Folha de pagamento sintético",
    "grh-dados-funcionario": "Dados do funcionário",
}
_PALAVRAS_FOLHA = ("SALARI", "REMUNERA", "FOLHA", "SERVIDOR", "FUNCIONARI", "VEREAD", "SUBSIDIO")
# Documentos que falam de salário mas não são a folha nominal (Câmara de Osasco: "Estatuto do Servidor", "Tabela de
# Cargos e Salários 2026", "Tabela de Remuneração de Cargos Efetivos"): ficam fora da lista de outros itens.
_NAO_NOMINAL = ("ESTATUTO", "TABELA", "PLANO DE CARGOS", "LEI ")
MAX_PASTAS = 40


def raiz(link: str) -> str:
    """https://<host> a partir do link do PNTP."""
    s = (link or "").strip()
    if s and "://" not in s:
        s = "https://" + s
    u = urllib.parse.urlsplit(s)
    if not u.netloc:
        raise SemConsulta(f"link sem endereço: {link}")
    return f"https://{u.netloc}"


class Sonner:
    def __init__(self, base: str, http: Http | None = None):
        self.base, self.http = base, http or Http(pausa=0.5, tempo=30)

    def texto(self, caminho: str) -> tuple[int, str]:
        st, corpo = self.http.chamar(self.base + caminho, cabecalhos={"Accept": "application/json, text/plain, */*"})
        return st, corpo.decode("utf-8", "replace")

    def portal_novo(self) -> bool:
        st, t = self.texto(NOVO_ATIVO)
        if st >= 500:
            raise ConnectionError(f"{self.base}{NOVO_ATIVO}: {st} (portal fora do ar)")
        if st == 404:
            raise SemConsulta(f"{self.base} não é um Portal Cidadão da Sonner ({NOVO_ATIVO} dá 404)")
        return st == 200 and t.strip().lower() == "true"

    def itens(self, node: str | None = None) -> list[dict]:
        q = "?" + urllib.parse.urlencode({"node": node}) if node else ""
        st, t = self.texto(FUNCIONALIDADE + q)
        if st >= 400:
            raise ConnectionError(f"{self.base}{FUNCIONALIDADE}{q}: {st} {t[:150]!r}")
        d = json.loads(t or "[]")
        return d if isinstance(d, list) else []

    def todos_os_itens(self) -> list[dict]:
        """Os itens da raiz e de todas as pastas (até MAX_PASTAS pastas)."""
        vistos, fila, out, pastas = set(), list(self.itens()), [], 0
        while fila:
            x = fila.pop(0)
            chave = x.get("id") or x.get("numericKey")
            if chave in vistos:
                continue
            vistos.add(chave)
            out.append(x)
            if x.get("hasChildren") and x.get("id") and pastas < MAX_PASTAS:
                pastas += 1
                fila += self.itens(x["id"])
        return out


_TIPOS = {"ARQUIVO": "arquivo", "LINK": "link", "HTML": "página", "BUILTIN": "tela"}
MAX_OUTROS = 6


def outros_de_pessoal(itens: list[dict]) -> list[str]:
    """Os outros itens de pessoal do portal (arquivos, links, páginas, telas de outro tipo), como 'título (tipo)'."""
    out = []
    for x in itens:
        titulo = " ".join(str(x.get("title") or "").split())
        t = sem_acento(titulo)
        if (x.get("level") != "item" or x.get("componentKey") in CONSULTAS_FOLHA
                or str(x.get("componentKey") or "").startswith(("ctp-", "pdf-"))
                or not any(p in t for p in _PALAVRAS_FOLHA) or any(p in t for p in _NAO_NOMINAL)):
            continue
        tipo = _TIPOS.get(str(x.get("itemType") or "").upper(), "item")
        if x.get("requerAutenticacao"):
            tipo += ", com login"
        rotulo = f"{titulo[:60]} ({tipo})"
        if rotulo not in out:
            out.append(rotulo)
    return sorted(out)


def examinar(itens: list[dict], base: str) -> None:
    """Decide o que fazer com as funcionalidades do portal: sempre levanta SemConsulta.

    As consultas de folha por servidor do portal são as telas `grh-*` com reCAPTCHA. Os outros itens de pessoal
    (arquivos, links, páginas) não são lidos; vão na mensagem para quem quiser olhar à mão.
    """
    folha = [x for x in itens if x.get("level") == "item" and x.get("componentKey") in CONSULTAS_FOLHA]
    outros = outros_de_pessoal(itens)
    resto = ""
    if outros:
        mais = f" e mais {len(outros) - MAX_OUTROS}" if len(outros) > MAX_OUTROS else ""
        resto = f"; outros itens de pessoal, que o robô não lê: {'; '.join(outros[:MAX_OUTROS])}{mais}"
    if not folha:
        raise SemConsulta(f"o Portal Cidadão ({base}/portal/) não tem consulta de remuneração por servidor{resto}")
    nomes = ", ".join(sorted({CONSULTAS_FOLHA[x["componentKey"]] for x in folha}))
    if all(x.get("requerAutenticacao") for x in folha):
        raise SemConsulta(f"as consultas de folha do Portal Cidadão da Sonner ({nomes}) pedem login{resto}")
    raise SemConsulta(f"as consultas de folha do Portal Cidadão da Sonner ({nomes}) pedem reCAPTCHA no "
                      f"formulário{resto}")


def coletar(orgao: dict, meses: int, s: Sonner | None = None) -> tuple[list[Linha], dict]:
    base = raiz(orgao.get("link"))
    s = s or Sonner(base)
    if not s.portal_novo():
        raise RuntimeError(f"{base} ainda usa o Portal Cidadão antigo (GWT): rever o robô")
    examinar(s.todos_os_itens(), base)
    return [], {"consulta": base + "/portal/"}   # não chega aqui: examinar() sempre levanta
