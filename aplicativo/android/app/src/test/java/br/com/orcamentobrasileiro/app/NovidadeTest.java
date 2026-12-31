package br.com.orcamentobrasileiro.app;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertNull;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;
import org.junit.Test;

public class NovidadeTest {

    private static JSONObject linha(String e, long v, String para) throws JSONException {
        return new JSONObject().put("e", e).put("quem", "Fundo").put("v", v).put("n", 1).put("para", para);
    }

    private static JSONObject mes(String m, long v, int n, JSONObject... linhas) throws JSONException {
        JSONArray l = new JSONArray();
        for (JSONObject x : linhas) l.put(x);
        return new JSONObject().put("mes", m).put("v", v).put("n", n).put("linhas", l);
    }

    private static JSONObject doc(int contas, JSONObject... meses) throws JSONException {
        JSONArray l = new JSONArray();
        for (JSONObject x : meses) l.put(x);
        JSONObject prefeitura = new JSONObject().put("ano", contas).put("areas", new JSONArray().put(new JSONArray().put("Saúde").put("postos").put(30)));
        return new JSONObject().put("ibge", "3170206").put("nome", "Uberlândia").put("ano", 2026).put("meses", l).put("prefeitura", prefeitura);
    }

    private static Novidade comparar(JSONObject antes, JSONObject agora) throws JSONException {
        // o resumo passa por texto, como no aparelho
        return Novidade.comparar(new JSONObject(Novidade.resumo(antes).toString()), agora, true, true);
    }

    private static String s(String t) {
        return t.replace('\u00a0', ' ');
    }

    @Test
    public void mesNovoViraAvisoComDestaque() throws JSONException {
        Novidade n = comparar(
            doc(2025, mes("2026-11", 500_000, 1)),
            doc(2025, mes("2026-12", 2_163_084, 8, linha("1", 995_000, ""), linha("2", 275_780, "Equipamentos de saúde bucal")), mes("2026-11", 500_000, 1))
        );
        assertEquals("Chegaram R$ 2,2 milhões em Uberlândia", s(n.titulo));
        assertEquals("São 8 pagamentos de emendas em dezembro. Um deles, de R$ 276 mil, é para equipamentos de saúde bucal.", s(n.texto));
        assertEquals("#/chegou", n.rota);
    }

    @Test
    public void nadaNovoNaoAvisa() throws JSONException {
        JSONObject d = doc(2025, mes("2026-12", 2_163_084, 8));
        assertNull(comparar(d, d));
    }

    @Test
    public void correcaoParaMenosECentavosNaoAvisam() throws JSONException {
        assertNull(comparar(doc(2025, mes("2026-12", 900_000, 3)), doc(2025, mes("2026-12", 800_000, 3))));
        assertNull(comparar(doc(2025, mes("2026-12", 900_000, 3)), doc(2025, mes("2026-12", 900_400, 3))));
    }

    @Test
    public void soContaADiferencaDoMes() throws JSONException {
        Novidade n = comparar(
            doc(2025, mes("2026-12", 900_000, 3, linha("1", 900_000, "Postos de saúde"))),
            doc(2025, mes("2026-12", 950_000, 4, linha("1", 900_000, "Postos de saúde"), linha("2", 50_000, "Reforma da praça")))
        );
        assertEquals("Chegaram R$ 50 mil em Uberlândia", s(n.titulo));
        assertEquals("É um pagamento de emenda em dezembro, para reforma da praça.", n.texto);
    }

    @Test
    public void mesAntigoQueVoltaParaAListaNaoENovidade() throws JSONException {
        assertNull(comparar(doc(2025, mes("2026-12", 900_000, 3), mes("2026-10", 5_000, 1)), doc(2025, mes("2026-12", 900_000, 3), mes("2026-10", 5_000, 1), mes("2026-02", 700_000, 2))));
    }

    @Test
    public void viradaDoAnoDizOAno() throws JSONException {
        JSONObject agora = doc(2025, mes("2027-01", 10_000, 2), mes("2026-12", 900_000, 3)).put("ano", 2027);
        assertEquals("São 2 pagamentos de emendas em janeiro.", comparar(doc(2025, mes("2026-12", 900_000, 3)), agora).texto);
        assertEquals("dezembro de 2026", Novidade.nomeMes("2026-12", 2027));
    }

    @Test
    public void contasNovasAvisamSoQuandoNaoHaDinheiroNovo() throws JSONException {
        JSONObject antes = doc(2025, mes("2026-12", 900_000, 3));
        Novidade n = comparar(antes, doc(2026, mes("2026-12", 900_000, 3)));
        assertEquals("Saíram as contas de 2026 de Uberlândia", n.titulo);
        assertEquals("De cada R$ 100 que a prefeitura gastou, R$ 30 foram para saúde.", s(n.texto));
        assertEquals("#/prefeitura", n.rota);
        assertNull(Novidade.comparar(Novidade.resumo(antes), doc(2026, mes("2026-12", 900_000, 3)), true, false));
        assertEquals("#/chegou", comparar(antes, doc(2026, mes("2026-12", 990_000, 4))).rota);
    }

    @Test
    public void cidadeSemContasNemEmendas() throws JSONException {
        JSONObject antes = doc(2025);
        antes.put("prefeitura", JSONObject.NULL);
        assertNull(comparar(antes, antes));
        assertEquals("Chegaram R$ 7 mil em Uberlândia", s(comparar(antes, doc(2025, mes("2026-12", 7_000, 1))).titulo));
    }

    @Test
    public void valoresCurtosIguaisAosDaTela() {
        assertEquals("R$ 1 milhão", s(Novidade.curto(1_000_000)));
        assertEquals("R$ 1,9 milhão", s(Novidade.curto(1_949_999)));
        assertEquals("R$ 1 milhão", s(Novidade.curto(999_600)));
        assertEquals("R$ 120 milhões", s(Novidade.curto(120_400_000)));
        assertEquals("R$ 2,5 bilhões", s(Novidade.curto(2_500_000_000L)));
        assertEquals("R$ 534", s(Novidade.curto(534)));
    }
}
