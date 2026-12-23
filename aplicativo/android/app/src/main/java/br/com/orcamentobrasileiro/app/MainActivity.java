package br.com.orcamentobrasileiro.app;

import android.os.Bundle;
import androidx.activity.EdgeToEdge;
import androidx.activity.OnBackPressedCallback;
import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        registerPlugin(AvisosPlugin.class);
        super.onCreate(savedInstanceState);
        EdgeToEdge.enable(this);
        // A tela sabe para onde voltar (src/main.js); quando já está na primeira, o aplicativo vai para trás.
        getOnBackPressedDispatcher().addCallback(this, new OnBackPressedCallback(true) {
            @Override
            public void handleOnBackPressed() {
                getBridge().getWebView().evaluateJavascript("!!(window.voltar && window.voltar())", voltou -> {
                    if (!"true".equals(voltou)) moveTaskToBack(true);
                });
            }
        });
    }
}
