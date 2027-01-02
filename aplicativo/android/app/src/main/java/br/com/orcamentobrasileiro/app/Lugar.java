package br.com.orcamentobrasileiro.app;

import android.Manifest;
import android.annotation.SuppressLint;
import android.content.Context;
import android.content.pm.PackageManager;
import android.location.Address;
import android.location.Geocoder;
import android.location.Location;
import android.location.LocationManager;
import android.os.Build;
import android.os.CancellationSignal;
import android.os.Handler;
import android.os.Looper;
import androidx.core.content.ContextCompat;
import androidx.core.location.LocationManagerCompat;
import com.getcapacitor.JSObject;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.function.Consumer;

/** Descobre o bairro de onde a pessoa está, uma vez, quando ela toca em "Usar onde estou". Quem troca a posição pelo nome do bairro é o próprio Android. */
final class Lugar {

    private static final long ESPERA = 12_000;
    /** Com a posição aproximada, o erro passa de um quilômetro: dá para dizer a cidade, não o bairro. */
    private static final float ATE = 1_000;

    private Lugar() {}

    static boolean deixa(Context c) {
        return tem(c, Manifest.permission.ACCESS_COARSE_LOCATION) || tem(c, Manifest.permission.ACCESS_FINE_LOCATION);
    }

    static boolean ligada(Context c) {
        return LocationManagerCompat.isLocationEnabled((LocationManager) c.getSystemService(Context.LOCATION_SERVICE));
    }

    private static boolean tem(Context c, String permissao) {
        return ContextCompat.checkSelfPermission(c, permissao) == PackageManager.PERMISSION_GRANTED;
    }

    /** Responde uma vez só: com os nomes (ou, com `ponto`, só a longitude, a latitude e o erro, em metros), ou vazio quando o aparelho não achou a tempo. */
    @SuppressLint("MissingPermission")   // quem chama já perguntou (deixa)
    static void achar(Context c, boolean ponto, Consumer<JSObject> resposta) {
        AtomicBoolean foi = new AtomicBoolean();
        Consumer<JSObject> uma = r -> { if (foi.compareAndSet(false, true)) resposta.accept(r); };
        CancellationSignal parar = new CancellationSignal();
        new Handler(Looper.getMainLooper()).postDelayed(() -> { parar.cancel(); uma.accept(new JSObject()); }, ESPERA);
        LocationManager m = (LocationManager) c.getSystemService(Context.LOCATION_SERVICE);
        String por = provedor(c, m);
        if (por == null) {
            uma.accept(new JSObject());
            return;
        }
        try {
            LocationManagerCompat.getCurrentLocation(m, por, parar, ContextCompat.getMainExecutor(c), l -> {
                if (l == null) uma.accept(new JSObject());
                else if (ponto) uma.accept(new JSObject().put("lng", l.getLongitude()).put("lat", l.getLatitude()).put("erro", l.hasAccuracy() ? l.getAccuracy() : ATE));
                else nomes(c, l, uma);
            });
        } catch (SecurityException erro) {   // a pessoa tirou a permissão agora mesmo
            uma.accept(new JSObject().put("negado", true));
        }
    }

    private static String provedor(Context c, LocationManager m) {
        if (Build.VERSION.SDK_INT >= 31 && m.isProviderEnabled(LocationManager.FUSED_PROVIDER)) return LocationManager.FUSED_PROVIDER;
        if (m.isProviderEnabled(LocationManager.NETWORK_PROVIDER)) return LocationManager.NETWORK_PROVIDER;
        return tem(c, Manifest.permission.ACCESS_FINE_LOCATION) && m.isProviderEnabled(LocationManager.GPS_PROVIDER) ? LocationManager.GPS_PROVIDER : null;
    }

    private static void nomes(Context c, Location l, Consumer<JSObject> uma) {
        if (!Geocoder.isPresent()) {
            uma.accept(new JSObject());
            return;
        }
        Geocoder g = new Geocoder(c, Locale.forLanguageTag("pt-BR"));
        if (Build.VERSION.SDK_INT >= 33) {
            g.getFromLocation(l.getLatitude(), l.getLongitude(), 1, new Geocoder.GeocodeListener() {
                @Override
                public void onGeocode(List<Address> achados) { uma.accept(escrito(achados, l)); }

                @Override
                public void onError(String erro) { uma.accept(new JSObject()); }
            });
            return;
        }
        new Thread(() -> {
            JSObject r = new JSObject();
            try {
                r = escrito(g.getFromLocation(l.getLatitude(), l.getLongitude(), 1), l);
            } catch (java.io.IOException | IllegalArgumentException erro) { /* sem internet: fica vazio */ }
            uma.accept(r);
        }).start();
    }

    private static JSObject escrito(List<Address> achados, Location l) {
        JSObject r = new JSObject();
        if (achados == null || achados.isEmpty()) return r;
        Address a = achados.get(0);
        // No Brasil, a cidade vem em SubAdminArea; Locality às vezes é o distrito.
        r.put("cidade", a.getSubAdminArea() != null ? a.getSubAdminArea() : a.getLocality()).put("estado", a.getAdminArea());
        if (l.hasAccuracy() && l.getAccuracy() <= ATE) r.put("bairro", a.getSubLocality()).put("cep", a.getPostalCode());
        return r;
    }
}
