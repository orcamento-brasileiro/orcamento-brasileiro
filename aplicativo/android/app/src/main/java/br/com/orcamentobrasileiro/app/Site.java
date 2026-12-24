package br.com.orcamentobrasileiro.app;

import android.content.Context;
import android.net.Uri;

/** Os endereços: o site, a página da cidade escolhida e as telas do próprio aplicativo. */
final class Site {

    static final String ORIGEM = "https://orcamentobrasileiro.com.br";
    static final String INICIO = ORIGEM + "/";
    private static final String LOCAL = "https://localhost/#/";

    private Site() {}

    static String local(String tela) {
        return LOCAL + tela;
    }

    static boolean eDoSite(Uri u) {
        return "https".equals(u.getScheme()) && ("orcamentobrasileiro.com.br".equals(u.getHost()) || "www.orcamentobrasileiro.com.br".equals(u.getHost()));
    }

    /** A página da cidade escolhida, ou null. */
    static String cidade(Context c) {
        String caminho = Conferir.guardado(c).getString("caminho", null);
        return caminho == null ? null : ORIGEM + caminho + "/";
    }

    /** Para onde vai o toque num aviso: a parte da página da cidade de que ele fala. */
    static String doAviso(Context c, String rota) {
        String cidade = cidade(c);
        return cidade == null ? INICIO : cidade + ("#/prefeitura".equals(rota) ? "" : "#emendas");
    }
}
