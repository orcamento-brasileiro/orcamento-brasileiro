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
import java.io.File;

/**
 * O site inteiro dentro do aplicativo, com a barra de baixo. As páginas vêm de orcamento.com.br na hora: o que muda no site muda aqui.
 * São do aplicativo (src/main.js) as boas-vindas, as escolhas, o Início, a tela sem internet e as telas da cidade, do estado e de Brasília; o resto é o site.
 */
public class MainActivity extends BridgeActivity {

    private WebView pagina;
    private Paginas paginas;
    /** Na primeira vez, as perguntas vêm uma depois da outra, sem a barra. */
    private boolean comecando;
    private boolean teclado;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        registerPlugin(AvisosPlugin.class);
        super.onCreate(savedInstanceState);
        if (getBridge() == null) return;   // aparelho sem WebView: o Capacitor já mostrou a tela dele
        EdgeToEdge.enable(this);
        if (savedInstanceState == null) apagarFotosDeAntes();   // senão, a câmera pode estar aberta
        pagina = getBridge().getWebView();
        WebSettings ajustes = pagina.getSettings();
        ajustes.setUserAgentString(ajustes.getUserAgentString() + " OrcamentoApp/" + BuildConfig.VERSION_NAME);   // o site sabe que está no aplicativo
        ajustes.setGeolocationEnabled(false);   // as páginas do site nunca recebem a posição; "Usar onde estou" não passa por aqui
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
                if (paginas.ficar(pagina)) return;   // a página pedida ainda não chegou: voltar desiste dela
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
        ViewCompat.setOnApplyWindowInsetsListener(findViewById(R.id.raiz), (v, w) -> {
            Insets sistema = w.getInsets(WindowInsetsCompat.Type.systemBars() | WindowInsetsCompat.Type.displayCutout());
            int altura = w.getInsets(WindowInsetsCompat.Type.ime()).bottom;
            teclado = altura > 0;
            mostrarBarra();
            v.setPadding(sistema.left, sistema.top, sistema.right, Math.max(sistema.bottom, altura));
            return WindowInsetsCompat.CONSUMED;
        });
    }

    private void mostrarBarra() {
        findViewById(R.id.barra).setVisibility(teclado || comecando ? View.GONE : View.VISIBLE);
    }

    /** O que sobrou de "Apontar um problema": a foto inteira de quem desistiu no meio, e a cópia que foi na mensagem. Esta espera um dia, porque o correio pode ainda estar lendo. */
    private void apagarFotosDeAntes() {
        AvisosPlugin.apagarOriginais(this);
        File copia = new File(getCacheDir(), "foto.jpg");
        if (copia.lastModified() < System.currentTimeMillis() - 86_400_000L) copia.delete();
    }

    /** false enquanto o Capacitor ainda monta a tela, dentro de super.onCreate. */
    boolean pronta() {
        return paginas != null;
    }

    void abrir(String url) {
        paginas.abrir(pagina, url);
    }

    /** Quantas páginas voltar: de uma página do site, para a anterior ou para o Início; de uma escolha, para a tela de antes. */
    private int passosParaTras() {
        WebBackForwardList lista = pagina.copyBackForwardList();
        int aqui = lista.getCurrentIndex();
        String url = pagina.getUrl();
        if (Site.eTela(url, "inicio") || Site.eTela(url, "boas-vindas")) return 0;   // o começo: voltar sai do aplicativo
        if (Site.eDeDentro(url) || Site.eTela(url, "assuntos") || Site.eTela(url, "avisos")) return aqui > 0 ? -1 : 0;
        for (int i = aqui - 1; i >= 0; i--) {
            String antes = lista.getItemAtIndex(i).getUrl();
            if (Site.eDoSite(Uri.parse(antes)) || Site.eTela(antes, "inicio") || Site.eDeDentro(antes)) return i - aqui;
        }
        return 0;
    }

    private void barra() {
        findViewById(R.id.aba_inicio).setOnClickListener(v -> abrir(Site.local("inicio")));
        findViewById(R.id.aba_cidade).setOnClickListener(v -> {
            abrir(Site.local(Site.cidade(this) == null ? "cidade" : "dinheiro"));
        });
        findViewById(R.id.aba_avisos).setOnClickListener(v -> abrir(Site.local(Site.cidade(this) == null ? "cidade" : "avisos")));
        findViewById(R.id.aba_menu).setOnClickListener(v -> abrir(Site.local("menu")));
        findViewById(R.id.aba_enviar).setOnClickListener(v -> {
            String url = pagina.getUrl();
            boolean doSite = url != null && Site.eDoSite(Uri.parse(url));
            if (doSite) {
                enviar(url);
                return;
            }
            // Numa tela do aplicativo, vai o endereço da mesma coisa no site (src/telas.js).
            pagina.evaluateJavascript("document.documentElement.dataset.site||''", valor -> {
                String endereco = valor == null ? "" : valor.replace("\"", "");
                enviar(Site.eDoSite(Uri.parse(endereco)) ? endereco : Site.INICIO);
            });
        });
    }

    private void enviar(String endereco) {
        String texto = (!endereco.equals(Site.INICIO) && pagina.getTitle() != null ? pagina.getTitle() + "\n" : "") + endereco;
        startActivity(Intent.createChooser(new Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, texto), getString(R.string.enviar_titulo)));
    }

    private void marcarAba(String url) {
        String cidade = Site.cidade(this);
        String limpa = url.replaceFirst("[?#].*$", "").replaceFirst("/$", "");
        comecando = url.startsWith(Site.local("")) && url.endsWith("?comeco");
        mostrarBarra();
        String botao = Site.botao(url);
        findViewById(R.id.aba_inicio).setSelected(botao.equals("inicio") || limpa.equals(Site.INICIO.replaceFirst("/$", "")));
        findViewById(R.id.aba_cidade).setSelected(botao.equals("cidade") || (cidade != null && limpa.equals(cidade.replaceFirst("/$", ""))));
        findViewById(R.id.aba_avisos).setSelected(botao.equals("avisos"));
        findViewById(R.id.aba_menu).setSelected(botao.equals("menu"));
    }
}
