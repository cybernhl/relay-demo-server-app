package demo.core

import java.io.BufferedReader
import java.io.InputStreamReader
import java.net.HttpURLConnection
import java.net.ServerSocket
import java.net.Socket
import java.net.URL
import kotlin.concurrent.thread

actual fun postJson(url: String, payload: String): Pair<Int, String> {
    val conn = URL(url).openConnection() as HttpURLConnection
    conn.requestMethod = "POST"
    conn.connectTimeout = 10_000
    conn.readTimeout = 10_000
    conn.doOutput = true
    conn.setRequestProperty("Content-Type", "application/json; charset=utf-8")
    conn.outputStream.use { it.write(payload.encodeToByteArray()) }
    val stream = if (conn.responseCode in 200..299) conn.inputStream else conn.errorStream
    val text = stream?.bufferedReader(Charsets.UTF_8)?.readText() ?: ""
    return conn.responseCode to text
}

actual class DemoHttpServer actual constructor(
    private val port: Int,
    private val handler: (path: String, body: String) -> Pair<Int, String>
) {
    @Volatile private var running = false
    private var socket: ServerSocket? = null
    actual fun start() {
        val server = ServerSocket(port)
        socket = server; running = true
        thread(isDaemon = true, name = "demo-http") {
            while (running) {
                try { handle(server.accept()) } catch (e: Exception) { if (!running) break }
            }
        }
    }
    actual fun stop() { running = false; socket?.close(); socket = null }
    private fun handle(client: Socket) {
        client.use { sock ->
            val reader = BufferedReader(InputStreamReader(sock.getInputStream(), Charsets.UTF_8))
            val requestLine = reader.readLine() ?: return
            val path = requestLine.split(" ").getOrNull(1) ?: "/"
            var length = 0
            while (true) {
                val line = reader.readLine() ?: break
                if (line.isEmpty()) break
                if (line.lowercase().startsWith("content-length:"))
                    length = line.substringAfter(":").trim().toIntOrNull() ?: 0
            }
            val buf = CharArray(length)
            var read = 0
            while (read < length) {
                val n = reader.read(buf, read, length - read)
                if (n < 0) break
                read += n
            }
            val (status, body) = try { handler(path, String(buf, 0, read)) }
                catch (e: Exception) { 500 to "{\"error\":\"${JsonMini.escape(e.message ?: "internal")}\"}" }
            val bytes = body.encodeToByteArray()
            val head = "HTTP/1.1 $status OK\r\nContent-Type: application/json; charset=utf-8\r\n" +
                "Content-Length: ${bytes.size}\r\nConnection: close\r\n\r\n"
            sock.getOutputStream().use { it.write(head.encodeToByteArray()); it.write(bytes) }
        }
    }
}
