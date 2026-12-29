package demo.core

/**
 * Server-sdk demo service: multi-client keys (see ClientKeyStore).
 *  POST /api/encrypt-request  {"client_id":"...","plain":"..."} -> envelope
 *  POST /api/decrypt-respond  {"client_id":"...","envelope":{...}} -> {"plain":"..."}
 *  POST /mock-api/echo        {"client_id":"...","envelope":{...}} -> envelope
 *                             Mock API holding the same per-client key;
 *                             login plains get access_token, payment a receipt.
 *  GET  /health               -> {"ok":true,"clients":N}
 * Unknown/disabled client or wrong key: visible 400, never silent.
 */
class ServerService(
    private val store: ClientKeyStore,
    private val log: (String) -> Unit
) {
    fun handle(path: String, body: String): Pair<Int, String> {
        return try {
            when {
                path.startsWith("/health") ->
                    200 to "{\"ok\":true,\"clients\":${store.clients.size}}"
                path.startsWith("/api/encrypt-request") -> {
                    val client = resolve(body) ?: return unknownClient(body)
                    val plain = JsonMini.stringField(body, "plain")
                        ?: return 400 to errorJson("missing plain")
                    store.touch(client)
                    store.debug(client.clientId, "client \u2192 server \u660e\u78bc request", plain)
                    log("[${client.clientId}] \u6536\u5230\u660e\u78bc request")
                    val env = Envelope.encryptText(client.key, plain)
                    store.debug(client.clientId, "server \u2192 client \u5bc6\u6587", env)
                    log("[${client.clientId}] \u7528\u8a72 client \u7684 key \u52a0\u5bc6 \u2192 \u5bc6\u6587\u4e1f\u56de")
                    200 to env
                }
                path.startsWith("/api/decrypt-respond") -> {
                    val client = resolve(body) ?: return unknownClient(body)
                    if (!Envelope.isEnvelopeJson(body)) return 400 to errorJson("not an envelope")
                    store.debug(client.clientId, "client \u2192 server \u52a0\u5bc6 respond", body)
                    val plain = Envelope.decryptText(client.key, body)
                    store.debug(client.clientId, "server \u2192 client \u89e3\u5bc6 respond", plain)
                    log("[${client.clientId}] \u7528\u8a72 client \u7684 key \u89e3\u5bc6 respond \u2192 \u4e1f\u56de client")
                    200 to "{\"plain\":\"${JsonMini.escape(plain)}\"}"
                }
                path.startsWith("/mock-api/echo") -> {
                    val client = resolve(body) ?: return unknownClient(body)
                    if (!Envelope.isEnvelopeJson(body)) return 400 to errorJson("not an envelope")
                    val plain = Envelope.decryptText(client.key, body)
                    store.debug(client.clientId, "[mock API] \u89e3\u5bc6 request", plain)
                    val respond = mockRespond(plain)
                    val env = Envelope.encryptText(client.key, respond)
                    store.debug(client.clientId, "[mock API] \u52a0\u5bc6 respond", env)
                    log("[mock API/${client.clientId}] \u8655\u7406\u5b8c\u6210\uff0c\u56de\u52a0\u5bc6 respond")
                    200 to env
                }
                else -> 404 to errorJson("unknown path $path")
            }
        } catch (e: Envelope.EnvelopeException) {
            log("\u2717 ${e.message}")
            400 to errorJson(e.message ?: "envelope error")
        }
    }
    private fun resolve(body: String): ClientKey? =
        store.find(JsonMini.stringField(body, "client_id"))
    private fun unknownClient(body: String): Pair<Int, String> {
        val id = JsonMini.stringField(body, "client_id") ?: "(\u672a\u63d0\u4f9b)"
        log("\u2717 \u672a\u77e5/\u505c\u7528/\u672a\u8a2d key \u7684 client: $id")
        return 400 to errorJson("unknown or disabled client_id: $id")
    }
    private fun mockRespond(plain: String): String = when {
        plain.contains("\"login\"") || plain.contains("password") ->
            "{\"ok\":true,\"access_token\":\"demo-access-token-7f3a\",\"token_type\":\"Bearer\",\"expires_in\":3600}"
        plain.contains("payment") || plain.contains("\"amount\"") ->
            "{\"ok\":true,\"receipt_id\":\"rcpt-demo-001\",\"status\":\"paid\"}"
        plain.contains("otp") || plain.contains("verify_code") ->
            "{\"ok\":true,\"verified\":true}"
        plain.contains("refresh_token") ->
            "{\"ok\":true,\"access_token\":\"demo-access-token-refreshed\",\"expires_in\":3600}"
        else -> "{\"ok\":true,\"echo\":\"${JsonMini.escape(plain)}\"}"
    }
    private fun errorJson(msg: String) = "{\"error\":\"${JsonMini.escape(msg)}\"}"
}
