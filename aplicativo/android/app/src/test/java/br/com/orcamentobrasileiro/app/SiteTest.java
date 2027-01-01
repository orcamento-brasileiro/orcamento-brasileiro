package br.com.orcamentobrasileiro.app;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

public class SiteTest {

    @Test
    public void cadaTelaMarcaOBotaoDela() {
        String[][] casos = {
            {"inicio", "inicio"}, {"inicio/saude", "inicio"}, {"estado/dinheiro", "inicio"}, {"brasil/area/saude", "inicio"},
            {"dinheiro", "cidade"}, {"p/emendas", "cidade"}, {"cidade", "cidade"}, {"avisos?comeco", "avisos"},
            {"menu", "menu"}, {"mapa/origem/MG", "menu"}, {"de/3106200/dinheiro", "menu"}, {"sugerir", "menu"}, {"apontar/tipo", "menu"}, {"perguntar", "menu"},
            {"boas-vindas?comeco", ""}, {"assuntos", ""}, {"sem-rede", ""}, {"", ""},
        };
        for (String[] c : casos) assertEquals(c[0], c[1], Site.botao(Site.local(c[0])));
        assertEquals("", Site.botao(Site.INICIO));
        assertEquals("", Site.botao(null));
    }

    @Test
    public void voltarDaUmPassoNasTelasDeDentro() {
        for (String t : new String[] {"menu", "mapa/obras/BA", "de/3106200/tudo", "area/saude", "brasil/dinheiro"}) assertTrue(t, Site.eDeDentro(Site.local(t)));
        for (String t : new String[] {"inicio", "boas-vindas", "assuntos", "avisos", "sem-rede", ""}) assertFalse(t, Site.eDeDentro(Site.local(t)));
        assertFalse(Site.eDeDentro(Site.INICIO));
    }
}
