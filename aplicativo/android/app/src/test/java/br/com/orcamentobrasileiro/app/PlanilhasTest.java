package br.com.orcamentobrasileiro.app;

import static org.junit.Assert.assertEquals;

import org.junit.Test;

public class PlanilhasTest {

    @Test
    public void nomeDoArquivo() {
        assertEquals("emendas.csv", Planilhas.nomeSeguro("emendas.csv"));
        assertEquals("São Paulo 2025.xlsx", Planilhas.nomeSeguro("São Paulo 2025.xlsx"));
        assertEquals("-..-etc-x.csv", Planilhas.nomeSeguro("/../etc/x"));
        assertEquals("virus.apk.csv", Planilhas.nomeSeguro("virus.apk"));
    }
}
