package demo.shared

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import demo.core.DemoHttpServer
import demo.core.Envelope
import demo.core.ServerService
import demo.core.secureRandomBytes
import demo.core.toHex

/** Server demo UI: set a key, serve encrypt/decrypt/mock endpoints. */
@Composable
fun ServerApp() {
    var key by remember { mutableStateOf("") }
    var port by remember { mutableStateOf("8791") }
    var running by remember { mutableStateOf(false) }
    var server by remember { mutableStateOf<DemoHttpServer?>(null) }
    val logs = remember { mutableStateListOf<String>() }
    MaterialTheme {
        Column(Modifier.fillMaxSize().padding(16.dp),
               verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Text("Relay Demo Server（CMP+KMP）", style = MaterialTheme.typography.headlineSmall)
            Text("設定一組 key（只存記憶體，不落 repo/log）；client 明碼 request 進來，" +
                 "用 key 加密丟回；加密 respond 回來，用 key 解密丟回 client。")
            OutlinedTextField(key, { key = it }, label = { Text("Key") },
                visualTransformation = PasswordVisualTransformation(),
                modifier = Modifier.fillMaxWidth(), singleLine = true)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(onClick = { key = secureRandomBytes(16).toHex() }) { Text("產生隨機 key") }
                Text(if (key.isEmpty()) "尚未設定 key" else "fingerprint: ${Envelope.fingerprint(key)}",
                     modifier = Modifier.padding(top = 12.dp))
            }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedTextField(port, { port = it.filter { c -> c.isDigit() } },
                    label = { Text("Port") }, singleLine = true, modifier = Modifier.width(120.dp))
                Button(onClick = {
                    if (running) { server?.stop(); server = null; running = false; logs.add("server 已停止") }
                    else {
                        try {
                            val svc = ServerService({ key }) { msg -> logs.add(msg) }
                            val srv = DemoHttpServer(port.toIntOrNull() ?: 8791, svc::handle)
                            srv.start(); server = srv; running = true
                            logs.add("server 啟動 port=${port}（/api/encrypt-request、/api/decrypt-respond、/mock-api/echo）")
                        } catch (e: Exception) { logs.add("✗ 啟動失敗: ${e.message}") }
                    }
                }) { Text(if (running) "停止 server" else "啟動 server") }
            }
            Text("Android 模擬器 client 連 host 用 http://10.0.2.2:$port；Desktop 用 http://127.0.0.1:$port")
            LazyColumn(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                items(logs) { line ->
                    Card(Modifier.fillMaxWidth()) { Text(line, Modifier.padding(10.dp)) }
                }
            }
        }
    }
}
