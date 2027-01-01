package br.com.orcamentobrasileiro.app;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

public class SiteTest {

    @Test
    public void cadaTelaMarcaOBotaoDela() {
        String[][] casos = {
            {"inicio", "inicio"}, {"inicio/estado", "inicio"}, {"estado/dinheiro", "inicio"}, {"brasil/area/saude", "inicio"}, {"comparar/saude", "inicio"},
            {"dinheiro", "inicio"}, {"p/emendas", "inicio"}, {"cidade", "inicio"}, {"avisos?comeco", "inicio"}, {"ajustes", "inicio"}, {"assuntos", "inicio"},
            {"mapa", "mapa"}, {"mapa/origem/MG", "mapa"}, {"participar", "participar"}, {"sugerir", "participar"}, {"apontar/tipo", "participar"}, {"perguntar", "participar"},
            {"de/3106200/dinheiro", ""}, {"boas-vindas?comeco", ""}, {"sem-rede", ""}, {"", ""},
        };
        for (String[] c : casos) assertEquals(c[0], c[1], Site.botao(Site.local(c[0])));
        assertEquals("", Site.botao(Site.INICIO));
        assertEquals("", Site.botao(null));
    }

    @Test
    public void voltarDaUmPassoNasTelasDeDentro() {
        for (String t : new String[] {"participar", "mapa/obras/BA", "de/3106200/tudo", "area/saude", "brasil/dinheiro", "ajustes", "assuntos", "avisos"}) assertTrue(t, Site.eDeDentro(Site.local(t)));
        for (String t : new String[] {"inicio", "inicio/estado", "boas-vindas", "sem-rede", ""}) assertFalse(t, Site.eDeDentro(Site.local(t)));
        assertFalse(Site.eDeDentro(Site.INICIO));
    }
}
