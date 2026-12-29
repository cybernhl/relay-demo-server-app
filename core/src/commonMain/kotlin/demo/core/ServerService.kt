package demo.core

/**
 * Server-side demo service: holds the UI-set key (memory only).
 * Endpoints (same as the Python demo UI):
 *  POST /api/encrypt-request  {"plain": "..."}    -> envelope
 *  POST /api/decrypt-respond  {"envelope": {...}} -> {"plain": "..."}
 *  POST /mock-api/echo        envelope -> envelope (mock API server
 *                             holding the same key; point the client
 *                             post URL at a real internal API instead)
 *  GET  /health               -> {"ok":true,...}
 */
class ServerService(
    private val keyProvider: () -> String,
    private val log: (String) -> Unit
) {
    fun handle(path: String, body: String): Pair<Int, String> {
        return try {
        when {
            path.startsWith("/health") ->
                200 to "{\"ok\":true,\"key_set\":${keyProvider().isNotEmpty()}}"
            path.startsWith("/api/encrypt-request") -> {
                val plain = JsonMini.stringField(body, "plain")
                    ?: return 400 to errorJson("missing plain")
                log("收到明碼 request: $plain")
                val env = Envelope.encryptText(keyProvider(), plain)
                log("用 key 加密 → 密文丟回 client: $env")
                200 to env
            }
            path.startsWith("/api/decrypt-respond") -> {
                if (!Envelope.isEnvelopeJson(body)) return 400 to errorJson("not an envelope")
                log("收到加密 respond: $body")
                val plain = Envelope.decryptText(keyProvider(), body)
                log("用 key 解密 respond → 丟回 client: $plain")
                200 to "{\"plain\":\"${JsonMini.escape(plain)}\"}"
            }
            path.startsWith("/mock-api/echo") -> {
                if (!Envelope.isEnvelopeJson(body)) return 400 to errorJson("not an envelope")
                val plain = Envelope.decryptText(keyProvider(), body)
                log("[mock API] 解密 request: $plain")
                val respond = "{\"ok\":true,\"echo\":\"${JsonMini.escape(plain)}\"}"
                val env = Envelope.encryptText(keyProvider(), respond)
                log("[mock API] 回加密 respond: $env")
                200 to env
            }
            else -> 404 to errorJson("unknown path $path")
        }
    } catch (e: Envelope.EnvelopeException) {
        log("✗ ${e.message}")
        400 to errorJson(e.message ?: "envelope error")
        }
    }
    private fun errorJson(msg: String) = "{\"error\":\"${JsonMini.escape(msg)}\"}"
}
