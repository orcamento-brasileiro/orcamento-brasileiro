package br.com.orcamentobrasileiro.app;

import android.content.Context;
import android.net.Uri;

/** Os endereços: o site, a página da cidade escolhida e as telas do próprio aplicativo. */
final class Site {

    static final String ORIGEM = BuildConfig.SITE;
    static final String INICIO = ORIGEM + "/";
    private static final String LOCAL = "https://localhost/#/";

    private Site() {}

    static String local(String tela) {
        return LOCAL + tela;
    }

    /** Uma tela do aplicativo, com ou sem o "?comeco" da primeira vez, ou uma de dentro dela ("saude/quem"). */
    static boolean eTela(String url, String tela) {
        return url != null && (url.equals(local(tela)) || url.startsWith(local(tela) + "?") || url.startsWith(local(tela) + "/"));
    }

    static boolean eDoSite(Uri u) {
        String de = u.getScheme() + "://" + u.getAuthority();
        return ORIGEM.equals(de) || "https://www.orcamentobrasileiro.com.br".equals(de);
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
