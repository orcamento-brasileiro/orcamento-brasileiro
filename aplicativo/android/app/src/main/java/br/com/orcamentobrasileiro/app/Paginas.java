package br.com.orcamentobrasileiro.app;

import android.graphics.Bitmap;
import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import android.view.View;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebView;
import android.widget.ProgressBar;
import com.getcapacitor.Bridge;
import com.getcapacitor.BridgeWebViewClient;
import java.util.function.Consumer;

/**
 * As páginas do site abrem aqui dentro; as de fora, no navegador. O site não recebe a ponte do Capacitor (allowNavigation fica vazio de
 * propósito): uma página da internet não manda no aparelho.
 */
final class Paginas extends BridgeWebViewClient {

    private static final long RESPOSTA = 10_000;

    private final Handler relogio = new Handler(Looper.getMainLooper());
    private final ProgressBar carregando;
    private final Consumer<String> aoMudar;
    /** A tela de onde a pessoa pediu a página do site que ainda não chegou; null quando não falta nenhuma. */
    private String de;
    /** A página que não abriu, para o "Tentar de novo". */
    static String falhou;

    Paginas(Bridge bridge, ProgressBar carregando, Consumer<String> aoMudar) {
        super(bridge);
        this.carregando = carregando;
        this.aoMudar = aoMudar;
    }

    @Override
    public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest pedido) {
        if (!pedido.isForMainFrame()) return false;
        if (Site.eDoSite(pedido.getUrl())) {
            esperar(view, pedido.getUrl().toString());
            return false;
        }
        return super.shouldOverrideUrlLoading(view, pedido);
    }

    void abrir(WebView view, String url) {
        if (url.equals(de)) {
            ficar(view);
            return;
        }
        if (Site.eDoSite(Uri.parse(url))) esperar(view, url);
        else desistir(view);
        view.loadUrl(url);
    }

    /** A pessoa foi para uma tela do aplicativo: a página do site que ainda vinha, e o relógio dela, não podem tomar o lugar dessa tela. */
    private boolean desistir(WebView view) {
        if (de == null) return false;
        chegou();
        view.stopLoading();
        carregando.setVisibility(View.GONE);
        return true;
    }

    /**
     * O mesmo, para quem já está na tela. Parar a página que vinha para também os números que a tela estava baixando: ela é desenhada de novo
     * (src/main.js), já sem o pedido parado.
     */
    boolean ficar(WebView view) {
        if (!desistir(view)) return false;
        view.evaluateJavascript("setTimeout(()=>dispatchEvent(new Event('tentar')),50)", null);
        return true;
    }

    /** O toque aparece na hora na tela. Com a rede travada não vem nem erro: depois de um tempo, vale como página que não abriu. */
    private void esperar(WebView view, String url) {
        relogio.removeCallbacksAndMessages(null);
        if (de == null) de = view.getUrl();
        carregando.setProgress(15);
        carregando.setVisibility(View.VISIBLE);
        relogio.postDelayed(() -> {
            view.stopLoading();
            naoAbriu(view, url);
        }, RESPOSTA);
    }

    private void chegou() {
        relogio.removeCallbacksAndMessages(null);
        de = null;
    }

    private void naoAbriu(WebView view, String url) {
        chegou();
        falhou = url;
        carregando.setVisibility(View.GONE);
        view.loadUrl(Site.local("sem-rede"));
    }

    @Override
    public void onPageStarted(WebView view, String url, Bitmap favicon) {
        super.onPageStarted(view, url, favicon);
        chegou();
        carregando.setProgress(40);
        carregando.setVisibility(Site.eDoSite(Uri.parse(url)) ? View.VISIBLE : View.GONE);
        aoMudar.accept(url);
    }

    @Override
    public void onPageCommitVisible(WebView view, String url) {
        super.onPageCommitVisible(view, url);
        carregando.setProgress(80);
    }

    @Override
    public void onPageFinished(WebView view, String url) {
        super.onPageFinished(view, url);
        carregando.setVisibility(View.GONE);
        if (url.equals(Site.INICIO + "#menu")) view.evaluateJavascript("{const m=document.querySelector('details.menu');if(m)m.open=true;history.replaceState(null,'','/')}", null);
    }

    @Override
    public void doUpdateVisitedHistory(WebView view, String url, boolean recarregou) {
        super.doUpdateVisitedHistory(view, url, recarregou);
        // A troca de tela dentro da mesma página (#) não passa por onPageStarted. A notícia da tela de onde saiu o pedido pode chegar depois dele: não conta.
        if (url.startsWith(Site.local("")) && !url.equals(de)) ficar(view);
        aoMudar.accept(url);
    }

    @Override
    public void onReceivedError(WebView view, WebResourceRequest pedido, WebResourceError erro) {
        super.onReceivedError(view, pedido, erro);
        if (!pedido.isForMainFrame() || !Site.eDoSite(pedido.getUrl())) return;
        if (erro.getErrorCode() == ERROR_UNKNOWN && "net::ERR_ABORTED".contentEquals(erro.getDescription())) return;   // a pessoa já foi para outra
        naoAbriu(view, pedido.getUrl().toString());
    }
}
