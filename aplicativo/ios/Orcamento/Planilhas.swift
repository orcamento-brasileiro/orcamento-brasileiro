import UIKit
import WebKit

/// "Baixar a planilha" no site cria o arquivo na própria página, e o botão "PDF" abre uma janela de imprimir: dentro de um aplicativo, o iPhone
/// não faz nenhum dos dois sozinho. Aqui a página do site entrega o arquivo, que vai para a janela de compartilhar (onde há "Salvar em
/// Arquivos"), ou a folha pronta, que vai para a impressão. São as únicas coisas que o site pode pedir ao aparelho.
final class Planilhas: NSObject, WKScriptMessageHandler, WKNavigationDelegate {
    weak var tela: Tela?
    private var folha: WKWebView?
    private static let maior = 40_000_000

    static let script = WKUserScript(source: """
        if (location.origin === "\(Site.origem)") (() => {
          const planilhas = window.webkit.messageHandlers.planilhas, criar = URL.createObjectURL, clicar = HTMLAnchorElement.prototype.click;
          let ultimo = null;
          URL.createObjectURL = (b) => { const u = criar.call(URL, b); ultimo = { u, b }; return u; };
          HTMLAnchorElement.prototype.click = function () {
            if (!this.download || ultimo?.u !== this.href) return clicar.call(this);
            const nome = this.download, leitor = new FileReader();
            leitor.onload = () => planilhas.postMessage({ nome, dados: leitor.result.split(",")[1] ?? "" });
            leitor.readAsDataURL(ultimo.b);
          };
          const abrir = window.open;
          window.open = function (url, ...resto) {
            if (url) return abrir.call(window, url, ...resto);
            let folha = "";
            return { document: { write: (h) => { folha += h; }, close() {} }, focus() {}, close() {}, print: () => planilhas.postMessage({ folha }) };
          };
        })()
        """, injectionTime: .atDocumentStart, forMainFrameOnly: true)

    func userContentController(_ c: WKUserContentController, didReceive m: WKScriptMessage) {
        guard m.frameInfo.isMainFrame, Site.eDoSite(m.frameInfo.request.url), let corpo = m.body as? [String: String] else { return }
        if let html = corpo["folha"], html.utf8.count <= Planilhas.maior { return imprimir(html) }
        guard let nome = corpo["nome"], let texto = corpo["dados"], texto.utf8.count <= Planilhas.maior, let dados = Data(base64Encoded: texto) else { return }
        let arquivo = FileManager.default.temporaryDirectory.appendingPathComponent(Planilhas.nomeSeguro(nome))
        guard (try? dados.write(to: arquivo)) != nil else { return }
        tela?.compartilhar([arquivo])
    }

    static func nomeSeguro(_ nome: String) -> String {
        let n = String(nome.replacingOccurrences(of: "[^\\p{L}\\p{N}._ -]", with: "-", options: .regularExpression)
            .replacingOccurrences(of: "^\\.+", with: "", options: .regularExpression).prefix(100))
        return n.hasSuffix(".csv") || n.hasSuffix(".xlsx") ? n : n + ".csv"
    }

    /// A folha abre numa página à parte, sem JavaScript e fora da tela, só para imprimir.
    private func imprimir(_ html: String) {
        let ajustes = WKWebViewConfiguration()
        ajustes.defaultWebpagePreferences.allowsContentJavaScript = false
        let f = WKWebView(frame: CGRect(x: 0, y: 0, width: 800, height: 1100), configuration: ajustes)
        f.navigationDelegate = self
        f.loadHTMLString(html, baseURL: nil)
        folha = f
    }

    func webView(_ v: WKWebView, didFinish n: WKNavigation!) {
        let janela = UIPrintInteractionController.shared, info = UIPrintInfo.printInfo()
        info.jobName = v.title.flatMap { $0.isEmpty ? nil : $0 } ?? "orcamento-brasileiro"
        janela.printInfo = info
        janela.printFormatter = v.viewPrintFormatter()
        janela.present(animated: true) { [weak self] _, _, _ in self?.folha = nil }
    }
}
