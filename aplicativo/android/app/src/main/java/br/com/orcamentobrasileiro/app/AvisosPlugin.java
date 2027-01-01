package br.com.orcamentobrasileiro.app;

import android.Manifest;
import android.accessibilityservice.AccessibilityServiceInfo;
import android.content.ClipData;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;
import android.os.Build;
import android.os.Environment;
import android.util.Base64;
import android.view.accessibility.AccessibilityManager;
import androidx.core.app.NotificationManagerCompat;
import androidx.core.content.FileProvider;
import com.getcapacitor.JSObject;
import com.getcapacitor.PermissionState;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import com.getcapacitor.annotation.Permission;
import com.getcapacitor.annotation.PermissionCallback;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.OutputStream;
import java.util.Locale;

/** O que as telas (src/avisos.js) pedem ao Android: permissão, avisos, a cidade escolhida, abrir o site, mandar uma imagem ou uma foto, o bairro e o ponto do mapa. */
@CapacitorPlugin(name = "Avisos", permissions = {
    @Permission(alias = "avisos", strings = { Manifest.permission.POST_NOTIFICATIONS }),
    @Permission(alias = "lugar", strings = { Manifest.permission.ACCESS_COARSE_LOCATION, Manifest.permission.ACCESS_FINE_LOCATION })
})
public class AvisosPlugin extends Plugin {

    private boolean deixa() {
        return NotificationManagerCompat.from(getContext()).areNotificationsEnabled();
    }

    @PluginMethod
    public void pedir(PluginCall call) {
        if (Build.VERSION.SDK_INT >= 33 && getPermissionState("avisos") != PermissionState.GRANTED) requestPermissionForAlias("avisos", call, "respondeu");
        else respondeu(call);
    }

    @PermissionCallback
    private void respondeu(PluginCall call) {
        call.resolve(new JSObject().put("permitido", deixa()));
    }

    @PluginMethod
    public void estado(PluginCall call) {
        SharedPreferences g = Conferir.guardado(getContext());
        call.resolve(new JSObject().put("ligado", deixa() && (g.getBoolean("emendas", false) || g.getBoolean("contas", false))));
    }

    @PluginMethod
    public void configurar(PluginCall call) {
        String ibge = call.getString("ibge", ""), base = call.getString("base", "");
        boolean emendas = Boolean.TRUE.equals(call.getBoolean("emendas", false)), contas = Boolean.TRUE.equals(call.getBoolean("contas", false));
        if (!ibge.matches("\\d{7}")) {
            call.reject("cidade inválida");
            return;
        }
        SharedPreferences g = Conferir.guardado(getContext());
        SharedPreferences.Editor e = g.edit().putString("ibge", ibge).putString("base", base).putBoolean("emendas", emendas).putBoolean("contas", contas);
        if (!ibge.equals(g.getString("ibge", null))) e.remove("avisou");   // cidade nova: a semana recomeça
        e.apply();
        if (emendas || contas) Conferir.ligar(getContext());
        else Conferir.desligar(getContext());
        call.resolve();
    }

    /** Guarda a cidade escolhida: a barra e os avisos abrem a página dela. */
    @PluginMethod
    public void cidade(PluginCall call) {
        String caminho = call.getString("caminho", "");
        if (!caminho.matches("/cidades/[a-z]{2}/[a-z0-9-]+")) {
            call.reject("cidade inválida");
            return;
        }
        Conferir.guardado(getContext()).edit().putString("caminho", caminho).apply();
        call.resolve();
    }

    /** Nas perguntas, as ações delas ficam no lugar da barra de baixo. A resposta só vai depois da mudança: a tela espera por ela para desenhar a pergunta. */
    @PluginMethod
    public void barra(PluginCall call) {
        boolean sim = !Boolean.FALSE.equals(call.getBoolean("sim", true));
        getActivity().runOnUiThread(() -> { ((MainActivity) getActivity()).semBarraNasTelas(!sim); call.resolve(); });
    }

    /** O TalkBack (ou outro leitor que anda pela tela com o dedo) ou o Acesso com interruptor está ligado? Com eles, as perguntas não passam sozinhas. */
    @PluginMethod
    public void leitor(PluginCall call) {
        AccessibilityManager m = (AccessibilityManager) getContext().getSystemService(Context.ACCESSIBILITY_SERVICE);
        boolean ligado = m != null && m.isEnabled() && m.isTouchExplorationEnabled();
        if (m != null && m.isEnabled()) for (AccessibilityServiceInfo s : m.getEnabledAccessibilityServiceList(AccessibilityServiceInfo.FEEDBACK_ALL_MASK)) ligado |= String.valueOf(s.getId()).toLowerCase(Locale.ROOT).contains("switch");
        call.resolve(new JSObject().put("ligado", ligado));
    }

    /** O aplicativo foi aberto pelo toque num aviso? Então a primeira tela é a página de que ele fala. */
    @PluginMethod
    public void aberto(PluginCall call) {
        Intent intent = getActivity().getIntent();
        call.resolve(new JSObject().put("aviso", intent != null && intent.hasExtra(Notificacao.ROTA)));
    }

