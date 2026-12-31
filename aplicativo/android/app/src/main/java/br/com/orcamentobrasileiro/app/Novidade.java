package br.com.orcamentobrasileiro.app;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.ArrayList;
import java.util.List;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * Compara o arquivo da cidade com o que já tinha sido visto e escreve o aviso. Não usa nada do Android além do JSON, para dar para testar
 * no computador (NovidadeTest).
 */
final class Novidade {

    /** Menos que isto é acerto de centavos, não dinheiro que chegou. */
    static final long MINIMO = 1000;
    private static final String NBSP = "\u00a0";
    private static final String[] MESES = { "janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro" };

    final String titulo;
    final String texto;
    /** A tela que o toque no aviso abre. */
    final String rota;

    private Novidade(String titulo, String texto, String rota) {
        this.titulo = titulo;
        this.texto = texto;
        this.rota = rota;
    }

    /** O que se guarda do arquivo para a próxima comparação: por mês, o valor, os pagamentos e as linhas; e o ano das contas. */
    static JSONObject resumo(JSONObject doc) throws JSONException {
        JSONObject meses = new JSONObject();
        JSONArray lista = doc.getJSONArray("meses");
        for (int i = 0; i < lista.length(); i++) {
            JSONObject m = lista.getJSONObject(i);
            JSONObject linhas = new JSONObject();
            JSONArray ls = m.getJSONArray("linhas");
            for (int k = 0; k < ls.length(); k++) linhas.put(chave(ls.getJSONObject(k)), ls.getJSONObject(k).getLong("v"));
            meses.put(m.getString("mes"), new JSONObject().put("v", m.getLong("v")).put("n", m.getInt("n")).put("linhas", linhas));
        }
        JSONObject contas = doc.optJSONObject("prefeitura");
        return new JSONObject().put("ibge", doc.getString("ibge")).put("meses", meses).put("contas", contas == null ? 0 : contas.getInt("ano"));
    }

    /** O aviso a mostrar, ou null quando não há nada novo. */
    static Novidade comparar(JSONObject visto, JSONObject doc, boolean emendas, boolean contas) throws JSONException {
        Novidade n = emendas ? dinheiro(visto, doc) : null;
        return n != null || !contas ? n : contasNovas(visto, doc);
    }

    private static Novidade dinheiro(JSONObject visto, JSONObject doc) throws JSONException {
        JSONObject antes = visto.getJSONObject("meses");
        String primeiro = null;   // o mês mais antigo já visto: o que vier de antes dele não é novidade
        for (java.util.Iterator<String> it = antes.keys(); it.hasNext(); ) {
            String m = it.next();
            if (primeiro == null || m.compareTo(primeiro) < 0) primeiro = m;
        }
        long valor = 0;
        int pagamentos = 0;
        List<String> quando = new ArrayList<>();
        JSONObject destaque = null;
        JSONArray lista = doc.getJSONArray("meses");
        for (int i = 0; i < lista.length(); i++) {
            JSONObject m = lista.getJSONObject(i);
            String mes = m.getString("mes");
            if (primeiro != null && mes.compareTo(primeiro) < 0) continue;
            JSONObject a = antes.optJSONObject(mes);
            long mais = m.getLong("v") - (a == null ? 0 : a.getLong("v"));
            if (mais <= 0) continue;
            valor += mais;
            pagamentos += Math.max(0, m.getInt("n") - (a == null ? 0 : a.getInt("n")));
            quando.add(mes);
            JSONObject linhas = a == null ? new JSONObject() : a.getJSONObject("linhas");
            JSONArray ls = m.getJSONArray("linhas");
            for (int k = 0; k < ls.length(); k++) {
                JSONObject l = ls.getJSONObject(k);
                String para = l.optString("para");
                boolean nova = !linhas.has(chave(l)) && l.optInt("n", 1) == 1 && !para.isEmpty() && para.length() <= 60;
                if (nova && (destaque == null || l.getLong("v") > destaque.getLong("v"))) destaque = l;
            }
        }
        if (valor < MINIMO) return null;
        String titulo = "Chegaram " + curto(valor) + " em " + doc.getString("nome");
        String em = quando.size() == 1 ? " em " + nomeMes(quando.get(0), doc.getInt("ano")) : "";
        String texto;
        if (pagamentos == 1) {
            texto = "É um pagamento de emenda" + em + (destaque == null ? "." : ", para " + minuscula(destaque.getString("para")) + ".");
        } else if (pagamentos > 1) {
            texto = "São " + pagamentos + " pagamentos de emendas" + em + "."
                + (destaque == null ? "" : " Um deles, de " + curto(destaque.getLong("v")) + ", é para " + minuscula(destaque.getString("para")) + ".");
        } else {
            texto = "É dinheiro de emendas" + em + ".";
        }
        return new Novidade(titulo, texto, "#/chegou");
    }

    private static Novidade contasNovas(JSONObject visto, JSONObject doc) throws JSONException {
        JSONObject p = doc.optJSONObject("prefeitura");
        if (p == null || p.getInt("ano") <= visto.optInt("contas")) return null;
        JSONArray maior = p.getJSONArray("areas").getJSONArray(0);
        return new Novidade(
            "Saíram as contas de " + p.getInt("ano") + " de " + doc.getString("nome"),
            "De cada R$" + NBSP + "100 que a prefeitura gastou, R$" + NBSP + maior.getInt(2) + " foram para " + minuscula(maior.getString(0)) + ".",
            "#/prefeitura"
        );
    }

    private static String chave(JSONObject linha) throws JSONException {
        return linha.getString("e") + "|" + linha.optString("quem");
    }

    private static String minuscula(String s) {
        return s.isEmpty() ? s : s.substring(0, 1).toLowerCase(java.util.Locale.ROOT) + s.substring(1);
    }

    static String nomeMes(String m, int ano) {
        String nome = MESES[Integer.parseInt(m.substring(5)) - 1];
        return Integer.parseInt(m.substring(0, 4)) == ano ? nome : nome + " de " + m.substring(0, 4);
    }

    /** "R$ 2,2 milhões", "R$ 276 mil": a mesma regra de curto() em src/texto.js. */
    static String curto(long v) {
        if (v >= 999_950_000L) return "R$" + NBSP + casa(v, 1_000_000_000L) + NBSP + (v < 1_950_000_000L ? "bilhão" : "bilhões");
        if (v >= 999_500L) return "R$" + NBSP + casa(v, 1_000_000L) + NBSP + (v < 1_950_000L ? "milhão" : "milhões");
        if (v >= 1_000L) return "R$" + NBSP + Math.round(v / 1000.0) + NBSP + "mil";
        return "R$" + NBSP + v;
    }

    private static String casa(long v, long por) {
        int casas = v < 100 * por ? 1 : 0;
        return new BigDecimal(v).divide(new BigDecimal(por), casas, RoundingMode.HALF_UP).stripTrailingZeros().toPlainString().replace('.', ',');
    }
}
