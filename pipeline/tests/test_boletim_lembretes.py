"""O lembrete a quem não confirmou (.github/scripts/boletim.py --lembretes), num SQLite com o esquema do D1."""
import datetime as dt
import pathlib
import smtplib
import sqlite3
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / ".github" / "scripts"))
import boletim

LUGARES = {"mun-4205407": ("Florianópolis", "municipio"), "uf-SC": ("Santa Catarina", "uf"),
           "mun-3304557": ("Rio de Janeiro", "municipio"), "uf-RJ": ("Rio de Janeiro", "uf")}
# nome: (dias desde o pedido, confirmou, lugares); None = o e-mail de confirmação não saiu
PESSOAS = {"ontem": (1, False, ["uf-SC"]), "quatro": (4, False, ["mun-4205407", "uf-SC"]), "seis": (6, False, ["mun-3304557", "uf-RJ"]),
           "dez": (10, False, ["uf-SC"]), "quarenta": (40, False, ["uf-SC"]), "confirmada": (5, True, ["uf-SC"]), "sem-email": (None, False, ["uf-SC"])}


@pytest.fixture
def banco(monkeypatch):
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    con.executescript("""CREATE TABLE pessoas (id INTEGER PRIMARY KEY, email TEXT NOT NULL UNIQUE, token TEXT NOT NULL UNIQUE,
                           criado_em TEXT NOT NULL, confirmado_em TEXT, pedido_em TEXT);
                         CREATE TABLE seguindo (pessoa_id INTEGER NOT NULL, alvo TEXT NOT NULL, criado_em TEXT NOT NULL,
                           confirmado INTEGER NOT NULL DEFAULT 0, enviado TEXT, enviado_em TEXT, PRIMARY KEY (pessoa_id, alvo));""")
    for i, (nome, (dias, confirmou, alvos)) in enumerate(PESSOAS.items(), 1):
        # Como o site grava: toISOString() do JavaScript.
        quando = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=5 if dias is None else dias)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        con.execute("INSERT INTO pessoas VALUES (?,?,?,?,?,?)", (i, f"{nome}@exemplo.com", f"segredo-{nome}", quando, quando if confirmou else None, None if dias is None else quando))
        con.executemany("INSERT INTO seguindo (pessoa_id, alvo, criado_em, confirmado) VALUES (?,?,?,?)", [(i, a, quando, int(confirmou)) for a in alvos])

    comandos: list[str] = []

    def d1(sql, params=None):
        comandos.append(sql.split()[0])
        return [dict(l) for l in con.execute(sql, params or [])]

    class Correio:
        recusar, caixa = set(), []

        def mandar(self, m):
            if m["To"] in self.recusar:
                raise smtplib.SMTPRecipientsRefused({m["To"]: (550, b"nao existe")})
            self.caixa.append(m)

        def fechar(self):
            pass

    Correio.recusar, Correio.caixa = set(), []
    monkeypatch.setattr(boletim, "d1", d1)
    monkeypatch.setattr(boletim, "Correio", Correio)
    monkeypatch.setattr(boletim, "PAUSA_S", 0)
    monkeypatch.setattr(boletim, "resumo", lambda a: {"alvo": a, "titulo": LUGARES[a][0], "esfera": LUGARES[a][1]})
    return SimpleNamespace(execute=con.execute, comandos=comandos, correio=Correio)


def rodar(monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", ["boletim.py", "--lembretes", *args])
    boletim.principal()


def nomes(con):
    return {l["email"].split("@")[0] for l in con.execute("SELECT email FROM pessoas")}


def test_quem_recebe_e_so_uma_vez(banco, monkeypatch):
    rodar(monkeypatch)
    caixa = {m["To"].split("@")[0]: m for m in banco.correio.caixa}
    assert set(caixa) == {"quatro", "seis"}
    assert caixa["quatro"]["Subject"] == "Ainda falta confirmar: seguir Florianópolis e Santa Catarina"
    assert caixa["seis"]["Subject"] == "Ainda falta confirmar: seguir Rio de Janeiro (cidade) e Rio de Janeiro (estado)"
    for parte in ("html", "plain"):
        corpo = caixa["quatro"].get_body((parte,)).get_content()
        assert "https://orcamento.com.br/api/confirmar?t=segredo-quatro" in corpo
        assert "https://orcamento.com.br/seguir/sair?t=segredo-quatro" in corpo and "Parar de seguir" in corpo
    assert nomes(banco) == set(PESSOAS) - {"quarenta"}      # só o pedido de 40 dias é apagado
    rodar(monkeypatch)
    assert len(banco.correio.caixa) == 2


def test_ensaio_nao_grava_nem_mostra_o_codigo(banco, monkeypatch, tmp_path, capsys):
    rodar(monkeypatch, "--ensaio", "--saida", str(tmp_path))
    assert set(banco.comandos) <= {"SELECT", "PRAGMA"} and nomes(banco) == set(PESSOAS) and not banco.correio.caixa
    arquivos = list(tmp_path.iterdir())
    assert len(arquivos) == 2
    tudo = "".join(a.read_text() for a in arquivos) + capsys.readouterr().out
    assert "segredo" not in tudo and "@exemplo.com" not in tudo and "confirmar?t=ensaio" in tudo and "sair?t=ensaio" in tudo


def test_endereco_recusado_nao_para_nem_repete(banco, monkeypatch):
    banco.correio.recusar = {"quatro@exemplo.com"}
    rodar(monkeypatch)
    assert [m["To"] for m in banco.correio.caixa] == ["seis@exemplo.com"]
    banco.correio.recusar = set()
    rodar(monkeypatch)
    assert len(banco.correio.caixa) == 1


def test_exemplo_nao_usa_o_banco(banco, monkeypatch):
    rodar(monkeypatch, "--teste-para", "eu@exemplo.com", "--teste-alvos", "mun-4205407,uf-SC")
    assert [m["To"] for m in banco.correio.caixa] == ["eu@exemplo.com"] and not banco.comandos


def test_do_da_de_antes_de_cada_lugar(banco, monkeypatch):
    lugares = {"uf-DF": ("Distrito Federal", "do"), "uf-BA": ("Bahia", "da"), "mun-4209102": ("Joinville", "de")}
    monkeypatch.setattr(boletim, "resumo", lambda a: {"alvo": a, "titulo": lugares[a][0], "esfera": a[:3], "de": lugares[a][1]})
    rodar(monkeypatch, "--teste-para", "eu@exemplo.com", "--teste-alvos", ",".join(lugares))
    assert banco.correio.caixa[0]["Subject"] == "Ainda falta confirmar: seguir o Distrito Federal, a Bahia e Joinville"
    texto, html = (" ".join(banco.correio.caixa[0].get_body((p,)).get_content().split()) for p in ("plain", "html"))
    assert "as novidades das contas do Distrito Federal, da Bahia e de Joinville." in texto
    assert 'contas do <strong style="color:#191919;">Distrito Federal</strong>, da <strong' in html


def test_lembrete_nao_apaga_quem_o_boletim_atende(banco, monkeypatch):
    rodar(monkeypatch)
    assert [p["email"] for p in boletim.inscritos(apagar=True).values()] == ["confirmada@exemplo.com"]