    /** Sai das telas do aplicativo para o site: a página que o aviso pediu, a que não abriu, a da cidade ou o início. */
    @PluginMethod
    public void site(PluginCall call) {
        String rota = tirarRota(getActivity().getIntent()), cidade = Site.cidade(getContext());
        String url = rota != null ? Site.doAviso(getContext(), rota)
            : Boolean.TRUE.equals(call.getBoolean("deNovo", false)) && Paginas.falhou != null ? Paginas.falhou
            : cidade != null ? cidade : Site.INICIO;
        abrir(url);
        call.resolve();
    }

    /** Abre a janela de mandar, com a imagem do quadro (ou a foto do problema, que pode não haver) e o texto. A imagem fica só na pasta temporária do aplicativo, e a próxima toma o lugar dela. */
    @PluginMethod
    public void mandar(PluginCall call) {
        boolean foto = Boolean.TRUE.equals(call.getBoolean("foto", false));
        if (foto && call.getString("imagem", "").isEmpty()) {
            Intent so = new Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, call.getString("texto", ""));
            getActivity().startActivity(Intent.createChooser(so, getContext().getString(R.string.mandar_titulo)));
            call.resolve();
            return;
        }
        File f = new File(getContext().getCacheDir(), foto ? "foto.jpg" : "orcamento-brasileiro.png");
        try (OutputStream s = new FileOutputStream(f)) {
            s.write(Base64.decode(call.getString("imagem", ""), Base64.DEFAULT));
        } catch (IOException | IllegalArgumentException erro) {
            call.reject("não deu para fazer a imagem");
            return;
        }
        Uri u = FileProvider.getUriForFile(getContext(), getContext().getPackageName() + ".fileprovider", f);
        Intent i = new Intent(Intent.ACTION_SEND).setType(foto ? "image/jpeg" : "image/png").putExtra(Intent.EXTRA_STREAM, u).putExtra(Intent.EXTRA_TEXT, call.getString("texto", "")).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        i.setClipData(ClipData.newRawUri(null, u));   // a janela de mandar mostra a imagem
        getActivity().startActivity(Intent.createChooser(i, getContext().getString(R.string.mandar_titulo)));
        call.resolve();
    }

    /** As fotos que a câmera gravou para "Apontar um problema": inteiras, com o lugar e a hora dentro. A tela já fez a cópia dela, sem nada disso. */
    @PluginMethod
    public void apagarFotos(PluginCall call) {
        apagarOriginais(getContext());
        call.resolve();
    }

    /** O Capacitor cria o arquivo em que a câmera grava (createImageFile, no BridgeWebChromeClient) e nunca o apaga, nem quando a pessoa desiste da foto. */
    static void apagarOriginais(Context c) {
        File pasta = c.getExternalFilesDir(Environment.DIRECTORY_PICTURES);
        File[] fotos = pasta == null ? null : pasta.listFiles((p, nome) -> nome.startsWith("JPEG_"));
        if (fotos != null) for (File f : fotos) f.delete();
    }

    /** O bairro, o CEP, a cidade e o estado de onde a pessoa está. A posição não sai daqui: a tela recebe só os nomes. */
    @PluginMethod
    public void onde(PluginCall call) {
        if (!Lugar.ligada(getContext())) call.resolve(new JSObject().put("desligado", true));
        else if (Lugar.deixa(getContext())) Lugar.achar(getContext(), false, call::resolve);
        else requestPermissionForAlias("lugar", call, "respondeuLugar");
    }

    /** O ponto do mapa em que a pessoa está, para "Apontar um problema" abrir o mapa ali. A tela não o manda a ninguém. */
    @PluginMethod
    public void posicao(PluginCall call) {
        if (Boolean.TRUE.equals(call.getBoolean("soSeDeixou", false)) && !Lugar.deixa(getContext())) call.resolve(new JSObject().put("semPermissao", true));   // ao abrir o mapa, sem perguntar nada
        else if (!Lugar.ligada(getContext())) call.resolve(new JSObject().put("desligado", true));
        else if (Lugar.deixa(getContext())) Lugar.achar(getContext(), true, call::resolve);
        else requestPermissionForAlias("lugar", call, "respondeuPosicao");
    }

    @PermissionCallback
    private void respondeuPosicao(PluginCall call) {
        if (Lugar.deixa(getContext())) Lugar.achar(getContext(), true, call::resolve);
        else call.resolve(new JSObject().put("negado", true));
    }

    @PermissionCallback
    private void respondeuLugar(PluginCall call) {
        if (Lugar.deixa(getContext())) Lugar.achar(getContext(), false, call::resolve);
        else call.resolve(new JSObject().put("negado", true));
    }

    @Override
    protected void handleOnNewIntent(Intent intent) {
        super.handleOnNewIntent(intent);
        // Na abertura, o Capacitor também passa por aqui, antes de haver página: aí quem abre é site().
        if (!((MainActivity) getActivity()).pronta()) return;
        String rota = tirarRota(intent);
        if (rota != null) abrir(Site.doAviso(getContext(), rota));
    }

    private void abrir(String url) {
        getActivity().runOnUiThread(() -> ((MainActivity) getActivity()).abrir(url));
    }

    private static String tirarRota(Intent intent) {
        String rota = intent == null ? null : intent.getStringExtra(Notificacao.ROTA);
        if (intent != null) intent.removeExtra(Notificacao.ROTA);
        return "#/chegou".equals(rota) || "#/prefeitura".equals(rota) ? rota : null;
    }
}
