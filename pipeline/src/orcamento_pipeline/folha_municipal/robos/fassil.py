"""Robô dos portais SCPI da Fiorilli hospedados por terceiros (Fassil e outros), sem robô próprio.

O "Portal da Transparência" da Fiorilli (SCPI 9.0, `Default.aspx?AcessoIndividual=LnkServidores`) roda também em
servidores de outras empresas, cada cidade num endereço e numa porta própria:
- Fassil (`fassilcloud.net`, MT): Campos de Júlio, Comodoro, Nossa Senhora do Livramento;
- OPP Cloud (`oppcloud.com.br`, RJ), TABS Assessoria (`tabsassessoria.com.br`, PE), CEGEP (`cegep.inf.br`, PE),
  `transparenciabr.net` (AP e PA), RCM Suporte (`rcmsuporte.com.br`, MS) e MS Gestão Pública
  (`msgestaopublica.app.br`, RS);
- e, desde 05/12/2026, os domínios da lista EMPRESAS abaixo (SIAFIC do Amapá, NAAP, SIG Araguaia, domínios das
  próprias prefeituras...) e os órgãos marcados `scpi-terceiros` no correcoes.csv (servidores em DNS dinâmico).
A página `Servidores.aspx` é a mesma dos outros 542 órgãos da Fiorilli, então o robô usa o código de
`robos/fiorilli.py` (troca de mês pelo formulário, filtro da coluna Cargo, troca de exercício e, na Câmara, a
entidade da Câmara). Outros órgãos nessas nuvens já marcados `fiorilli` no PNTP ficam com aquele robô.

O que muda aqui:
- o robô abre antes a página inicial (que também cria a sessão: sem ela a Câmara de Comodoro manda `Servidores.aspx`
  para Erro.aspx depois de ~45 s), e uma consulta que dá erro 500 vira `erro` com duas tentativas, não três
  (de madrugada a Câmara de Comodoro respondia "Erro no tempo de execução", e os servidores da Fassil na porta
  879 ficam desligados: vale coletar de dia);
- link do PNTP que não abre: tenta o mesmo endereço sem a porta (MS Gestão Pública: a Cloudflare na frente não
  aceita as portas 8090/8094 do PNTP) e `http://<host>:8079` (Chapadão do Sul: o https recusa o nome do site);
- na Câmara, o endereço precisa ter a entidade da Câmara: se só houver a prefeitura (Câmara de Xangri-lá, cujo
  link leva à Prefeitura de Xangri-lá), vira `sem-consulta`, em vez de gravar o prefeito como se fosse da Câmara;
- portal aberto num exercício antigo com o ano corrente publicado (Câmara de Machados abre em 2025): troca para
  o ano corrente ou, se ele ainda não existe (janeiro), para o anterior;
- as linhas saem com `empresa="fassil"`.
"""

from __future__ import annotations

import dataclasses
import html
import re
import urllib.parse
from datetime import date

from ..comum import Linha, SemConsulta, sem_acento
from . import fiorilli

EMPRESAS = ("outra:fassilcloud.net", "outra:oppcloud.com.br", "outra:tabsassessoria.com.br", "outra:cegep.inf.br",
            "outra:transparenciabr.net", "outra:rcmsuporte.com.br", "outra:msgestaopublica.app.br",
            # 05/12/2026 (cauda das empresas): o mesmo SCPI em mais hospedeiros e domínios das prefeituras
            "outra:fassilcloud.com.br", "outra:siaficcutias.net", "outra:siaficmazagao.net",
            "outra:siaficpedrabranca.net", "outra:siaficpracuuba.net", "outra:siaficsantana.net", "outra:naap.app.br",
            "outra:sigaraguaia.com.br", "outra:sistemacentrooeste.com.br", "outra:dcsistemasweb.app.br",
            "outra:transparenciagov.cloud", "outra:adtrcloud.com.br", "outra:informatizi.com.br", "outra:iepe.app.br",
            "outra:amendolaeamendola.com.br", "outra:regentesistema.com.br", "outra:pmmarau.com.br",
            "outra:prefsrpq.com.br", "outra:pmariranha.com.br", "outra:brtransparenciapublica.com.br",
            "outra:transparenciacmipirangapi.com.br",
            # correção à mão (correcoes.csv) para o SCPI em DNS dinâmico (ddns.net, dyndns.org, mynetname.net), onde o
            # domínio não diz o sistema
            "scpi-terceiros")
