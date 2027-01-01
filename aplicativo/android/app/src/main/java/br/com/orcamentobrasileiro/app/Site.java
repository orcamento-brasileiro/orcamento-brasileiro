package br.com.orcamentobrasileiro.app;

import android.content.Context;
import android.net.Uri;
import java.util.Arrays;
import java.util.List;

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

    /** Uma tela com os números da cidade ou do estado: todas as do aplicativo, menos as de escolher e a de sem internet. */
    static boolean eDaCidade(String url) {
        if (url == null || !url.startsWith(LOCAL)) return false;
        String nome = url.substring(LOCAL.length()).split("[/?]", 2)[0];
        return !nome.isEmpty() && !Arrays.asList("inicio", "boas-vindas", "assuntos", "avisos", "sem-rede").contains(nome);
    }

    /** Links antigos têm o endereço de antes, que leva à mesma página no de agora. */
    private static final List<String> OUTROS = Arrays.asList("https://www.orcamento.com.br", "https://orcamentobrasileiro.com.br", "https://www.orcamentobrasileiro.com.br");

    static boolean eDoSite(Uri u) {
        String de = u.getScheme() + "://" + u.getAuthority();
        return ORIGEM.equals(de) || OUTROS.contains(de);
    }

    /** A página da cidade escolhida, ou null. */
    static String cidade(Context c) {
        String caminho = Conferir.guardado(c).getString("caminho", null);
        return caminho == null ? null : ORIGEM + caminho + "/";
    }

    /** Para onde vai o toque num aviso: a tela da cidade de que ele fala. */
    static String doAviso(Context c, String rota) {
        return cidade(c) == null ? INICIO : local("#/prefeitura".equals(rota) ? "dinheiro" : "cap/emendas");
    }
}
