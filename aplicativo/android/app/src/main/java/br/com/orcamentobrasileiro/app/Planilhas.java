package br.com.orcamentobrasileiro.app;

import android.app.Activity;
import android.content.ContentResolver;
import android.content.ContentValues;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.os.Environment;
import android.print.PrintManager;
import android.provider.MediaStore;
import android.util.Base64;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Toast;
import androidx.core.content.FileProvider;
import androidx.webkit.WebViewCompat;
import androidx.webkit.WebViewFeature;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.OutputStream;
import java.util.Set;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * "Baixar a planilha" no site cria o arquivo na própria página, e o WebView do Android não sabe guardar isso; também não sabe abrir a janela
 * de imprimir do botão "PDF". Aqui a página do site entrega o arquivo, que vai para Downloads, ou a folha pronta, que vai para a impressão do
 * Android (onde há "Salvar como PDF"). São as únicas coisas que o site pode pedir ao aparelho.
 */
final class Planilhas {

    private static final int MAIOR = 40_000_000;
    private static final String SCRIPT = """
        (() => {
          const criar = URL.createObjectURL, clicar = HTMLAnchorElement.prototype.click;
          let ultimo = null;
          URL.createObjectURL = (b) => { const u = criar.call(URL, b); ultimo = { u, b }; return u; };
          HTMLAnchorElement.prototype.click = function () {
            if (!this.download || ultimo?.u !== this.href) return clicar.call(this);
            const nome = this.download, leitor = new FileReader();
            leitor.onload = () => planilhas.postMessage(JSON.stringify({ nome, dados: leitor.result.split(",")[1] ?? "" }));
            leitor.readAsDataURL(ultimo.b);
          };
          const abrir = window.open;
          window.open = function (url, ...resto) {
            if (url) return abrir.call(window, url, ...resto);
            let folha = "";
            return { document: { write: (h) => { folha += h; }, close() {} }, focus() {}, close() {}, print: () => planilhas.postMessage(JSON.stringify({ folha })) };
          };
        })()""";

    private Planilhas() {}

    static void ligar(Activity a, WebView pagina) {
        if (!WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_LISTENER) || !WebViewFeature.isFeatureSupported(WebViewFeature.DOCUMENT_START_SCRIPT)) return;
        Set<String> site = Set.of(Site.ORIGEM);
        WebViewCompat.addWebMessageListener(pagina, "planilhas", site, (v, mensagem, origem, principal, resposta) -> {
            if (!principal || mensagem.getData() == null || mensagem.getData().length() > MAIOR) return;
            try {
                JSONObject m = new JSONObject(mensagem.getData());
                if (m.has("folha")) imprimir(a, m.getString("folha"));
                else salvar(a, nomeSeguro(m.getString("nome")), Base64.decode(m.getString("dados"), Base64.DEFAULT));
            } catch (JSONException | IOException | IllegalArgumentException erro) {
                Toast.makeText(a, R.string.planilha_falhou, Toast.LENGTH_LONG).show();
            }
        });
        WebViewCompat.addDocumentStartJavaScript(pagina, SCRIPT, site);
    }

    static String nomeSeguro(String nome) {
        String n = nome.replaceAll("[^\\p{L}\\p{N}._ -]", "-").replaceFirst("^\\.+", "");
        if (n.length() > 100) n = n.substring(0, 100);
        return n.endsWith(".csv") || n.endsWith(".xlsx") ? n : n + ".csv";
    }

    private static String tipo(String nome) {
        return nome.endsWith(".xlsx") ? "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" : "text/csv";
    }

    /** A folha abre numa página à parte, sem JavaScript e fora da tela, só para o Android imprimir. */
    private static void imprimir(Activity a, String html) {
        WebView folha = new WebView(a);
        folha.setWebViewClient(new WebViewClient() {
            @Override
            public void onPageFinished(WebView v, String url) {
                String nome = v.getTitle() == null || v.getTitle().isEmpty() || v.getTitle().startsWith("about:") ? "orcamento-brasileiro" : v.getTitle();
                ((PrintManager) a.getSystemService(Activity.PRINT_SERVICE)).print(nome, v.createPrintDocumentAdapter(nome), null);
            }
        });
        folha.loadDataWithBaseURL(null, html, "text/html", "UTF-8", null);
    }

    private static void salvar(Activity a, String nome, byte[] dados) throws IOException {
        if (Build.VERSION.SDK_INT < 29) {   // antes do Android 10, guardar em Downloads pede permissão: a pessoa escolhe para onde vai
            File f = new File(a.getCacheDir(), nome);
            try (OutputStream s = new FileOutputStream(f)) {
                s.write(dados);
            }
            Uri u = FileProvider.getUriForFile(a, a.getPackageName() + ".fileprovider", f);
            a.startActivity(Intent.createChooser(new Intent(Intent.ACTION_SEND).setType(tipo(nome)).putExtra(Intent.EXTRA_STREAM, u).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION), nome));
            return;
        }
        ContentResolver r = a.getContentResolver();
        ContentValues v = new ContentValues();
        v.put(MediaStore.Downloads.DISPLAY_NAME, nome);
        v.put(MediaStore.Downloads.MIME_TYPE, tipo(nome));
        v.put(MediaStore.Downloads.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS);
        Uri u = r.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, v);
        if (u == null) throw new IOException("Downloads não aceitou o arquivo");
        try (OutputStream s = r.openOutputStream(u)) {
            if (s == null) throw new IOException("sem saída");
            s.write(dados);
        }
        Toast.makeText(a, R.string.planilha_salva, Toast.LENGTH_LONG).show();
    }
}
