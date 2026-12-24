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
        if (Site.eDoSite(Uri.parse(url))) esperar(view, url);
        view.loadUrl(url);
    }

    /** O toque aparece na hora na tela. Com a rede travada não vem nem erro: depois de um tempo, vale como página que não abriu. */
    private void esperar(WebView view, String url) {
        relogio.removeCallbacksAndMessages(null);
        carregando.setProgress(15);
        carregando.setVisibility(View.VISIBLE);
        relogio.postDelayed(() -> {
            view.stopLoading();
            naoAbriu(view, url);
        }, RESPOSTA);
    }

    private void naoAbriu(WebView view, String url) {
        relogio.removeCallbacksAndMessages(null);
        falhou = url;
        carregando.setVisibility(View.GONE);
        view.loadUrl(Site.local("sem-rede"));
    }

    @Override
    public void onPageStarted(WebView view, String url, Bitmap favicon) {
        super.onPageStarted(view, url, favicon);
        relogio.removeCallbacksAndMessages(null);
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
        aoMudar.accept(url);   // a troca de tela dentro da mesma página (#) não passa por onPageStarted
    }

    @Override
    public void onReceivedError(WebView view, WebResourceRequest pedido, WebResourceError erro) {
        super.onReceivedError(view, pedido, erro);
        if (!pedido.isForMainFrame() || !Site.eDoSite(pedido.getUrl())) return;
        if (erro.getErrorCode() == ERROR_UNKNOWN && "net::ERR_ABORTED".contentEquals(erro.getDescription())) return;   // a pessoa já foi para outra
        naoAbriu(view, pedido.getUrl().toString());
    }
}
