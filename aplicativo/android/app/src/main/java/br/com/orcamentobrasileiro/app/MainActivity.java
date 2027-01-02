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
    /** A tela do aplicativo que está aberta é a das perguntas, que tem as ações dela no lugar da barra. Numa página do site, não vale. */
    private boolean lendo;
    /** O botão marcado na barra: "inicio", "mapa" ou "participar". */
    private String marcada = "inicio";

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
        findViewById(R.id.barra).setVisibility(teclado || comecando || (lendo && !eDoSite(pagina.getUrl())) ? View.GONE : View.VISIBLE);
    }

    /** O recado da tela (src/main.js) chega depois de o endereço mudar: a barra se acerta de novo com ele. */
    void semBarraNasTelas(boolean sim) {
        lendo = sim;
        if (pagina != null) mostrarBarra();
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

    /** Quantas páginas voltar: de uma página do site, para a anterior ou para o Início; de uma tela de dentro, para a de antes. */
    private int passosParaTras() {
        WebBackForwardList lista = pagina.copyBackForwardList();
        int aqui = lista.getCurrentIndex();
        String url = pagina.getUrl();
        if (Site.eTela(url, "inicio") || Site.eTela(url, "boas-vindas")) return 0;   // o começo: voltar sai do aplicativo
        if (Site.eDeDentro(url)) return aqui > 0 ? -1 : 0;
        for (int i = aqui - 1; i >= 0; i--) {
            String antes = lista.getItemAtIndex(i).getUrl();
            if (Site.eDoSite(Uri.parse(antes)) || Site.eTela(antes, "inicio") || Site.eDeDentro(antes)) return i - aqui;
        }
        return 0;
    }

    private void barra() {
        findViewById(R.id.aba_inicio).setOnClickListener(v -> tocar("inicio"));
        findViewById(R.id.aba_mapa).setOnClickListener(v -> tocar("mapa"));
        findViewById(R.id.aba_participar).setOnClickListener(v -> tocar("participar"));
        findViewById(R.id.aba_enviar).setOnClickListener(v -> enviar(eDoSite(pagina.getUrl()) ? pagina.getUrl() : Site.INICIO));
    }

    /** No botão em que já se está, a tela volta ao começo (src/main.js). */
    private void tocar(String tela) {
        String para = Site.local(tela);
        if (para.equals(pagina.getUrl())) pagina.evaluateJavascript("dispatchEvent(new Event('alto'))", null);
        abrir(para);
    }

    private static boolean eDoSite(String url) {
        return url != null && Site.eDoSite(Uri.parse(url));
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
        if (!botao.isEmpty()) marcada = botao;
        else if (limpa.equals(Site.ORIGEM) || (cidade != null && limpa.equals(cidade.replaceFirst("/$", "")))) marcada = "inicio";   // nas outras páginas do site, a marca fica em quem as abriu
        findViewById(R.id.aba_inicio).setSelected(marcada.equals("inicio"));
        findViewById(R.id.aba_mapa).setSelected(marcada.equals("mapa"));
        findViewById(R.id.aba_participar).setSelected(marcada.equals("participar"));
        findViewById(R.id.aba_enviar).setVisibility(eDoSite(url) ? View.VISIBLE : View.GONE);   // as telas do aplicativo têm o botão delas, no alto
    }
}
