pluginManagement {
    repositories { google(); mavenCentral(); gradlePluginPortal() }
}
dependencyResolutionManagement {
    repositories { google(); mavenCentral() }
}
rootProject.name = "relay-demo-server-app"
include(":core")     // KMP logic: envelope / flow (no UI)
include(":shared")   // CMP shared UI (Android + Desktop)
include(":desktop")
project(":desktop").projectDir = file("./app/desktop")
include(":androidApp")
project(":androidApp").projectDir = file("./app/androidApp")
