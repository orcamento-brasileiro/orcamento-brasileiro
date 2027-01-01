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

    /** O começo do endereço de uma tela do aplicativo ("area", "estado", "mapa"); vazio numa página do site. */
    private static String nome(String url) {
        return url == null || !url.startsWith(LOCAL) ? "" : url.substring(LOCAL.length()).split("[/?]", 2)[0];
    }

    /** Uma tela de onde voltar leva à anterior, uma por uma: todas as do aplicativo, menos o Início, as de escolher e a de sem internet. */
    static boolean eDeDentro(String url) {
        return !nome(url).isEmpty() && !Arrays.asList("inicio", "boas-vindas", "assuntos", "avisos", "sem-rede").contains(nome(url));
    }

    /** O botão de baixo de uma tela do aplicativo: "inicio", "cidade", "avisos" ou "menu"; vazio se ela não é de nenhum. */
    static String botao(String url) {
        switch (nome(url)) {
            case "": case "boas-vindas": case "assuntos": case "sem-rede": return "";
            case "inicio": case "estado": case "brasil": return "inicio";   // o estado e o governo federal não têm um botão: a pessoa entra neles pelo Início
            case "avisos": return "avisos";
            case "menu": case "mapa": case "de": case "sugerir": case "apontar": case "perguntar": return "menu";   // "de": outra cidade, aberta pelo mapa ou pela busca
            default: return "cidade";
        }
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
