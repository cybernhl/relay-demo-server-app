package demo.relayserver.desktop

import androidx.compose.ui.window.Window
import androidx.compose.ui.window.application
import demo.core.ClientKeyStore
import demo.core.DemoHttpServer
import demo.core.ServerService
import demo.shared.ServerApp

/**
 * Desktop entry: no args = CMP UI. CLI standalone:
 *   --cli [--port 8791]
 *   DEMO_CLIENT_KEYS="client-a:key1,client-b:key2" (env only, never repo)
 * Spring Boot integration uses the server-sdk starter instead
 * (relay-sdk-server spring-boot starter, relay.server.* properties).
 */
fun main(args: Array<String>) {
    if (args.contains("--cli")) {
        val port = args.getOrNull(args.indexOf("--port") + 1)?.toIntOrNull() ?: 8791
        val store = ClientKeyStore()
        store.debugEnabled = args.contains("--debug")
        val spec = System.getenv("DEMO_CLIENT_KEYS") ?: ""
        spec.split(",").map { it.trim() }.filter { it.contains(":") }.forEach {
            val (id, key) = it.split(":", limit = 2)
            store.upsert(id.trim(), id.trim(), key.trim())
        }
        if (store.clients.isEmpty()) {
            println("DEMO_CLIENT_KEYS not set; example: DEMO_CLIENT_KEYS=\"demo-client-1:change-me\" --cli")
        }
        val svc = ServerService(store) { msg -> println(msg) }
        DemoHttpServer(port, svc::handle).start()
        println("relay demo server CLI on port $port, clients=${store.clients.map { it.clientId }}")
        Thread.sleep(Long.MAX_VALUE)
    } else {
        application {
            Window(onCloseRequest = ::exitApplication, title = "Relay Demo Server") { ServerApp() }
        }
    }
}
