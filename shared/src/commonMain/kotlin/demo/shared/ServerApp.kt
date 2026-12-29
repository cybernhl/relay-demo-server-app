package demo.shared

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import demo.core.ClientKeyStore
import demo.core.DemoHttpServer
import demo.core.ServerService
import demo.core.secureRandomBytes
import demo.core.toHex

/**
 * Server-sdk UI: manage multiple clients and their request/respond
 * keys, watch connected clients, optionally debug client content.
 * Keys are memory-only; UI shows fingerprints, never the key itself
 * after entry (password field). Debug content only when toggled on.
 */
@Composable
fun ServerApp() {
    val store = remember { ClientKeyStore() }
    var version by remember { mutableStateOf(0) }
    var newId by remember { mutableStateOf("demo-client-1") }
    var newLabel by remember { mutableStateOf("") }
    var newKey by remember { mutableStateOf("") }
    var port by remember { mutableStateOf("8791") }
    var running by remember { mutableStateOf(false) }
    var debug by remember { mutableStateOf(false) }
    var server by remember { mutableStateOf<DemoHttpServer?>(null) }
    val logs = remember { mutableStateListOf<String>() }
    fun refresh() { version++ }
    MaterialTheme {
        Column(Modifier.fillMaxSize().padding(16.dp),
               verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Text("Server SDK 操作介面（CMP+KMP）", style = MaterialTheme.typography.headlineSmall)
            Text("設定多組 clients 的 request/respond 加解密 keys；每個 client 用自己的 key，" +
                 "互不能解。也可以不用 UI：server-sdk 直接串 Spring Boot starter，或本 app --cli standalone（見 docs/cmp.md）。")
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedTextField(newId, { newId = it }, label = { Text("client_id") },
                    singleLine = true, modifier = Modifier.weight(1f))
                OutlinedTextField(newLabel, { newLabel = it }, label = { Text("名稱（選填）") },
                    singleLine = true, modifier = Modifier.weight(1f))
            }
            OutlinedTextField(newKey, { newKey = it }, label = { Text("該 client 的 key") },
                visualTransformation = PasswordVisualTransformation(),
                singleLine = true, modifier = Modifier.fillMaxWidth())
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(onClick = { newKey = secureRandomBytes(16).toHex() }) { Text("產生隨機 key") }
                Button(enabled = newId.isNotBlank() && newKey.isNotEmpty(), onClick = {
                    store.upsert(newId.trim(), newLabel.trim(), newKey)
                    logs.add("已設定 client ${newId.trim()}（fingerprint ${store.find(newId.trim())?.fingerprint}）")
                    newKey = ""; refresh()
                }) { Text("新增/更新 client key") }
                Button(onClick = {
                    listOf("demo-client-1", "demo-client-2").forEach {
                        store.upsert(it, it, secureRandomBytes(16).toHex())
                    }
                    logs.add("已產生示範 clients demo-client-1 / demo-client-2（隨機 key）")
                    refresh()
                }) { Text("產生示範 clients") }
            }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedTextField(port, { port = it.filter { c -> c.isDigit() } },
                    label = { Text("Port") }, singleLine = true, modifier = Modifier.width(110.dp))
                Button(onClick = {
                    if (running) { server?.stop(); server = null; running = false; logs.add("server 已停止") }
                    else try {
                        val svc = ServerService(store) { msg -> logs.add(msg); refresh() }
                        val srv = DemoHttpServer(port.toIntOrNull() ?: 8791, svc::handle)
                        srv.start(); server = srv; running = true
                        logs.add("server 啟動 port=$port，clients=${store.clients.size}")
                    } catch (e: Exception) { logs.add("\u2717 啟動失敗: ${e.message}") }
                }) { Text(if (running) "停止 server" else "啟動 server") }
                Row(Modifier.padding(top = 8.dp)) {
                    Text("Debug 顯示 client 內容", Modifier.padding(top = 6.dp))
                    Switch(debug, { debug = it; store.debugEnabled = it; refresh() })
                }
            }
            Text("目前 clients（${store.clients.size}）— key 只顯示 fingerprint", style = MaterialTheme.typography.titleMedium)
            key(version) {
                LazyColumn(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    items(store.clients.toList()) { client ->
                        Card(Modifier.fillMaxWidth()) {
                            Column(Modifier.padding(10.dp)) {
                                Text("${client.clientId}（${client.label}） fingerprint=${client.fingerprint}")
                                Text("狀態: ${client.lastSeen}，request 次數 ${client.requestCount}，${if (client.enabled) "啟用" else "停用"}")
                                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                    Button(onClick = { client.enabled = !client.enabled; refresh() }) {
                                        Text(if (client.enabled) "停用" else "啟用") }
                                    Button(onClick = { store.remove(client.clientId); refresh() }) { Text("刪除") }
                                }
                            }
                        }
                    }
                    if (debug) {
                        item { Text("Debug：clients 傳來/回去的內容", style = MaterialTheme.typography.titleMedium) }
                        items(store.debugLog.toList()) { entry ->
                            Card(Modifier.fillMaxWidth()) {
                                Text("[${entry.clientId}] ${entry.direction}\n${entry.content}",
                                     Modifier.padding(10.dp))
                            }
                        }
                    }
                    item { Text("Log", style = MaterialTheme.typography.titleMedium) }
                    items(logs.toList()) { line ->
                        Card(Modifier.fillMaxWidth()) { Text(line, Modifier.padding(10.dp)) }
                    }
                }
            }
        }
    }
}
