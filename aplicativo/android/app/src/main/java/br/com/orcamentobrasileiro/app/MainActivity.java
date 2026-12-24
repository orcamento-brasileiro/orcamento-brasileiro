package br.com.orcamentobrasileiro.app;

import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.view.View;
import android.webkit.WebBackForwardList;
import android.webkit.WebSettings;
import android.webkit.WebView;
import androidx.activity.EdgeToEdge;
import androidx.activity.OnBackPressedCallback;
import androidx.core.graphics.Insets;
import androidx.core.view.ViewCompat;
import androidx.core.view.WindowInsetsCompat;
import com.getcapacitor.BridgeActivity;

/**
 * O site inteiro dentro do aplicativo, com a barra de baixo. As páginas vêm de orcamentobrasileiro.com.br na hora: o que muda no site muda aqui.
 * Só a escolha da cidade, os avisos e a tela sem internet são do aplicativo (src/main.js), porque têm de funcionar sem rede.
 */
public class MainActivity extends BridgeActivity {

    private WebView pagina;
    private Paginas paginas;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        registerPlugin(AvisosPlugin.class);
        super.onCreate(savedInstanceState);
        if (getBridge() == null) return;   // aparelho sem WebView: o Capacitor já mostrou a tela dele
        EdgeToEdge.enable(this);
        pagina = getBridge().getWebView();
        WebSettings ajustes = pagina.getSettings();
        ajustes.setUserAgentString(ajustes.getUserAgentString() + " OrcamentoApp/" + BuildConfig.VERSION_NAME);   // o site sabe que está no aplicativo
        paginas = new Paginas(getBridge(), findViewById(R.id.carregando), this::marcarAba);
        getBridge().setWebViewClient(paginas);
        Planilhas.ligar(this, pagina);
        // Um arquivo pronto do site (e não feito na página) vai para o navegador, que sabe baixar.
        pagina.setDownloadListener((url, agente, disposicao, tipo, tamanho) -> {
            if (url.startsWith("https://")) startActivity(Intent.createChooser(new Intent(Intent.ACTION_VIEW, Uri.parse(url)), null));
        });
        margens();
        barra();
        getOnBackPressedDispatcher().addCallback(this, new OnBackPressedCallback(true) {
            @Override
            public void handleOnBackPressed() {
                // Com o menu ou uma janela do site (o vídeo) aberta, voltar fecha.
                pagina.evaluateJavascript("(()=>{const j=document.querySelector('dialog[open]');if(j){j.close();return true}const m=document.querySelector('details.menu[open]');if(m)m.open=false;return !!m})()", fechou -> {
                    if ("true".equals(fechou)) return;
                    int passos = passosParaTras();
                    if (passos < 0) pagina.goBackOrForward(passos);
                    else moveTaskToBack(true);
                });
            }
        });
    }

    /** A página fica entre a barra do aparelho e a do aplicativo. Com o teclado aberto, a barra some e a página encolhe. */
    private void margens() {
        View barra = findViewById(R.id.barra);
        ViewCompat.setOnApplyWindowInsetsListener(findViewById(R.id.raiz), (v, w) -> {
            Insets sistema = w.getInsets(WindowInsetsCompat.Type.systemBars() | WindowInsetsCompat.Type.displayCutout());
            int teclado = w.getInsets(WindowInsetsCompat.Type.ime()).bottom;
            barra.setVisibility(teclado > 0 ? View.GONE : View.VISIBLE);
            v.setPadding(sistema.left, sistema.top, sistema.right, Math.max(sistema.bottom, teclado));
            return WindowInsetsCompat.CONSUMED;
        });
    }

    /** false enquanto o Capacitor ainda monta a tela, dentro de super.onCreate. */
    boolean pronta() {
        return paginas != null;
    }

    void abrir(String url) {
        paginas.abrir(pagina, url);
    }

    /** A última página do site antes desta. As telas do aplicativo são puladas: a de abertura mandaria de novo para o site. */
    private int passosParaTras() {
        WebBackForwardList lista = pagina.copyBackForwardList();
        int aqui = lista.getCurrentIndex();
        for (int i = aqui - 1; i >= 0; i--) if (Site.eDoSite(Uri.parse(lista.getItemAtIndex(i).getUrl()))) return i - aqui;
        // Ainda escolhendo os avisos pela primeira vez: volta para a escolha da cidade.
        return aqui > 0 && Site.local("avisos").equals(pagina.getUrl()) ? -1 : 0;
    }

    private void barra() {
        findViewById(R.id.aba_inicio).setOnClickListener(v -> abrir(Site.INICIO));
        findViewById(R.id.aba_cidade).setOnClickListener(v -> {
            String cidade = Site.cidade(this);
            abrir(cidade == null ? Site.local("cidade") : cidade);
        });
        findViewById(R.id.aba_avisos).setOnClickListener(v -> abrir(Site.local(Site.cidade(this) == null ? "cidade" : "avisos")));
        // O menu é o ☰ do próprio site: um item novo lá aparece aqui sozinho.
        findViewById(R.id.aba_menu).setOnClickListener(v -> pagina.evaluateJavascript(
            "(()=>{const m=document.querySelector('details.menu');if(m)m.open=!m.open;return !!m})()",
            tem -> { if (!"true".equals(tem)) abrir(Site.INICIO + "#menu"); }));
        findViewById(R.id.aba_enviar).setOnClickListener(v -> {
            String url = pagina.getUrl();
            boolean doSite = url != null && Site.eDoSite(Uri.parse(url));
            String texto = (doSite && pagina.getTitle() != null ? pagina.getTitle() + "\n" : "") + (doSite ? url : Site.INICIO);
            startActivity(Intent.createChooser(new Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, texto), getString(R.string.enviar_titulo)));
        });
    }

    private void marcarAba(String url) {
        String cidade = Site.cidade(this);
        String limpa = url.replaceFirst("[?#].*$", "").replaceFirst("/$", "");
        findViewById(R.id.aba_inicio).setSelected(limpa.equals(Site.INICIO.replaceFirst("/$", "")));
        findViewById(R.id.aba_cidade).setSelected(url.startsWith(Site.local("cidade")) || (cidade != null && limpa.equals(cidade.replaceFirst("/$", ""))));
        findViewById(R.id.aba_avisos).setSelected(url.startsWith(Site.local("avisos")));
    }
}