_CAMARA = re.compile(r"CAMARA|LEGISLATIV|VEREADORES")


def candidatos(url_base: str) -> list[str]:
    """O endereço do PNTP e, se ele não abrir, o mesmo sem a porta e na porta 8079 por http."""
    u = urllib.parse.urlsplit(url_base)
    out = [url_base]
    if u.port:
        out.append(f"{u.scheme}://{u.hostname}{u.path}")
    out.append(f"http://{u.hostname}:8079{u.path}")
    return list(dict.fromkeys(out))


class FiorilliFassil(fiorilli.Fiorilli):
    def __init__(self, url_base: str, http: fiorilli.Sessao | None = None, tipo: str | None = None):
        # duas tentativas, não três: um erro 500 deste servidor demora quase um minuto para chegar
        super().__init__(url_base, http or fiorilli.Sessao(pausa=0.5, tentativas=2, tempo=90))
        self.tipo = tipo      # "CAMARA" na Câmara
        self.nome = ""        # a entidade mostrada na página inicial

    def _inicial(self) -> None:
        """A página inicial, no endereço do PNTP ou num dos outros `candidatos` (um servidor fora do ar falha aqui,
        sem esperar a consulta)."""
        primeiro = None
        for c in candidatos(self.base):
            try:
                st, d = self.http.pedir(c + "Default.aspx", tentativas=1, tempo=30)
            except ConnectionError as e:
                primeiro = primeiro or str(e)
                continue
            nome = re.search(r'id="lblNome">([^<]*)<', d)
            if st < 400 and nome:
                self.base, self.url = c, c + "Servidores.aspx"
                self.nome = html.unescape(nome.group(1)).strip()
                return
            primeiro = primeiro or f"a página inicial do portal respondeu com erro {st} em {c}"
        raise ConnectionError(primeiro)

    def _confere_camara(self) -> None:
        if self.tipo != "CAMARA" or _CAMARA.search(sem_acento(self.nome)):
            return
        st, t = self.http.pedir(self.base + "TrocarEntidadeExercicio.aspx")
        if not any(_CAMARA.search(sem_acento(n)) for _, n in fiorilli.entidades(t)):
            raise SemConsulta(f"o endereço {self.base} só mostra a entidade {self.nome}, não a Câmara")

    def abrir(self) -> str:
        self._inicial()
        self._confere_camara()
        st, p = self.http.pedir(self.url)
        if re.search(r"(?i)/erro\.aspx", self.http.url_final):
            raise ConnectionError("o portal só abre a página de erro (Erro.aspx)")
        if st >= 500:
            raise ConnectionError(f"a consulta de servidores responde com erro {st} do servidor "
                                  "(\"Erro no tempo de execução\")")
        if st >= 400 or "gridPessoal" not in p:
            raise SemConsulta(f"sem a consulta de servidores do SCPI ({st}) em {self.url}")
        self._guardar(p)
        atual = fiorilli.mes_da_pagina(p)
        este = date.today().year
        if atual and atual[0] < este:  # aberto num ano antigo: o ano corrente ou, se o portal não o tem, o anterior
            for ano in range(este, max(atual[0], este - 2), -1):
                self.trocar_exercicio(ano, self.tipo)
                if (fiorilli.mes_da_pagina(self.pagina) or (0, 0))[0] == ano:
                    break
            if not fiorilli.mes_da_pagina(self.pagina):
                self.trocar_exercicio(atual[0], self.tipo)
        return self.pagina


def coletar(orgao: dict, meses: int, f: fiorilli.Fiorilli | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados, e o resumo para o estado."""
    tipo = "CAMARA" if orgao.get("orgao") == "camara" else None
    f = f or FiorilliFassil(fiorilli.base(orgao["link"]), tipo=tipo)
    linhas, resumo = fiorilli.coletar(orgao, meses, f)
    return [dataclasses.replace(x, empresa="fassil") for x in linhas], resumo
