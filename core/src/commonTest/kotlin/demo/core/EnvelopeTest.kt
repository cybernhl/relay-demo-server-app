package demo.core

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith

class EnvelopeTest {
    @Test fun sha256Vector() {
        assertEquals("ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
            Sha256.hash("abc".encodeToByteArray()).toHex())
    }
    @Test fun roundTripUnicode() {
        val plain = "{\"action\":\"ping\",\"note\":\"中文😀\"}"
        val env = Envelope.encryptText("test-key", plain)
        assertEquals(plain, Envelope.decryptText("test-key", env))
    }
    @Test fun wrongKeyFails() {
        val env = Envelope.encryptText("key-a", "hello")
        assertFailsWith<Envelope.EnvelopeException> { Envelope.decryptText("key-b", env) }
    }
    @Test fun emptyKeyFails() {
        assertFailsWith<Envelope.EnvelopeException> { Envelope.encryptText("", "hello") }
    }
}
