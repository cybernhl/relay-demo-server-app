package demo.core

/** Blocking JSON POST; returns (status, body). Transport errors throw. */
expect fun postJson(url: String, payload: String): Pair<Int, String>

/** Minimal blocking HTTP server for the demo endpoints. */
expect class DemoHttpServer(port: Int, handler: (path: String, body: String) -> Pair<Int, String>) {
    fun start()
    fun stop()
}
