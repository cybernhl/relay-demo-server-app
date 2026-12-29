package demo.relayserver.desktop

import androidx.compose.ui.window.Window
import androidx.compose.ui.window.application
import demo.shared.ServerApp

fun main() = application {
    Window(onCloseRequest = ::exitApplication, title = "Relay Demo Server") { ServerApp() }
}
