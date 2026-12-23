package br.com.orcamentobrasileiro.app;

import android.Manifest;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Build;
import androidx.core.app.NotificationManagerCompat;
import com.getcapacitor.JSObject;
import com.getcapacitor.PermissionState;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import com.getcapacitor.annotation.Permission;
import com.getcapacitor.annotation.PermissionCallback;
import org.json.JSONException;
import org.json.JSONObject;

/** O que as telas (src/avisos.js) pedem ao Android: permissão, ligar e desligar os avisos, e marcar o que já foi visto. */
@CapacitorPlugin(name = "Avisos", permissions = @Permission(alias = "avisos", strings = { Manifest.permission.POST_NOTIFICATIONS }))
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

    @PluginMethod
    public void visto(PluginCall call) {
        try {
            Conferir.guardarVisto(Conferir.guardado(getContext()), new JSONObject(call.getString("doc", "")));
            call.resolve();
        } catch (JSONException erro) {
            call.reject("arquivo da cidade em formato inesperado", erro);
        }
    }

    /** A tela pedida pelo aviso que abriu o aplicativo, uma vez só. */
    @PluginMethod
    public void rota(PluginCall call) {
        call.resolve(new JSObject().put("rota", tirarRota(getActivity().getIntent())));
    }

    @Override
    protected void handleOnNewIntent(Intent intent) {
        super.handleOnNewIntent(intent);
        String rota = tirarRota(intent);
        if (rota != null) notifyListeners("abrir", new JSObject().put("rota", rota));
    }

    private static String tirarRota(Intent intent) {
        String rota = intent == null ? null : intent.getStringExtra(Notificacao.ROTA);
        if (intent != null) intent.removeExtra(Notificacao.ROTA);
        return "#/chegou".equals(rota) || "#/prefeitura".equals(rota) ? rota : null;
    }
}
