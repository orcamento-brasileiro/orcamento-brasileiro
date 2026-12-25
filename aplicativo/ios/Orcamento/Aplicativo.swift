import UIKit
import UserNotifications

@main
final class Aplicativo: UIResponder, UIApplicationDelegate, UNUserNotificationCenterDelegate {
    func application(_ a: UIApplication, didFinishLaunchingWithOptions o: [UIApplication.LaunchOptionsKey: Any]?) -> Bool {
        Conferir.registrar()
        UNUserNotificationCenter.current().delegate = self
        return true
    }

    /// Com o aplicativo aberto, o aviso aparece do mesmo jeito.
    func userNotificationCenter(_ c: UNUserNotificationCenter, willPresent n: UNNotification) async -> UNNotificationPresentationOptions { [.banner, .list, .sound] }

    @MainActor
    func userNotificationCenter(_ c: UNUserNotificationCenter, didReceive r: UNNotificationResponse) async {
        guard let rota = r.notification.request.content.userInfo["rota"] as? String else { return }
        Janela.tela.tocouNoAviso(rota)
    }
}

final class Janela: UIResponder, UIWindowSceneDelegate {
    static let tela = Tela()
    var window: UIWindow?

    func scene(_ s: UIScene, willConnectTo sessao: UISceneSession, options: UIScene.ConnectionOptions) {
        guard let s = s as? UIWindowScene else { return }
        let w = UIWindow(windowScene: s)
        w.rootViewController = Janela.tela
        w.makeKeyAndVisible()
        window = w
        #if DEBUG
        if ProcessInfo.processInfo.arguments.contains("-testar-aviso") { Task { await Conferir.testarAviso() } }
        #endif
    }

    func sceneDidBecomeActive(_ s: UIScene) { Task { await Conferir.seFazUmDia() } }
    func sceneDidEnterBackground(_ s: UIScene) { Conferir.marcar() }
}
