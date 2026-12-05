"""Robô da 7Focus sem rede: respostas falsas da API do portal."""

import unittest
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import sevenfocus

HOST = "https://riosono.7focus.inf.br"
API = HOST + "/sfapiriosono"
LINK = HOST + "/riosono/#/portal-transparencia/menu-transparencia/portal-folha-pagamento"


def pessoa(mat, nome, cargo, tipo, proventos, salario=None):
    # Como a API manda: com CPF completo e muito cadastro, que o robô tem de descartar.
    return {"matricula": mat, "nome": nome, "nomeCargo": cargo, "nomeTipoAdmissao": tipo,
            "valorProventos": proventos, "salario": salario or proventos, "cpf": "123.456.789-00",
            "dataNascimento": 0, "numeroPisPasepNit": "1", "senhaWEB": None, "nomeOrgao": "X"}


# Rio Sono: a prefeitura (PM, código 3) tem prefeito e vice; a Câmara (código 1) vem no mesmo portal; o FMS (7)
# só tem servidores. Liberado até 11/2026; 11/2026 ainda sem cálculo (proventos 0); 09/2026 sem folha.
FOLHA = {
    3: [pessoa(1, "ANA PREFEITA", "PREFEITO MUNICIPAL", "Prefeito", 18000.0),
        pessoa(2, "BETO VICE", "VICE-PREFEITO", "Vice-Prefeito", 9000.0),
        pessoa(3, "CARLA CHEFE", "CHEFE DE GABINETE DO PREFEITO", "Comissionado", 5000.0),
        pessoa(4, "DANI GARI", "GARI", "Concursado", 1518.0)],
    1: [pessoa(10, "EVA VEREADORA", "VEREADOR", "Vereador", 7000.0),
        pessoa(11, "FABIO PRESIDENTE", "PRESIDENTE", "Presidente da Camara", 9000.0),
        pessoa(12, "GIL ASSESSOR", "ASSESSOR DA PRESIDENCIA", "Comissionado", 3000.0)],
    7: [pessoa(20, "HELO ENFERMEIRA", "ENFERMEIRA", "Concursado", 4000.0)],
}
ORGAOS = [{"codigo": 1, "nomeResumido": "CAMARA", "nome": None, "cpfResponsavel": "x"},
          {"codigo": 3, "nomeResumido": "PM", "nome": None},
          {"codigo": 7, "nomeResumido": "FMS", "nome": None}]


class ApiFalsa:
    def __init__(self, liberado=(2026, 11), sem_folha=((2026, 9),), calculando=((2026, 11),), config=True,
                 sem_modulo=False):
        self.liberado, self.sem_folha, self.calculando = liberado, set(sem_folha), set(calculando)
        self.config, self.sem_modulo, self.pedidos = config, sem_modulo, []

    def json(self, url):
        self.pedidos.append(url)
        u = urllib.parse.urlsplit(url)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query, keep_blank_values=True).items()}
        if url.endswith("/assets/config.json"):
            if not self.config:
                raise ConnectionError(f"{url}: HTTP 404")
            return {"API_ENDPOINT": API, "API_ENDPOINT_PORTALTRANSPARENCIA": API}
        assert url.startswith(API + "/"), url
        if self.sem_modulo:
            raise ConnectionError(f"{url}: HTTP 404")
        if "/lista-para-filtro" in url:
            assert q["sistema"] == "15"
            return ORGAOS
        if url.endswith("/get-mes-ano-liberado-portal"):
            return {"ano": self.liberado[0], "mes": self.liberado[1]}
        assert "/listaPaginada" in url, url
        ano, mes, org = int(q["exercicio"]), int(q["mes"]), int(q["orgao"])
        if (ano, mes) in self.sem_folha or (ano, mes) > self.liberado:
            return []
        termo = q["nomeCargo"].upper()
        gente = [dict(x) for x in FOLHA.get(org, []) if termo in x["nomeCargo"]]
        if (ano, mes) in self.calculando:
            for x in gente:
                x["valorProventos"] = 0.0
        inicio = int(q["pagina"]) * int(q["registrosPorPagina"])
        return gente[inicio:inicio + int(q["registrosPorPagina"])]


def portal(api=None, link=LINK):
    return sevenfocus.Portal(link, api or ApiFalsa())


PREF = {"uf": "TO", "municipio": "Rio Sono", "orgao": "prefeitura", "ibge": "1718758",
        "empresa": "outra:7focus.inf.br", "link": LINK}
CAM = PREF | {"orgao": "camara"}
HOJE = date(2026, 12, 5)


class LerLink(unittest.TestCase):
    def test_host_e_pasta(self):
        self.assertEqual(sevenfocus.ler_link("https://cmjau.7focus.inf.br/cmjau/#/portal-folha-pagamento"),
                         ("cmjau.7focus.inf.br", "cmjau"))
        self.assertEqual(sevenfocus.ler_link(LINK), ("riosono.7focus.inf.br", "riosono"))

    def test_fora_da_7focus(self):
        with self.assertRaises(SemConsulta):
            sevenfocus.ler_link("https://riosono.to.gov.br/")

    def test_api_pelo_config_ou_pelo_padrao(self):
        self.assertEqual(portal().base, API)
        self.assertEqual(portal(ApiFalsa(config=False)).base, API)


