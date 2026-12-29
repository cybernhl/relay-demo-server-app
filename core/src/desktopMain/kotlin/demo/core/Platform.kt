package demo.core

import java.security.SecureRandom
actual fun secureRandomBytes(count: Int): ByteArray =
    ByteArray(count).also { SecureRandom().nextBytes(it) }
