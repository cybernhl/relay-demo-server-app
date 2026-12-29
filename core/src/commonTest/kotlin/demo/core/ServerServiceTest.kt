package demo.core

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertTrue

class ServerServiceTest {
    private fun service(): Pair<ClientKeyStore, ServerService> {
        val store = ClientKeyStore()
        store.upsert("client-a", "A", "key-a")
        store.upsert("client-b", "B", "key-b")
        store.debugEnabled = true
        return store to ServerService(store) {}
    }
    @Test fun multiClientIsolation() {
        val (_, svc) = service()
        val (s1, env) = svc.handle("/api/encrypt-request",
            "{\"client_id\":\"client-a\",\"plain\":\"hello\"}")
        assertEquals(200, s1)
        // client-b key cannot open client-a ciphertext via mock
        val (s2, _) = svc.handle("/mock-api/echo",
            "{\"client_id\":\"client-b\",\"envelope\":$env}")
        assertEquals(400, s2)
        val (s3, respond) = svc.handle("/mock-api/echo",
            "{\"client_id\":\"client-a\",\"envelope\":$env}")
        assertEquals(200, s3)
        val (s4, plain) = svc.handle("/api/decrypt-respond",
            "{\"client_id\":\"client-a\",\"envelope\":$respond}")
        assertEquals(200, s4)
        assertTrue(plain.contains("hello"))
    }
    @Test fun loginGetsAccessToken() {
        val (_, svc) = service()
        val (_, env) = svc.handle("/api/encrypt-request",
            "{\"client_id\":\"client-a\",\"plain\":\"{\\\"action\\\":\\\"login\\\",\\\"password\\\":\\\"x\\\"}\"}")
        val (_, respond) = svc.handle("/mock-api/echo",
            "{\"client_id\":\"client-a\",\"envelope\":$env}")
        val (_, plain) = svc.handle("/api/decrypt-respond",
            "{\"client_id\":\"client-a\",\"envelope\":$respond}")
        assertTrue(plain.contains("access_token"), plain)
    }
    @Test fun unknownClientRejected() {
        val (_, svc) = service()
        val (status, body) = svc.handle("/api/encrypt-request",
            "{\"client_id\":\"nobody\",\"plain\":\"hi\"}")
        assertEquals(400, status)
        assertTrue(body.contains("unknown"))
    }
}