class Coletar(unittest.TestCase):
    def test_prefeitura(self):
        api = ApiFalsa()
        linhas, resumo = sevenfocus.coletar(PREF, 2, portal(api), hoje=HOJE)
        # 11/2026 está liberado mas sem cálculo e 09/2026 sem folha: ficam 10/2026 e 08/2026.
        self.assertEqual(resumo["meses_publicados"], 2)
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertEqual(sorted({ln.competencia for ln in linhas}), ["2026-08", "2026-10"])
        self.assertEqual({(ln.nome, ln.mandato, ln.bruto) for ln in linhas},
                         {("ANA PREFEITA", "prefeito", 18000.0), ("BETO VICE", "vice-prefeito", 9000.0)})
        self.assertTrue(all(ln.liquido is None and ln.empresa == "sevenfocus" and ln.uf == "TO" for ln in linhas))
        self.assertEqual(resumo["cargos"], "PREFEITO MUNICIPAL; VICE-PREFEITO")
        # A Câmara que vem no portal da prefeitura não entra; depois do 1º mês, só o órgão em que os eleitos estão.
        orgaos = [urllib.parse.parse_qs(urllib.parse.urlsplit(u).query)["orgao"][0]
                  for u in api.pedidos if "listaPaginada" in u]
        self.assertNotIn("1", orgaos)
        self.assertIn("7", orgaos)
        self.assertEqual(set(orgaos[-len(sevenfocus.BUSCA_CARGOS):]), {"3"})

    def test_camara_pelo_tipo_de_admissao(self):
        linhas, resumo = sevenfocus.coletar(CAM, 1, portal(), hoje=HOJE)
        self.assertEqual({(ln.nome, ln.mandato, ln.cargo, ln.situacao) for ln in linhas},
                         {("EVA VEREADORA", "vereador", "VEREADOR", "Vereador"),
                          ("FABIO PRESIDENTE", "vereador", "PRESIDENTE", "Presidente da Camara")})

    def test_sem_cpf_nas_linhas(self):
        linhas, _ = sevenfocus.coletar(PREF, 1, portal(), hoje=HOJE)
        self.assertTrue(linhas)
        for ln in linhas:
            self.assertNotIn("123.456.789-00", repr(ln))

    def test_liberado_depois_de_hoje_comeca_hoje(self):
        api = ApiFalsa(liberado=(2027, 3), calculando=())
        sevenfocus.coletar(PREF, 1, portal(api), hoje=HOJE)
        primeiro = next(u for u in api.pedidos if "listaPaginada" in u)
        self.assertIn("exercicio=2026", primeiro)
        self.assertIn("mes=12", primeiro)

    def test_sem_eleitos_para_de_procurar(self):
        api = ApiFalsa(liberado=(2026, 11), sem_folha={(a, m) for a in range(2020, 2027) for m in range(1, 13)})
        linhas, resumo = sevenfocus.coletar(PREF, 12, portal(api), hoje=HOJE)
        self.assertEqual((linhas, resumo["meses_publicados"]), ([], 0))
        meses = {u.split("exercicio=")[1].split("&")[0] + u.split("&mes=")[1].split("&")[0]
                 for u in api.pedidos if "listaPaginada" in u}
        self.assertEqual(len(meses), sevenfocus.MESES_VAZIOS)

    def test_sem_modulo_de_folha(self):
        with self.assertRaises(SemConsulta):
            sevenfocus.coletar(PREF, 1, portal(ApiFalsa(sem_modulo=True)), hoje=HOJE)

    def test_camara_pela_sigla(self):
        eh = sevenfocus._eh_camara
        self.assertTrue(eh({"nomeResumido": "CM"}))
        self.assertTrue(eh({"nomeResumido": "C.M.V."}))
        self.assertTrue(eh({"nomeResumido": "CÂMARA MUNICIPAL"}))
        self.assertFalse(eh({"nomeResumido": "PM"}))
        self.assertFalse(eh({"nomeResumido": "FMAS"}))
        self.assertFalse(eh({"nomeResumido": "PREFEITURA", "nome": "PREFEITURA MUNICIPAL"}))

    def test_paginacao(self):
        velho = sevenfocus.POR_PAGINA
        sevenfocus.POR_PAGINA = 1
        try:
            gente = portal().lista(2026, 10, 1, "")
        finally:
            sevenfocus.POR_PAGINA = velho
        self.assertEqual([x["nome"] for x in gente], ["EVA VEREADORA", "FABIO PRESIDENTE", "GIL ASSESSOR"])
        self.assertEqual(set(gente[0]), {"matricula", "nome", "cargo", "tipo", "proventos"})


if __name__ == "__main__":
    unittest.main()
