package demo.core

import kotlin.io.encoding.Base64
import kotlin.io.encoding.ExperimentalEncodingApi

expect fun secureRandomBytes(count: Int): ByteArray

/**
 * Demo key envelope, wire-compatible with app/envelope.py:
 * {"v":1,"alg":"hmac-sha256-ctr-etm","nonce":b64,"ciphertext":b64,"tag":b64}
 * Key is set in the server UI, kept in memory only, never stored/logged.
 * Demo-grade glue, not the SDK session crypto.
 */
@OptIn(ExperimentalEncodingApi::class)
object Envelope {
    const val ALG = "hmac-sha256-ctr-etm"
    class EnvelopeException(message: String) : Exception(message)

    private fun derive(key: String): Pair<ByteArray, ByteArray> {
        if (key.isEmpty()) throw EnvelopeException("key is empty（server UI 尚未設定 key）")
        val master = Sha256.hash("relay-demo-key-v1\u0000".encodeToByteArray() + key.encodeToByteArray())
        return Sha256.hmac(master, "enc".encodeToByteArray()) to
               Sha256.hmac(master, "mac".encodeToByteArray())
    }
    fun fingerprint(key: String): String =
        Sha256.hash("relay-demo-fp-v1\u0000".encodeToByteArray() + key.encodeToByteArray())
            .toHex().substring(0, 8)

    private fun keystream(encKey: ByteArray, nonce: ByteArray, length: Int): ByteArray {
        val out = ByteArray(length); var offset = 0; var counter = 0
        while (offset < length) {
            val block = Sha256.hmac(encKey, nonce + byteArrayOf(
                (counter ushr 24).toByte(), (counter ushr 16).toByte(),
                (counter ushr 8).toByte(), counter.toByte()))
            val n = minOf(block.size, length - offset)
            block.copyInto(out, offset, 0, n); offset += n; counter++
        }
        return out
    }
    fun encryptText(key: String, plain: String): String {
        val (encKey, macKey) = derive(key)
        val nonce = secureRandomBytes(16)
        val data = plain.encodeToByteArray()
        val stream = keystream(encKey, nonce, data.size)
        val ciphertext = ByteArray(data.size) { i -> (data[i].toInt() xor stream[i].toInt()).toByte() }
        val tag = Sha256.hmac(macKey, "v1\u0000".encodeToByteArray() + nonce + ciphertext)
        return "{\"v\":1,\"alg\":\"$ALG\",\"nonce\":\"${Base64.encode(nonce)}\""+
               ",\"ciphertext\":\"${Base64.encode(ciphertext)}\",\"tag\":\"${Base64.encode(tag)}\"}"
    }
    fun isEnvelopeJson(json: String): Boolean =
        json.contains("\"ciphertext\"") && json.contains("\"tag\"") && json.contains("\"nonce\"")
    fun decryptText(key: String, json: String): String {
        val nonceB64 = JsonMini.stringField(json, "nonce") ?: throw EnvelopeException("not an envelope object")
        val cipherB64 = JsonMini.stringField(json, "ciphertext") ?: throw EnvelopeException("not an envelope object")
        val tagB64 = JsonMini.stringField(json, "tag") ?: throw EnvelopeException("not an envelope object")
        if (JsonMini.stringField(json, "alg") != ALG) throw EnvelopeException("unsupported envelope alg")
        val (encKey, macKey) = derive(key)
        val nonce = decodeB64(nonceB64); val ciphertext = decodeB64(cipherB64); val tag = decodeB64(tagB64)
        val expected = Sha256.hmac(macKey, "v1\u0000".encodeToByteArray() + nonce + ciphertext)
        if (!tag.contentEquals(expected)) throw EnvelopeException("authentication failed (wrong key or tampered data)")
        val stream = keystream(encKey, nonce, ciphertext.size)
        return ByteArray(ciphertext.size) { i -> (ciphertext[i].toInt() xor stream[i].toInt()).toByte() }
            .decodeToString()
    }
    private fun decodeB64(text: String): ByteArray = try {
        Base64.decode(text)
    } catch (e: Exception) { throw EnvelopeException("envelope field is not valid base64") }
}

object JsonMini {
    fun escape(text: String): String = buildString {
        for (ch in text) when (ch) {
            '"' -> append("\\\""); '\\' -> append("\\\\")
            '\n' -> append("\\n"); '\r' -> append("\\r"); '\t' -> append("\\t")
            else -> if (ch.code < 0x20) append("\\u" + ch.code.toString(16).padStart(4, '0')) else append(ch)
        }
    }
    fun stringField(json: String, field: String): String? {
        val pattern = Regex("\"" + Regex.escape(field) + "\"\\s*:\\s*\"((?:\\\\.|[^\"\\\\])*)\"")
        val raw = pattern.find(json)?.groupValues?.get(1) ?: return null
        return unescape(raw)
    }
    private fun unescape(raw: String): String = buildString {
        var i = 0
        while (i < raw.length) {
            val ch = raw[i]
            if (ch == '\\' && i + 1 < raw.length) {
                when (val n = raw[i + 1]) {
                    'n' -> { append('\n'); i += 2 }
                    'r' -> { append('\r'); i += 2 }
                    't' -> { append('\t'); i += 2 }
                    'u' -> { append(raw.substring(i + 2, minOf(i + 6, raw.length)).toIntOrNull(16)?.toChar() ?: '?'); i += 6 }
                    else -> { append(n); i += 2 }
                }
            } else { append(ch); i++ }
        }
    }
}
