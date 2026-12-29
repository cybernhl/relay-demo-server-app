package demo.core

/** One client's request/respond encryption key, set from the server UI. */
data class ClientKey(
    val clientId: String,
    val label: String,
    val key: String,
    var enabled: Boolean = true,
    var requestCount: Int = 0,
    var lastSeen: String = "尚未連線"
) {
    val fingerprint: String get() = if (key.isEmpty()) "-" else Envelope.fingerprint(key)
}

/** Debug view entry: what a client sent / what went back. */
data class DebugEntry(
    val clientId: String,
    val direction: String,
    val content: String
)

/**
 * Multi-client key registry for the server-sdk UI: each client has its
 * own key; encrypt/decrypt always uses the key of the client_id in the
 * request, so one client's ciphertext cannot be opened with another's.
 * Keys live in memory only (UI-set or CLI env), never in the repo/log.
 * Debug content is only recorded/shown when debug mode is on.
 */
class ClientKeyStore {
    val clients = mutableListOf<ClientKey>()
    val debugLog = mutableListOf<DebugEntry>()
    var debugEnabled: Boolean = false

    fun upsert(clientId: String, label: String, key: String) {
        val existing = clients.firstOrNull { it.clientId == clientId }
        if (existing == null) {
            clients.add(ClientKey(clientId, label.ifBlank { clientId }, key))
        } else {
            clients[clients.indexOf(existing)] =
                existing.copy(label = label.ifBlank { existing.label }, key = key)
        }
    }
    fun remove(clientId: String) { clients.removeAll { it.clientId == clientId } }
    fun find(clientId: String?): ClientKey? =
        clients.firstOrNull { it.clientId == clientId && it.enabled && it.key.isNotEmpty() }
            ?: if (clientId.isNullOrBlank() && clients.count { it.enabled && it.key.isNotEmpty() } == 1)
                clients.first { it.enabled && it.key.isNotEmpty() } else null
    fun touch(client: ClientKey) {
        client.requestCount++
        client.lastSeen = "已連線（第 ${client.requestCount} 次）"
    }
    fun debug(clientId: String, direction: String, content: String) {
        if (debugEnabled) debugLog.add(DebugEntry(clientId, direction, content))
        if (debugLog.size > 200) debugLog.removeAt(0)
    }
}
